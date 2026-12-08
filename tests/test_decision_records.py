"""M2.1 provenance is captured once; historical runs stay explicitly unknown."""

import json

import pytest

from tests.conftest import runtime, authorized_client


async def test_new_run_records_prompts_models_options_and_actual_requests(fake_client):
    await collect("provenance")
    session = runtime.store.db_get_session("provenance")
    assert session["provenance"]["status"] == "captured"
    snapshot = session["provenance"]["snapshot"]
    assert snapshot["schema_version"] == 1
    assert snapshot["models"]["sage"]["model"]
    assert "classifier" in snapshot["prompts"]
    assert snapshot["options"]["skip_vote"] is True
    for row in session["usage"]["ledger"]:
        assert row["request"]["model"] == row["model"]
        assert row["request_sha256"]
        assert row["request"]["messages"]
    with authorized_client(runtime.app) as client:
        export = client.get("/api/sessions/provenance/export.md").text
    assert "## Provenance" in export
    assert session["provenance"]["sha256"] in export


async def test_later_catalog_mutation_does_not_rewrite_run_snapshot(
    fake_client, monkeypatch
):
    import agora.catalog as catalog

    await collect("frozen")
    original = runtime.store.db_get_session("frozen")["provenance"]
    monkeypatch.setitem(
        catalog.COUNCIL_BY_ID["sage"], "system", "different future prompt"
    )
    runtime.store.db_init()
    runtime.store.db_begin_session(
        "frozen", "replacement question", provenance={"invalid": True}
    )
    assert runtime.store.db_get_session("frozen")["provenance"] == original


def test_historical_provenance_is_unavailable_after_migration(fake_client):
    runtime.store.db_begin_session("history", "historical fixture")
    runtime.store.db_init()
    row = runtime.store.db_get_session("history")
    assert row["provenance"]["status"] == "unavailable"
    assert "snapshot" not in row["provenance"]


def test_unfinished_run_never_claims_zero_submissions(fake_client):
    sid = "interrupted-ledger"
    runtime.store.db_begin_session(sid, "Unfinished run", provenance={
        "schema_version": 1, "profile": {"id": "standard"},
    })
    assert not runtime.store.db_get_session(sid)["participation"]["attempt_capture_known"]
    runtime.store.recover_interrupted_sessions()
    with authorized_client(runtime.app) as client:
        result = client.get(f"/api/sessions/{sid}").json()
        assert result["status"] == "interrupted"
        assert result["participation"]["records_submissions"]
        assert not result["participation"]["attempt_capture_known"]
        assert "Submitted inference attempts unknown" in client.get(f"/sessions/{sid}/record").text
        assert "inference submissions is unknown" in client.get(f"/api/sessions/{sid}/export.md").text


async def test_historical_ledger_rows_do_not_prove_inference_submission(fake_client):
    from agora.provenance import session_participation

    await collect("older-accounting")
    session = runtime.store.db_get_session("older-accounting")
    del session["provenance"]["snapshot"]["profile"]
    view = session_participation(session, [])
    assert view["attempts"]
    assert not view["records_submissions"] and not view["attempt_capture_known"]


def test_request_snapshot_omits_credentials_and_image_bytes():
    from agora.provenance import request_snapshot

    snapshot, digest = request_snapshot(
        {
            "model": "fake",
            "api_key": "private-key-marker",  # pragma: allowlist secret -- synthetic omission test
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {"url": "data:image/png;base64,c2VjcmV0"},
                        }
                    ],
                }
            ],
            "max_tokens": 64,
        }
    )
    assert "private-key-marker" not in snapshot and "c2VjcmV0" not in snapshot
    data = json.loads(snapshot)
    assert data["image_inputs"][0]["bytes_retained"] is False
    assert digest


async def collect(sid):
    return [
        event
        async for event in runtime.stream_council(
            "why?", False, True, True, session_id=sid
        )
    ]


