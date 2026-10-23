"""Bounded literal history search, deterministic pagination and escaped controls."""

import pytest
from tests.conftest import runtime, authorized_client


def seed():
    for sid, question in [
        ("a", "needle 100% literal"),
        ("b", "needle other"),
        ("c", "unrelated"),
    ]:
        runtime.store.db_begin_session(sid, question, template_id="research")
    conn = runtime.store.get_conn()
    conn.execute("UPDATE sessions SET created_at=1")
    conn.commit()
    conn.close()


def test_history_search_paginates_stably_without_losing_ties(fake_client):
    seed()
    with authorized_client(runtime.app) as client:
        one = client.get("/api/sessions", params={"q": "needle", "limit": 1}).json()
        two = client.get(
            "/api/sessions", params={"q": "needle", "limit": 1, "offset": 1}
        ).json()
    assert one["total"] == two["total"] == 2
    assert one["has_more"] is True and two["has_more"] is False
    assert [one["items"][0]["id"], two["items"][0]["id"]] == ["b", "a"]


def test_history_treats_sql_like_metacharacters_literally(fake_client):
    seed()
    with authorized_client(runtime.app) as client:
        result = client.get("/api/sessions", params={"q": "100%"}).json()
        injection = client.get("/api/sessions", params={"q": "' OR 1=1 --"}).json()
    assert [item["id"] for item in result["items"]] == ["a"]
    assert injection["total"] == 0


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0},
        {"limit": 101},
        {"offset": -1},
        {"q": "a" * 201},
        {"status": "invalid"},
    ],
)
def test_history_bounds_are_validated(fake_client, params):
    with authorized_client(runtime.app) as client:
        assert client.get("/api/sessions", params=params).status_code == 422


def test_history_search_controls_escape_user_input_and_preserve_filters(fake_client):
    seed()
    evil = '"><script>alert(1)</script>'
    with authorized_client(runtime.app) as client:
        result = client.get("/sessions", params={"q": evil, "status": "running"})
        page = client.get("/sessions", params={"q": "needle", "limit": 1})
    assert result.status_code == 200 and evil not in result.text
    assert "&lt;script&gt;" in result.text
    assert "Next" in page.text and "q=needle" in page.text
    assert "form-action 'self'" in page.headers["content-security-policy"]


def test_collection_requires_capability(fake_client):
    from fastapi.testclient import TestClient

    with TestClient(runtime.app, base_url="http://127.0.0.1:8765") as client:
        assert client.get("/api/sessions").status_code == 403
