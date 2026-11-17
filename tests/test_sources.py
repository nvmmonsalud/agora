"""Source identity, limits and no-admission regressions for local text inputs."""

import hashlib
import json

import pytest

from agora.sources import MAX_SOURCE_BYTES, SourceInput, prepare_sources, read_sources
from tests.conftest import authorized_client, runtime


def test_normalized_source_identity_retains_whitespace_and_full_hash():
    one = prepare_sources(
        [
            {
                "name": " First ",
                "text": "\ufeff  café\r\nline 2\r",
                "filename": "notes.TXT",
            }
        ]
    )[0]
    two = prepare_sources([{"name": "Other", "text": "  café\nline 2\n"}])[0]
    assert one["text"] == "  café\nline 2\n"
    assert one["id"] == two["id"]
    assert one["sha256"] == hashlib.sha256(one["text"].encode()).hexdigest()
    assert one["name"] == "First" and one["lines"] == 3
    assert read_sources(json.dumps([one]))["status"] == "captured"
    one["text"] += "changed"
    assert read_sources(json.dumps([one]))["status"] == "digest_mismatch"


@pytest.mark.parametrize(
    "source",
    [
        {"name": "x", "text": "\x00binary"},
        {"name": "x", "text": "   "},
        {"name": "x", "text": "é" * (MAX_SOURCE_BYTES // 2 + 1)},
        {"name": "x", "text": "ok", "filename": "../notes.txt"},
        {"name": "x", "text": "ok", "filename": "notes.pdf"},
        {"name": "x", "text": "ok", "filename": "https://host/notes.md"},
        {"name": "x", "text": "ok", "url": "https://host"},
    ],
)
def test_reject_invalid_sources(source):
    with pytest.raises(ValueError):
        prepare_sources([source])


def test_aggregate_and_rendered_context_limits_reject_instead_of_truncating():
    with pytest.raises(ValueError, match="four"):
        prepare_sources([{"name": "x", "text": str(i)} for i in range(5)])
    with pytest.raises(ValueError, match="duplicate"):
        prepare_sources(
            [{"name": "one", "text": "same"}, {"name": "two", "text": "same"}]
        )
    with pytest.raises(ValueError, match="32 KiB"):
        prepare_sources(
            [
                {"name": "x", "text": str(i) + "a" * (MAX_SOURCE_BYTES - 1)}
                for i in range(3)
            ]
        )
    with pytest.raises(ValueError, match="48 KiB"):
        prepare_sources(
            [
                {"name": "x", "text": str(i) + "\n" * (MAX_SOURCE_BYTES - 1)}
                for i in range(2)
            ]
        )


@pytest.mark.parametrize("raw", ["broken", "{}", "[1]", '[{"text":"x"}]'])
def test_malformed_source_records_do_not_break_history(raw):
    assert read_sources(raw) == {"status": "invalid", "items": []}
    assert read_sources(None)["status"] == "unavailable"


@pytest.mark.parametrize(
    "route", ["/api/council", "/api/council/from-template", "/api/council/async"]
)
def test_invalid_sources_are_rejected_before_admission(fake_client, route):
    with authorized_client(runtime.app) as client:
        response = client.post(
            route,
            json={
                "question": "q",
                "template_id": "research",
                "sources": [{"name": "bad", "text": "ok", "filename": "binary.pdf"}],
            },
        )
        assert response.status_code == 422
        assert runtime.store.db_search_sessions()["total"] == 0
    assert fake_client.chat.completions.calls == []


def test_valid_sources_are_admitted_and_not_merged_into_question(fake_client):
    with authorized_client(runtime.app) as client:
        response = client.post(
            "/api/council/from-template",
            json={
                "question": "Compare options",
                "template_id": "research",
                "skip_round2": True,
                "skip_vote": True,
                "sources": [
                    {"name": "notes", "text": "SOURCE_FACT_UNIQUE: option A costs 12."}
                ],
            },
        )
        assert response.status_code == 200
        sid = runtime.store.db_list_sessions()[0]["id"]
        data = client.get("/api/sessions/" + sid).json()
        assert data["question"] == "Compare options"
        assert data["sources"][0]["text"].startswith("SOURCE_FACT_UNIQUE")
        assert data["source_status"] == "captured"


async def test_every_phase_and_retry_records_sources_exactly_once(
    fake_client, monkeypatch
):
    from agora.sources import SOURCE_INSTRUCTION

    fake_client.chat.completions.fail_times = 1
    monkeypatch.setattr(runtime, "RETRY_BASE_DELAY", 0)
    sources = [{"name": "Brief", "text": "ATTACHED_FACT: choose Cedar."}]
    _ = [
        event
        async for event in runtime.stream_council(
            "Compare", False, False, sources=sources, session_id="source-phases"
        )
    ]
    session = runtime.store.db_get_session("source-phases")
    assert (
        session["provenance"]["snapshot"]["sources"][0]["sha256"]
        == session["sources"][0]["sha256"]
    )
    ledger = session["usage"]["ledger"]
    assert any(call["attempt"] == 2 for call in ledger)
    assert {call["phase"] for call in ledger} >= {
        "classifier",
        "round1",
        "round2",
        "vote",
        "judge",
    }
    for call in ledger:
        messages = call["request"]["messages"]
        assert (
            sum("ATTACHED_FACT" in str(message["content"]) for message in messages) == 1
        )
        assert (
            messages[0]["role"] == "system"
            and SOURCE_INSTRUCTION in messages[0]["content"]
        )
        assert messages[-1]["role"] == "user"
    assert len(ledger) == len(fake_client.chat.completions.calls)
    assert all(
        call["request"]["messages"] == submitted["messages"]
        for call, submitted in zip(ledger, fake_client.chat.completions.calls)
    )


async def test_queued_source_snapshot_survives_caller_mutation(
    fake_client, monkeypatch
):
    from agora.runner import SessionScheduler

    scheduler = SessionScheduler(max_active=1, max_queued=1)
    held = scheduler.reserve("held")
    monkeypatch.setattr(runtime, "SCHEDULER", scheduler)
    inputs = [{"name": "Original", "text": "ORIGINAL_SOURCE_TEXT"}]
    stream = runtime.stream_council(
        "q", False, True, True, session_id="source-queue", sources=inputs
    )
    try:
        first = await anext(stream)
        assert '"type": "queued"' in first
        inputs[0]["text"] = "MUTATED_SOURCE_TEXT"
        held.release()
        _ = [event async for event in stream]
        data = runtime.store.db_get_session("source-queue")
        assert data["sources"][0]["text"] == "ORIGINAL_SOURCE_TEXT"
        for call in data["usage"]["ledger"]:
            assert "ORIGINAL_SOURCE_TEXT" in json.dumps(call["request"])
            assert "MUTATED_SOURCE_TEXT" not in json.dumps(call["request"])
    finally:
        await stream.aclose()
        held.release()


def test_sources_survive_history_export_record_and_trash_restore(fake_client):
    from tests.test_retention import payload

    with authorized_client(runtime.app) as client:
        client.post(
            "/api/council",
            json={
                "question": "q",
                "skip_round2": True,
                "skip_vote": True,
                "sources": [
                    {
                        "name": "<script>label</script>",
                        "text": "PRIVATE_SOURCE_MARKER\n```\n<img src=x onerror=alert(1)>",
                    }
                ],
            },
        )
        sid = runtime.store.db_list_sessions()[0]["id"]
        before = client.get("/api/sessions/" + sid).json()["sources"]
        export = client.get(f"/api/sessions/{sid}/export.md").text
        page = client.get(f"/sessions/{sid}/record").text
        assert before[0]["sha256"] in export and "    PRIVATE_SOURCE_MARKER" in export
        assert "&lt;script&gt;label&lt;/script&gt;" in page and "<img src=x" not in page
        assert client.get("/api/sessions", params={"q": "q"}).json()["total"] == 1
        item = client.get(f"/api/sessions/{sid}/retention-preview?action=trash").json()
        assert (
            client.post(
                f"/api/sessions/{sid}/retention", json=payload(item)
            ).status_code
            == 200
        )
        assert client.get(f"/api/sessions/{sid}").status_code == 404
        item = client.get(
            f"/api/sessions/{sid}/retention-preview?action=restore"
        ).json()
        assert (
            client.post(
                f"/api/sessions/{sid}/retention", json=payload(item)
            ).status_code
            == 200
        )
        assert client.get(f"/api/sessions/{sid}").json()["sources"] == before


async def test_export_writes_markdown_text_not_html_entities(fake_client):
    question = "Q&A <script>x</script> *stars* | pipe\n# injected"
    _ = [
        event
        async for event in runtime.stream_council(
            question,
            False,
            True,
            True,
            session_id="export-markdown",
            sources=[{"name": "<script>label</script>", "text": "PLAIN_SOURCE"}],
        )
    ]
    with authorized_client(runtime.app) as client:
        session = client.get("/api/sessions/export-markdown").json()
        assert session["ballot_version"] == 1
        assert (
            client.post(
                "/api/sessions/export-markdown/vote",
                json={
                    "voted_for_id": session["eligible_candidate_ids"][0],
                    "reason": "Clearest & fastest\nnot a heading",
                },
            ).status_code
            == 200
        )
        markdown = client.get("/api/sessions/export-markdown/export.md").text

    assert "&amp;" not in markdown and "&lt;" not in markdown
    assert "Q&A" in markdown
    heading = markdown.splitlines()[0]
    assert r"\<script\>x\</script\>" in heading and "<script>" not in heading
    source_heading = next(
        line for line in markdown.splitlines() if line.startswith("### ") and "label" in line
    )
    assert source_heading == r"### \<script\>label\</script\>"
    assert "\n# injected" not in markdown
    assert not [line for line in markdown.splitlines() if line.startswith("# injected")]
    assert r"\# injected" in heading
    vote_line = next(line for line in markdown.splitlines() if "Clearest" in line)
    assert vote_line == f"- **{session['eligible_candidate_ids'][0]}**: Clearest & fastest not a heading"
    assert vote_line.count("&") == 1
    assert markdown.startswith("# Agora Session: Q&A ")
    assert markdown.count("# Agora Session:") == 1
    assert "### The Sage (sage)" in markdown
    assert "ok done" in markdown


@pytest.mark.parametrize(
    "route", ["/api/council", "/api/council/from-template", "/api/council/async"]
)
@pytest.mark.parametrize(
    "invalid", ["count", "bytes", "combined", "context", "duplicate", "controls"]
)
def test_all_source_bounds_reject_before_side_effects(fake_client, route, invalid):
    sources = [{"name": "notes", "text": "small"}]
    if invalid == "count":
        sources *= 5
    elif invalid == "bytes":
        sources[0]["text"] = "界" * 6000
    elif invalid == "combined":
        sources = [{"name": "n", "text": str(i) + "x" * 16383} for i in range(3)]
    elif invalid == "context":
        sources = [{"name": "n", "text": str(i) + "\n" * 16383} for i in range(2)]
    elif invalid == "duplicate":
        sources *= 2
    else:
        sources[0]["text"] = "binary\x00"
    with authorized_client(runtime.app) as client:
        result = client.post(
            route, json={"question": "q", "template_id": "research", "sources": sources}
        )
        assert result.status_code == 422
        assert runtime.store.db_list_sessions() == []
    assert fake_client.chat.completions.calls == []


def test_normalization_applies_before_byte_limit():
    text = "\ufeff" + "x\r\n" * (MAX_SOURCE_BYTES // 2)
    source = prepare_sources([{"name": "notes", "text": text}])[0]
    assert source["bytes"] == MAX_SOURCE_BYTES


async def test_corrupt_stored_source_blocks_provider_calls(fake_client):
    from contextlib import closing

    runtime.begin_session(
        "bad-source", "q", status="queued", sources=[{"name": "n", "text": "original"}]
    )
    with closing(runtime.store.get_conn()) as conn, conn:
        conn.execute(
            "UPDATE sessions SET sources_json=replace(sources_json,'original','changed') WHERE id='bad-source'"
        )
    _ = [
        event
        async for event in runtime.stream_council(
            "q", False, True, True, session_id="bad-source"
        )
    ]
    assert fake_client.chat.completions.calls == []
    assert (
        runtime.store.db_get_session("bad-source")["source_status"] == "digest_mismatch"
    )


def test_repeated_bom_normalization_is_idempotent():
    records = prepare_sources([{"name": "notes", "text": "\ufeff\ufefffact\r\nline"}])
    assert records[0]["text"] == "fact\nline"
    assert read_sources(json.dumps(records)) == {"status": "captured", "items": records}


@pytest.mark.parametrize("field", ["name", "text", "filename"])
@pytest.mark.parametrize("control", ["\x7f", "\u0085", "\u009f"])
def test_unicode_controls_are_rejected(field, control):
    source = {"name": "notes", "text": "fact", "filename": "notes.txt"}
    source[field] = control + source[field]
    with pytest.raises(ValueError):
        prepare_sources([source])


@pytest.mark.parametrize("replacement", ["[]", None])
def test_erased_source_bundle_cannot_bypass_admission_provenance(
    fake_client, replacement
):
    from contextlib import closing
    from types import SimpleNamespace

    runtime.begin_session("erased", "q", sources=[{"name": "n", "text": "fact"}])
    with closing(runtime.store.get_conn()) as conn, conn:
        conn.execute(
            "UPDATE sessions SET sources_json=? WHERE id='erased'", (replacement,)
        )
    with pytest.raises(ValueError, match="source_record_invalid"):
        runtime._gateway(SimpleNamespace(session_id="erased"))
    with authorized_client(runtime.app) as client:
        data = client.get("/api/sessions/erased").json()
        assert data["source_status"] == "provenance_mismatch" and data["sources"] == []
        assert "provenance_mismatch" in client.get("/sessions/erased/record").text
    assert fake_client.chat.completions.calls == []