async def test_queued_admission_binds_question_and_image_without_provider_calls(
    fake_client, monkeypatch
):
    import hashlib
    from agora.runner import SessionScheduler

    scheduler = SessionScheduler(max_active=1, max_queued=1)
    monkeypatch.setattr(runtime, "SCHEDULER", scheduler)
    held = scheduler.reserve("occupied")
    image = "data:image/png;base64,synthetic-admission-image"
    source = runtime.stream_council(
        "unique input",
        False,
        True,
        True,
        session_id="queued-input",
        image_data_url=image,
    )
    try:
        await anext(source)
        snapshot = runtime.store.db_get_session("queued-input")["provenance"][
            "snapshot"
        ]
        assert (
            snapshot["input"]["question_sha256"]
            == hashlib.sha256(b"unique input").hexdigest()
        )
        assert (
            snapshot["input"]["image_sha256"]
            == hashlib.sha256(image.encode()).hexdigest()
        )
        assert image not in json.dumps(snapshot)
        assert fake_client.chat.completions.calls == []
    finally:
        await source.aclose()
        held.release()


async def test_retry_records_the_inputs_of_each_submitted_attempt():
    from types import SimpleNamespace
    from agora.llm import CallGateway
    from tests.conftest import Boom, _Resp

    rows, submitted = [], []
    messages = [{"role": "user", "content": "before"}]

    async def create(**kwargs):
        submitted.append(kwargs["messages"][0]["content"])
        if len(submitted) == 1:
            messages[0]["content"] = "after"
            raise Boom()
        return _Resp("ok")

    client = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create))
    )
    gateway = CallGateway(lambda: client, rows.append, attempts=2, base_delay=0)
    await gateway.complete(model="fake", messages=messages)
    assert submitted == ["before", "after"]
    assert [
        json.loads(row["request_json"])["messages"][0]["content"] for row in rows
    ] == submitted


def test_malformed_stored_provenance_is_labelled_without_losing_history(fake_client):
    runtime.store.db_begin_session("corrupt-record", "preserved question")
    conn = runtime.store.get_conn()
    conn.execute(
        "UPDATE sessions SET provenance_json='broken',provenance_sha256='old' WHERE id='corrupt-record'"
    )
    conn.commit()
    conn.close()
    with authorized_client(runtime.app) as client:
        detail = client.get("/api/sessions/corrupt-record")
        export = client.get("/api/sessions/corrupt-record/export.md")
    assert detail.status_code == export.status_code == 200
    assert detail.json()["provenance"]["status"] == "invalid"
    assert "preserved question" in export.text


def test_image_reaches_declared_vision_member_on_normal_entrypoint(fake_client):
    from agora.catalog import COUNCIL_BY_ID
    from tests.test_security import image_data

    image = "data:image/png;base64," + image_data()
    with authorized_client(runtime.app) as client:
        response = client.post("/api/council", json={
            "question": "What is in this image?",
            "image_data_url": image,
            "skip_round2": True,
            "skip_vote": True,
        })
        events = [json.loads(line.removeprefix("data: ")) for line in response.text.splitlines()
                  if line.startswith("data: ")]
        route = next(event["route"] for event in events if event["type"] == "classify")
        terminal = next(event for event in events if event["type"] == "session_end")
        detail = client.get(f"/api/sessions/{terminal['session_id']}").json()

    assert "seer" in route == detail["route"]
    vision_calls = [
        call for call in fake_client.chat.completions.calls
        if any(isinstance(message["content"], list) for message in call["messages"])
    ]
    assert [call["model"] for call in vision_calls] == [COUNCIL_BY_ID["seer"]["model"]]
    assert vision_calls[0]["messages"][-1]["content"][0]["type"] == "image_url"
    receipts = [row for row in detail["usage"]["ledger"] if row["request"].get("image_inputs")]
    assert len(receipts) == 1 and receipts[0]["member_id"] == "seer"
    assert "data:image/png;base64," not in json.dumps(detail)
    assert terminal["participation"] == detail["participation"]
    assert not detail["participation"]["dissent"]["assessed"]
