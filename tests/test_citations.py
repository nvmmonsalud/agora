"""Mechanical span checks never certify claim support or factual truth."""

import copy

import pytest

from agora.citations import CITATION_POLICY, citation_report, resolve_span
from agora.sources import prepare_sources


def source_set():
    return prepare_sources(
        [{"name": "Note <script>", "text": "first\r\n東京\r\n\r\nlast\r\n"}]
    )


def report(text, **overrides):
    return citation_report(
        text,
        **{
            "sources": source_set(),
            "source_status": "captured",
            "provenance": {
                "status": "captured",
                "snapshot": {"citation_policy": copy.deepcopy(CITATION_POLICY)},
            },
            "response_status": "completed",
            **overrides,
        },
    )


def test_resolve_exact_inclusive_normalized_unicode_and_blank_lines():
    sources = source_set()
    result = resolve_span(sources, sources[0]["id"], 2, 4)
    assert result["status"] == "resolved" and result["quote"] == "東京\n\nlast"
    assert result["source_sha256"] == sources[0]["sha256"]
    assert resolve_span(sources, sources[0]["id"], 5, 5)["quote"] == ""


@pytest.mark.parametrize(
    "first,last,status",
    [
        (0, 1, "out_of_range"),
        (-1, 1, "out_of_range"),
        (3, 2, "reversed_range"),
        (1, 6, "out_of_range"),
        (True, 2, "out_of_range"),
    ],
)
def test_invalid_line_ranges(first, last, status):
    sources = source_set()
    assert resolve_span(sources, sources[0]["id"], first, last)["status"] == status


def test_markers_resolve_only_known_exact_bounded_source_spans():
    sid = source_set()[0]["id"]
    checked = report(f"Claim [{sid}:L2-L4]")
    assert checked["status"] == "checked" and checked["mechanical_only"]
    assert checked["items"][0]["quote"] == "東京\n\nlast"
    bad = report(
        f"[{sid}:L0-L1] [src_0000000000000000:L1-L1] [{sid}:L2] [{sid}:L999999999999999-L2]"
    )
    assert bad["status"] == "issues" and bad["invalid_count"] == 4


def test_bad_markers_and_overflow_cannot_gain_a_valid_link():
    sid = source_set()[0]["id"]
    for marker in [
        f"[{sid}:L1-L2",
        f"[{sid}:L1-L2\n",
        "[src_<script>:L1-L2]",
        "[src_" + "x" * 1000 + "]",
    ]:
        result = report(marker)
        assert result["status"] == "issues" and result["resolved_count"] == 0
    result = report((f"[{sid}:L1-L1] " * 65))
    assert (
        result["status"] == "issues"
        and result["limit_exceeded"]
        and len(result["items"]) == 64
    )


def test_long_spans_are_rejected_without_truncating_quotes():
    source = prepare_sources([{"name": "long", "text": "x\n" * 22}])[0]
    assert resolve_span([source], source["id"], 1, 21)["status"] == "span_too_large"
    source = prepare_sources([{"name": "long", "text": "界" * 1500}])[0]
    assert resolve_span([source], source["id"], 1, 1)["status"] == "span_too_large"


def test_missing_policy_sources_and_answers_stay_explicit():
    assert report("uncertain")["status"] == "no_citations"
    assert report("", response_status="running")["status"] == "pending"
    assert (
        report("x", source_status="digest_mismatch")["status"] == "source_unavailable"
    )
    assert (
        report("x", provenance={"status": "captured", "snapshot": {}})["status"]
        == "not_requested"
    )
    assert (
        report(
            "x",
            provenance={
                "status": "captured",
                "snapshot": {"citation_policy": {"version": 2}},
            },
        )["status"]
        == "policy_unavailable"
    )


async def test_answer_prompt_policy_and_terminal_reports_match_stored_json(fake_client):
    import json
    from tests.conftest import runtime
    from agora.citations import CITATION_INSTRUCTION

    sources = prepare_sources(
        [
            {
                "name": "Pricing",
                "text": "Cedar costs 12 credits.\nWillow costs 19 credits.",
            }
        ]
    )
    marker = f"[{sources[0]['id']}:L1-L1]"
    fake_client.chat.completions.stream_text = (
        "Source-based statement: Cedar costs 12 credits. " + marker
    )
    chunks = [
        chunk
        async for chunk in runtime.stream_council(
            "Compare",
            False,
            False,
            sources=[{"name": "Pricing", "text": sources[0]["text"]}],
            session_id="citations-run",
        )
    ]
    data = runtime.store.db_get_session("citations-run")
    assert data["provenance"]["snapshot"]["citation_policy"] == CITATION_POLICY
    terminal = {}
    for chunk in chunks:
        for line in chunk.splitlines():
            if line.startswith("data: "):
                event = json.loads(line[6:])
                if event.get("type") in {"done", "member_end"}:
                    terminal[event["member"], event["round"]] = event["citations"]
    assert terminal
    for response in data["responses"]:
        assert (
            response["citations"] == terminal[response["member_id"], response["round"]]
        )
        assert response["citations"]["status"] == "checked"
    for call in data["usage"]["ledger"]:
        present = CITATION_INSTRUCTION in call["request"]["messages"][0]["content"]
        assert present == (call["phase"] in {"round1", "round2"})


