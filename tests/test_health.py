"""Smoke tests over the HTTP surface (no network, no real DB)."""
from fastapi.testclient import TestClient


def test_health_ok(fake_client):
    from app import app

    with TestClient(app) as client:
        r = client.get("/health")

    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["council_size"] == 6


def test_index_serves_the_council_ui_with_its_sanitizer(fake_client):
    from app import app

    with TestClient(app) as client:
        r = client.get("/")

    assert r.status_code == 200
    assert "Agora" in r.text
    # the client-side markdown pipeline must stay sanitized
    assert "DOMPurify.sanitize(marked.parse(" in r.text


def test_sessions_and_stats_pages_render(fake_client):
    from app import app

    with TestClient(app) as client:
        sessions = client.get("/sessions")
        stats = client.get("/stats")

    assert sessions.status_code == 200
    assert stats.status_code == 200
    assert "Past Sessions" in sessions.text
    assert "Council Statistics" in stats.text


def test_unknown_session_is_404(fake_client):
    from app import app

    with TestClient(app) as client:
        r = client.get("/api/sessions/does-not-exist")

    assert r.status_code == 404
