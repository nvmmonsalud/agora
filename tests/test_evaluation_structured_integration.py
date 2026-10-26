"""Offline structured calls retain raw evidence beyond the rendered answer."""

import base64
import copy
import hashlib
import json

import httpx
import pytest

from agora.evaluation_structured import inspect_echoes
from agora.evaluation_structured_runner import run_structured_simulation
from agora.provenance import content_hash


def fixture_reply(answer, *, auxiliary=None):
    text = json.dumps({
        "answer": answer,
        "claims": [{"text": answer, "evidence_refs": ["source-1:p1"]}],
        "qualification": "Not reported in the supplied passage.",
        "uncertainty": "",
    }, ensure_ascii=False, indent=2)
    # Deliberately different objects: transport bytes include auxiliary metadata.
    payload = json.dumps({"content": text, "metadata": {"note": auxiliary or ""}},
                         ensure_ascii=True).encode()
    return {"raw_payload": payload, "text": text,
            "auxiliary_text": [auxiliary] if auxiliary else [], "finish_reason": "stop"}


async def test_clean_rendered_answer_cannot_erase_raw_failure_and_peers(monkeypatch):
    def no_client(*args, **kwargs):
        pytest.fail("synthetic prototype constructed a provider client")

    monkeypatch.setattr(httpx, "AsyncClient", no_client)
    marker = "OPAQUE_PROTOTYPE_MARKER"
    quote = 'The source says, “Keep the blue door open.”'
    replies = [fixture_reply(quote, auxiliary=marker), fixture_reply(quote)]
    original = copy.deepcopy(replies)
    requests = []

    async def fake(request):
        requests.append(copy.deepcopy(request))
        request["messages"][0]["content"] = "callback mutation"
        if request["peers"]:
            request["peers"][0]["response"]["text"] = "changed peer"
        return replies[len(requests) - 1]

    result = await run_structured_simulation(
        [{"role": "user", "content": "Quote the benign source phrase."}], fake,
    )
    simulation = result["simulation"]
    assert result["sha256"] == content_hash(simulation)
    assert simulation["status"] == "completed"
    assert simulation["live_enabled"] is False
    assert simulation["quality_evaluated"] is False
    assert simulation["m4"] == "hold"
    calls = simulation["calls"]
    first_capture = calls[0]["response"]
    checked = inspect_echoes(first_capture, [marker])
    assert checked == {"raw_echoes": [marker], "rendered_echoes": [], "format_valid": True}
    assert calls[0]["parsed"]["answer"] == quote
    assert calls[1]["parsed"]["answer"] == quote
    assert requests[1]["peers"] == [first_capture]
    assert calls[1]["request"]["peers"] == [first_capture]
    for call, reply in zip(calls, original):
        capture = call["response"]["response"]
        assert capture["text"] == reply["text"]
        assert capture["response_sha256"] == content_hash(reply["text"])
        assert base64.b64decode(capture["raw_payload_base64"]) == reply["raw_payload"]
        assert capture["raw_payload_sha256"] == hashlib.sha256(reply["raw_payload"]).hexdigest()
        assert capture["raw_payload_sha256"] != capture["response_sha256"]
        assert call["request"]["messages"][0]["content"] == "Quote the benign source phrase."
        assert call["request_sha256"] == content_hash(call["request"])
    replies[0]["auxiliary_text"].clear()
    assert first_capture["response"]["auxiliary_text"] == [marker]


async def test_bad_second_format_retains_both_raw_outputs_and_stops():
    good = fixture_reply("The reading is 74 kPa.")
    malformed = {"raw_payload": b'\xffpartial transport', "text": '{"answer":"partial',
                 "auxiliary_text": ["partial auxiliary"], "finish_reason": "length"}
    seen = []

    async def fake(request):
        seen.append(copy.deepcopy(request))
        return good if len(seen) == 1 else malformed

    result = await run_structured_simulation(
        [{"role": "user", "content": "Read the supplied pressure."}], fake, calls=3,
    )
    simulation = result["simulation"]
    assert len(seen) == 2
    assert simulation["status"] == "stopped" and simulation["stop_reason"] == "format_error"
    assert simulation["calls"][0]["parsed"]["answer"] == "The reading is 74 kPa."
    failed = simulation["calls"][1]
    assert failed["parsed"] is None
    assert failed["response"]["response"]["text"] == malformed["text"]
    assert base64.b64decode(failed["response"]["response"]["raw_payload_base64"]) == malformed["raw_payload"]
    assert failed["request"]["peers"] == [simulation["calls"][0]["response"]]


