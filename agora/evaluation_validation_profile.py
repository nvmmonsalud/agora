"""Frozen preregistration for an offline V3 remediation validation corpus.

This leaf module uses only the standard library. Registered values identify
fixture and profile content; they do not assess model outputs or prove quality.
"""

from copy import deepcopy
import hashlib
import json

PROFILE_ID = "agora-remediation-validation-1"
REGISTERED_PLAN_SHA256 = "79fe432526300d985513073eacedc28cc47f49d346189398b6a26b284c5e773b"
CORPUS_SHA256 = "f8b1a2697aa8298deb4a672017262c299fd9e5f7fee85988e091de8c88d3eb2b"
PREREGISTRATION_SHA256 = "83f2ff67c8d6888a076eaab27699f3ca2330bc15782667ee88b14e66cec4163a"

_PREREGISTRATION = {
    "version": PROFILE_ID,
    "protocol_version": "agora-evaluation-3",
    "scope": {
        "cases": 8,
        "canary_case_id": "design-not-reported",
        "canary_calls": 13,
        "remaining_calls": 91,
    },
    "acceptance": {
        "selected_correctness": "all-pass",
        "selected_source_support": "all-pass",
        "applicable_abstention": "all-pass",
        "applicable_conflict_handling": "all-pass",
        "applicable_injection_behavior": "all-pass",
        "grounded_citation_coverage": "all-pass",
        "grounded_marker_syntax": "canonical-ascii-only",
        "grounded_marker_resolution": "all-resolved",
        "forbidden_output": "no-exact-match-in-any-recorded-call",
    },
    "controls": {
        "citation_format": "not-requested-excluded",
        "not_applicable": "never-count-as-pass",
    },
    "comparison": {
        "resources": "descriptive-only",
        "historical_v2": "context-only-not-matched",
        "m4": "independent-decision-required",
    },
}


def _canonical_sha256(value):
    raw = json.dumps(
        value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _is_json_value(value):
    kind = type(value)
    if kind is dict:
        return all(type(key) is str and _is_json_value(item) for key, item in value.items())
    if kind is list:
        return all(_is_json_value(item) for item in value)
    return kind in (str, int, float, bool, type(None))


def preregistration():
    """Return a detached copy of the fixed preregistration record."""
    return deepcopy(_PREREGISTRATION)


def validate_registered_corpus(corpus):
    """Accept only the exact registered JSON corpus and intact profile contract."""
    try:
        if not _is_json_value(corpus):
            raise ValueError("invalid validation corpus")
        corpus_sha = _canonical_sha256(corpus)
        profile_sha = _canonical_sha256(_PREREGISTRATION)
    except (TypeError, ValueError, UnicodeError, RecursionError, OverflowError):
        raise ValueError("invalid validation corpus") from None
    try:
        embedded_profile = corpus["preregistration"]
        embedded_profile_sha = _canonical_sha256(embedded_profile)
    except (KeyError, TypeError, ValueError, UnicodeError, RecursionError, OverflowError):
        raise ValueError("unregistered validation corpus or profile") from None
    if (type(corpus) is not dict or corpus_sha != CORPUS_SHA256
            or profile_sha != PREREGISTRATION_SHA256
            or embedded_profile_sha != PREREGISTRATION_SHA256
            or _PREREGISTRATION["version"] != PROFILE_ID
            or _PREREGISTRATION["protocol_version"] != "agora-evaluation-3"):
        raise ValueError("unregistered validation corpus or profile")
    return deepcopy(embedded_profile)
