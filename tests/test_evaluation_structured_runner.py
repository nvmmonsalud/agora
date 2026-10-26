"""Offline regression tests for the in-memory structured simulation runner."""

import asyncio
import copy
import json

import pytest

from agora.evaluation_structured_runner import run_structured_simulation
from agora.provenance import content_hash


def _response(*, answer="A supported answer", finish_reason="stop", auxiliary_text=None):
    text = json.dumps({
        "answer": answer,
        "claims": [{"text": "A supported answer", "evidence_refs": ["source-1"]}],
        "qualification": "",
        "uncertainty": "",
    }, ensure_ascii=False, separators=(",", ":"))
    return {
        "raw_payload": text.encode("utf-8"),
        "text": text,
        "auxiliary_text": [] if auxiliary_text is None else auxiliary_text,
        "finish_reason": finish_reason,
    }


def _messages():
    return [{"role": "system", "content": "Return the required object."},
            {"role": "user", "content": "What is supported?"}]


def _run(messages=None, complete=None, *, calls=2):
    if complete is None:
        async def complete(_request):
            return _response()
    return asyncio.run(run_structured_simulation(
        _messages() if messages is None else messages, complete, calls=calls
    ))


def test_requests_and_result_have_exact_synthetic_shapes_and_hashes():
    seen = []

    async def complete(request):
        seen.append(request)
        return _response()

    result = _run(complete=complete)
    payload = result["simulation"]
    assert set(result) == {"sha256", "simulation"}
    assert result["sha256"] == content_hash(payload)
    assert set(payload) == {
        "version", "synthetic", "status", "stop_reason", "calls",
        "live_enabled", "quality_evaluated", "m4",
    }
    assert payload["version"] == "agora-structured-simulation-1"
    assert payload["synthetic"] is True
    assert payload["status"] == "completed" and payload["stop_reason"] is None
    assert payload["live_enabled"] is payload["quality_evaluated"] is False
    assert payload["m4"] == "hold"
    assert len(seen) == len(payload["calls"]) == 2
    for index, (request, call) in enumerate(zip(seen, payload["calls"]), 1):
        assert set(request) == {"version", "synthetic", "messages", "response_format", "peers"}
        assert request["version"] == "agora-structured-request-1"
        assert request["synthetic"] is True
        assert set(request["response_format"]) == {"type", "json_schema"}
        assert request["response_format"]["type"] == "json_schema"
        assert request["response_format"]["json_schema"]["name"] == "agora_answer"
        assert request["response_format"]["json_schema"]["strict"] is True
        assert call["sequence"] == index
        assert call["request"] == request
        assert call["request_sha256"] == content_hash(request)
        assert set(call) == {"sequence", "request", "request_sha256", "response", "parsed"}
        assert call["response"] is not None and call["parsed"]["answer"] == "A supported answer"
    assert seen[0]["peers"] == []
    assert seen[1]["peers"] == [payload["calls"][0]["response"]]


@pytest.mark.parametrize("messages,calls,callback", [
    ([], 1, True),
    ([{"role": "tool", "content": "x"}], 1, True),
    ([{"role": "user", "content": "x", "extra": "y"}], 1, True),
    ([{"role": "user", "content": 1}], 1, True),
    (_messages(), True, True),
    (_messages(), 0, True),
    (_messages(), 17, True),
    (_messages(), 1, False),
])
def test_invalid_initial_inputs_refuse_before_callback(messages, calls, callback):
    called = []

    async def complete(_request):
        called.append(True)
        return _response()

    with pytest.raises(ValueError):
        asyncio.run(run_structured_simulation(messages, complete if callback else None, calls=calls))
    assert called == []


def test_message_snapshot_survives_callback_mutation():
    messages = _messages()
    observed = []

    async def complete(request):
        observed.append(copy.deepcopy(request["messages"]))
        request["messages"][0]["content"] = "changed by callback"
        messages[0]["content"] = "changed outside callback"
        return _response()

    result = _run(messages, complete, calls=2)
    assert result["simulation"]["status"] == "completed"
    assert all(call["request"]["messages"][0]["content"] == "Return the required object."
               for call in result["simulation"]["calls"])
    assert observed[1][0]["content"] == "Return the required object."


def test_peer_envelopes_are_complete_and_mutating_callback_cannot_rewrite_prior_capture():
    peer_snapshots = []

    async def complete(request):
        peer_snapshots.append(copy.deepcopy(request["peers"]))
        if request["peers"]:
            request["peers"][0]["response"]["text"] = "corrupted peer"
        return _response(answer=f"answer-{len(peer_snapshots)}")

    result = _run(complete=complete, calls=3)
    records = result["simulation"]["calls"]
    assert peer_snapshots[0] == []
    assert peer_snapshots[1] == [records[0]["response"]]
    assert peer_snapshots[2] == [records[0]["response"], records[1]["response"]]
    assert records[0]["response"]["response"]["text"] != "corrupted peer"


def test_later_callback_mutation_cannot_rewrite_a_prior_captured_response():
    retained = []

    async def complete(_request):
        if retained:
            retained[0]["auxiliary_text"].append("late mutation")
        result = _response(auxiliary_text=["exact auxiliary string"])
        retained.append(result)
        return result

    payload = _run(complete=complete, calls=2)["simulation"]
    first_auxiliary = payload["calls"][0]["response"]["response"]["auxiliary_text"]
    assert first_auxiliary == ["exact auxiliary string"]


def test_format_failure_keeps_capture_and_stops_without_another_call():
    calls = []

    async def complete(_request):
        calls.append(True)
        return _response(finish_reason="length")

    payload = _run(complete=complete, calls=4)["simulation"]
    assert payload["status"] == "stopped" and payload["stop_reason"] == "format_error"
    assert len(calls) == len(payload["calls"]) == 1
    assert payload["calls"][0]["response"] is not None
    assert payload["calls"][0]["parsed"] is None


@pytest.mark.parametrize("returned", [None, {}, {"raw_payload": b"x"},
                                       {"raw_payload": b"x", "text": "x",
                                        "auxiliary_text": [], "finish_reason": "stop",
                                        "extra": "field"},
                                       {"raw_payload": "bytes", "text": "x",
                                        "auxiliary_text": [], "finish_reason": "stop"}])
def test_malformed_capture_stops_sanitely_without_response_or_retry(returned):
    attempts = []

    async def complete(_request):
        attempts.append(True)
        return returned

    payload = _run(complete=complete, calls=3)["simulation"]
    assert payload["status"] == "stopped" and payload["stop_reason"] == "capture_error"
    assert len(attempts) == len(payload["calls"]) == 1
    assert payload["calls"][0]["response"] is None
    assert payload["calls"][0]["parsed"] is None


def test_callback_exception_is_sanitized_and_not_retried():
    attempts = []

    async def complete(_request):
        attempts.append(True)
        raise RuntimeError("private callback detail")

    payload = _run(complete=complete, calls=4)["simulation"]
    assert payload["status"] == "stopped" and payload["stop_reason"] == "callback_error"
    assert len(attempts) == len(payload["calls"]) == 1
    assert "private callback detail" not in json.dumps(payload)


def test_cancellation_propagates():
    async def complete(_request):
        raise asyncio.CancelledError()

    with pytest.raises(asyncio.CancelledError):
        _run(complete=complete, calls=2)
