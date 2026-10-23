"""Evidence is readable stored output with explicit trust and uncertainty labels."""

from contextlib import closing

import pytest

from tests.conftest import authorized_client, runtime
from tests.test_retention import seed


def test_record_view_quotes_exact_text_without_executing_markup(fake_client):
    sid = seed()
    with authorized_client(runtime.app) as client:
        response = client.get(f"/sessions/{sid}/record")
        assert response.status_code == 200
        body = response.text
        assert "&lt;img src=x onerror=alert(1)&gt;" in body
        assert "<img src=x" not in body and "<script>alert(1)" not in body
        assert "Quoted member responses" in body and "Round 1" in body
        assert "not independently checked evidence" in body
        assert "Unavailable — no recorded fault line" in body
        assert "No per-call provenance recorded" in body
        assert 'id="response-' in body
        assert "Snapshot state: unavailable" in body
        assert "/record" in client.get("/sessions").text
    assert fake_client.chat.completions.calls == []


def test_phase_provenance_reports_corrupt_request_without_breaking_record(fake_client):
    sid = seed()
    with closing(runtime.store.get_conn()) as conn, conn:
        conn.execute(
            "INSERT INTO usage(session_id,model,day,created_at,phase,attempt,outcome,request_json,request_sha256) VALUES (?,'fake','2000-01-01',0,'round1',1,'failed','{broken','bad')",
            (sid,),
        )
    with authorized_client(runtime.app) as client:
        data = client.get(f"/api/sessions/{sid}").json()
        assert data["usage"]["ledger"][0]["request_status"] == "invalid"
        page = client.get(f"/sessions/{sid}/record")
        assert (
            page.status_code == 200 and "round1" in page.text and "invalid" in page.text
        )
        assert "unknown calls: 0" in page.text


def test_record_views_require_local_read_capability(fake_client):
    from fastapi.testclient import TestClient

    sid = seed()
    with TestClient(runtime.app, base_url="http://127.0.0.1:8765") as client:
        assert client.get(f"/sessions/{sid}/record").status_code == 403


@pytest.mark.parametrize(
    "constant", ["NaN", "Infinity", "-Infinity", "1e9999", "-1e9999"]
)
def test_nonfinite_stored_request_is_invalid_without_breaking_api(
    fake_client, constant
):
    sid = seed()
    with closing(runtime.store.get_conn()) as conn, conn:
        conn.execute(
            "INSERT INTO usage(session_id,model,day,created_at,request_json,request_sha256) VALUES (?,'fake','2000-01-01',0,?,'bad')",
            (sid, '{"value":' + constant + "}"),
        )
    with authorized_client(runtime.app) as client:
        response = client.get(f"/api/sessions/{sid}")
        assert response.status_code == 200
        assert response.json()["usage"]["ledger"][0]["request_status"] == "invalid"
        assert client.get(f"/sessions/{sid}/record").status_code == 200
