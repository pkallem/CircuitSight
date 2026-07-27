from fastapi.testclient import TestClient

from circuitsight.server.web import app
from conftest import HEADERS


def test_each_account_only_sees_its_own_projects(signed_in):
    ann, bob = signed_in(app, "ann@example.com"), signed_in(app, "bob@example.com")
    pid = ann.post("/api/bench", json={"name": "Ann's"}, headers=HEADERS).json()["project"]["id"]
    assert bob.get("/api/bench").json()["projects"] == []
    for reply in (bob.get(f"/api/bench/{pid}"), bob.get(f"/api/bench/{pid}/diagram.svg"),
                  bob.delete(f"/api/bench/{pid}", headers=HEADERS),
                  bob.post(f"/api/bench/{pid}/duplicate", headers=HEADERS)):
        assert reply.status_code == 404
    assert TestClient(app).get("/api/bench").status_code == 401


def test_login_logout_and_guessing_is_slowed(signed_in):
    client = signed_in(app)
    assert client.post("/api/auth/logout", headers=HEADERS).status_code == 200
    assert client.get("/api/auth/me").status_code == 401
    good = {"email": "maker@example.com", "password": "a-long-password"}
    assert client.post("/api/auth/login", json=good).status_code == 403  # no header, no action
    assert client.post("/api/auth/login", json=good, headers=HEADERS).json()["email"] == good["email"]
    for _ in range(8):
        assert client.post("/api/auth/login", json={**good, "password": "nope"}, headers=HEADERS).status_code == 401
    assert client.post("/api/auth/login", json=good, headers=HEADERS).status_code == 429


def test_ai_requests_have_a_daily_ceiling(signed_in, monkeypatch):
    from circuitsight.server import workbench
    monkeypatch.setenv("CIRCUITSIGHT_DAILY_LIMIT", "1")
    monkeypatch.setattr(workbench.agents, "run", lambda *a: {"headline": "ok"})
    client = signed_in(app)
    pid = client.post("/api/bench", json={"objective": "blink"}, headers=HEADERS).json()["project"]["id"]
    assert client.post(f"/api/bench/{pid}/agents/review", json={}, headers=HEADERS).status_code == 200
    assert client.post(f"/api/bench/{pid}/agents/review", json={}, headers=HEADERS).status_code == 429


def test_invite_code(signed_in, monkeypatch):
    monkeypatch.setenv("CIRCUITSIGHT_INVITE_CODE", "solder")
    body = {"email": "x@example.com", "password": "a-long-password"}
    client = TestClient(app)
    signed_in  # database fixture is active
    assert client.post("/api/auth/signup", json=body, headers=HEADERS).status_code == 403
    assert client.post("/api/auth/signup", json={**body, "invite": "solder"}, headers=HEADERS).status_code == 200
