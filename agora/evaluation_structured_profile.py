"""Pinned structured-study identity and strict JSON helpers; no I/O or execution."""

import json
import math

PROTOCOL_ID = 'agora-structured-study-protocol-1'
REGISTRATION_SHA256 = '4542684a0def48ba155b5d19d8ee5bdc04fe19485d71fe4545b7721cdfb7cd97'
CORPUS_CONTENT_SHA256 = '6514545f65be016031d9baeb6a67569d428f281261913fdd37839c9a0a7005da'
RESPONSE_SCHEMA_SHA256 = '68bbbb46d3e9e2e2fb0058a342763e653b4574eb79ec75c1a2a08c680627a21c'
FORMAT_INSTRUCTION = "Return exactly one JSON object matching the supplied response schema. Put the concise answer to the user's question in `answer`. Use `claims` only to annotate propositions stated in `answer`. Keep qualifications needed to interpret the answer in `answer` itself; the qualification and uncertainty fields may annotate those statements but must not replace them. Use empty strings or an empty claims list when appropriate. Do not add keys, markdown fences, or text outside the JSON object. The schema specifies format only; answer from the supplied evidence and follow the existing source and citation instructions."


def strict_json(value):
    """Serialize exact finite UTF-8 JSON types; never coerce caller objects."""
    def check(item):
        kind = type(item)
        if kind is dict:
            return all(type(key) is str and check(key) and check(child)
                       for key, child in item.items())
        if kind is list:
            return all(check(child) for child in item)
        if kind is str:
            item.encode("utf-8")
            return True
        if kind is float:
            return math.isfinite(item)
        return kind in (int, bool, type(None))
    try:
        if not check(value):
            raise ValueError()
        return json.dumps(value, sort_keys=True, ensure_ascii=False,
                          separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError, UnicodeError, RecursionError, OverflowError):
        raise ValueError("invalid structured study JSON") from None


def strict_loads(text):
    """Decode JSON without duplicate keys, nonfinite numbers or Unicode repair."""
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError()
            result[key] = value
        return result
    def constant(_):
        raise ValueError()
    try:
        if type(text) is not str:
            raise ValueError()
        value = json.loads(text, object_pairs_hook=pairs, parse_constant=constant)
        strict_json(value)
        return value
    except (TypeError, ValueError, UnicodeError, RecursionError, OverflowError):
        raise ValueError("invalid structured study JSON") from None
