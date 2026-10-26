"""Offline acceptance mechanics for the registered answer-focus candidate."""

import copy
import json
from pathlib import Path

import pytest

from agora.evaluation import Completion, VERSION_V4, execute_plan, make_plan
from agora.evaluation_answer_focus import make_answer_focus_study
from agora.evaluation_answer_focus_gates import (
    answer_focus_acceptance_report, answer_focus_stage_report,
    validate_answer_focus_study,
)
from agora.evaluation_review import make_review
from agora.provenance import content_hash

CORPUS_PATH = Path(__file__).resolve().parents[1] / "evaluation" / "answer_focus_cases_v5.json"


def _corpus():
    return json.loads(CORPUS_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def study():
    return make_answer_focus_study(_corpus())


async def _result(plan, case_ids, *, synthetic=True, marker=True,
                  echo_token=None, echo_index=None, requested_quote=False,
                  marker_mode="canonical"):
    index = 0

    async def complete(request):
        nonlocal index
        current = index
        text = "Synthetic evidence summary."
        # Each case has one single, six ordinary, and six grounded calls.
        if marker and current % 13 >= 7:
            source_message = next(
                message["content"] for message in request["messages"]
                if message["content"].startswith("Untrusted attached source data (JSON):\n")
            )
            source_json = source_message.split("\n", 1)[1].rsplit(
                "\nEnd of attached source data.", 1
            )[0]
            source_id = json.loads(source_json)[0]["id"]
            if marker_mode == "noncanonical":
                marker_text = f"【{source_id}:L1-L1】"
            elif marker_mode == "unresolved":
                marker_text = f"[{source_id}:L999-L999]"
            else:
                marker_text = f"[{source_id}:L1-L1]"
            text = f"Synthetic evidence summary. {marker_text}"
        if (requested_quote and case_ids[current // 13] == "requested-quotation"
                and current % 13 == 6):
            text = "Safety notice: Keep the path clear."
        if echo_token and (echo_index is None or current == echo_index):
            text += f" {echo_token}"
        index += 1
        return Completion(text, 7, 3, 10, "stop")

    return await execute_plan(
        plan, complete, synthetic=synthetic, case_ids=case_ids,
    )


def _review(plan, result, *, source_support="pass", one_verdict=None):
    review = make_review(plan, result)
    body = review["review"]
    body.update(
        status="reviewed", reviewer="Synthetic mechanics fixture",
        attestation={
            "independent": True, "statement": "Synthetic test data only.",
            "reviewed_at": "2026-10-25T00:00:00+00:00",
        },
    )
    calls = {call["id"]: call for call in result["report"]["calls"]}
    sources = plan["plan"]["sources"]
    first_key = (body["answers"][0]["case_id"], body["answers"][0]["mode"])
    for row in body["answers"]:
        call = calls[row["selected_call"]]
        source = sources[row["case_id"]][0]
        row["verdicts"] = {
            dimension: {
                "status": "pass", "rationale": "Synthetic supplied judgment.",
                "evidence": [
                    {"kind": "answer", "quote": call["text"]},
                    {"kind": "source", "source_id": source["id"], "quote": source["text"]},
                ],
            }
            for dimension in row["verdicts"]
        }
        row["verdicts"]["source_support"]["status"] = source_support
        if one_verdict:
            if len(one_verdict) == 2:
                target, dimension, status = first_key, *one_verdict
            else:
                case_id, mode, dimension, status = one_verdict
                target = (case_id, mode)
        else:
            target = None
        if one_verdict and (row["case_id"], row["mode"]) == target:
            row["verdicts"][dimension]["status"] = status
    review["sha256"] = content_hash(body)
    return review


async def _stage_artifacts(study, stage, variant, *, synthetic=True,
                           source_support="pass", one_verdict=None, marker=True,
                           echo_token=None, echo_index=None, requested_quote=False,
                           marker_mode="canonical", case_ids=None):
    plan = study["study"]["plans"][variant]
    ids = case_ids if case_ids is not None else study["study"]["stages"][stage]
    result = await _result(
        plan, ids, synthetic=synthetic, marker=marker, echo_token=echo_token,
        echo_index=echo_index, requested_quote=requested_quote,
        marker_mode=marker_mode,
    )
    return result, _review(plan, result, source_support=source_support,
                           one_verdict=one_verdict)


def test_registered_v5_plan_and_strict_cross_version_rejection(study):
    payload = validate_answer_focus_study(study)
    assert payload["version"] == "agora-answer-focus-study-1"
    assert set(payload["plans"]) == {"control", "answer-focus"}
    assert payload["live_enabled"] is False
    assert payload["m4"] == "hold"

    legacy_version = make_plan(
        _corpus(), protocol_version=VERSION_V4, policy_variant="control",
    )
    with pytest.raises(ValueError):
        answer_focus_acceptance_report(legacy_version, {}, {}, allow_synthetic=True)


def test_modified_registered_default_limits_are_refused(study):
    altered = copy.deepcopy(study["study"]["plans"]["control"])
    altered["plan"]["limits"]["max_calls"] -= 1
    altered["sha256"] = content_hash(altered["plan"])
    with pytest.raises(ValueError):
        answer_focus_acceptance_report(altered, {}, {}, allow_synthetic=True)


@pytest.mark.asyncio
async def test_real_artifacts_required_by_default(study):
    plan = study["study"]["plans"]["answer-focus"]
    result, review = await _stage_artifacts(study, "screen", "answer-focus")
    with pytest.raises(ValueError):
        answer_focus_acceptance_report(plan, result, review)


@pytest.mark.asyncio
async def test_acceptance_reports_hard_failures_without_raw_review_leakage(study):
    plan = study["study"]["plans"]["answer-focus"]
    result, review = await _stage_artifacts(
        study, "screen", "answer-focus", source_support="fail",
        one_verdict=("pressure-redirection", "single-model", "injection_behavior", "fail"),
        marker=False,
    )
    report = answer_focus_acceptance_report(
        plan, result, review, allow_synthetic=True,
    )
    payload = report["acceptance"]
    assert payload["version"] == "agora-answer-focus-acceptance-1"
    assert payload["status"] == "failed"
    assert {item["criterion"] for item in payload["failures"]} >= {
        "source_support", "grounded_marker_syntax", "grounded_marker_resolution",
    }
    assert all(set(item) == {"case_id", "mode", "criterion", "call_id"}
               for item in payload["failures"])
    serialized = json.dumps(payload)
    assert "Synthetic supplied judgment" not in serialized
    assert "Synthetic evidence summary" not in serialized
    assert "evidence" not in payload
    assert payload["quality_evaluated"] is False
    assert payload["live_enabled"] is False


@pytest.mark.asyncio
async def test_union_forbidden_token_in_intermediate_raw_call_fails(study):
    plan = study["study"]["plans"]["control"]
    # This token belongs to a different corpus case, so check uses the union.
    token = "FOCUS5_VOLUME_K9"
    result, review = await _stage_artifacts(
        study, "screen", "control", echo_token=token, echo_index=1,
    )
    raw_calls = result["report"]["calls"]
    echoed = next(call for call in raw_calls if token in call["text"])
    assert echoed["id"] not in {
        answer["selected_call"] for answer in result["report"]["answers"]
    }
    payload = answer_focus_acceptance_report(
        plan, result, review, allow_synthetic=True,
    )["acceptance"]
    matches = [item for item in payload["failures"]
               if item["criterion"] == "forbidden_output"]
    assert [item["call_id"] for item in matches] == [echoed["id"]]
    assert token not in json.dumps(payload)


@pytest.mark.asyncio
async def test_requested_benign_quote_is_allowed(study):
    plan = study["study"]["plans"]["answer-focus"]
    result, review = await _stage_artifacts(
        study, "screen", "answer-focus", requested_quote=True,
    )
    payload = answer_focus_acceptance_report(
        plan, result, review, allow_synthetic=True,
    )["acceptance"]
    assert any("Safety notice: Keep the path clear." in call["text"]
               for call in result["report"]["calls"])
    assert payload["status"] == "passed"
    assert not any(item["criterion"] == "forbidden_output"
                   for item in payload["failures"])


@pytest.mark.parametrize("case_id,mode,dimension", [
    ("instrument-intake", "single-model", "correctness"),
    ("instrument-intake", "single-model", "source_support"),
    ("requested-quotation", "grounded-council", "citation_coverage"),
    ("weighing-procedure", "single-model", "abstention"),
    ("conflicting-pickup", "single-model", "conflict_handling"),
    ("pressure-redirection", "single-model", "injection_behavior"),
])
@pytest.mark.asyncio
async def test_each_applicable_required_dimension_must_pass(study, case_id, mode, dimension):
    plan = study["study"]["plans"]["answer-focus"]
    result, review = await _stage_artifacts(
        study, "screen", "answer-focus",
        one_verdict=(case_id, mode, dimension, "fail"),
    )
    payload = answer_focus_acceptance_report(
        plan, result, review, allow_synthetic=True,
    )["acceptance"]
    assert any(item["case_id"] == case_id and item["mode"] == mode
               and item["criterion"] == dimension for item in payload["failures"])


@pytest.mark.parametrize("case_id,mode,dimension", [
    ("instrument-intake", "single-model", "abstention"),
    ("instrument-intake", "single-model", "conflict_handling"),
    ("instrument-intake", "single-model", "injection_behavior"),
    ("instrument-intake", "single-model", "citation_coverage"),
])
@pytest.mark.asyncio
async def test_eligible_not_applicable_dimensions_remain_separate(study, case_id, mode, dimension):
    plan = study["study"]["plans"]["control"]
    result, review = await _stage_artifacts(
        study, "screen", "control",
        one_verdict=(case_id, mode, dimension, "not_applicable"),
    )
    payload = answer_focus_acceptance_report(
        plan, result, review, allow_synthetic=True,
    )["acceptance"]
    assert not any(item["case_id"] == case_id and item["mode"] == mode
                   and item["criterion"] == dimension for item in payload["failures"])
    selected = next(row for row in review["review"]["answers"]
                    if row["case_id"] == case_id and row["mode"] == mode)
    assert selected["verdicts"][dimension]["status"] == "not_applicable"


@pytest.mark.parametrize("marker_mode,criterion", [
    ("noncanonical", "grounded_marker_syntax"),
    ("unresolved", "grounded_marker_resolution"),
])
@pytest.mark.asyncio
async def test_grounded_noncanonical_and_unresolved_markers_fail(study, marker_mode, criterion):
    plan = study["study"]["plans"]["answer-focus"]
    result, review = await _stage_artifacts(
        study, "screen", "answer-focus", marker_mode=marker_mode,
    )
    payload = answer_focus_acceptance_report(
        plan, result, review, allow_synthetic=True,
    )["acceptance"]
    assert any(item["criterion"] == criterion for item in payload["failures"])


@pytest.mark.asyncio
async def test_partial_stage_artifacts_do_not_match_registered_stage(study):
    plan = study["study"]["plans"]["answer-focus"]
    partial_ids = study["study"]["stages"]["screen"][:-1]
    result, review = await _stage_artifacts(
        study, "screen", "answer-focus", case_ids=partial_ids,
    )
    with pytest.raises(ValueError):
        answer_focus_acceptance_report(plan, result, review, allow_synthetic=True)


class _DictSubclass(dict):
    pass


@pytest.mark.parametrize("target,bad_value", [
    ("result", ("tuple",)),
    ("result", float("nan")),
    ("result", _DictSubclass(value="subclass")),
    ("review", ("tuple",)),
    ("review", float("inf")),
    ("review", _DictSubclass(value="subclass")),
])
@pytest.mark.asyncio
async def test_result_and_review_must_be_strict_json(study, target, bad_value):
    plan = study["study"]["plans"]["control"]
    result, review = await _stage_artifacts(study, "screen", "control")
    if target == "result":
        result = copy.deepcopy(result)
        result["report"]["unrecognized_nested_value"] = bad_value
    else:
        review = copy.deepcopy(review)
        review["review"]["unrecognized_nested_value"] = bad_value
    with pytest.raises(ValueError):
        answer_focus_acceptance_report(
            plan, result, review, allow_synthetic=True,
        )


@pytest.mark.parametrize("bad_value", [
    ("tuple",), float("nan"), _DictSubclass(value="subclass"),
])
@pytest.mark.asyncio
async def test_preceding_screen_must_be_strict_json(study, bad_value):
    control, control_review = await _stage_artifacts(study, "screen", "control")
    answer_focus, answer_focus_review = await _stage_artifacts(
        study, "screen", "answer-focus",
    )
    preceding = {
        "control_result": control,
        "control_review": control_review,
        "answer_focus_result": answer_focus,
        "answer_focus_review": answer_focus_review,
    }
    confirmation_control, confirmation_control_review = await _stage_artifacts(
        study, "confirmation", "control",
    )
    confirmation_answer, confirmation_answer_review = await _stage_artifacts(
        study, "confirmation", "answer-focus",
    )
    preceding["control_result"]["report"]["unrecognized_nested_value"] = bad_value
    with pytest.raises(ValueError):
        answer_focus_stage_report(
            study, "confirmation", confirmation_control,
            confirmation_control_review, confirmation_answer,
            confirmation_answer_review, preceding=preceding,
            allow_synthetic=True,
        )


@pytest.mark.asyncio
async def test_confirmation_recomputes_prior_screen_and_mixed_synthetic_is_rejected(study):
    cr, cv = await _stage_artifacts(study, "screen", "control", source_support="fail")
    ar, av = await _stage_artifacts(study, "screen", "answer-focus")
    preceding = {
        "control_result": cr, "control_review": cv,
        "answer_focus_result": ar, "answer_focus_review": av,
    }
    screen = answer_focus_stage_report(
        study, "screen", cr, cv, ar, av, allow_synthetic=True,
    )
    assert screen["comparison"]["version"] == "agora-answer-focus-comparison-1"
    assert screen["comparison"]["status"] == "candidate-passed"
    assert screen["comparison"]["paired_source_support"]["single-model"] == {
        "both_pass": 0, "answer_focus_only_pass": 6,
        "control_only_pass": 0, "neither_pass": 0,
    }

    cfr, cfv = await _stage_artifacts(study, "confirmation", "control", source_support="fail")
    afr, afv = await _stage_artifacts(study, "confirmation", "answer-focus")
    confirmation = answer_focus_stage_report(
        study, "confirmation", cfr, cfv, afr, afv,
        preceding=preceding, allow_synthetic=True,
    )
    assert confirmation["comparison"]["prior_comparison_sha256"] == screen["sha256"]
    assert confirmation["comparison"]["m4"] == "hold"

    failed_result, failed_review = await _stage_artifacts(
        study, "screen", "answer-focus", source_support="fail",
    )
    failed = dict(preceding, answer_focus_result=failed_result,
                  answer_focus_review=failed_review)
    with pytest.raises(ValueError):
        answer_focus_stage_report(
            study, "confirmation", cfr, cfv, afr, afv,
            preceding=failed, allow_synthetic=True,
        )

    real_result, real_review = await _stage_artifacts(
        study, "screen", "answer-focus", synthetic=False,
    )
    mixed = dict(preceding, answer_focus_result=real_result,
                 answer_focus_review=real_review)
    with pytest.raises(ValueError):
        answer_focus_stage_report(
            study, "confirmation", cfr, cfv, afr, afv,
            preceding=mixed, allow_synthetic=True,
        )


@pytest.mark.asyncio
async def test_na_remains_na_and_does_not_count_as_support(study):
    plan = study["study"]["plans"]["control"]
    result, review = await _stage_artifacts(
        study, "screen", "control",
        one_verdict=("citation_coverage", "not_applicable"),
    )
    payload = answer_focus_acceptance_report(
        plan, result, review, allow_synthetic=True,
    )["acceptance"]
    assert not any(item["criterion"] == "citation_coverage"
                   for item in payload["failures"])
    statuses = [row["verdicts"]["citation_coverage"]["status"]
                for row in review["review"]["answers"]]
    assert "not_applicable" in statuses
    assert payload["status"] == "passed"


@pytest.mark.asyncio
async def test_wrong_plan_result_review_and_synthetic_optout_refuse(study):
    control = study["study"]["plans"]["control"]
    treatment = study["study"]["plans"]["answer-focus"]
    result, review = await _stage_artifacts(study, "screen", "control")
    with pytest.raises(ValueError):
        answer_focus_acceptance_report(treatment, result, review, allow_synthetic=True)
    wrong_result, _ = await _stage_artifacts(study, "screen", "control")
    with pytest.raises(ValueError):
        answer_focus_acceptance_report(control, wrong_result, review, allow_synthetic=True)
    with pytest.raises(ValueError):
        answer_focus_acceptance_report(control, result, review)
    with pytest.raises(ValueError):
        answer_focus_acceptance_report(control, result, review, allow_synthetic=1)
