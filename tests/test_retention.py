"""Recovery and stale-preview regressions, always on disposable fixture databases."""

import time
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from agora.retention import RetentionError
from tests.conftest import authorized_client, runtime


def seed(sid="retention-one", status="completed", age=0):
    runtime.store.db_begin_session(sid, "Question <script>alert(1)</script>")
    with closing(runtime.store.get_conn()) as conn, conn:
        conn.execute(
            "UPDATE sessions SET status=?,created_at=? WHERE id=?",
            (status, time.time() - age * 86400, sid),
        )
    runtime.store.db_save_response(
        sid, "sage", "Sage", 1, "quote <img src=x onerror=alert(1)>", 1, 9, 0
    )
    return sid


def payload(item):
    return {key: item[key] for key in ("action", "preview_token", "confirmation")}


def test_trash_preview_restore_preserves_all_content_and_hides_routes(fake_client):
    sid = seed()
    before = runtime.store.db_get_session(sid)
    with authorized_client(runtime.app) as client:
        item = client.get(f"/api/sessions/{sid}/retention-preview?action=trash").json()
        original_trash_preview = item
        assert item["counts"]["responses"] == 1
        assert runtime.store.db_get_session(sid) is not None  # preview has no mutation
        assert (
            client.post(
                f"/api/sessions/{sid}/retention", json=payload(item)
            ).status_code
            == 200
        )
        assert client.get("/api/sessions").json()["total"] == 0
        assert runtime.store.db_list_sessions() == []
        for path in (
            f"/api/sessions/{sid}",
            f"/api/sessions/{sid}/export.md",
            f"/api/sessions/{sid}/votes",
            f"/api/council/async/{sid}",
            f"/sessions/{sid}/record",
        ):
            assert client.get(path).status_code == 404, path
        assert (
            client.post(
                f"/api/sessions/{sid}/vote", json={"voted_for_id": "sage"}
            ).status_code
            == 404
        )
        # Trash still contributes to the accounting ledger.
        assert client.get("/api/stats").json()["total_sessions"] == 1
        item = client.get(
            f"/api/sessions/{sid}/retention-preview?action=restore"
        ).json()
        assert (
            client.post(
                f"/api/sessions/{sid}/retention", json=payload(item)
            ).status_code
            == 200
        )
        assert runtime.store.db_get_session(sid) == before
        # Restoring the same content must not revive a previously consumed token.
        assert (
            client.post(
                f"/api/sessions/{sid}/retention", json=payload(original_trash_preview)
            ).status_code
            == 409
        )
        assert (
            client.post(
                f"/api/sessions/{sid}/retention", json=payload(item)
            ).status_code
            == 409
        )


@pytest.mark.parametrize("status", ["queued", "running"])
def test_active_sessions_cannot_be_trashed(fake_client, status):
    with authorized_client(runtime.app) as client:
        sid = seed(status=status)
        assert (
            client.get(
                f"/api/sessions/{sid}/retention-preview?action=trash"
            ).status_code
            == 409
        )
        assert "Preview trash" not in client.get("/retention").text


@pytest.mark.parametrize("change", ["question", "response", "vote", "usage"])
def test_changed_records_invalidate_preview(fake_client, change):
    sid = seed()
    item = runtime.store.db_retention_preview("key", sid, "trash")
    with closing(runtime.store.get_conn()) as conn, conn:
        if change == "question":
            conn.execute("UPDATE sessions SET question='changed' WHERE id=?", (sid,))
        elif change == "response":
            conn.execute(
                "UPDATE responses SET text='changed' WHERE session_id=?", (sid,)
            )
        elif change == "vote":
            conn.execute(
                "INSERT INTO votes(session_id,voter_id,voted_for_id,created_at) VALUES (?,'human','sage',0)",
                (sid,),
            )
        else:
            conn.execute(
                "INSERT INTO usage(session_id,model,day,created_at) VALUES (?,'fake','2000-01-01',0)",
                (sid,),
            )
    with pytest.raises(RetentionError, match="record changed"):
        runtime.store.db_apply_retention("key", sid, **payload(item))
    assert runtime.store.db_get_session(sid)


@pytest.mark.parametrize(
    "mutation", ["token", "confirmation", "key", "action", "id", "expired"]
)
def test_preview_binds_exact_action_identity_and_expiry(
    fake_client, monkeypatch, mutation
):
    sid = seed()
    other = seed("other")
    item = payload(runtime.store.db_retention_preview("key", sid, "trash"))
    key = "key"
    if mutation == "token":
        item["preview_token"] = "bad"
    elif mutation == "confirmation":
        item["confirmation"] = "yes"
    elif mutation == "key":
        key = "other-process"
    elif mutation == "action":
        item.update(action="restore", confirmation="RESTORE " + sid)
    elif mutation == "id":
        sid = other
        item["confirmation"] = "TRASH " + sid
    elif mutation == "expired":
        item_expiry = int(item["preview_token"].split(".")[0])
        monkeypatch.setattr("agora.retention.time.time", lambda: item_expiry + 1)
    with pytest.raises(RetentionError):
        runtime.store.db_apply_retention(key, sid, **item)
    assert runtime.store.db_get_session(sid)


def test_age_filter_is_preview_only_with_bounded_pagination(fake_client):
    seed("young", age=0)
    seed("old-a", age=100)
    seed("old-b", age=101)
    seed("active-old", status="running", age=102)
    page = runtime.store.db_retention_records(
        trashed=False, older_than_days=90, limit=1, offset=0
    )
    assert page["total"] == 2 and page["has_more"]
    assert page["items"][0]["id"] == "old-a"
    assert runtime.store.db_search_sessions()["total"] == 4
    with authorized_client(runtime.app) as client:
        assert client.get("/api/retention").json()["automatic_deletion"] is False
        assert client.get("/retention?limit=0").status_code == 422
        page = client.get("/retention?older_than_days=90&limit=1").text
        assert "offset=1" in page and "older_than_days=90" in page
        assert "secure erasure" in page


def test_retention_requires_capability_header_for_writes(fake_client):
    sid = seed()
    with TestClient(runtime.app, base_url="http://127.0.0.1:8765") as client:
        assert client.get("/retention").status_code == 403
        assert (
            client.get(
                f"/api/sessions/{sid}/retention-preview?action=trash"
            ).status_code
            == 403
        )
        token = client.get(
            "/api/local-capability", headers={"X-Agora-Bootstrap": "1"}
        ).json()["token"]
        item = client.get(f"/api/sessions/{sid}/retention-preview?action=trash").json()
        assert (
            client.post(
                f"/api/sessions/{sid}/retention", json=payload(item)
            ).status_code
            == 403
        )
        response = client.post(
            f"/api/sessions/{sid}/retention",
            headers={"X-Agora-Capability": token},
            json={**payload(item), "purge": True},
        )
        assert response.status_code == 422
    assert runtime.store.db_get_session(sid)


def test_racing_confirmation_only_changes_visibility_once(fake_client):
    from concurrent.futures import ThreadPoolExecutor

    sid = seed()
    item = payload(runtime.store.db_retention_preview("key", sid, "trash"))

    def confirm():
        try:
            runtime.store.db_apply_retention("key", sid, **item)
            return 200
        except RetentionError as exc:
            return exc.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: confirm(), range(2))) == [200, 409]
    assert runtime.store.db_get_session(sid) is None
