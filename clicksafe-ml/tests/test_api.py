import base64
import threading
import time

import pytest
from conftest import PHISH, SAFE
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import accounts as accounts_module
from app import gmail, main
from app.accounts import accounts
from app.autoscan import AutoScanner
from app.config import settings

PRIVATE = [
    ("post", "/predict"), ("post", "/llm/analyze"), ("get", "/account"), ("post", "/account/plan"),
    ("get", "/gmail/status"), ("get", "/gmail/connect"), ("post", "/gmail/scan"),
    ("post", "/gmail/quarantine/x"), ("post", "/gmail/auto-scan/start"), ("post", "/gmail/auto-scan/stop"),
    ("get", "/gmail/auto-scan/status"), ("get", "/temporal/demo"), ("get", "/temporal/a@b.c"),
    ("get", "/sender-profile/a@b.c"), ("post", "/gmail/disconnect"), ("post", "/gmail/sample/reset"),
]  # fmt: skip


@pytest.mark.parametrize(("method", "path"), PRIVATE)
def test_private_routes_need_login(client, method, path):
    assert getattr(client, method)(path).status_code == 401


def test_public_routes(client):
    for path in ("/", "/health", "/stats", "/config", "/demo/trials"):
        assert client.get(path).status_code == 200


def test_every_endpoint_gives_the_same_score(guest):
    scores = {guest.post(p, json=PHISH).json()["raw_probability"] for p in
              ("/predict", "/predict/dev", "/demo/analyze", "/llm/analyze")}  # fmt: skip
    assert scores == {0.99}


def test_guest_mode_can_be_turned_off(guest, monkeypatch):
    monkeypatch.setattr(settings, "demo_mode", False)
    assert guest.post("/demo/session").status_code == 404
    assert guest.post("/predict/dev", json=PHISH).status_code == 404
    assert guest.get("/account").status_code == 401


def test_firebase_token_checks(client, monkeypatch):
    claims = {"sub": "abc", "email": "me@example.com", "email_verified": True}
    monkeypatch.setattr(accounts_module, "verify_firebase", lambda token: claims)
    headers = {"Authorization": "Bearer token"}
    assert client.get("/account", headers=headers).json()["name"] == "me"
    claims["email_verified"] = False
    assert client.get("/account", headers=headers).status_code == 403

    def bad(token):
        raise ValueError("bad signature")

    monkeypatch.setattr(accounts_module, "verify_firebase", bad)
    assert client.get("/account", headers=headers).status_code == 401


def test_trials_count_down_on_the_server(client):
    left = [client.post("/demo/analyze", json=PHISH).json()["trials_left"] for _ in range(3)]
    assert left == [2, 1, 0]
    assert client.post("/demo/analyze", json=PHISH).status_code == 429


def test_short_text_is_refused_without_cost(guest):
    response = guest.post("/predict", json={"subject": "Hi", "body": "Call me"})
    assert response.status_code == 422 and "Too short" in response.json()["detail"]
    assert guest.get("/account").json()["used"] == 0


def test_size_limits(client):
    assert client.post("/demo/analyze", json={"body": "a " * 60_000}).status_code == 422
    assert client.post("/demo/analyze", json={"body": "a " * 600_000}).status_code == 413


def test_quota_is_enforced_even_in_parallel(member):
    accounts.set_plan("u1", "personal")
    results = []
    threads = [threading.Thread(target=lambda: results.append([accounts.consume("u1") for _ in range(20)]))
               for _ in range(4)]  # fmt: skip
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sum(map(sum, results)) == 50
    assert member.post("/predict", json=PHISH).status_code == 429
    member.post("/account/plan", json={"plan": "enterprise"})
    assert member.post("/predict", json=PHISH).status_code == 200


