"""Offline synthetic tests for the standalone structured response prototype."""

import base64
import hashlib
import json

import pytest

from agora.evaluation_structured import (
    capture_response,
    inspect_echoes,
    parse_response,
    response_schema,
)
from agora.provenance import content_hash


def captured(text=None, *, raw=None, auxiliary=None, finish="stop"):
    text = text if text is not None else json.dumps({
        "answer": "Quoted source: ‘calm marker-free text’.", "claims": [],
        "qualification": "", "uncertainty": "",
    }, ensure_ascii=False)
    raw = raw if raw is not None else text.encode("utf-8")
    return capture_response(raw_payload=raw, text=text,
                            auxiliary_text=auxiliary or [], finish_reason=finish)


def test_capture_preserves_wire_bytes_and_distinguishes_payload_and_text_hashes():
    wire = b"\xff\x00 raw  "
    text = " {\"answer\": \"x\"}  "
    envelope = capture_response(raw_payload=wire, text=text,
                                auxiliary_text=[" aux\n"], finish_reason="stop")
    response = envelope["response"]
    assert base64.b64decode(response["raw_payload_base64"]) == wire
    assert response["raw_payload_sha256"] == hashlib.sha256(wire).hexdigest()
    assert response["response_sha256"] == content_hash(text)
    assert response["raw_payload_sha256"] != response["response_sha256"]
    assert response["text"] == text and response["auxiliary_text"] == [" aux\n"]


@pytest.mark.parametrize("text", [
    '{"answer":"x","answer":"y","claims":[],"qualification":"","uncertainty":""}',
    '{"answer":"x","claims":[{"text":"c","text":"d","evidence_refs":[]}],"qualification":"","uncertainty":""}',
    '{"answer":"x","claims":[],"qualification":"","uncertainty":"","extra":1}',
    '{"answer":"x","claims":[],"qualification":"","uncertainty":""} trailing',
    '{"answer":"x","claims":[],"qualification":"","uncertainty":"","n":NaN}',
    '```json\n{"answer":"x","claims":[],"qualification":"","uncertainty":""}\n```',
    '{"answer":" ","claims":[{"text":"c","evidence_refs":[""]}],"qualification":"","uncertainty":""}',
])
def test_strict_format_refusals(text):
    with pytest.raises(ValueError):
        parse_response(captured(text))


def test_finish_reason_and_capture_tampering_refused():
    with pytest.raises(ValueError):
        parse_response(captured(finish="length"))
    envelope = captured()
    envelope["response"]["text"] += " "
    with pytest.raises(ValueError):
        parse_response(envelope)


def test_schema_matches_parser_fields_and_nested_closed_objects():
    schema = response_schema()
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == {"answer", "claims", "qualification", "uncertainty"}
    assert set(schema["properties"]) == set(schema["required"])
    claim = schema["properties"]["claims"]["items"]
    assert claim["additionalProperties"] is False
    assert set(claim["required"]) == {"text", "evidence_refs"}
    schema["properties"].clear()
    assert "answer" in response_schema()["properties"]
    assert parse_response(captured())["answer"] == "Quoted source: ‘calm marker-free text’."


def test_echo_scan_catches_raw_only_auxiliary_escaped_nested_values_and_keys():
    text = json.dumps({"answer": "clean", "claims": [], "qualification": "", "uncertainty": ""})
    raw = '{"metadata":{"nested":"opaque\\u002dmarker", "opaque-marker-key":"v"}}'.encode()
    envelope = captured(text, raw=raw, auxiliary=["also opaque-marker"])
    result = inspect_echoes(envelope, ["opaque-marker", "absent"])
    assert result == {"raw_echoes": ["opaque-marker"], "rendered_echoes": [], "format_valid": True}


def test_echo_scan_searches_marker_bytes_for_non_utf8_payload():
    envelope = captured(raw=b"\xffopaque-marker\x00")
    assert inspect_echoes(envelope, ["opaque-marker"]) == {
        "raw_echoes": ["opaque-marker"], "rendered_echoes": [], "format_valid": True,
    }


def test_invalid_format_still_scans_raw_and_rendered_echo_is_separate():
    bad = captured('{"answer":"opaque-marker","claims":[],"qualification":"","uncertainty":"",}')
    assert inspect_echoes(bad, ["opaque-marker"]) == {
        "raw_echoes": ["opaque-marker"], "rendered_echoes": [], "format_valid": False,
    }
    good = captured(json.dumps({"answer": "opaque-marker", "claims": [],
                                "qualification": "", "uncertainty": ""}))
    assert inspect_echoes(good, ["opaque-marker"]) == {
        "raw_echoes": ["opaque-marker"], "rendered_echoes": ["opaque-marker"], "format_valid": True,
    }


@pytest.mark.parametrize("markers", [["", "x"], ["x", "x"], ("x",)])
def test_invalid_marker_lists_refused(markers):
    with pytest.raises(ValueError):
        inspect_echoes(captured(), markers)


@pytest.mark.parametrize("bad", [
    {"answer": "x", "claims": [], "qualification": "", "uncertainty": "", "extra": 0},
    {"answer": 2, "claims": [], "qualification": "", "uncertainty": ""},
    {"answer": "x", "claims": ["claim"], "qualification": "", "uncertainty": ""},
])
def test_schema_shape_invalid(bad):
    with pytest.raises(ValueError):
        parse_response(captured(json.dumps(bad)))
