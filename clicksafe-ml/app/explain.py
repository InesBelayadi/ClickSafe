"""Turning SHAP values into plain language.

Rule that keeps explanations consistent: the wording of a reason comes from the
feature's value, and the side it argues for comes only from the sign of its SHAP
value. Prosecution lists what raised the score, defence lists what lowered it.
"""

from __future__ import annotations

import logging
import re

import numpy as np

from .config import Settings
from .features import HANDCRAFTED, pressure_phrases
from .models import ModelStore, Prediction

log = logging.getLogger(__name__)

SECTIONS = ("SUMMARY", "PROSECUTION", "DEFENSE", "VERDICT")
MEDIUM_FROM = 30  # "be careful" starts here; phishing starts at the model's threshold
MIN_IMPACT = 0.05  # log-odds; smaller contributions are noise to a reader

LABELS = {
    "text_meaning": "Wording and topic",
    "urgency_score": "Urgency pattern",
    "body_word_count": "Word count",
    "subject_len": "Subject length",
    "body_len": "Email length",
    "avg_word_len": "Average word length",
    "has_url": "Contains links",
    "ai_likeness_score": "Generic writing style",
    "url_count": "Number of links",
    "has_ip_url": "Link to a raw IP address",
    "suspicious_tld": "Unusual link ending",
    "max_subdomains": "Depth of link address",
    "has_at_in_url": "@ sign inside a link",
    "max_url_entropy": "Randomness of links",
    "domain_mismatch": "Brand name on another domain",
    "has_https": "HTTPS links",
    "url_has_numbers": "Digits in link address",
    "replyto_mismatch": "Reply-To mismatch",
}


# Known danger signs. When one is present but the model gave it no weight against the
# email, it is never presented as an argument in the email's favour.
DANGER_SIGNS = {"urgency_score", "has_ip_url", "suspicious_tld", "domain_mismatch", "has_at_in_url"}


def describe(feature: str, value: float, raises: bool, phrases: list[str]) -> str:
    """One plain, factual fragment about this email."""
    n = int(value)
    if feature == "text_meaning":
        kind = "phishing" if raises else "legitimate"
        return f"the wording and topic resemble {kind} emails in the training data"
    if feature == "urgency_score":
        if raises and phrases:
            return "it uses pressure wording (" + ", ".join(f'"{p}"' for p in phrases[:3]) + ")"
        if raises:
            return "its short sentences and punctuation match the urgency pattern"
        return "the model's urgency measure had little effect" if value else "it shows no urgency pattern"
    if feature == "has_url":
        return "it contains links" if value else "it contains no links"
    if feature == "url_count":
        return f"it has {n} link{'' if n == 1 else 's'}" if value else "it has no links"
    if feature == "body_word_count":
        return f"its length is typical of {'phishing' if raises else 'normal mail'} ({n} words)"
    if feature == "body_len":
        return f"its body size is closer to {'phishing' if raises else 'normal mail'} ({n:,} characters)"
    if feature == "subject_len":
        return f"its subject length is closer to {'phishing' if raises else 'normal mail'} ({n} characters)"
    if feature == "avg_word_len":
        kind = "unusual" if raises else "ordinary"
        return f"its average word length is {kind} ({value:.1f} characters, links included)"
    if feature == "ai_likeness_score":
        kind = "generic, like mass mail" if raises else "natural for normal mail"
        return f"its writing style looks {kind}"
    if feature == "has_ip_url":
        return "a link points to a raw IP address" if value else "no link points to a raw IP address"
    if feature == "suspicious_tld":
        return "a link uses an ending often abused by scammers" if value else "no link uses an unusual ending"
    if feature == "domain_mismatch":
        return (
            "a link mentions a brand or login word that is not its real domain"
            if value
            else "no link borrows a brand name"
        )
    if feature == "has_https":
        return "it has HTTPS links" if value else "it has no HTTPS links"
    if feature == "has_at_in_url":
        return "a link contains an @ sign" if value else "no link hides an @ sign"
    if feature == "url_has_numbers":
        return "a link address contains digits" if value else "no link address contains digits"
    if feature == "max_subdomains":
        return (
            f"its links look {'unusual' if raises else 'ordinary'} in structure"
            if value
            else "it has no link address"
        )
    if feature == "max_url_entropy":
        if not value:
            return "it has no link to examine"
        return "its links look randomly generated" if raises else "its links do not look randomly generated"
    return LABELS.get(feature, feature).lower()


def explain(model: ModelStore, result: Prediction, subject: str, body: str) -> list[dict]:
    """Every contribution, strongest first. The 384 text dimensions are summed into one."""
    values = np.asarray(model.explainer.shap_values(result.vector.reshape(1, -1)))[0]
    phrases = pressure_phrases(subject, body)
    split = len(HANDCRAFTED)
    pairs = [(n, float(values[i]), result.features[n]) for i, n in enumerate(HANDCRAFTED)]
    pairs.append(("text_meaning", float(values[split:].sum()), 0.0))
    reasons = [
        {
            "feature": name,
            "label": LABELS[name],
            "value": round(impact, 4),
            "direction": "phishing" if impact > 0 else "legitimate",
            "reason": describe(name, raw, impact > 0, phrases),
        }
        for name, impact, raw in pairs
        if abs(impact) > 1e-6
    ]
    return sorted(reasons, key=lambda r: -abs(r["value"]))


