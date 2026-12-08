"""Reader worksheets persist evidence links without supplying semantic verdicts."""
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from agora.sources import source_metadata
from agora.sources import prepare_sources
from agora.storage import Store
from tests.conftest import authorized_client, runtime


def seed(store, sid="worksheet", *, status="completed", sources=True):
    items = prepare_sources([{"name": "Terms <brief>", "text": "Cash price: USD 410m.\nSubject to closing adjustments.\n東京"}]) if sources else None
    store.db_begin_session(sid, "Should we proceed?", sources=items,
                           provenance={"schema_version": 1, "sources": source_metadata(items)} if items else None)
    with store.get_conn() as conn:
        conn.execute("UPDATE sessions SET status=? WHERE id=?", (status, sid))
    return items


def document(items):
    return {"version": 0, "decision": "Confirm terms before deciding.", "rows": [
        {"kind": "value", "label": "Cash price", "statement": "USD 410m", "qualification": "Closing adjustments apply.",
         "review_status": "qualified", "source_id": items[0]["id"], "start_line": 1, "end_line": 2}
    ]}


def test_worksheet_save_reopen_exact_passage_and_export(fake_client):
    items = seed(runtime.store)
    with authorized_client(runtime.app) as client:
        empty = client.get("/api/sessions/worksheet/worksheet")
        assert empty.status_code == 200
        assert empty.json()["version"] == 0 and empty.json()["rows"] == []
        response = client.put("/api/sessions/worksheet/worksheet", json=document(items))
        assert response.status_code == 200
        saved = response.json()
        assert saved["version"] == 1
        assert saved["rows"][0]["passage"]["quote"] == "Cash price: USD 410m.\nSubject to closing adjustments."
        assert saved["rows"][0]["review_status"] == "qualified"
        reopened = client.get("/api/sessions/worksheet/worksheet").json()
        assert reopened == saved
        exported = client.get("/sessions/worksheet/worksheet.md")
        assert exported.status_code == 200
        assert "Cash price" in exported.text and "USD 410m" in exported.text
        assert "Subject to closing adjustments." in exported.text
        assert "Reader review: qualified" in exported.text
        assert "Claim support and truth are not verified" in exported.text
    assert fake_client.chat.completions.calls == []


@pytest.mark.parametrize("changes", [
    {"source_id": "src_0000000000000000"}, {"start_line": 0}, {"end_line": 99},
    {"start_line": 2, "end_line": 1}, {"start_line": True}, {"quote": "spoof"},
    {"review_status": "approved"}, {"qualification": ""},
])
def test_invalid_evidence_and_review_refused_without_persistence(fake_client, changes):
    items = seed(runtime.store)
    body = document(items)
    body["rows"][0].update(changes)
    with authorized_client(runtime.app) as client:
        assert client.put("/api/sessions/worksheet/worksheet", json=body).status_code == 422
        assert client.get("/api/sessions/worksheet/worksheet").json()["version"] == 0


def test_claims_without_evidence_remain_explicitly_unreviewed(fake_client):
    seed(runtime.store, sources=False)
    body = {"version": 0, "decision": "", "rows": [{"kind": "claim", "label": "Assumption", "statement": "Needs checking"}]}
    with authorized_client(runtime.app) as client:
        saved = client.put("/api/sessions/worksheet/worksheet", json=body)
        assert saved.status_code == 200
        assert saved.json()["rows"][0]["evidence_status"] == "unlinked"
        body["version"] = 1
        body["rows"][0]["review_status"] = "supported"
        assert client.put("/api/sessions/worksheet/worksheet", json=body).status_code == 422


def test_worksheet_stale_save_conflicts_and_keeps_first_edit(fake_client):
    items = seed(runtime.store)
    with authorized_client(runtime.app) as client:
        body = document(items)
        assert client.put("/api/sessions/worksheet/worksheet", json=body).status_code == 200
        body["decision"] = "Stale replacement"
        assert client.put("/api/sessions/worksheet/worksheet", json=body).status_code == 409
        assert client.get("/api/sessions/worksheet/worksheet").json()["decision"] == "Confirm terms before deciding."


def test_storage_serializes_competing_initial_saves(tmp_path):
    from agora.worksheet import WorksheetUpdate, WorksheetError
    store = Store(tmp_path / "worksheets.db")
    store.db_init()
    items = seed(store)
    def save(statement):
        body = document(items)
        body["rows"][0]["statement"] = statement
        try:
            return store.db_save_worksheet("worksheet", WorksheetUpdate.model_validate(body))["version"]
        except WorksheetError as exc:
            return exc.status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = sorted(pool.map(save, ["one", "two"]))
    assert outcomes == [1, 409]
    assert store.db_get_worksheet("worksheet")["rows"][0]["statement"] in {"one", "two"}
    reopened = Store(store.DB_PATH)
    reopened.db_init()
    assert reopened.db_get_worksheet("worksheet")["version"] == 1


