"""Request and response models."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from .config import MAX_ADDRESS, MAX_BODY, MAX_SUBJECT

Source = Literal["sample", "gmail"]
PlanName = Literal["personal", "startup", "enterprise"]


class EmailRequest(BaseModel):
    """An email pasted by the user."""

    subject: str = Field("", max_length=MAX_SUBJECT)
    body: str = Field("", max_length=MAX_BODY)
    sender: str = Field("", max_length=MAX_ADDRESS)
    reply_to: str = Field("", max_length=MAX_ADDRESS)


class PlanRequest(BaseModel):
    plan: PlanName


class Reason(BaseModel):
    feature: str
    label: str
    value: float
    direction: Literal["phishing", "legitimate"]
    reason: str


class Sections(BaseModel):
    summary: str
    prosecution: str
    defense: str
    verdict: str


class Analysis(BaseModel):
    """Result of scoring one email."""

    risk_score: int = Field(description="Displayed score: probability x 100, capped")
    raw_probability: float = Field(description="Unmodified model output, 0 to 1")
    threshold: float
    prediction: Literal["PHISH", "LEGIT"]
    risk_level: Literal["high", "medium", "low"]
    anomaly_score: int | None = Field(description="Null when the sender has no profile")
    combined_score: int = Field(description="70% risk + 30% anomaly; equals risk without a profile")
    known_domain: bool
    is_promotional: bool
    features: dict[str, float]
    top_shap: list[Reason]
    warnings: list[str]
    sections: Sections
    analysis: str = Field(description="The four sections as text")
    explanation_source: Literal["shap", "ollama"]


class DemoAnalysis(Analysis):
    trials_left: int


class ScannedEmail(BaseModel):
    """One inbox email. Score fields are null when it was too short to score."""

    id: str
    subject: str
    sender: str
    date: str
    snippet: str
    scored: bool
    skip_reason: str = ""
    risk_score: int | None = None
    raw_probability: float | None = None
    prediction: Literal["PHISH", "LEGIT"] | None = None
    risk_level: Literal["high", "medium", "low"] | None = None
    flagged: bool = False
    trusted: bool = False
    is_promotional: bool = False
    quarantined: bool = False
    top_reasons: list[Reason] = []
    sections: Sections | None = None


class ScanResult(BaseModel):
    source: Source
    total: int
    analyzed: int
    flagged_count: int
    safe_count: int
    skipped_count: int
    quarantined: int
    quota_reached: bool
    emails: list[ScannedEmail]
