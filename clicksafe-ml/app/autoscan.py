"""Background inbox checks: one worker per user, stopped through an event."""

from __future__ import annotations

import logging
import threading
from collections import deque
from collections.abc import Callable
from datetime import datetime, timezone

from .accounts import accounts
from .service import scan_email

log = logging.getLogger(__name__)


class AutoScanner:
    """Checks a mailbox on a schedule and looks at each email once."""

    def __init__(
        self, uid: str, source: str, interval_minutes: int, auto_quarantine: bool, open_mailbox: Callable
    ) -> None:
        self.uid, self.source = uid, source
        self.interval_minutes, self.auto_quarantine = interval_minutes, auto_quarantine
        self._open_mailbox = open_mailbox
        self._stop = threading.Event()
        self._seen: set[str] = set()
        self._events: deque[dict] = deque(maxlen=30)
        self.checked = self.flagged = self.quarantined = self.runs = 0
        self.last_run: str | None = None
        self.message = "Starting"
        self._thread = threading.Thread(target=self._loop, name="auto-scan", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    @property
    def active(self) -> bool:
        return self._thread.is_alive() and not self._stop.is_set()

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.run_once()
                self.message = "Waiting for the next check"
            except Exception as error:  # keep the worker alive; show the problem to the user
                log.warning("auto-scan run failed: %s", error)
                self.message = str(error)
            self._stop.wait(self.interval_minutes * 60)

    def run_once(self) -> None:
        mailbox = self._open_mailbox()
        if self.runs and self.source == "sample":
            mailbox.deliver_next()
        self.runs += 1
        self.last_run = datetime.now(timezone.utc).isoformat()
        for email in mailbox.recent(10):
            if self._stop.is_set():
                return
            if email["id"] in self._seen:
                continue
            result = scan_email(email)
            if result.scored:
                if not accounts.consume(self.uid):
                    raise RuntimeError("Monthly limit reached. Auto-scan is paused.")
                self.checked += 1
            self._seen.add(email["id"])
            if not result.flagged:
                continue
            self.flagged += 1
            if self.auto_quarantine and not result.trusted:
                mailbox.quarantine(result.id)
                self.quarantined += 1
                result.quarantined = True
            self._events.appendleft({
                "time": self.last_run, "subject": result.subject, "sender": result.sender,
                "risk_score": result.risk_score, "quarantined": result.quarantined,
            })  # fmt: skip

    def status(self) -> dict:
        return {
            "active": self.active, "source": self.source, "interval_minutes": self.interval_minutes,
            "auto_quarantine": self.auto_quarantine, "runs": self.runs, "checked": self.checked,
            "flagged": self.flagged, "quarantined": self.quarantined, "last_run": self.last_run,
            "message": self.message if self.active else "Stopped", "events": list(self._events),
        }  # fmt: skip


IDLE = {
    "active": False, "source": None, "interval_minutes": None, "auto_quarantine": False, "runs": 0,
    "checked": 0, "flagged": 0, "quarantined": 0, "last_run": None, "message": "Stopped", "events": [],
}  # fmt: skip


class AutoScanManager:
    """At most one running scanner per user."""

    def __init__(self) -> None:
        self._scanners: dict[str, AutoScanner] = {}
        self._lock = threading.Lock()

    def start(self, scanner: AutoScanner) -> bool:
        """False when this user already has one running."""
        with self._lock:
            current = self._scanners.get(scanner.uid)
            if current and current.active:
                return False
            self._scanners[scanner.uid] = scanner
            scanner.start()
            return True

    def stop(self, uid: str) -> None:
        with self._lock:
            if uid in self._scanners:
                self._scanners[uid].stop()

    def stop_all(self) -> None:
        for scanner in list(self._scanners.values()):
            scanner.stop()

    def status(self, uid: str) -> dict:
        scanner = self._scanners.get(uid)
        return scanner.status() if scanner else IDLE


auto_scans = AutoScanManager()
