"""Feature extraction, kept identical to notebooks/02_feature_engineering.ipynb.

The model only works if serving computes features exactly as training did. Two
quirks of the training code are therefore reproduced on purpose:

* The imperative and threat checks in `urgency_score` assign 1 instead of adding 1.
* A missing subject or body was read back from CSV as NaN, so it became the text "nan".
"""

from __future__ import annotations

import math
import re
from email.utils import parseaddr
from urllib.parse import urlparse

import numpy as np
import tldextract

# Use the bundled public suffix list, so no network call is made while scoring.
_extract = tldextract.TLDExtract(suffix_list_urls=())

HANDCRAFTED = [
    "urgency_score", "replyto_mismatch", "body_word_count", "subject_len", "body_len",
    "avg_word_len", "has_url", "ai_likeness_score", "url_count", "has_ip_url",
    "suspicious_tld", "max_subdomains", "has_at_in_url", "max_url_entropy",
    "domain_mismatch", "has_https", "url_has_numbers",
]  # fmt: skip
EMBEDDING_SIZE = 384
FEATURE_NAMES = HANDCRAFTED + [f"embedding_{i}" for i in range(EMBEDDING_SIZE)]

URL_PATTERN = re.compile(r"http[s]?://(?:[a-zA-Z]|[0-9]|[$-_@.&+]|[!*\(\),]|(?:%[0-9a-fA-F][0-9a-fA-F]))+")
SUSPICIOUS_TLDS = [
    ".xyz", ".ru", ".tk", ".ml", ".ga", ".cf", ".gq", ".pw", ".top", ".click", ".link",
    ".work", ".info", ".biz", ".cc", ".su", ".to",
]  # fmt: skip
BRANDS = [
    "paypal", "microsoft", "google", "apple", "amazon", "facebook", "netflix", "linkedin",
    "twitter", "instagram", "bank", "secure", "verify", "account", "login", "signin",
]  # fmt: skip

URGENCY_WORDS = re.compile(
    "|".join([
        r"urgent", r"immediately", r"action required", r"verify now", r"account.*suspend",
        r"limited time", r"expire", r"deadline", r"asap", r"click here", r"confirm.*identity",
        r"security alert", r"warning", r"critical", r"important notice", r"act now",
        r"unusual activity", r"suspicious activity", r"within 24 hours", r"will be suspended",
        r"will be deleted", r"lose access", r"last chance", r"before midnight", r"today only",
        r"unauthorized",
    ]),
    re.IGNORECASE,
)  # fmt: skip
IMPERATIVES = re.compile(
    r"(?:^|\.\s+)(verify|confirm|click|update|login|reset|check|review|complete|submit)\b",
    re.IGNORECASE,
)
THREATS = re.compile(
    r"will be (suspended|deleted|terminated|closed|blocked|disabled)|"
    r"lose (access|your account)|account (will|may) be|failure to (comply|respond|verify)",
    re.IGNORECASE,
)
# Short phrases quoted back to the user as evidence. Display only, never a model input.
PRESSURE_PHRASES = re.compile(
    r"urgent(?:ly)?|immediately|action required|verify now|limited time|expires?|deadline|asap|"
    r"click here|security alert|final warning|act now|unusual activity|suspicious activity|"
    r"within \d+ hours?|will be (?:suspended|deleted|terminated|closed|blocked|disabled)|"
    r"lose access|last chance|unauthorized",
    re.IGNORECASE,
)


def clean_text(text: str) -> str:
    """Normalise whitespace, drop most punctuation, lowercase."""
    text = re.sub(r"\s+", " ", str(text))
    return re.sub(r"[^\w\s\.,!?@]", "", text).lower().strip()


def deep_clean_text(text: str) -> str:
    """Text passed to the sentence encoder."""
    for pattern in (r"http\S+|www\S+|https\S+", r"\S+@\S+", r"<.*?>", r"&\w+;", r"\b\d+\b", r"\b\w\b"):
        text = re.sub(pattern, "", text)
    return re.sub(r"\s+", " ", text).strip().lower()


