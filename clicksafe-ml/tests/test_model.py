"""Checks against the real trained model. Skipped when the files are not installed."""

import json
from pathlib import Path

import numpy as np
import pytest

from app import main
from app.features import HANDCRAFTED
from app.models import ModelStore

ROOT = Path(__file__).resolve().parent.parent
needed = [ROOT / "models/xgb_model.pkl", ROOT / "models/threshold.pkl", ROOT / "data/mean_embedding.npy"]
pytestmark = [
    pytest.mark.model,
    pytest.mark.skipif(not all(p.exists() for p in needed), reason="trained model files not installed"),
]
EXPECTED_PHISHING = {"s01", "s03", "s05", "s07", "s09", "n01"}


@pytest.fixture(scope="module")
def real():
    model = ModelStore()
    model.load(ROOT / "models", ROOT / "data", "all-MiniLM-L6-v2")
    return model


def test_sample_inbox_verdicts(real):
    emails = json.loads((ROOT / "app/sample_inbox.json").read_text(encoding="utf-8"))
    flagged = {e["id"] for e in emails if real.predict(e["subject"], e["body"]).prediction == "PHISH"}
    assert flagged == EXPECTED_PHISHING


def test_slow_burn_example_escalates(real, monkeypatch):
    monkeypatch.setattr(main.store, "threshold", real.threshold)
    monkeypatch.setattr(main.store, "classifier", real.classifier)
    monkeypatch.setattr(main.store, "encoder", real.encoder)
    monkeypatch.setattr(main.store, "mean_embedding", real.mean_embedding)
    view = main.temporal_demo(None)
    assert view["escalating"] and view["timeline"][0]["prediction"] == "LEGIT"
    assert view["timeline"][-1]["prediction"] == "PHISH"


@pytest.mark.skipif(not (ROOT / "data/X_features.npy").exists(), reason="training data not installed")
def test_serving_features_equal_training_features(real):
    import pandas as pd

    rows = pd.read_csv(ROOT / "data/dataset_master_features.csv", nrows=60, usecols=["subject", "body"])
    stored = np.load(ROOT / "data/X_features.npy", mmap_mode="r")
    skip = {HANDCRAFTED.index("has_url")}  # training read this from a separate dataset column
    columns = [i for i in range(401) if i not in skip]
    for i, row in enumerate(rows.itertuples()):
        subject, body = (("" if pd.isna(v) else str(v)) for v in (row.subject, row.body))
        vector = real.predict(subject, body).vector
        np.testing.assert_allclose(vector[columns], stored[i][columns], atol=1e-3, err_msg=f"row {i}")
