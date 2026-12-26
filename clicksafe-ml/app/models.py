"""Loading and running the trained model."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from .features import address_of, extract_features

log = logging.getLogger(__name__)
MIN_PROFILE_WORDS = 5  # the Enron part of the dataset lost its bodies, see docs/MODEL.md


@dataclass
class Prediction:
    """One scored email."""

    probability: float
    prediction: str
    features: dict[str, float]
    vector: np.ndarray


@dataclass
class ModelStore:
    """The trained artefacts, plus lookups by sender address."""

    classifier: Any = None
    threshold: float = 0.75
    encoder: Any = None
    explainer: Any = None
    mean_embedding: np.ndarray = field(default_factory=lambda: np.zeros(384))
    profiles: dict[str, dict] = field(default_factory=dict)
    history: pd.DataFrame | None = None

    @property
    def ready(self) -> bool:
        return None not in (self.classifier, self.encoder, self.explainer)

    def load(self, models_dir: Path, data_dir: Path, embedding_model: str) -> None:
        """Load everything needed for serving. Raw datasets are not required."""
        import shap
        from sentence_transformers import SentenceTransformer

        self.classifier = joblib.load(models_dir / "xgb_model.pkl")
        self.threshold = float(joblib.load(models_dir / "threshold.pkl"))
        self.explainer = shap.TreeExplainer(self.classifier)
        self.mean_embedding = np.load(data_dir / "mean_embedding.npy")
        self.encoder = SentenceTransformer(embedding_model)
        self.encoder.encode(["warm up"])
        if (models_dir / "sender_profiles.pkl").exists():
            self.set_profiles(joblib.load(models_dir / "sender_profiles.pkl"))
        elif (models_dir / "sender_profiles.example.json").exists():
            self.set_profiles(json.loads((models_dir / "sender_profiles.example.json").read_text("utf-8")))
        for name in ("sender_history.csv", "sender_history.example.csv"):
            if (data_dir / name).exists():
                self.history = pd.read_csv(data_dir / name, keep_default_na=False)
                break
        log.info("model ready: threshold=%s profiles=%d", self.threshold, len(self.profiles))

    def set_profiles(self, raw: dict[str, dict]) -> None:
        """Index profiles by bare address; the best-supported one wins a collision."""
        for sender, profile in raw.items():
            address = address_of(sender)
            if "@" not in address or profile["avg_word_count"] < MIN_PROFILE_WORDS:
                continue
            current = self.profiles.get(address)
            if current is None or profile["email_count"] > current["email_count"]:
                self.profiles[address] = profile

    def predict(self, subject: str, body: str, sender: str = "", reply_to: str = "") -> Prediction:
        """Score one email. The label depends only on probability >= threshold."""
        vector, named = extract_features(subject, body, sender, reply_to, self.encoder, self.mean_embedding)
        probability = float(self.classifier.predict_proba(vector.reshape(1, -1))[0][1])
        label = "PHISH" if probability >= self.threshold else "LEGIT"
        return Prediction(probability, label, named, vector)

    def anomaly_score(self, sender: str, features: dict[str, float]) -> int | None:
        """0-100 deviation from the sender's known habits, or None without a profile."""
        profile = self.profiles.get(address_of(sender))
        if profile is None:
            return None
        checks = [
            ("body_word_count", "word_count"), ("subject_len", "subject_len"),
            ("urgency_score", "urgency"), ("ai_likeness_score", "ai_likeness"),
            ("avg_word_len", "word_len"),
        ]  # fmt: skip
        deviations = []
        for feature, key in checks:
            std = profile[f"std_{key}"]
            deviations.append(abs(features[feature] - profile[f"avg_{key}"]) / std if std > 0 else 0.0)
        return int(100 / (1 + np.exp(-0.5 * (np.mean(deviations) - 3))))


store = ModelStore()
