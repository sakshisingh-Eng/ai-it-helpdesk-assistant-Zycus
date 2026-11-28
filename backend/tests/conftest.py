import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    """A fresh app with its own empty database for every test."""
    monkeypatch.setenv("HELPDESK_DB", str(tmp_path / "test.db"))
    from app.main import app
    with TestClient(app) as c:
        yield c


def chat(client, user, message):
    r = client.post("/api/chat", json={"message": message}, headers={"X-Mock-User": user})
    assert r.status_code == 200, r.text
    return r.json()
