"""Create the two small files the API needs from the large training files.

    python scripts/build_serving_data.py

data/embeddings.npy                                  -> data/mean_embedding.npy (3 KB)
data/dataset_master_features.csv + X_features.npy    -> data/sender_history.csv
"""

from __future__ import annotations

import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.features import address_of  # noqa: E402

DATA, MODELS = ROOT / "data", ROOT / "models"
MIN_EMAILS = 3
MIN_WORDS = 5  # Enron bodies were lost during collection, see docs/MODEL.md


def main() -> None:
    embeddings = np.load(DATA / "embeddings.npy")
    embeddings /= np.linalg.norm(embeddings, axis=1, keepdims=True).clip(1e-12)
    np.save(DATA / "mean_embedding.npy", embeddings.mean(axis=0))
    del embeddings

    df = pd.read_csv(
        DATA / "dataset_master_features.csv", usecols=["sender", "subject", "label", "body_word_count"]
    )
    df["address"] = df["sender"].fillna("").map(address_of)
    known = df["address"].str.contains("@") & (df["body_word_count"] >= MIN_WORDS)
    counts = df.loc[known, "address"].value_counts()
    keep = known & df["address"].isin(counts[counts >= MIN_EMAILS].index)
    rows = np.flatnonzero(keep)
    features = np.load(DATA / "X_features.npy", mmap_mode="r")
    model = joblib.load(MODELS / "xgb_model.pkl")
    out = df.loc[keep, ["address", "subject", "label"]].copy()
    out["subject"] = out["subject"].fillna("(no subject)").str.slice(0, 80)
    out["probability"] = model.predict_proba(np.asarray(features[rows]))[:, 1].round(4)
    out.sort_values("address", kind="stable").to_csv(DATA / "sender_history.csv", index=False)
    print(f"{len(out):,} emails from {out['address'].nunique():,} senders")


if __name__ == "__main__":
    main()
