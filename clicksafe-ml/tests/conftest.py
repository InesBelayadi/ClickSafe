"""Fixtures: a tiny fake model, so the suite runs without the trained files."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from app import accounts as accounts_module  # noqa: E402
from app import main  # noqa: E402
from app.accounts import User, current_user, limiter  # noqa: E402
from app.config import settings  # noqa: E402
from app.features import FEATURE_NAMES  # noqa: E402
from app.models import store  # noqa: E402

PHISH = {
    "subject": "URGENT: verify your account",
    "sender": "Bank <help@bank-login.xyz>",
    "reply_to": "x@evil.ru",
    "body": "Your account will be suspended within 24 hours. Verify now at "
    "http://paypal.bank-login.xyz/verify or lose access to all of your money today.",
}
SAFE = {
    "subject": "Lunch on Friday",
    "sender": "Samir <samir@studio.example>",
    "body": "A few of us are going to the new place near the station on Friday around noon. "
    "Let me know if you want to come along.",
}


class FakeEncoder:
    def encode(self, texts):
        return np.ones((len(texts), 384), dtype=float)


class FakeClassifier:
    """Phishing exactly when the email contains a link. `fixed` overrides it."""

    fixed: float | None = None

    def predict_proba(self, rows):
        link = np.asarray(rows)[:, FEATURE_NAMES.index("has_url")]
        p = np.full(len(rows), self.fixed) if self.fixed is not None else np.where(link > 0, 0.99, 0.1)
        return np.column_stack([1 - p, p])


class FakeExplainer:
    def shap_values(self, rows):
        out = np.zeros_like(np.asarray(rows, dtype=float))
        sign = np.where(np.asarray(rows)[:, FEATURE_NAMES.index("has_url")] > 0, 1.0, -1.0)
        out[:, FEATURE_NAMES.index("has_url")] = sign
        out[:, FEATURE_NAMES.index("subject_len")] = -0.4
        return out


@pytest.fixture(autouse=True)
def environment(tmp_path, monkeypatch):
    """Isolated settings, database and model for every test."""
    for name, value in {
        "database_path": tmp_path / "test.db", "gmail_token_dir": tmp_path / "tokens",
        "demo_mode": True, "firebase_project_id": "test-project", "ollama_enabled": False,
        "free_analyses": 3, "rate_limit_per_minute": 1000, "scan_limit_per_minute": 1000,
        "risk_display_cap": 97, "min_words": 15,
    }.items():  # fmt: skip
        monkeypatch.setattr(settings, name, value)
    profile = {"email_count": 5}
    for key in ("word_count", "subject_len", "urgency", "ai_likeness", "word_len"):
        profile |= {f"avg_{key}": 1.0, f"std_{key}": 1.0}
    history = pd.DataFrame({
        "address": ["a@known.example"] * 3, "subject": ["x", "y", "z"],
        "label": ["legit"] * 3, "probability": [0.1, 0.8, 0.2],
    })  # fmt: skip
    for name, value in {
        "classifier": FakeClassifier(), "encoder": FakeEncoder(), "explainer": FakeExplainer(),
        "mean_embedding": np.ones(384), "threshold": 0.75, "history": history,
        "profiles": {"a@known.example": profile},
    }.items():  # fmt: skip
        monkeypatch.setattr(store, name, value)
    limiter.reset()
    main._trials.clear()
    accounts_module._demo_sessions.clear()
    yield
    main.auto_scans.stop_all()
    main.app.dependency_overrides.clear()


@pytest.fixture
def client():
    return TestClient(main.app)


@pytest.fixture
def guest(client):
    client.headers["Authorization"] = "Bearer " + client.post("/demo/session").json()["token"]
    return client


@pytest.fixture
def member(client):
    """A signed-in, verified Firebase user."""
    main.app.dependency_overrides[current_user] = lambda: User("u1", "me@example.com", "Me", False)
    return client