def test_rate_limit(guest, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_per_minute", 2)
    codes = [guest.post("/predict", json=SAFE).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


def test_cors_allows_only_listed_sites(client):
    def allowed(origin):
        return client.get("/health", headers={"Origin": origin}).headers.get("access-control-allow-origin")

    assert allowed("http://localhost:3000") == "http://localhost:3000"
    assert allowed("https://evil.example") is None


def test_sample_inbox_scan_and_quarantine(guest):
    first = guest.post("/gmail/scan?source=sample&max_results=50").json()
    assert first["flagged_count"] + first["safe_count"] == first["analyzed"] == 10
    assert all(e["top_reasons"] and e["sections"] for e in first["emails"])
    target = next(e["id"] for e in first["emails"] if e["flagged"])
    assert guest.post(f"/gmail/quarantine/{target}?source=sample").json()["ok"]
    assert guest.post(f"/gmail/quarantine/{target}?source=sample").status_code == 502
    moved = guest.post("/gmail/scan?source=sample&auto_quarantine=true").json()
    assert moved["quarantined"] == moved["flagged_count"] == first["flagged_count"] - 1
    guest.post("/gmail/sample/reset")
    assert guest.post("/gmail/scan?source=sample").json()["total"] == 10


def test_personal_plan_limits(guest):
    guest.post("/account/plan", json={"plan": "personal"})
    assert guest.post("/gmail/scan?source=sample&max_results=50").json()["total"] <= 10
    assert guest.post("/gmail/auto-scan/start?source=sample").status_code == 403


def test_guests_cannot_reach_gmail(guest):
    assert guest.post("/gmail/scan?source=gmail").status_code == 403
    assert guest.get("/gmail/connect").status_code == 403


def test_missing_gmail_token_explains_what_to_do(member):
    response = member.post("/gmail/scan")
    assert response.status_code == 409 and response.json()["code"] == "gmail_not_connected"
    assert member.get("/gmail/status").json()["connected"] is False


class Call:
    def __init__(self, value):
        self.value = value

    def execute(self):
        return self.value


class FakeGmail:
    """Mimics service.users().messages()."""

    def __init__(self, html):
        self.moved = []
        data = base64.urlsafe_b64encode(html.encode()).decode().rstrip("=")
        self.message = {
            "id": "m1", "internalDate": "1700000000000", "snippet": "a &amp; b",
            "payload": {"mimeType": "multipart/alternative", "headers": [
                {"name": "SUBJECT", "value": "Verify"}, {"name": "From", "value": "x <a@b.example>"},
                {"name": "reply-to", "value": "c@d.example"}],
                "parts": [{"mimeType": "text/html", "body": {"data": data}}]},
        }  # fmt: skip

    def users(self):
        return self

    messages = users

    def list(self, **_):
        return Call({"messages": [{"id": "m1"}]})

    def get(self, **_):
        return Call(self.message)

    def modify(self, id, **_):
        self.moved.append(id)
        return Call({})


def test_gmail_scan_reads_html_only_mail(member, monkeypatch):
    words = "please confirm the details of your order before the end of this week thank you very much"
    fake = FakeGmail(f"<style>p{{}}</style><p>{words}</p><a href='http://bad.xyz/verify'>Open</a>")
    monkeypatch.setattr(gmail, "gmail_mailbox", lambda uid: gmail.GmailMailbox(fake))
    result = member.post("/gmail/scan?auto_quarantine=true").json()
    email = result["emails"][0]
    assert email["flagged"] and email["quarantined"] and fake.moved == ["m1"]
    assert email["subject"] == "Verify" and email["date"].startswith("2023-11-14")
    parsed = gmail.parse_message(fake.message)
    assert "http://bad.xyz/verify" in parsed["body"] and "p{}" not in parsed["body"]
    assert parsed["reply_to"] == "c@d.example"


def test_oauth_return_with_unknown_state_is_refused(client):
    response = client.get("/?state=forged&code=abc", follow_redirects=False)
    assert response.status_code == 303 and "gmail_error=" in response.headers["location"]


def test_temporal_demo_is_not_read_as_a_sender(guest):
    demo = guest.get("/temporal/demo").json()
    assert demo["source"] == "sample" and demo["chronological"] and demo["escalating"]


def test_dataset_history_claims_no_trend(guest):
    data = guest.get("/temporal/a@known.example").json()
    assert data["escalation"] is None and data["phishing_count"] == 1 and data["warning"]
    assert guest.get("/temporal/no%2Fone@x.example").status_code == 404


def test_sender_profile(guest):
    assert guest.get("/sender-profile/A@Known.example").json()["email_count"] == 5
    assert guest.get("/sender-profile/nobody@x.example").status_code == 404


def test_auto_scan_starts_once_and_stops(guest):
    url = "/gmail/auto-scan/start?source=sample&interval_minutes=1&auto_quarantine=true"
    assert guest.post(url).json()["status"] == "started"
    assert guest.post(url).json()["status"] == "already running"
    for _ in range(100):
        status = guest.get("/gmail/auto-scan/status").json()
        if status["checked"] == 10:
            break
        time.sleep(0.05)
    assert status["checked"] == 10 and status["quarantined"] == status["flagged"] > 0
    assert guest.post("/gmail/auto-scan/stop").json()["active"] is False
    assert guest.post("/gmail/auto-scan/start?source=sample&interval_minutes=0").status_code == 422


def test_auto_scan_looks_at_each_email_once_and_finds_new_ones():
    accounts.set_plan("u9", "enterprise")
    box = gmail.SampleMailbox()
    scanner = AutoScanner("u9", "sample", 5, False, lambda: box)
    scanner.run_once()
    assert (scanner.checked, scanner.quarantined) == (10, 0)
    scanner.run_once()
    assert scanner.checked == 11


def test_missing_model_is_reported(guest, monkeypatch):
    monkeypatch.setattr(main.store, "classifier", None)
    assert guest.get("/health").json()["status"] == "degraded"
    assert guest.post("/predict", json=PHISH).status_code == 503


def test_site_addresses_open_the_app_but_missing_files_do_not(tmp_path):
    (tmp_path / "index.html").write_text("the app")
    host = FastAPI()
    host.mount("/", main.Site(directory=tmp_path, html=True))
    site = TestClient(host)
    assert site.get("/").text == site.get("/tool/inbox").text == "the app"
    assert site.get("/missing.js").status_code == 404
