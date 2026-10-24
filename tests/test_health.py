"""Smoke tests over the HTTP surface (no network, no real DB)."""
from tests.conftest import authorized_client


def test_health_ok(fake_client):
    from tests.conftest import runtime
    app = runtime.app

    with authorized_client(app) as client:
        r = client.get("/health")

    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["council_size"] == 6


def test_index_serves_the_council_ui_with_its_sanitizer(fake_client):
    from tests.conftest import runtime
    app = runtime.app

    with authorized_client(app) as client:
        r = client.get("/")
        script = client.get("/static/agora.js")

    assert r.status_code == 200
    assert "Agora" in r.text
    # the client-side markdown pipeline must stay sanitized
    assert 'src="/static/agora.js"' in r.text
    assert script.status_code == 200
    assert "DOMPurify.sanitize(marked.parse(" in script.text


def test_sessions_and_stats_pages_render(fake_client):
    from tests.conftest import runtime
    app = runtime.app

    with authorized_client(app) as client:
        sessions = client.get("/sessions")
        stats = client.get("/stats")
        css = client.get("/static/pages.css")

    assert sessions.status_code == 200
    assert stats.status_code == 200
    # Sentence case is the house style; assert the copy that is actually shipped.
    assert "Past sessions" in sessions.text
    assert "Council statistics" in stats.text
    # Both pages must carry the shared design tokens, not their own one-off palette.
    assert 'href="/static/pages.css"' in sessions.text
    assert 'href="/static/pages.css"' in stats.text
    assert css.status_code == 200 and "color-scheme: light" in css.text
    assert "--canvas: #f7f8fa" in css.text and "--ink: #1c2430" in css.text


def test_unknown_session_is_404(fake_client):
    from tests.conftest import runtime
    app = runtime.app

    with authorized_client(app) as client:
        r = client.get("/api/sessions/does-not-exist")

    assert r.status_code == 404