def test_passage_page_and_export_preserve_exact_private_span(fake_client):
    from tests.conftest import runtime, authorized_client

    source = prepare_sources(
        [{"name": "Unsafe <img>", "text": "first\n<script>window.pwn=1</script>\n東京"}]
    )[0]
    fake_client.chat.completions.stream_text = f"Claim [{source['id']}:L2-L3]"
    with authorized_client(runtime.app) as client:
        result = client.post(
            "/api/council",
            json={
                "question": "q",
                "skip_round2": True,
                "skip_vote": True,
                "sources": [{"name": source["name"], "text": source["text"]}],
            },
        )
        assert result.status_code == 200
        sid = runtime.store.db_list_sessions()[0]["id"]
        page = client.get(f"/sessions/{sid}/sources/{source['id']}?start=2&end=3")
        assert (
            page.status_code == 200
            and "&lt;script&gt;window.pwn=1&lt;/script&gt;" in page.text
        )
        assert "<script>window.pwn" not in page.text
        assert (
            client.get(
                f"/sessions/{sid}/sources/{source['id']}?start=0&end=1"
            ).status_code
            == 422
        )
        export = client.get(f"/api/sessions/{sid}/export.md").text
        assert "Citation check: checked" in export and "claim support" in export


@pytest.mark.parametrize(
    "marker",
    [
        "[SRC_0123456789ABCDEF:L1-L1]",
        "[src_bad:L1-L1]",
        "[src_0123456789abcdef:L1-L2]oops]",
        "[src_0123456789abcdef:L1–L2]",
    ],
)
def test_malformed_and_unknown_marker_forms_never_resolve(marker):
    assert report(marker)["resolved_count"] == 0


def test_unknown_and_corrupt_policies_are_not_retroactively_certified():
    sid = source_set()[0]["id"]
    text = f"[{sid}:L1-L1]"
    assert (
        report(text, provenance={"status": "unavailable"})["status"] == "not_requested"
    )
    assert (
        report(text, provenance={"status": "invalid"})["status"] == "policy_unavailable"
    )
    assert (
        report(
            text,
            provenance={"status": "captured", "snapshot": {"citation_policy": None}},
        )["status"]
        == "policy_unavailable"
    )
    assert report(text, response_status="partial")["answer_status"] == "partial"
    assert report(text, response_status="cancelled")["answer_status"] == "cancelled"


def test_passages_require_capability_and_hide_trash(fake_client):
    from fastapi.testclient import TestClient
    from tests.conftest import runtime, authorized_client
    from tests.test_retention import payload

    source = prepare_sources([{"name": "Notes", "text": "fact"}])[0]
    with authorized_client(runtime.app) as client:
        client.post(
            "/api/council",
            json={
                "question": "q",
                "skip_round2": True,
                "skip_vote": True,
                "sources": [{"name": "Notes", "text": "fact"}],
            },
        )
        sid = runtime.store.db_list_sessions()[0]["id"]
        url = f"/sessions/{sid}/sources/{source['id']}?start=1&end=1"
        assert client.get(url).status_code == 200
        original = client.get("/api/sessions/" + sid).json()["responses"][0][
            "citations"
        ]
        item = client.get(f"/api/sessions/{sid}/retention-preview?action=trash").json()
        client.post(f"/api/sessions/{sid}/retention", json=payload(item))
        assert client.get(url).status_code == 404
        item = client.get(
            f"/api/sessions/{sid}/retention-preview?action=restore"
        ).json()
        client.post(f"/api/sessions/{sid}/retention", json=payload(item))
        assert client.get(url).status_code == 200
        assert (
            client.get("/api/sessions/" + sid).json()["responses"][0]["citations"]
            == original
        )
        assert (
            client.get(
                f"/sessions/{sid}/sources/src_0000000000000000?start=1&end=1"
            ).status_code
            == 404
        )
    with TestClient(runtime.app, base_url="http://127.0.0.1:8765") as client:
        assert client.get(url).status_code == 403


