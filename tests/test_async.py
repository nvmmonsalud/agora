from agora.ui import HTML
"""P6: the async/background path — and the UI control that finally reaches it.

`/api/council/async` has existed since Phase 6 with no UI caller and, until now,
no test. It is the answer to "why would I wait 4 minutes?" — fire it and get
pinged — so it needs to actually work before it goes in front of anyone.
"""
import time


def test_async_queue_returns_a_pollable_session_id(fake_client):
    from tests.conftest import authorized_client

    from tests.conftest import runtime

    api = runtime.app

    with authorized_client(api) as client:
        r = client.post("/api/council/async",
                        json={"question": "q", "skip_round2": True, "skip_vote": True})

    assert r.status_code == 200
    body = r.json()
    assert body["session_id"]
    assert body["poll_url"].endswith(body["session_id"])
    assert body["status"] == "queued"


def test_async_run_completes_and_persists(fake_client):
    from tests.conftest import authorized_client

    from tests.conftest import runtime

    api = runtime.app

    with authorized_client(api) as client:
        sid = client.post("/api/council/async", json={
            "question": "q", "skip_round2": True, "skip_vote": True,
        }).json()["session_id"]

        status = "queued"
        for _ in range(200):
            time.sleep(0.02)
            status = client.get(f"/api/council/async/{sid}").json()["status"]
            if status in ("completed", "failed"):
                break

        assert status == "completed", f"never finished, last status={status}"
        session = client.get(f"/api/sessions/{sid}").json()

    assert session["question"] == "q"
    assert session["responses"], "a completed background run must persist responses"
    assert session["elapsed_total"] > 0


def test_async_accepts_a_curated_council(fake_client):
    from tests.conftest import authorized_client

    from tests.conftest import runtime

    api = runtime.app

    with authorized_client(api) as client:
        r = client.post("/api/council/async", json={
            "template": "research", "question": "q",
            "skip_round2": True, "skip_vote": True,
        })
        assert r.status_code == 200

        sid = r.json()["session_id"]
        for _ in range(200):
            time.sleep(0.02)
            if client.get(f"/api/council/async/{sid}").json()["status"] == "completed":
                break

    session_id = sid
    from tests.conftest import runtime as mod

    session = mod.store.db_get_session(session_id)
    assert session["intent"].startswith("(template:"), session["intent"]


def test_async_unknown_session_is_404(fake_client):
    from tests.conftest import authorized_client

    from tests.conftest import runtime

    api = runtime.app

    with authorized_client(api) as client:
        r = client.get("/api/council/async/definitely-not-a-session")

    assert r.status_code == 404


# ------------------------------------------------------------------- the UI

def test_ui_exposes_a_background_run_control():
    from tests.conftest import runtime as app

    assert "bgRun" in HTML, "no background-run control in the UI"


def test_client_posts_to_the_async_endpoint_and_polls():
    import re

    from tests.conftest import runtime as app

    from tests.test_client_js import _inline_script
    js = _inline_script()
    assert "/api/council/async" in js, "the control must actually use the async endpoint"
    assert "poll" in js.lower()
    assert "setTimeout(" in js or "setInterval(" in js


def test_client_can_render_a_finished_session():
    """A background run finishes long after the stream would have; the results
    arrive as one JSON blob and must be rendered into the same panels."""
    import re

    from tests.conftest import runtime as app

    from tests.test_client_js import _inline_script
    js = _inline_script()
    assert "renderSession" in js
    for field in ("responses", "agreement_before", "plurality"):
        assert field in js, f"renderSession ignores {field}"