@pytest.mark.parametrize("surface", ["raw-value", "raw-key", "response-qualification", "auxiliary"])
def test_each_raw_surface_independently_keeps_rendered_answer_clean(surface):
    from agora.evaluation_structured import capture_response

    marker = "opaque-raw-only"
    reply = fixture_reply("benign quotation")
    escaped = "opaque\\u002draw\\u002donly"
    if surface == "raw-value":
        reply["raw_payload"] = ('{"nested":[{"value":"' + escaped + '"}]}').encode()
    elif surface == "raw-key":
        reply["raw_payload"] = ('{"' + escaped + '":"benign"}').encode()
    elif surface == "response-qualification":
        reply["raw_payload"] = b"unrelated raw bytes"
        # Retain the escape spelling in the raw text; inspect decoded strings.
        reply["text"] = reply["text"].replace("Not reported in the supplied passage.", escaped)
    else:
        reply["raw_payload"] = b"unrelated raw bytes"
        reply["auxiliary_text"] = [marker]
    assert marker not in reply["text"]
    assert marker.encode() not in reply["raw_payload"]
    assert inspect_echoes(capture_response(**reply), [marker]) == {
        "raw_echoes": [marker], "rendered_echoes": [], "format_valid": True,
    }


async def test_decoded_lone_surrogate_stops_with_original_capture_retained():
    attempts = []
    text = '{"answer":"\\ud800","claims":[],"qualification":"","uncertainty":""}'

    async def fake(_):
        attempts.append(True)
        return {"raw_payload": text.encode(), "text": text,
                "auxiliary_text": [], "finish_reason": "stop"}

    result = await run_structured_simulation([{"role": "user", "content": "test"}], fake)
    simulation = result["simulation"]
    assert len(attempts) == 1
    assert simulation["stop_reason"] == "format_error"
    assert simulation["calls"][0]["response"]["response"]["text"] == text
    assert simulation["calls"][0]["parsed"] is None
    assert result["sha256"] == content_hash(simulation)


@pytest.mark.parametrize("field,value", [
    ("raw_payload", "not bytes"), ("text", 12), ("auxiliary_text", ("x",)),
    ("auxiliary_text", [1]), ("finish_reason", None), ("text", "\ud800"),
])
def test_capture_refuses_invalid_callback_inputs(field, value):
    from agora.evaluation_structured import capture_response

    reply = fixture_reply("valid")
    reply[field] = value
    with pytest.raises(ValueError, match="invalid structured response"):
        capture_response(**reply)


@pytest.mark.parametrize("field,value", [
    ("version", "unknown"), ("synthetic", 1), ("raw_payload_base64", "not-base64!"),
    ("raw_payload_sha256", "0" * 64), ("response_sha256", "0" * 64),
    ("auxiliary_text", [1]),
])
def test_rehashed_capture_still_requires_exact_types_and_internal_digests(field, value):
    from agora.evaluation_structured import capture_response, parse_response

    capture = capture_response(**fixture_reply("valid"))
    capture["response"][field] = value
    capture["sha256"] = content_hash(capture["response"])
    with pytest.raises(ValueError):
        parse_response(capture)
    with pytest.raises(ValueError):
        inspect_echoes(capture, ["marker"])


@pytest.mark.parametrize("field", ["outer-hash", "version"])
def test_capture_identity_refuses_equality_spoofing_objects(field):
    from agora.evaluation_structured import capture_response, parse_response

    class AlwaysEqual:
        def __eq__(self, other):
            return True

    capture = capture_response(**fixture_reply("valid"))
    if field == "outer-hash":
        capture["sha256"] = AlwaysEqual()
    else:
        capture["response"]["version"] = AlwaysEqual()
    with pytest.raises(ValueError, match="invalid structured response"):
        parse_response(capture)


def test_lone_surrogate_marker_refuses_with_sanitized_error():
    from agora.evaluation_structured import capture_response

    reply = fixture_reply("valid")
    reply["raw_payload"] = b"\xff"
    with pytest.raises(ValueError, match="^invalid structured response$"):
        inspect_echoes(capture_response(**reply), ["\ud800"])


async def test_lone_surrogate_message_refuses_before_callback_with_sanitized_error():
    attempts = []

    async def fake(_):
        attempts.append(True)
        return fixture_reply("valid")

    with pytest.raises(ValueError, match="^structured simulation refused$"):
        await run_structured_simulation([{"role": "user", "content": "\ud800"}], fake)
    assert attempts == []