def extra_checks(features: dict[str, float], reasons: list[dict], phrases: list[str]) -> list[str]:
    """Warning signs worth reading that did not raise the model's score."""
    raised = {r["feature"] for r in reasons if r["direction"] == "phishing" and r["value"] >= MIN_IMPACT}
    checks = []
    if features["replyto_mismatch"]:
        checks.append("Replies would go to a different domain than the sender's.")
    # One phrase alone is common in normal mail ("the library will be closed").
    if len(phrases) >= 2 and "urgency_score" not in raised:
        checks.append("It uses pressure wording: " + ", ".join(f'"{p}"' for p in phrases[:3]) + ".")
    for name in ("has_ip_url", "suspicious_tld", "domain_mismatch", "has_at_in_url"):
        if features[name] and name not in raised:
            text = describe(name, features[name], True, phrases)
            checks.append(text[0].upper() + text[1:] + ".")
    return checks


def devils_advocate(
    risk: int,
    prediction: str,
    threshold: float,
    reasons: list[dict],
    warnings: list[str],
    features: dict[str, float],
) -> dict[str, str]:
    """The four sections, built only from this email's real contributions."""
    strong = [r for r in reasons if abs(r["value"]) >= MIN_IMPACT]
    against = [r["reason"] for r in strong if r["direction"] == "phishing"][:3]
    in_favour = [
        r["reason"]
        for r in strong
        if r["direction"] == "legitimate" and not (r["feature"] in DANGER_SIGNS and features[r["feature"]])
    ][:3]
    limit = round(threshold * 100)
    is_phish = prediction == "PHISH"

    if is_phish:
        summary = f"Classified as phishing: {risk}/100, at or above the {limit}/100 threshold."
        verdict = "Treat as malicious. Do not click links, open attachments or reply. Report it."
    else:
        summary = f"Classified as legitimate: {risk}/100, below the {limit}/100 threshold."
        verdict = "No action needed. Still confirm unexpected requests through another channel."
        if risk >= MEDIUM_FROM or warnings:
            verdict = "Not classified as phishing, but be careful: check the sender before acting."

    prosecution = (
        "What raised the score: " + "; ".join(against) + "."
        if against
        else "Nothing in this email raised the score noticeably."
    )
    if warnings:
        prosecution += " Also check: " + " ".join(warnings)
    defense = (
        "What lowered the score: " + "; ".join(in_favour) + "."
        if in_favour
        else "Nothing in this email lowered the score noticeably."
    )
    return {"summary": summary, "prosecution": prosecution, "defense": defense, "verdict": verdict}


def parse_sections(text: str) -> dict[str, str] | None:
    """Parse the four-section format. None unless every section is present and filled."""
    pattern = r"^\W*(" + "|".join(SECTIONS) + r")\W*:\W*(.+?)(?=^\W*(?:" + "|".join(SECTIONS) + r")\W*:|\Z)"
    found = {m[1].lower(): " ".join(m[2].split()) for m in re.finditer(pattern, text, re.M | re.S)}
    return found if len(found) == len(SECTIONS) and all(found.values()) else None


def format_sections(sections: dict[str, str]) -> str:
    """Render as SUMMARY / PROSECUTION / DEFENSE / VERDICT lines."""
    return "\n".join(f"{name}: {sections[name.lower()]}" for name in SECTIONS)


def rephrase(sections: dict[str, str], settings: Settings) -> tuple[dict[str, str], str]:
    """Optionally let a local model reword the arguments. Facts and verdict stay ours."""
    if not settings.ollama_enabled:
        return sections, "shap"
    try:
        import ollama

        client = ollama.Client(host=settings.ollama_host, timeout=settings.ollama_timeout)
        reply = client.chat(
            model=settings.ollama_model,
            messages=[{
                "role": "user",
                "content": "Rewrite each section in one clear, simple sentence. Keep every fact and "
                "number, add nothing, and keep the same four labels.\n\n" + format_sections(sections),
            }],
            options={"temperature": 0.1, "num_predict": 300},
        )  # fmt: skip
        reworded = parse_sections(reply["message"]["content"])
    except Exception as error:  # any Ollama failure must fall back, never break analysis
        log.warning("ollama unavailable, using SHAP text: %s", error)
        return sections, "shap"
    if reworded is None:
        log.warning("ollama reply lacked the four sections, using SHAP text")
        return sections, "shap"
    return {**sections, "prosecution": reworded["prosecution"], "defense": reworded["defense"]}, "ollama"
