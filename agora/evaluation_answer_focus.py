"""Offline package inspection for the frozen V5 answer-focus study.

This module constructs and validates a preregistered package only. It supplies
no acceptance, stage progression, funding, provider or execution interface.
"""

import json

from agora.evaluation import VERSION_V5, make_plan
from agora.evaluation_answer_focus_profile import (
    PROFILE_ID, PREREGISTRATION_SHA256, validate_registered_corpus,
)
from agora.provenance import content_hash

STUDY_VERSION = "agora-answer-focus-study-1"
VARIANTS = ("control", "answer-focus")

_LIMITS = [
    "Offline package only; acceptance, stage progression, funding and provider adapters are unsupported.",
    "Synthetic verification checks package plumbing only and does not evaluate answer quality.",
    "The source-instruction treatment is one bundle; this design cannot attribute effects to individual wording.",
    "Cases and policy identities are visible; fixed policy order, model drift and separate reviewer contexts limit interpretation.",
    "Prior V3 and V4 grants are consumed and cannot be reused for this study.",
]


def _fail():
    raise ValueError("invalid answer-focus study artifact") from None


def _strict_json(value):
    """Serialize exact built-in JSON types, rejecting Python aliases/subclasses."""
    def valid(item):
        kind = type(item)
        if kind is dict:
            return all(type(key) is str and valid(child)
                       for key, child in item.items())
        if kind is list:
            return all(valid(child) for child in item)
        return kind in (str, int, float, bool, type(None))

    if not valid(value):
        raise TypeError("invalid JSON value")
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False)


def _plan_for(corpus, variant):
    return make_plan(corpus, protocol_version=VERSION_V5,
                     policy_variant=variant)


def _study_payload(corpus):
    registered = validate_registered_corpus(corpus)
    plans = {variant: _plan_for(corpus, variant) for variant in VARIANTS}
    return {
        "version": STUDY_VERSION,
        "profile_id": PROFILE_ID,
        "corpus_sha256": content_hash(corpus),
        "preregistration_sha256": PREREGISTRATION_SHA256,
        "preregistration": registered,
        "plans": plans,
        "plan_sha256": {variant: plans[variant]["sha256"]
                        for variant in VARIANTS},
        "stages": {
            stage: list(case_ids)
            for stage, case_ids in registered["stages"].items()
        },
        "live_enabled": False,
        "ready": False,
        "model_calls": 0,
        "quality_evaluated": False,
        "m4": "hold",
        "limits": list(_LIMITS),
    }


def make_answer_focus_study(corpus):
    """Build the exact frozen offline study package without side effects."""
    try:
        payload = _study_payload(corpus)
        # Ensure the returned envelope itself contains only plain JSON values.
        encoded = _strict_json(payload)
        return {"sha256": content_hash(payload), "study": json.loads(encoded)}
    except Exception:
        _fail()


def validate_answer_focus_study(study_envelope):
    """Reconstruct the canonical package and return its detached payload."""
    try:
        if (type(study_envelope) is not dict
                or set(study_envelope) != {"sha256", "study"}
                or type(study_envelope["study"]) is not dict):
            _fail()
        payload = study_envelope["study"]
        corpus = payload["plans"]["control"]["plan"]["corpus"]
        expected = make_answer_focus_study(corpus)
        encoded = _strict_json(study_envelope)
        if encoded != _strict_json(expected):
            _fail()
        return json.loads(_strict_json(payload))
    except Exception:
        _fail()
