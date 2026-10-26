"""Completed synthetic result reconstruction and refusal regressions."""

import copy

import pytest

from agora.evaluation_structured_result import (
    assemble_study_result, validate_study_result,
)
from tests.structured_study_fixtures import (
    synthetic_calls, synthetic_plan, synthetic_result,
)


@pytest.mark.parametrize("variant,stage", [
    ("text-control", "screen"), ("structured-answer", "screen"),
    ("text-control", "confirmation"), ("structured-answer", "confirmation"),
])
def test_complete_synthetic_result_is_derived_and_reconstructs(variant, stage):
    plan = synthetic_plan(variant, stage)
    result = synthetic_result(plan)
    body = validate_study_result(plan, result, allow_synthetic=True)
    assert body["version"] == "agora-structured-study-result-1"
    assert body["status"] == "completed" and body["synthetic"] is True
    assert body["submitted_calls"] == len(body["calls"]) == 78
    assert len(body["answers"]) == 18
    assert body["requested_output_tokens"] == 221184
    assert body["quality_evaluated"] is body["live_enabled"] is False
    assert body["m4"] == "hold"
    if variant == "structured-answer":
        assert all(call["parsed"]["answer"] == call["rendered_text"] for call in body["calls"])
    else:
        assert all(call["parsed"] is None for call in body["calls"])


@pytest.mark.parametrize("opt_in", [False, 1, "true", None])
def test_result_validation_requires_literal_synthetic_opt_in(opt_in):
    plan = synthetic_plan()
    with pytest.raises(ValueError):
        validate_study_result(plan, synthetic_result(plan), allow_synthetic=opt_in)


@pytest.mark.parametrize("mutation", ["order", "usage", "request", "elapsed", "extra"])
def test_assembler_refuses_tampered_call_artifacts(mutation):
    plan = synthetic_plan()
    calls = synthetic_calls(plan)
    if mutation == "order":
        calls[0], calls[1] = calls[1], calls[0]
    elif mutation == "usage":
        calls[0]["usage"]["total_tokens"] += 1
    elif mutation == "request":
        calls[0]["request"]["model"] = "not-registered"
    elif mutation == "elapsed":
        calls[0]["elapsed_ns"] = True
    else:
        calls[0]["extra"] = "unexpected"
    with pytest.raises(ValueError):
        assemble_study_result(plan, calls)


def test_result_validator_reconstructs_instead_of_trusting_derived_fields():
    plan = synthetic_plan()
    result = synthetic_result(plan)
    for mutate in (
        lambda report: report["calls"][0].update({"rendered_text": "forged"}),
        lambda report: report["answers"][0].update({"selected_call": "forged"}),
        lambda report: report.update({"recorded_tokens": False}),
        lambda report: report.update({"live_enabled": True}),
    ):
        changed = copy.deepcopy(result)
        mutate(changed["report"])
        with pytest.raises(ValueError):
            validate_study_result(plan, changed, allow_synthetic=True)


def test_result_envelope_rejects_custom_equality_hash_alias():
    class AlwaysEqual:
        def __eq__(self, _other):
            return True

    plan = synthetic_plan()
    result = synthetic_result(plan)
    changed = copy.deepcopy(result)
    changed["sha256"] = AlwaysEqual()
    with pytest.raises(ValueError):
        validate_study_result(plan, changed, allow_synthetic=True)


def test_real_declaration_and_stopped_or_incomplete_artifacts_refuse():
    plan = synthetic_plan()
    result = synthetic_result(plan)
    real = copy.deepcopy(result)
    real["report"]["synthetic"] = False
    with pytest.raises(ValueError):
        validate_study_result(plan, real, allow_synthetic=True)
    incomplete = synthetic_calls(plan)[:-1]
    with pytest.raises(ValueError):
        assemble_study_result(plan, incomplete)
