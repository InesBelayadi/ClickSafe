"""Mailboxes: real Gmail accounts through OAuth, and a built-in sample inbox.

Each user authorises their own Gmail. Tokens are stored per user and are never shared.
"""

from __future__ import annotations

import base64
import hashlib
import html
import json
import logging
import os
import re
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .config import MAX_BODY, settings

log = logging.getLogger(__name__)

# gmail.modify covers reading and moving mail to spam. It cannot delete permanently.
SCOPES = ["https://www.googleapis.com/auth/gmail.modify"]
RECONNECT = "Gmail access is missing or has expired. Use Connect Gmail to authorise it again."


class GmailNotConnected(Exception):
    """The user has no usable Gmail authorisation."""


class MailboxError(Exception):
    """Gmail refused or failed a request."""


# --- Reading messages -----------------------------------------------------------------


def html_to_text(source: str) -> str:
    """Plain text from HTML, keeping link targets because the model needs them."""
    source = re.sub(r"(?is)<(script|style|head)\b.*?</\1>", " ", source)
    source = re.sub(
        r"""(?is)<a\b[^>]*?href\s*=\s*["']?(https?://[^"'\s>]+)[^>]*>(.*?)</a>""", r"\2 \1 ", source
    )
    source = re.sub(r"(?i)<(br|/p|/div|/tr|/li|/h\d)\b[^>]*>", "\n", source)
    text = html.unescape(re.sub(r"(?s)<[^>]+>", " ", source))
    return re.sub(r"\n\s*\n+", "\n\n", re.sub(r"[ \t\xa0]+", " ", text)).strip()


def extract_body(payload: dict) -> str:
    """First plain-text part, or the HTML part converted to text."""
    plain: list[str] = []
    rich: list[str] = []

    def walk(part: dict) -> None:
        data = part.get("body", {}).get("data")
        if data and not part.get("filename"):
            raw = base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))
            kind = part.get("mimeType", "")
            if kind in ("text/plain", "text/html"):
                (plain if kind == "text/plain" else rich).append(raw.decode("utf-8", "replace"))
        for child in part.get("parts", []):
            walk(child)

    walk(payload)
    text = "\n".join(plain).strip() or html_to_text("\n".join(rich))
    return text[:MAX_BODY]


def parse_message(message: dict) -> dict:
    """Gmail API message -> the plain dict used by the scanner."""
    payload = message.get("payload", {})
    headers: dict[str, str] = {}
    for item in payload.get("headers", []):
        # Keep the first of each: Gmail puts its own Authentication-Results on top.
        headers.setdefault(item["name"].lower(), item["value"])
    sent = datetime.fromtimestamp(int(message.get("internalDate", 0)) / 1000, timezone.utc)
    return {
        "id": message["id"],
        "subject": headers.get("subject", ""),
        "sender": headers.get("from", ""),
        "reply_to": headers.get("reply-to", ""),
        "authentication": headers.get("authentication-results", ""),
        "date": sent.isoformat(),
        "snippet": html.unescape(message.get("snippet", "")),
        "body": extract_body(payload),
    }


class GmailMailbox:
    """The signed-in user's own Gmail."""

    source = "gmail"

    def __init__(self, service) -> None:
        self._service = service

    def _run(self, request):
        from google.auth.exceptions import RefreshError
        from googleapiclient.errors import HttpError

        try:
            return request.execute()
        except RefreshError as error:
            raise GmailNotConnected(RECONNECT) from error
        except HttpError as error:
            if error.resp.status == 401:
                raise GmailNotConnected(RECONNECT) from error
            log.warning("gmail request failed: %s", error.resp.status)
            raise MailboxError(f"Gmail returned an error ({error.resp.status}). Try again.") from error

    def _fetch(self, limit: int, **query) -> list[dict]:
        messages = self._service.users().messages()
        listing = self._run(messages.list(userId="me", maxResults=limit, **query))
        return [
            parse_message(self._run(messages.get(userId="me", id=m["id"], format="full")))
            for m in listing.get("messages", [])
        ]

    def recent(self, limit: int) -> list[dict]:
        return self._fetch(limit, labelIds=["INBOX"])

    def from_sender(self, address: str, limit: int = 30) -> list[dict]:
        """Emails from one address, oldest first."""
        emails = self._fetch(limit, q=f'from:"{address}"')
        return sorted(emails, key=lambda e: e["date"])

    def quarantine(self, email_id: str) -> None:
        """Move to spam. The user can move it back from Gmail."""
        body = {"addLabelIds": ["SPAM"], "removeLabelIds": ["INBOX"]}
        self._run(self._service.users().messages().modify(userId="me", id=email_id, body=body))

    def address(self) -> str:
        return self._run(self._service.users().getProfile(userId="me"))["emailAddress"]


# --- Sample inbox ---------------------------------------------------------------------


def _load_json(name: str):
    return json.loads((Path(__file__).parent / name).read_text(encoding="utf-8"))


