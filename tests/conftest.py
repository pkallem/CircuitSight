import pytest
from fastapi.testclient import TestClient

HEADERS = {"X-CircuitSight": "1"}


@pytest.fixture
def signed_in(tmp_path, monkeypatch):
    """A factory: signed_in(app, email) -> a client with its own account on a throwaway database."""
    from circuitsight.server import deps

    monkeypatch.setenv("CIRCUITSIGHT_DATA", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    deps.bench.cache_clear()

    def make(app, email="maker@example.com"):
        client = TestClient(app)
        reply = client.post("/api/auth/signup", json={"email": email, "password": "a-long-password"}, headers=HEADERS)
        assert reply.status_code == 200, reply.text
        return client

    yield make
    deps.bench.cache_clear()
