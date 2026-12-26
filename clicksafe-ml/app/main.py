"""HTTP routes. Run from clicksafe-ml/:  python -m uvicorn app.main:app --port 8000"""

from __future__ import annotations

import logging
from collections import defaultdict
from contextlib import asynccontextmanager
from urllib.parse import quote

import numpy as np
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import gmail
from .accounts import (
    PLANS,
    User,
    accounts,
    client_ip,
    current_user,
    limit_analysis,
    limit_scan,
    limiter,
    start_demo_session,
)  # fmt: skip
from .autoscan import AutoScanner, auto_scans
from .config import MAX_REQUEST_BYTES, settings
from .features import address_of
from .models import store
from .schemas import Analysis, DemoAnalysis, EmailRequest, PlanRequest, ScanResult, Source
from .service import analyze, display_score, require_content, require_ready, scan_email

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("clicksafe")

VERSION = "3.1.0"
TOOL_PAGE = "/app/tool/inbox"


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        store.load(settings.models_dir, settings.data_dir, settings.embedding_model)
    except FileNotFoundError as error:
        log.error("model file missing: %s. Scoring is disabled; see the README.", error.filename)
    yield
    auto_scans.stop_all()


app = FastAPI(title="ClickSafe API", version=VERSION, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def guard(request: Request, call_next):
    """Reject oversized requests early and set safe headers."""
    length = request.headers.get("content-length", "0")
    if not length.isdigit() or int(length) > MAX_REQUEST_BYTES:
        return JSONResponse({"detail": "Request too large."}, 413)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    if request.url.path.startswith("/app"):
        # Built assets have a content hash in their name, so they can be cached for good.
        hashed = request.url.path.startswith("/app/assets/") and response.status_code == 200
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable" if hashed else "no-cache"
    return response


@app.exception_handler(gmail.GmailNotConnected)
async def gmail_not_connected(_: Request, error: gmail.GmailNotConnected) -> JSONResponse:
    return JSONResponse({"detail": str(error), "code": "gmail_not_connected"}, 409)


@app.exception_handler(gmail.MailboxError)
async def mailbox_error(_: Request, error: gmail.MailboxError) -> JSONResponse:
    return JSONResponse({"detail": str(error), "code": "mailbox_error"}, 502)


# --- Service --------------------------------------------------------------------------


@app.get("/")
def root(state: str = "", code: str = "", error: str = ""):
    """Service banner. Also the default OAuth return address, forwarded to the callback."""
    if state:
        return gmail_callback(state, code, error)
    return {"status": "ClickSafe API running", "version": VERSION, "site": "/app/", "docs": "/docs"}


@app.get("/health")
def health() -> dict:
    return {"status": "ok" if store.ready else "degraded", "model_loaded": store.ready}


@app.get("/config")
def public_config() -> dict:
    """What the website needs to know before login."""
    return {
        "demo_mode": settings.demo_mode,
        "login_enabled": bool(settings.firebase_project_id),
        "free_analyses": settings.free_analyses,
        "min_words": settings.min_words,
        "plans": {name: vars(plan) for name, plan in PLANS.items()},
    }


@app.get("/stats")
def stats() -> dict:
    """Facts about the shipped model. Accuracy figures come from docs/MODEL.md."""
    return {
        "total_emails": 82_888,
        "emails_trained": 64_332,
        "sender_profiles": len(store.profiles),
        "model_threshold": store.threshold,
        "test_accuracy": 0.984,
        "features_count": 401,
    }


# --- Account --------------------------------------------------------------------------


def account_view(user: User) -> dict:
    plan = accounts.plan(user.uid)
    return {
        "email": user.email,
        "name": user.name,
        "is_demo": user.is_demo,
        "plan": accounts.plan_name(user.uid),
        "used": accounts.used(user.uid),
        "remaining": accounts.remaining(user.uid),
        "limits": vars(plan),
    }


@app.post("/demo/session")
def demo_session(request: Request) -> dict:
    """Open a guest session. Available only with DEMO_MODE=true."""
    if not settings.demo_mode:
        raise HTTPException(404, "Guest access is turned off on this server.")
    limiter.check(f"session:{client_ip(request)}", 10)
    return {"token": start_demo_session()}


@app.get("/account")
def get_account(user: User = Depends(current_user)) -> dict:
    return account_view(user)


@app.post("/account/plan")
def choose_plan(body: PlanRequest, user: User = Depends(current_user)) -> dict:
    """Switch plan. No payment exists in this project."""
    accounts.set_plan(user.uid, body.plan)
    if not PLANS[body.plan].auto_scan:
        auto_scans.stop(user.uid)
    return account_view(user)


# --- Analysis -------------------------------------------------------------------------


@app.post("/predict", response_model=Analysis)
def predict(email: EmailRequest, user: User = Depends(limit_analysis)) -> Analysis:
    """Score and explain one email. Costs one analysis."""
    require_ready()
    require_content(email.subject, email.body)
    accounts.spend_or_429(user.uid)
    return analyze(email.subject, email.body, email.sender, email.reply_to)


@app.post("/predict/dev", response_model=Analysis)
def predict_dev(email: EmailRequest, request: Request) -> Analysis:
    """Same as /predict without login, for local development. Needs DEMO_MODE=true."""
    if not settings.demo_mode:
        raise HTTPException(404, "Not available.")
    limiter.check(f"dev:{client_ip(request)}", settings.rate_limit_per_minute)
    require_ready()
    require_content(email.subject, email.body)
    return analyze(email.subject, email.body, email.sender, email.reply_to)


@app.post("/llm/analyze")
def llm_analyze(email: EmailRequest, user: User = Depends(limit_analysis)) -> dict:
    """Devil's Advocate sections only. Costs one analysis."""
    result = predict(email, user)
    return {
        "risk_score": result.risk_score,
        "raw_probability": result.raw_probability,
        "prediction": result.prediction,
        "explanation_source": result.explanation_source,
        "analysis": result.analysis,
        **result.sections.model_dump(),
    }


_trials: dict[str, int] = defaultdict(int)


@app.get("/demo/trials")
def demo_trials(request: Request) -> dict:
    return {"trials_left": max(0, settings.free_analyses - _trials[client_ip(request)])}


@app.post("/demo/analyze", response_model=DemoAnalysis)
def demo_analyze(email: EmailRequest, request: Request) -> DemoAnalysis:
    """Free trial on the landing page, counted per address until the server restarts."""
    ip = client_ip(request)
    limiter.check(f"demo:{ip}", settings.rate_limit_per_minute)
    require_ready()
    require_content(email.subject, email.body)
    if _trials[ip] >= settings.free_analyses:
        raise HTTPException(429, "You have used your free analyses. Create an account to continue.")
    _trials[ip] += 1
    result = analyze(email.subject, email.body, email.sender, email.reply_to, reword=False)
    return DemoAnalysis(**result.model_dump(), trials_left=settings.free_analyses - _trials[ip])


# --- Inbox ----------------------------------------------------------------------------


def open_mailbox(user: User, source: str):
    if source == "sample":
        return gmail.sample_mailbox(user.uid)
    if user.is_demo:
        raise HTTPException(403, "Guests use the sample inbox. Create an account to connect Gmail.")
    return gmail.gmail_mailbox(user.uid)


@app.get("/gmail/status")
def gmail_status(user: User = Depends(current_user)) -> dict:
    """Connection state. Never starts a login."""
    if user.is_demo:
        return {"connected": False, "address": "", "message": "Guests use the sample inbox."}
    try:
        return {"connected": True, "address": gmail.gmail_mailbox(user.uid).address(), "message": ""}
    except (gmail.GmailNotConnected, gmail.MailboxError) as error:
        return {"connected": False, "address": "", "message": str(error)}


@app.get("/gmail/connect")
def gmail_connect(user: User = Depends(current_user)) -> dict:
    """Return the Google consent page to open."""
    if user.is_demo:
        raise HTTPException(403, "Create an account to connect your own Gmail.")
    return {"auth_url": gmail.start_connection(user.uid)}


@app.get("/gmail/callback", include_in_schema=False)
def gmail_callback(state: str = "", code: str = "", error: str = "") -> RedirectResponse:
    """Google returns here after consent."""
    outcome = "gmail=connected"
    try:
        if error or not code:
            raise gmail.MailboxError("Gmail access was not granted.")
        gmail.finish_connection(state, code)
    except gmail.MailboxError as problem:
        outcome = "gmail_error=" + quote(str(problem))
    return RedirectResponse(f"{TOOL_PAGE}?{outcome}", 303)


@app.post("/gmail/disconnect")
def gmail_disconnect(user: User = Depends(current_user)) -> dict:
    auto_scans.stop(user.uid)
    gmail.disconnect(user.uid)
    return {"connected": False}


@app.post("/gmail/scan", response_model=ScanResult)
def gmail_scan(
    max_results: int = Query(20, ge=1, le=50),
    auto_quarantine: bool = False,
    source: Source = "gmail",
    user: User = Depends(limit_scan),
) -> ScanResult:
    """Score recent emails. Each scored email costs one analysis."""
    require_ready()
    mailbox = open_mailbox(user, source)
    emails = mailbox.recent(min(max_results, accounts.plan(user.uid).scan_max))
    results, quota_reached = [], False
    for email in emails:
        if accounts.remaining(user.uid) == 0:
            quota_reached = True
            break
        result = scan_email(email)
        if result.scored:
            accounts.consume(user.uid)
        if result.flagged and auto_quarantine and not result.trusted:
            mailbox.quarantine(result.id)
            result.quarantined = True
        results.append(result)
    if quota_reached and not results:
        raise HTTPException(429, "You have used all analyses in your plan this month.")
    scored = [r for r in results if r.scored]
    flagged = sum(r.flagged for r in scored)
    return ScanResult(
        source=source,
        total=len(results),
        analyzed=len(scored),
        flagged_count=flagged,
        safe_count=len(scored) - flagged,
        skipped_count=len(results) - len(scored),
        quarantined=sum(r.quarantined for r in results),
        quota_reached=quota_reached,
        emails=results,
    )


@app.post("/gmail/quarantine/{email_id}")
def quarantine(email_id: str, source: Source = "gmail", user: User = Depends(current_user)) -> dict:
    """Move one email to spam."""
    open_mailbox(user, source).quarantine(email_id)
    return {"ok": True, "email_id": email_id}


@app.post("/gmail/sample/reset")
def reset_sample(user: User = Depends(current_user)) -> dict:
    """Put the sample inbox back to its starting state."""
    gmail.sample_mailbox(user.uid, reset=True)
    return {"ok": True}


@app.post("/gmail/auto-scan/start")
def start_auto_scan(
    interval_minutes: int = Query(5, ge=1, le=1440),
    auto_quarantine: bool = False,
    source: Source = "gmail",
    user: User = Depends(current_user),
) -> dict:
    """Check the inbox on a schedule. Moves mail only with auto_quarantine=true."""
    require_ready()
    if not accounts.plan(user.uid).auto_scan:
        raise HTTPException(403, "Auto-scan is part of the Startup and Enterprise plans.")
    open_mailbox(user, source)  # fail now rather than inside the worker
    scanner = AutoScanner(
        user.uid, source, interval_minutes, auto_quarantine, lambda: open_mailbox(user, source)
    )
    started = auto_scans.start(scanner)
    return {"status": "started" if started else "already running", **auto_scans.status(user.uid)}


@app.post("/gmail/auto-scan/stop")
def stop_auto_scan(user: User = Depends(current_user)) -> dict:
    auto_scans.stop(user.uid)
    return {"status": "stopped", **auto_scans.status(user.uid)}


@app.get("/gmail/auto-scan/status")
def auto_scan_status(user: User = Depends(current_user)) -> dict:
    return auto_scans.status(user.uid)


# --- Senders --------------------------------------------------------------------------


def slope(values: list[int]) -> float:
    return round(float(np.polyfit(range(len(values)), values, 1)[0]), 2) if len(values) > 1 else 0.0


def timeline_view(sender: str, source: str, timeline: list[dict], chronological: bool, note: str) -> dict:
    """Summary of one sender. A trend is reported only when the order is known."""
    risks = [t["risk"] for t in timeline]
    trend = slope(risks) if chronological else None
    phishing = sum(t["prediction"] == "PHISH" for t in timeline)
    escalating = trend is not None and trend > 2 and phishing > 0
    return {
        "sender": sender, "source": source, "chronological": chronological, "emails": len(timeline),
        "escalation": trend, "escalating": escalating, "max_risk": max(risks),
        "avg_risk": round(sum(risks) / len(risks), 1), "phishing_count": phishing,
        "warning": escalating or phishing > 0, "timeline": timeline, "note": note,
    }  # fmt: skip


def score_timeline(emails: list[dict]) -> list[dict]:
    out = []
    for email in emails:
        result = store.predict(email["subject"], email["body"])
        out.append({
            "subject": email["subject"], "date": email["date"][:10],
            "risk": display_score(result.probability), "prediction": result.prediction,
        })  # fmt: skip
    return out


@app.get("/temporal/demo")
def temporal_demo(_: User = Depends(limit_analysis)) -> dict:
    """A written slow-burn scenario, scored live. Must stay above /temporal/{sender}."""
    require_ready()
    sender, emails = gmail.sample_escalation()
    note = "Fictional emails written to show a slow-burn attack. The scores are live model output."
    return timeline_view(sender, "sample", score_timeline(emails), True, note)


@app.get("/temporal/{sender:path}")
def temporal(sender: str, user: User = Depends(limit_analysis)) -> dict:
    """Risk history of a sender, from the user's Gmail if connected, else the public dataset."""
    require_ready()
    address = address_of(sender) or sender.strip().lower()
    if not user.is_demo:
        try:
            emails = gmail.gmail_mailbox(user.uid).from_sender(address)
        except gmail.GmailNotConnected:
            emails = []
        if len(emails) >= 3:
            return timeline_view(
                address, "gmail", score_timeline(emails), True, "Your Gmail messages, oldest first."
            )
    if store.history is None:
        raise HTTPException(503, "Sender history is not installed on this server.")
    rows = store.history[store.history["address"] == address]
    if rows.empty:
        raise HTTPException(404, "No history for this sender. At least 3 emails are needed.")
    timeline = [
        {
            "subject": row.subject,
            "date": "",
            "risk": display_score(row.probability),
            "prediction": "PHISH" if row.probability >= store.threshold else "LEGIT",
        }
        for row in rows.head(60).itertuples()
    ]
    note = "From the public training data, which has no dates, so no trend over time is shown."
    return timeline_view(address, "dataset", timeline, False, note)


@app.get("/sender-profile/{sender:path}")
def sender_profile(sender: str, _: User = Depends(limit_analysis)) -> dict:
    """Writing habits of a sender in the public dataset."""
    address = address_of(sender) or sender.strip().lower()
    profile = store.profiles.get(address)
    if profile is None:
        raise HTTPException(404, "No profile for this sender. Profiles exist for public dataset senders.")
    return {
        "sender": address,
        "email_count": int(profile["email_count"]),
        "avg_word_count": round(profile["avg_word_count"], 1),
        "std_word_count": round(profile["std_word_count"], 1),
        "avg_subject_len": round(profile["avg_subject_len"], 1),
        "avg_urgency": round(profile["avg_urgency"], 3),
        "avg_ai_likeness": round(float(profile["avg_ai_likeness"]), 3),
        "avg_word_len": round(profile["avg_word_len"], 2),
    }


class Site(StaticFiles):
    """The built website. Page addresses such as /app/tool/inbox are all handled by index.html."""

    async def get_response(self, path, scope):
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as error:
            if error.status_code != 404 or "." in path.replace("\\", "/").rsplit("/", 1)[-1]:
                raise
            return await super().get_response("index.html", scope)


if settings.frontend_dir.exists():
    app.mount("/app", Site(directory=settings.frontend_dir, html=True), name="site")