def compute_urgency_score(text: str) -> float:
    """Urgency between 0 and 1, as computed for training (quirks included)."""
    score = 0
    if URGENCY_WORDS.search(text):
        score += 1
    if text.count("!") > 1:
        score += 1
    if len(re.findall(r"\b[A-Z]{2,}\b", text)) > 2:
        score += 1
    sentences = [s for s in re.split(r"[.!?]+", text) if s.strip()]
    if sentences and np.mean([len(s.split()) for s in sentences]) < 12:
        score += 1
    if IMPERATIVES.search(text):
        score = 1  # training quirk, see module docstring
    if THREATS.search(text):
        score = 1  # training quirk, see module docstring
    return round(score / 6, 2)


def _entropy(text: str) -> float:
    probabilities = [text.count(c) / len(text) for c in set(text)]
    return -sum(p * math.log(p, 2) for p in probabilities if p > 0)


def get_url_features(raw_text: str) -> dict[str, float]:
    """Link features. Must receive the RAW body: cleaning destroys URLs."""
    urls = URL_PATTERN.findall(str(raw_text))
    out: dict[str, float] = {
        "url_count": len(urls), "has_ip_url": 0, "suspicious_tld": 0, "max_subdomains": 0,
        "has_at_in_url": 0, "max_url_entropy": 0, "domain_mismatch": 0, "has_https": 0,
        "url_has_numbers": 0,
    }  # fmt: skip
    for url in urls:
        lower = url.lower()
        try:
            host = urlparse(url).hostname or ""
        except ValueError:
            host = ""
        if re.match(r"^\d{1,3}(\.\d{1,3}){3}$", host):
            out["has_ip_url"] = 1
        if any(tld in lower for tld in SUSPICIOUS_TLDS):
            out["suspicious_tld"] = 1
        out["max_subdomains"] = max(out["max_subdomains"], host.count("."))
        if "@" in url:
            out["has_at_in_url"] = 1
        out["max_url_entropy"] = max(out["max_url_entropy"], round(_entropy(url), 3))
        try:
            domain = _extract(url).domain.lower()
            if any(brand in lower and brand not in domain for brand in BRANDS):
                out["domain_mismatch"] = 1
        except ValueError:
            pass
        if url.startswith("https"):
            out["has_https"] = 1
        if re.search(r"\d", host):
            out["url_has_numbers"] = 1
    return out


def address_of(sender: str) -> str:
    """'Name <user@host>' -> 'user@host'."""
    return parseaddr(sender or "")[1].lower()


def registered_domain(address: str) -> str:
    """Registrable domain of an email address, or an empty string."""
    host = address_of(address).rpartition("@")[2]
    return _extract(host).registered_domain if host else ""


def replyto_mismatch(sender: str, reply_to: str) -> int:
    """1 when replies go to a different domain than the sender's."""
    a, b = registered_domain(sender), registered_domain(reply_to)
    return int(bool(a and b and a != b))


def pressure_phrases(subject: str, body: str) -> list[str]:
    """Distinct pressure phrases actually present in the email, for display."""
    found = (m.group(0).lower() for m in PRESSURE_PHRASES.finditer(f"{subject} . {body}"))
    return list(dict.fromkeys(found))[:6]


def extract_features(
    subject: str, body: str, sender: str, reply_to: str, encoder, mean_embedding: np.ndarray
) -> tuple[np.ndarray, dict[str, float]]:
    """Return the 401-value model vector and the 17 named handcrafted features."""
    subject_t, body_t = subject or "nan", body or "nan"
    text = f"{clean_text(subject_t)} [SEP] {clean_text(body_t)}"
    words = body_t.split()
    urls = get_url_features(body_t)
    embedding = np.asarray(encoder.encode([deep_clean_text(text)])[0], dtype=float)
    norms = np.linalg.norm(embedding) * np.linalg.norm(mean_embedding)
    named: dict[str, float] = {
        "urgency_score": compute_urgency_score(text),
        "replyto_mismatch": replyto_mismatch(sender, reply_to),
        "body_word_count": len(words),
        "subject_len": len(subject_t),
        "body_len": len(body_t),
        "avg_word_len": float(np.mean([len(w) for w in words])) if words else 0.0,
        "has_url": int(urls["url_count"] > 0),
        "ai_likeness_score": float(embedding @ mean_embedding / norms) if norms else 0.0,
        **urls,
    }
    return np.concatenate([[named[n] for n in HANDCRAFTED], embedding]), named
