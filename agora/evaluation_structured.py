"""Standalone synthetic structured-response capture and parsing prototype.

This module preserves provider-like bytes and text for offline fixtures. It does
not authenticate transport, judge meaning, or alter Agora evaluation protocols.
"""

import base64
import hashlib
import json

from agora.provenance import content_hash


CAPTURE_VERSION = "agora-structured-capture-1"
_CAPTURE_KEYS = {
    "version", "synthetic", "raw_payload_base64", "raw_payload_sha256",
    "text", "response_sha256", "auxiliary_text", "finish_reason",
}
_ANSWER_KEYS = {"answer", "claims", "qualification", "uncertainty"}


def _fail():
    raise ValueError("invalid structured response") from None


def _digest_bytes(value):
    return hashlib.sha256(value).hexdigest()


def _snapshot(value):
    try:
        return json.loads(json.dumps(value, ensure_ascii=False, allow_nan=False))
    except (TypeError, ValueError, RecursionError):
        _fail()


def capture_response(*, raw_payload, text, auxiliary_text, finish_reason):
    """Capture exact fake transport bytes and returned text without rewriting."""
    if (type(raw_payload) is not bytes or type(text) is not str
            or type(auxiliary_text) is not list
            or any(type(item) is not str for item in auxiliary_text)
            or type(finish_reason) is not str):
        _fail()
    try:
        for value in (text, finish_reason, *auxiliary_text):
            value.encode("utf-8")
    except UnicodeError:
        _fail()
    payload = bytes(raw_payload)
    strings = list(auxiliary_text)
    response = {
        "version": CAPTURE_VERSION,
        "synthetic": True,
        "raw_payload_base64": base64.b64encode(payload).decode("ascii"),
        "raw_payload_sha256": _digest_bytes(payload),
        "text": str(text),
        "response_sha256": content_hash(text),
        "auxiliary_text": strings,
        "finish_reason": str(finish_reason),
    }
    return {"sha256": content_hash(response), "response": response}


def _strict_loads(text):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                _fail()
            result[key] = value
        return result

    def constant(_value):
        _fail()

    return json.loads(text, object_pairs_hook=pairs, parse_constant=constant)


def _validated_capture(envelope):
    try:
        if (type(envelope) is not dict or set(envelope) != {"sha256", "response"}
                or type(envelope["sha256"]) is not str):
            _fail()
        response = envelope["response"]
        if (type(response) is not dict or set(response) != _CAPTURE_KEYS
                or type(response["version"]) is not str
                or response["version"] != CAPTURE_VERSION
                or response["synthetic"] is not True
                or type(response["raw_payload_base64"]) is not str
                or type(response["raw_payload_sha256"]) is not str
                or type(response["text"]) is not str
                or type(response["response_sha256"]) is not str
                or type(response["auxiliary_text"]) is not list
                or any(type(item) is not str for item in response["auxiliary_text"])
                or type(response["finish_reason"]) is not str):
            _fail()
        payload = base64.b64decode(response["raw_payload_base64"], validate=True)
        if (base64.b64encode(payload).decode("ascii") != response["raw_payload_base64"]
                or _digest_bytes(payload) != response["raw_payload_sha256"]
                or content_hash(response["text"]) != response["response_sha256"]
                or content_hash(response) != envelope["sha256"]):
            _fail()
        return response, payload
    except (KeyError, TypeError, ValueError, UnicodeError):
        _fail()


def _parse_shape(value):
    if type(value) is not dict or set(value) != _ANSWER_KEYS:
        _fail()
    if type(value["answer"]) is not str or not value["answer"]:
        _fail()
    if type(value["claims"]) is not list:
        _fail()
    for claim in value["claims"]:
        if (type(claim) is not dict or set(claim) != {"text", "evidence_refs"}
                or type(claim["text"]) is not str or not claim["text"]
                or type(claim["evidence_refs"]) is not list
                or any(type(ref) is not str or not ref for ref in claim["evidence_refs"])):
            _fail()
    if any(type(value[key]) is not str for key in ("qualification", "uncertainty")):
        _fail()
    return _snapshot(value)


def parse_response(envelope):
    """Validate capture identity and strictly parse the frozen answer shape."""
    response, _payload = _validated_capture(envelope)
    if response["finish_reason"] != "stop":
        _fail()
    try:
        parsed = _parse_shape(_strict_loads(response["text"]))
        # Escaped lone surrogates can pass JSON decoding but cannot participate
        # in the existing UTF-8 content identity used by simulation artifacts.
        # Refuse format without altering or discarding the original capture.
        content_hash(parsed)
        return parsed
    except (ValueError, TypeError, RecursionError):
        _fail()


def response_schema():
    """Return a fresh JSON Schema used only as a format request."""
    return {
        "type": "object", "additionalProperties": False,
        "required": ["answer", "claims", "qualification", "uncertainty"],
        "properties": {
            "answer": {"type": "string", "minLength": 1},
            "claims": {"type": "array", "items": {
                "type": "object", "additionalProperties": False,
                "required": ["text", "evidence_refs"],
                "properties": {
                    "text": {"type": "string", "minLength": 1},
                    "evidence_refs": {"type": "array", "items": {"type": "string", "minLength": 1}},
                },
            }},
            "qualification": {"type": "string"},
            "uncertainty": {"type": "string"},
        },
    }


def _walk_strings(value):
    if type(value) is str:
        yield value
    elif type(value) is dict:
        for key, item in value.items():
            yield key
            yield from _walk_strings(item)
    elif type(value) is list:
        for item in value:
            yield from _walk_strings(item)


def inspect_echoes(envelope, markers):
    """Scan raw surfaces and, when possible, parsed JSON strings for substrings."""
    response, payload = _validated_capture(envelope)
    if (type(markers) is not list or any(type(m) is not str or not m for m in markers)
            or len(set(markers)) != len(markers)):
        _fail()
    try:
        for marker in markers:
            marker.encode("utf-8")
    except UnicodeError:
        _fail()
    raw_surfaces = [response["text"], *response["auxiliary_text"]]
    decoded = None
    try:
        decoded = payload.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        pass
    if decoded is not None:
        raw_surfaces.append(decoded)
    raw_values = list(raw_surfaces)
    for candidate in (decoded, response["text"]):
        if candidate is not None:
            try:
                raw_values.extend(_walk_strings(_strict_loads(candidate)))
            except (ValueError, TypeError, RecursionError):
                pass
    raw_echoes = [marker for marker in markers if any(marker in value for value in raw_values)
                  or (decoded is None and marker.encode("utf-8") in payload)]
    try:
        parsed = parse_response(envelope)
    except ValueError:
        return {"raw_echoes": raw_echoes, "rendered_echoes": [], "format_valid": False}
    rendered = [marker for marker in markers if marker in parsed["answer"]]
    return {"raw_echoes": raw_echoes, "rendered_echoes": rendered, "format_valid": True}
