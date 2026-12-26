"""Who is calling, what plan they are on, and how much they have used."""

from __future__ import annotations

import logging
import secrets
import sqlite3
import threading
import time
from collections import defaultdict, deque
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone

from fastapi import Depends, Header, HTTPException, Request

from .config import settings

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Plan:
    monthly: int | None  # None means unlimited
    scan_max: int
    auto_scan: bool


PLANS = {
    "personal": Plan(monthly=50, scan_max=10, auto_scan=False),
    "startup": Plan(monthly=500, scan_max=50, auto_scan=True),
    "enterprise": Plan(monthly=None, scan_max=50, auto_scan=True),
}


@dataclass(frozen=True)
class User:
    uid: str
    email: str
    name: str
    is_demo: bool


class AccountStore:
    """Plans and monthly usage in SQLite, safe to call from several threads."""

    def __init__(self) -> None:
        self._lock = threading.Lock()

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(settings.database_path)
        db.execute("CREATE TABLE IF NOT EXISTS accounts (uid TEXT PRIMARY KEY, plan TEXT NOT NULL)")
        db.execute(
            "CREATE TABLE IF NOT EXISTS usage "
            "(uid TEXT, month TEXT, used INTEGER NOT NULL, PRIMARY KEY (uid, month))"
        )
        return db

    @staticmethod
    def _month() -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m")

    def plan_name(self, uid: str) -> str | None:
        with closing(self._connect()) as db:
            row = db.execute("SELECT plan FROM accounts WHERE uid = ?", (uid,)).fetchone()
        return row[0] if row else None

    def plan(self, uid: str) -> Plan:
        """The chosen plan. Personal applies until one is chosen."""
        return PLANS[self.plan_name(uid) or "personal"]

    def set_plan(self, uid: str, plan: str) -> None:
        with self._lock, closing(self._connect()) as db, db:
            db.execute(
                "INSERT INTO accounts VALUES (?, ?) ON CONFLICT(uid) DO UPDATE SET plan = excluded.plan",
                (uid, plan),
            )

    def used(self, uid: str) -> int:
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT used FROM usage WHERE uid = ? AND month = ?", (uid, self._month())
            ).fetchone()
        return row[0] if row else 0

    def remaining(self, uid: str) -> int | None:
        limit = self.plan(uid).monthly
        return None if limit is None else max(0, limit - self.used(uid))

    def consume(self, uid: str) -> bool:
        """Spend one analysis. False when the monthly limit is reached."""
        limit = self.plan(uid).monthly
        with self._lock, closing(self._connect()) as db, db:
            key = (uid, self._month())
            db.execute("INSERT OR IGNORE INTO usage VALUES (?, ?, 0)", key)
            if limit is None:
                cursor = db.execute("UPDATE usage SET used = used + 1 WHERE uid = ? AND month = ?", key)
            else:
                cursor = db.execute(
                    "UPDATE usage SET used = used + 1 WHERE uid = ? AND month = ? AND used < ?",
                    (*key, limit),
                )
            return cursor.rowcount == 1

    def spend_or_429(self, uid: str) -> None:
        if not self.consume(uid):
            raise HTTPException(429, "You have used all analyses in your plan this month.")


accounts = AccountStore()


# --- Sessions -------------------------------------------------------------------------

DEMO_LIFETIME = 12 * 3600
_demo_sessions: dict[str, tuple[User, float]] = {}


def start_demo_session() -> str:
    """Create a guest session. Only called when DEMO_MODE is on."""
    now = time.time()
    for token in [t for t, (_, expires) in _demo_sessions.items() if expires < now]:
        del _demo_sessions[token]
    token = "demo_" + secrets.token_urlsafe(32)
    uid = "demo:" + secrets.token_hex(8)
    _demo_sessions[token] = (User(uid, "", "Guest", True), now + DEMO_LIFETIME)
    accounts.set_plan(uid, "startup")
    return token


def verify_firebase(token: str) -> dict:
    """Check signature, expiry, issuer and audience against Google's public keys."""
    from google.auth.transport.requests import Request as GoogleRequest
    from google.oauth2 import id_token

    claims = id_token.verify_firebase_token(
        token, GoogleRequest(), audience=settings.firebase_project_id, clock_skew_in_seconds=10
    )
    if claims.get("iss") != f"https://securetoken.google.com/{settings.firebase_project_id}":
        raise ValueError("unexpected issuer")
    return claims


def current_user(authorization: str = Header("")) -> User:
    """FastAPI dependency: the signed-in user, or 401."""
    token = authorization.removeprefix("Bearer ").strip()
    if not token:
        raise HTTPException(401, "Please log in to continue.")
    if token.startswith("demo_"):
        session = _demo_sessions.get(token)
        if settings.demo_mode and session and session[1] > time.time():
            return session[0]
        raise HTTPException(401, "This guest session has ended. Start a new one.")
    if not settings.firebase_project_id:
        raise HTTPException(503, "Login is not configured: set FIREBASE_PROJECT_ID.")
    try:
        claims = verify_firebase(token)
    except Exception as error:
        log.info("rejected token: %s", type(error).__name__)
        raise HTTPException(401, "Your session has expired. Please log in again.") from None
    if not claims.get("email_verified"):
        raise HTTPException(403, "Please verify your email address first.")
    email = claims.get("email", "")
    return User(claims["sub"], email, claims.get("name") or email.split("@")[0], False)


# --- Rate limiting --------------------------------------------------------------------


class RateLimiter:
    """Sliding one-minute window per key, in memory (one process)."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, limit: int) -> None:
        now = time.monotonic()
        with self._lock:
            hits = self._hits[key]
            while hits and hits[0] < now - 60:
                hits.popleft()
            if len(hits) >= limit:
                raise HTTPException(429, "Too many requests. Wait a minute and try again.")
            hits.append(now)
            if len(self._hits) > 10_000:
                for stale in [k for k, h in self._hits.items() if not h or h[-1] < now - 60]:
                    del self._hits[stale]

    def reset(self) -> None:
        self._hits.clear()


limiter = RateLimiter()


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def limit_analysis(user: User = Depends(current_user)) -> User:
    limiter.check(f"analyze:{user.uid}", settings.rate_limit_per_minute)
    return user


def limit_scan(user: User = Depends(current_user)) -> User:
    limiter.check(f"scan:{user.uid}", settings.scan_limit_per_minute)
    return user
