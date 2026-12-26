"""Shared scoring logic. Every endpoint goes through here, so scores always agree."""

from __future__ import annotations

from fastapi import HTTPException

from . import explain
from .config import settings
from .features import pressure_phrases
from .models import Prediction, store
from .schemas import Analysis, ScannedEmail
from .trust import is_known_domain, is_promotional, is_trusted_sender

TOP_REASONS = 8


def display_score(probability: float) -> int:
    """Probability as 0-100, rounded down and capped. No other remapping."""
    return min(int(probability * 100 + 1e-9), settings.risk_display_cap)


def risk_level(prediction: str, risk: int, warnings: list[str]) -> str:
    """'high' always means the model said PHISH, so colour and label cannot disagree."""
    if prediction == "PHISH":
        return "high"
    return "medium" if risk >= explain.MEDIUM_FROM or warnings else "low"


def too_short(subject: str, body: str) -> bool:
    return len(f"{subject} {body}".split()) < settings.min_words


def require_ready() -> None:
    if not store.ready:
        raise HTTPException(503, "The model is not loaded. See the setup guide for the model files.")


def require_content(subject: str, body: str) -> None:
    """Refuse text the model cannot judge, before any quota is spent."""
    if too_short(subject, body):
        raise HTTPException(
            422, f"Too short to judge reliably. Paste the full email, at least {settings.min_words} words."
        )


def analyze(subject: str, body: str, sender: str, reply_to: str, reword: bool = True) -> Analysis:
    """Score and explain one email."""
    result: Prediction = store.predict(subject, body, sender, reply_to)
    risk = display_score(result.probability)
    reasons = explain.explain(store, result, subject, body)
    warnings = explain.extra_checks(result.features, reasons, pressure_phrases(subject, body))
    sections = explain.devils_advocate(
        risk, result.prediction, store.threshold, reasons, warnings, result.features
    )
    source = "shap"
    if reword:
        sections, source = explain.rephrase(sections, settings)
    anomaly = store.anomaly_score(sender, result.features)
    return Analysis(
        risk_score=risk,
        raw_probability=round(result.probability, 6),
        threshold=store.threshold,
        prediction=result.prediction,
        risk_level=risk_level(result.prediction, risk, warnings),
        anomaly_score=anomaly,
        combined_score=risk if anomaly is None else round(0.7 * risk + 0.3 * anomaly),
        known_domain=is_known_domain(sender),
        is_promotional=is_promotional(subject, body, sender),
        features=result.features,
        top_shap=reasons[:TOP_REASONS],
        warnings=warnings,
        sections=sections,
        analysis=explain.format_sections(sections),
        explanation_source=source,
    )


def scan_email(email: dict) -> ScannedEmail:
    """Score one inbox email. PHISH is always flagged, whoever the sender is."""
    base = {k: email.get(k, "") for k in ("id", "subject", "sender", "date", "snippet")}
    subject, body, sender = email["subject"], email["body"], email["sender"]
    if too_short(subject, body):
        return ScannedEmail(**base, scored=False, skip_reason="Too little text to score")
    a = analyze(subject, body, sender, email.get("reply_to", ""), reword=False)
    return ScannedEmail(
        **base,
        scored=True,
        risk_score=a.risk_score,
        raw_probability=a.raw_probability,
        prediction=a.prediction,
        risk_level=a.risk_level,
        flagged=a.prediction == "PHISH",
        trusted=is_trusted_sender(sender, email.get("authentication", "")),
        is_promotional=a.is_promotional,
        top_reasons=a.top_shap[:4],
        sections=a.sections,
    )
