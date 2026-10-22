"""Item 3: the catch-up batch — packed XSS, missing indexes, wrong status codes.

Note the deliberate aliasing: the FastAPI instance and the module are both
named `app`, so every test imports them explicitly as `mod` / `api`. Passing
the module to authorized_client() silently looks fine and fails at request time.
"""
from tests.conftest import authorized_client

EVIL = "<script>alert(1)</script>"
EVIL_ATTR = '<img src=x onerror="alert(2)">'


def test_sessions_page_escapes_the_question(fake_client):
    """H4: the question is user input interpolated straight into HTML. Harmless
    on localhost, stored XSS the moment this is deployed."""
    from tests.conftest import runtime as mod
    from tests.conftest import runtime
    api = runtime.app

    mod.store.db_begin_session("xss-1", EVIL)
    mod.store.db_save_session("xss-1", EVIL, "clean intent", ["sage"], 1.0, 1)

    with authorized_client(api) as client:
        html = client.get("/sessions").text

    assert EVIL not in html, "raw <script> reached the page"
    assert "&lt;script&gt;" in html, "the question should be HTML-escaped"


def test_sessions_page_escapes_model_generated_intent(fake_client):
    """`intent` comes from the classifier LLM, so it is untrusted input too."""
    from tests.conftest import runtime as mod
    from tests.conftest import runtime
    api = runtime.app

    mod.store.db_begin_session("xss-2", "harmless")
    mod.store.db_save_session("xss-2", "harmless", EVIL_ATTR, ["sage"], 1.0, 1)

    with authorized_client(api) as client:
        page = client.get("/sessions").text

    # Escaping keeps the literal text "onerror" (it becomes inert text); what
    # must be gone is the live tag. Assert on the tag, not on the word.
    assert EVIL_ATTR not in page, "raw tag reached the page"
    assert "<img" not in page
    assert "&lt;img" in page


def test_session_lookup_indexes_exist(fake_client, tmp_db):
    """M7: responses/votes were scanned by session_id on every page view."""
    from tests.conftest import runtime as mod

    conn = mod.store.get_conn()
    try:
        names = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='index'")}
    finally:
        conn.close()

    missing = {"idx_responses_session", "idx_responses_round",
               "idx_votes_session"} - names
    assert not missing, f"missing indexes: {sorted(missing)}"


def test_unknown_template_returns_400_not_200(fake_client):
    """M11: error payloads were returned with a 200 status."""
    from tests.conftest import runtime
    api = runtime.app

    with authorized_client(api) as client:
        r = client.post("/api/council/from-template",
                        json={"template": "nope", "question": "q"})

    assert r.status_code == 400
    assert "nope" in r.json()["error"]


def test_template_without_question_returns_422(fake_client):
    from tests.conftest import runtime
    api = runtime.app

    with authorized_client(api) as client:
        r = client.post("/api/council/from-template", json={"template": "research"})

    assert r.status_code == 422


def test_council_without_question_returns_422(fake_client):
    from tests.conftest import runtime
    api = runtime.app

    with authorized_client(api) as client:
        r = client.post("/api/council", json={})

    assert r.status_code == 422


def test_unknown_template_returns_400_in_the_async_path(fake_client):
    from tests.conftest import runtime
    api = runtime.app

    with authorized_client(api) as client:
        r = client.post("/api/council/async",
                        json={"template": "nope", "question": "q"})

    assert r.status_code == 400


def test_from_template_still_streams_on_success(fake_client):
    from tests.conftest import runtime
    api = runtime.app

    with authorized_client(api) as client:
        r = client.post("/api/council/from-template",
                        json={"template": "research", "question": "q",
                              "skip_round2": True, "skip_vote": True})

    assert r.status_code == 200
    assert "text/event-stream" in r.headers["content-type"]
    assert '"type": "classify"' in r.text