async def test_partial_output_references_remain_labeled_and_match_saved_text(
    fake_client, monkeypatch
):
    from tests.conftest import runtime, _Chunk

    sources = source_set()
    marker = f"[{sources[0]['id']}:L1-L2]"
    original = fake_client.chat.completions.create

    async def broken():
        yield _Chunk(content="Retained partial " + marker)
        raise RuntimeError("synthetic stream failure")

    async def create(**kwargs):
        return broken() if kwargs.get("stream") else await original(**kwargs)

    monkeypatch.setattr(fake_client.chat.completions, "create", create)
    _ = [
        event
        async for event in runtime.stream_council(
            "q",
            False,
            True,
            True,
            sources=[{"name": sources[0]["name"], "text": sources[0]["text"]}],
            session_id="partial-citations",
        )
    ]
    data = runtime.store.db_get_session("partial-citations")
    assert data["status"] == "partial"
    assert data["responses"]
    for response in data["responses"]:
        assert response["status"] == "partial"
        assert response["citations"]["answer_status"] == "partial"
        assert response["citations"]["items"][0]["quote"] == "first\n東京"


def test_m31_history_is_not_retroactively_validated(fake_client):
    import json
    from contextlib import closing
    from agora.provenance import canonical, content_hash
    from tests.conftest import runtime, authorized_client

    source = source_set()[0]
    fake_client.chat.completions.stream_text = f"[{source['id']}:L1-L1]"
    with authorized_client(runtime.app) as client:
        client.post(
            "/api/council",
            json={
                "question": "q",
                "skip_round2": True,
                "skip_vote": True,
                "sources": [{"name": source["name"], "text": source["text"]}],
            },
        )
        sid = runtime.store.db_list_sessions()[0]["id"]
        snapshot = client.get("/api/sessions/" + sid).json()["provenance"]["snapshot"]
        snapshot.pop("citation_policy")
        with closing(runtime.store.get_conn()) as conn, conn:
            conn.execute(
                "UPDATE sessions SET provenance_json=?,provenance_sha256=? WHERE id=?",
                (canonical(snapshot), content_hash(snapshot), sid),
            )
        after = client.get("/api/sessions/" + sid).json()
        assert all(
            response["citations"]["status"] == "not_requested"
            and response["citations"]["items"] == []
            for response in after["responses"]
        )
        assert (
            'class="source-reference"' not in client.get(f"/sessions/{sid}/record").text
        )


async def test_deadline_terminal_events_reconcile_cancelled_partial_references(
    fake_client, monkeypatch, parse_sse
):
    import asyncio
    from tests.conftest import runtime, _Chunk

    source = source_set()[0]
    marker = f"[{source['id']}:L1-L2]"
    monkeypatch.setattr(runtime, "SESSION_TIMEOUT", 0.4)
    original = fake_client.chat.completions.create

    async def stalled():
        yield _Chunk(content="retained " + marker)
        await asyncio.Event().wait()

    async def create(**kwargs):
        return stalled() if kwargs.get("stream") else await original(**kwargs)

    monkeypatch.setattr(fake_client.chat.completions, "create", create)
    chunks = [
        event
        async for event in runtime.stream_council(
            "q",
            False,
            True,
            True,
            sources=[{"name": source["name"], "text": source["text"]}],
            session_id="deadline-citations",
        )
    ]
    saved = runtime.store.db_get_session("deadline-citations")
    assert saved["status"] == "partial" and saved["error_code"] == "deadline_exceeded"
    terminal = parse_sse(chunks)[-1]
    assert terminal["type"] == "session_end"
    response = saved["responses"][0]
    assert terminal["citation_responses"][0]["citations"] == response["citations"]
    assert terminal["citation_responses"][0]["text"] == response["text"]
    assert terminal["citation_responses"][0]["status"] == "cancelled"
    assert terminal["citation_responses"][0]["citations"]["status"] == "checked"
    assert (
        parse_sse([runtime.terminal_sse("deadline-citations")])[0]["citation_responses"]
        == terminal["citation_responses"]
    )


@pytest.mark.parametrize("policy", [None, {"version": 2}])
def test_unknown_admission_citation_policy_blocks_calls(fake_client, policy):
    from contextlib import closing
    from types import SimpleNamespace
    from tests.conftest import runtime
    from agora.provenance import canonical, content_hash

    runtime.begin_session(
        "bad-citation-policy", "q", sources=[{"name": "Note", "text": "fact"}]
    )
    data = runtime.store.db_get_session("bad-citation-policy")
    snapshot = data["provenance"]["snapshot"]
    snapshot["citation_policy"] = policy
    with closing(runtime.store.get_conn()) as conn, conn:
        conn.execute(
            "UPDATE sessions SET provenance_json=?,provenance_sha256=? WHERE id='bad-citation-policy'",
            (canonical(snapshot), content_hash(snapshot)),
        )
    with pytest.raises(ValueError, match="citation_policy_unavailable"):
        runtime._gateway(SimpleNamespace(session_id="bad-citation-policy"), "round1")
    assert fake_client.chat.completions.calls == []