def sample_escalation() -> tuple[str, list[dict]]:
    """The written slow-burn scenario, dated relative to today."""
    data = _load_json("sample_escalation.json")
    now = datetime.now(timezone.utc)
    return data["sender"], [
        {**e, "date": (now - timedelta(days=e["days_ago"])).isoformat()} for e in data["emails"]
    ]


class SampleMailbox:
    """Fictional emails, scored by the real model. Lets every feature run without Gmail."""

    source = "sample"

    def __init__(self) -> None:
        now = datetime.now(timezone.utc)
        self._lock = threading.Lock()
        self._inbox: list[dict] = []
        self._queue: list[dict] = []
        for i, item in enumerate(_load_json("sample_inbox.json")):
            sent = now - timedelta(days=item["days_ago"], minutes=17 * i + 4)
            email = {
                "id": item["id"], "subject": item["subject"], "sender": item["sender"],
                "reply_to": item.get("reply_to", ""), "authentication": "", "body": item["body"],
                "date": sent.isoformat(), "snippet": " ".join(item["body"].split())[:150] + "...",
            }  # fmt: skip
            (self._queue if item.get("queued") else self._inbox).append(email)

    def recent(self, limit: int) -> list[dict]:
        with self._lock:
            return list(self._inbox[:limit])

    def from_sender(self, address: str, limit: int = 30) -> list[dict]:
        with self._lock:
            found = [e for e in self._inbox if address.lower() in e["sender"].lower()]
        return sorted(found, key=lambda e: e["date"])[:limit]

    def quarantine(self, email_id: str) -> None:
        with self._lock:
            kept = [e for e in self._inbox if e["id"] != email_id]
            if len(kept) == len(self._inbox):
                raise MailboxError("That email is no longer in the sample inbox.")
            self._inbox = kept

    def deliver_next(self) -> None:
        """Simulate one new arrival, so auto-scan has something to find."""
        with self._lock:
            if self._queue:
                email = self._queue.pop(0)
                email["date"] = datetime.now(timezone.utc).isoformat()
                self._inbox.insert(0, email)


_samples: dict[str, SampleMailbox] = {}


def sample_mailbox(uid: str, reset: bool = False) -> SampleMailbox:
    if reset or uid not in _samples:
        if len(_samples) > 500:
            _samples.pop(next(iter(_samples)))
        _samples[uid] = SampleMailbox()
    return _samples[uid]


# --- OAuth ----------------------------------------------------------------------------

_pending: dict[str, tuple[str, object, float]] = {}
_FLOW_LIFETIME = 600


def _token_path(uid: str) -> Path:
    return settings.gmail_token_dir / f"{hashlib.sha256(uid.encode()).hexdigest()}.json"


def _save(uid: str, credentials) -> None:
    settings.gmail_token_dir.mkdir(parents=True, exist_ok=True)
    path = _token_path(uid)
    path.write_text(credentials.to_json(), encoding="utf-8")
    path.chmod(0o600)


def start_connection(uid: str) -> str:
    """Return the Google consent URL for this user."""
    from google_auth_oauthlib.flow import Flow

    if not settings.gmail_credentials_path.exists():
        raise MailboxError("Gmail is not set up on this server: the OAuth credentials file is missing.")
    if settings.gmail_redirect_uri.startswith("http://localhost"):
        os.environ["OAUTHLIB_INSECURE_TRANSPORT"] = "1"  # http is allowed for localhost only
    now = time.time()
    for state in [s for s, (_, _, expires) in _pending.items() if expires < now]:
        del _pending[state]
    flow = Flow.from_client_secrets_file(
        str(settings.gmail_credentials_path), SCOPES, redirect_uri=settings.gmail_redirect_uri
    )
    state = secrets.token_urlsafe(24)
    url, _ = flow.authorization_url(access_type="offline", prompt="consent", state=state)
    _pending[state] = (uid, flow, now + _FLOW_LIFETIME)
    return url


def finish_connection(state: str, code: str) -> None:
    """Exchange Google's one-time code and store the token for the user who started it."""
    uid, flow, expires = _pending.pop(state, ("", None, 0.0))
    if flow is None or expires < time.time():
        raise MailboxError("This Gmail authorisation link has expired. Start again.")
    try:
        flow.fetch_token(code=code)
    except Exception as error:
        log.warning("gmail token exchange failed: %s", type(error).__name__)
        raise MailboxError("Google did not complete the authorisation. Try again.") from error
    _save(uid, flow.credentials)


def disconnect(uid: str) -> None:
    _token_path(uid).unlink(missing_ok=True)


def gmail_mailbox(uid: str) -> GmailMailbox:
    """The user's Gmail. Refreshes a stale token, never opens a login by itself."""
    from google.auth.exceptions import GoogleAuthError
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    path = _token_path(uid)
    if not path.exists():
        raise GmailNotConnected(RECONNECT)
    try:
        credentials = Credentials.from_authorized_user_file(str(path), SCOPES)
        if not credentials.valid:
            credentials.refresh(Request())
            _save(uid, credentials)
    except (GoogleAuthError, ValueError) as error:
        raise GmailNotConnected(RECONNECT) from error
    return GmailMailbox(build("gmail", "v1", credentials=credentials, cache_discovery=False))
