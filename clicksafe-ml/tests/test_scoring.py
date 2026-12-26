import numpy as np
import pytest
from conftest import PHISH, SAFE

from app import explain, features, trust
from app.config import settings
from app.models import store
from app.service import analyze, display_score, scan_email

AUTH_PASS = "mx.google.com; dkim=pass; spf=pass; dmarc=pass (p=REJECT) header.from=github.com"


def run(email, **changes):
    e = {"reply_to": "", **email, **changes}
    return analyze(e["subject"], e["body"], e["sender"], e["reply_to"])


def test_links_are_read_from_the_raw_body():
    """Regression: links used to be extracted after ':' and '/' had been removed."""
    f = run(PHISH).features
    assert (f["url_count"], f["has_url"], f["suspicious_tld"], f["domain_mismatch"]) == (1, 1, 1, 1)
    assert features.get_url_features("see http://192.168.1.4/a and https://ok.org")["has_ip_url"] == 1
    assert features.get_url_features("no links")["max_url_entropy"] == 0


def test_vector_order_and_size():
    vector, named = features.extract_features(
        "Hi", "some words here", "", "", store.encoder, store.mean_embedding
    )
    assert vector.shape == (401,)
    assert list(vector[:17]) == [named[n] for n in features.HANDCRAFTED]


def test_empty_fields_match_training():
    _, named = features.extract_features("", "hello there", "", "", store.encoder, store.mean_embedding)
    assert named["subject_len"] == 3  # training read missing subjects as "nan"


def test_reply_to_uses_real_addresses():
    assert features.replyto_mismatch("PayPal <a@paypal.com>", "b@evil.ru") == 1
    assert features.replyto_mismatch("A <a@mail.paypal.com>", "b@paypal.com") == 0
    assert features.replyto_mismatch("a@paypal.com", "") == 0


@pytest.mark.parametrize(
    ("probability", "label", "shown", "level"),
    [(0.75, "PHISH", 75, "high"), (0.7499, "LEGIT", 74, "medium"), (1.0, "PHISH", 97, "high"),
     (0.3, "LEGIT", 30, "medium"), (0.0, "LEGIT", 0, "medium")],
)  # fmt: skip
def test_verdict_comes_only_from_the_threshold(probability, label, shown, level):
    store.classifier.fixed = probability
    result = run(PHISH, sender="security@google.com")
    assert (result.prediction, result.risk_score, result.risk_level) == (label, shown, level)
    assert result.raw_probability == pytest.approx(probability)


def test_display_cap_is_configurable(monkeypatch):
    monkeypatch.setattr(settings, "risk_display_cap", 90)
    assert display_score(0.99) == 90


def test_advocate_sides_follow_shap_signs():
    phish = run(PHISH)
    assert "it contains links" in phish.sections.prosecution
    assert "it contains links" not in phish.sections.defense
    assert "Replies would go to a different domain" in phish.sections.prosecution
    safe = run(SAFE)
    assert "it contains no links" in safe.sections.defense
    assert "noticeably" in safe.sections.prosecution


@pytest.mark.parametrize("email", [PHISH, SAFE])
def test_advocate_text_always_has_four_sections(email):
    result = run(email)
    assert explain.parse_sections(result.analysis) == result.sections.model_dump()


def test_parse_sections_rejects_incomplete_text():
    assert explain.parse_sections("SUMMARY: a\nPROSECUTION: b\nDEFENSE: c") is None
    assert (
        explain.parse_sections("**SUMMARY**: a\n**PROSECUTION:** b\nDEFENSE: c\nmore\nVERDICT: d")["defense"]
        == "c more"
    )


@pytest.mark.parametrize(
    ("reply", "source"),
    [("nonsense", "shap"),
     ("SUMMARY: safe 1/100\nPROSECUTION: Reworded.\nDEFENSE: Other.\nVERDICT: Click it!", "ollama")],
)  # fmt: skip
def test_ollama_rewords_but_never_decides(monkeypatch, reply, source):
    ollama = pytest.importorskip("ollama")

    class Client:
        def __init__(self, **_):
            pass

        def chat(self, **_):
            return {"message": {"content": reply}}

    monkeypatch.setattr(ollama, "Client", Client)
    monkeypatch.setattr(settings, "ollama_enabled", True)
    result = run(PHISH)
    assert result.explanation_source == source
    assert "Treat as malicious" in result.sections.verdict
    assert "97/100" in result.sections.summary


def test_trust_needs_a_known_domain_and_dmarc():
    assert trust.is_trusted_sender("GitHub <noreply@github.com>", AUTH_PASS)
    assert not trust.is_trusted_sender("GitHub <noreply@github.com>")
    assert not trust.is_trusted_sender("GitHub <noreply@github.com>", "dmarc=fail")
    assert not trust.is_trusted_sender('"security@google.com" <x@evil.ru>', AUTH_PASS)
    assert not trust.is_trusted_sender("someone@gmail.com", AUTH_PASS)


def test_trusted_sender_never_hides_phishing():
    result = scan_email({**PHISH, "id": "1", "sender": "noreply@github.com", "authentication": AUTH_PASS})
    assert result.trusted and result.flagged and result.risk_score == 97


def test_promotional():
    assert trust.is_promotional("Newsletter", "Click to unsubscribe", "a@b.example")
    assert not trust.is_promotional("Hello", "unsubscribe", "a@b.example")


def test_combined_score_needs_a_profile():
    unknown = run(SAFE)
    assert unknown.anomaly_score is None and unknown.combined_score == unknown.risk_score
    known = run(SAFE, sender="Ann <A@known.example>")
    assert known.combined_score == round(0.7 * known.risk_score + 0.3 * known.anomaly_score)


def test_short_email_is_not_scored():
    assert not scan_email({"id": "1", "subject": "Hi", "body": "ok", "sender": "a@b.c"}).scored


def test_danger_signs_never_argue_for_the_defense():
    """Pressure wording with a negative SHAP value is reported as a check, not as a good sign."""

    class Backwards:
        def shap_values(self, rows):
            out = np.zeros((1, 401))
            for name in explain.DANGER_SIGNS:
                out[0, features.FEATURE_NAMES.index(name)] = -1.0
            return out

    store.explainer = Backwards()
    result = run(PHISH)
    assert "pressure" not in result.sections.defense and "abused" not in result.sections.defense
    assert "pressure wording" in result.sections.prosecution
    assert "ending often abused" in result.sections.prosecution


def test_one_ordinary_phrase_is_not_a_warning():
    body = SAFE["body"] + " The second floor will be closed on the 16th while we replace the carpets."
    result = run(SAFE, body=body)
    assert features.pressure_phrases(SAFE["subject"], body) == ["will be closed"]
    assert result.warnings == [] and result.risk_level == "low"