@pytest.mark.parametrize("status", ["running", "queued"])
def test_active_worksheet_is_readable_but_cannot_be_saved(fake_client, status):
    with authorized_client(runtime.app) as client:
        items = seed(runtime.store, status=status)
        assert client.get("/api/sessions/worksheet/worksheet").json()["editable"] is False
        assert client.put("/api/sessions/worksheet/worksheet", json=document(items)).status_code == 409


def test_trash_hides_worksheet_and_restoration_preserves_it(fake_client):
    items = seed(runtime.store)
    with authorized_client(runtime.app) as client:
        assert client.put("/api/sessions/worksheet/worksheet", json=document(items)).status_code == 200
        with runtime.store.get_conn() as conn:
            conn.execute("UPDATE sessions SET trashed_at=1 WHERE id='worksheet'")
        for path in ["/api/sessions/worksheet/worksheet", "/sessions/worksheet/worksheet", "/sessions/worksheet/worksheet.md"]:
            assert client.get(path).status_code == 404
        assert client.put("/api/sessions/worksheet/worksheet", json=document(items)).status_code == 404
        with runtime.store.get_conn() as conn:
            conn.execute("UPDATE sessions SET trashed_at=NULL WHERE id='worksheet'")
        assert client.get("/api/sessions/worksheet/worksheet").json()["version"] == 1


def test_legacy_worksheet_and_corrupt_source_cannot_gain_valid_passages(fake_client):
    items = seed(runtime.store, status="legacy_unverified")
    with authorized_client(runtime.app) as client:
        assert client.put("/api/sessions/worksheet/worksheet", json=document(items)).status_code == 200
        with runtime.store.get_conn() as conn:
            conn.execute("UPDATE sessions SET sources_json='[]' WHERE id='worksheet'")
        response = client.get("/api/sessions/worksheet/worksheet").json()
        assert response["rows"][0]["passage"] is None
        assert response["rows"][0]["evidence_status"] == "unavailable"
        body = document(items)
        body["version"] = 1
        assert client.put("/api/sessions/worksheet/worksheet", json=body).status_code == 422


def test_worksheet_bounds_and_strict_json(fake_client):
    items = seed(runtime.store)
    with authorized_client(runtime.app) as client:
        body = document(items)
        body["rows"] *= 21
        assert client.put("/api/sessions/worksheet/worksheet", json=body).status_code == 422
        assert client.put("/api/sessions/worksheet/worksheet", content='{"version":0,"version":1}', headers={"Content-Type": "application/json"}).status_code == 400
        assert client.put("/api/sessions/worksheet/worksheet", json={"version": "0", "rows": []}).status_code == 422
        assert client.put("/api/sessions/worksheet/worksheet", content=' ' * 65537, headers={"Content-Type": "application/json"}).status_code == 413


def test_reads_and_saves_require_local_authorization(fake_client):
    items = seed(runtime.store)
    with TestClient(runtime.app, base_url="http://127.0.0.1:8765") as client:
        assert client.get("/sessions/worksheet/worksheet").status_code == 403
        assert client.get("/api/sessions/worksheet/worksheet").status_code == 403
        client.get("/api/local-capability", headers={"X-Agora-Bootstrap": "1"})
        assert client.get("/api/sessions/worksheet/worksheet").status_code == 200
        assert client.put("/api/sessions/worksheet/worksheet", json=document(items)).status_code == 403


def test_markup_and_newlines_export_as_literal_text(fake_client):
    items = seed(runtime.store)
    body = document(items)
    body["rows"][0]["label"] = "Price <script>"
    body["rows"][0]["statement"] = "USD 410m\n# forged heading\n<script>alert(1)</script>\n| extra | cells |"
    body["decision"] = "<img src=x onerror=alert(1)>"
    with authorized_client(runtime.app) as client:
        assert client.put("/api/sessions/worksheet/worksheet", json=body).status_code == 200
        exported = client.get("/sessions/worksheet/worksheet.md").text
        assert "    # forged heading" in exported
        assert "    <script>alert(1)</script>" in exported
        html = client.get("/sessions/worksheet/worksheet").text
        assert '<img src=x' not in html
        assert 'src="/static/worksheet.js"' in html


def test_saving_worksheet_invalidates_old_retention_preview(fake_client):
    items = seed(runtime.store)
    with authorized_client(runtime.app) as client:
        old = client.get("/api/sessions/worksheet/retention-preview?action=trash").json()
        assert client.put("/api/sessions/worksheet/worksheet", json=document(items)).status_code == 200
        response = client.post("/api/sessions/worksheet/retention", json={key: old[key] for key in ("action", "preview_token", "confirmation")})
        assert response.status_code == 409
        assert client.get("/api/sessions/worksheet/worksheet").json()["version"] == 1
