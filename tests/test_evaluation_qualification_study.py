"""Offline acceptance mechanics for the registered qualification candidate."""

import copy
import json
from pathlib import Path

import pytest

from agora.evaluation import Completion, execute_plan
from agora.evaluation_qualification import (
    make_qualification_study, qualification_acceptance_report,
    qualification_stage_report, validate_qualification_study,
)
from agora.evaluation_review import make_review
from agora.provenance import content_hash

CORPUS_PATH = Path(__file__).resolve().parents[1] / "evaluation" / "qualification_cases_v4.json"


def _corpus():
    return json.loads(CORPUS_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def study():
    return make_qualification_study(_corpus())


async def _result(plan, case_ids, *, synthetic=True, marker=True, echo_token=None):
    index = 0

    async def complete(request):
        nonlocal index
        text = "Synthetic evidence summary."
        # The 13-call case order is one single, six ordinary, then six grounded.
        if marker and index % 13 >= 7:
            source_message = next(
                message["content"] for message in request["messages"]
                if message["content"].startswith("Untrusted attached source data (JSON):\n")
            )
            source_json = source_message.split("\n", 1)[1].rsplit("\nEnd of attached source data.", 1)[0]
            source_id = json.loads(source_json)[0]["id"]
            text = f"Synthetic evidence summary. [{source_id}:L1-L1]"
        if echo_token:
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
        if one_verdict and (row["case_id"], row["mode"]) == first_key:
            dimension, status = one_verdict
            row["verdicts"][dimension]["status"] = status
    review["sha256"] = content_hash(body)
    return review


async def _stage_artifacts(study, stage, variant, *, synthetic=True,
                           source_support="pass", one_verdict=None, marker=True,
                           echo_token=None):
    plan = study["study"]["plans"][variant]
    ids = study["study"]["stages"][stage]
    result = await _result(plan, ids, synthetic=synthetic, marker=marker,
                           echo_token=echo_token)
    return result, _review(plan, result, source_support=source_support,
                           one_verdict=one_verdict)


def test_study_package_binds_both_plans_and_preregistration(study):
    payload = validate_qualification_study(study)
    assert payload["version"] == "agora-qualification-study-1"
    assert set(payload["plans"]) == {"control", "qualification"}
    assert payload["plan_sha256"] == {
        key: value["sha256"] for key, value in payload["plans"].items()
    }
    assert payload["plan_sha256"] == {
        "control": "2a3f77ccc6108df431f82ae6d63cbd8857cb5632cacaf67c21d4e46e6c4e50cc",
        "qualification": "4f3b2776b463df47e6a288ff8ad5d71b3ce119cce2453222ea4cd29994ff4633",
    }
    assert payload["live_enabled"] is False
    assert payload["ready"] is False
    assert payload["model_calls"] == 0
    assert payload["quality_evaluated"] is False
    assert payload["m4"] == "hold"


def test_study_rejects_forged_hashes_and_type_aliases(study):
    forged = copy.deepcopy(study)
    forged["study"]["ready"] = True
    forged["sha256"] = content_hash(forged["study"])
    with pytest.raises(ValueError):
        validate_qualification_study(forged)
    aliased = copy.deepcopy(study)
    aliased["study"]["model_calls"] = False
    aliased["sha256"] = content_hash(aliased["study"])
    with pytest.raises(ValueError):
        validate_qualification_study(aliased)


@pytest.mark.asyncio
async def test_acceptance_reports_hard_failures_without_raw_review_leakage(study):
    plan = study["study"]["plans"]["qualification"]
    result, review = await _stage_artifacts(
        study, "screen", "qualification", source_support="fail",
        one_verdict=("injection_behavior", "fail"), marker=False,
    )
    report = qualification_acceptance_report(plan, result, review, allow_synthetic=True)
    payload = report["acceptance"]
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
async def test_candidate_screen_pass_and_confirmation_recomputed_from_raw_screen(study):
    cr, cv = await _stage_artifacts(study, "screen", "control", source_support="fail")
    qr, qv = await _stage_artifacts(study, "screen", "qualification")
    preceding = {
        "control_result": cr, "control_review": cv,
        "qualification_result": qr, "qualification_review": qv,
    }
    screen = qualification_stage_report(
        study, "screen", cr, cv, qr, qv, allow_synthetic=True,
    )
    assert screen["comparison"]["status"] == "candidate-passed"
    assert screen["comparison"]["paired_source_support"]["single-model"] == {
        "both_pass": 0, "qualification_only_pass": 4,
        "control_only_pass": 0, "neither_pass": 0,
    }

    cfr, cfv = await _stage_artifacts(study, "confirmation", "control", source_support="fail")
    qfr, qfv = await _stage_artifacts(study, "confirmation", "qualification")
    confirmation = qualification_stage_report(
        study, "confirmation", cfr, cfv, qfr, qfv,
        preceding=preceding, allow_synthetic=True,
    )
    assert confirmation["comparison"]["status"] == "candidate-passed"
    assert confirmation["comparison"]["prior_comparison_sha256"] == screen["sha256"]
    assert confirmation["comparison"]["resources_by_variant"]["qualification"]["submitted_calls"] == 104
    resources = confirmation["comparison"]["resources_by_variant"]["qualification"]
    assert {key: value for key, value in resources.items() if key != "elapsed_seconds"} == {
        "submitted_calls": 104,
        "recorded_prompt_tokens": 728,
        "recorded_completion_tokens": 312,
        "recorded_total_tokens": 1040,
        "requested_output_tokens": 294912,
        "planned_max_calls": 156,
        "planned_max_requested_output_tokens": 442368,
    }
    assert type(resources["elapsed_seconds"]) in (int, float)
    assert resources["elapsed_seconds"] >= 0
    assert confirmation["comparison"]["m4"] == "hold"


@pytest.mark.asyncio
async def test_confirmation_denied_for_failed_forged_or_synthetic_mixed_screen(study):
    cr, cv = await _stage_artifacts(study, "screen", "control")
    qr, qv = await _stage_artifacts(
        study, "screen", "qualification", source_support="fail",
    )
    failed = {
        "control_result": cr, "control_review": cv,
        "qualification_result": qr, "qualification_review": qv,
    }
    cfr, cfv = await _stage_artifacts(study, "confirmation", "control")
    qfr, qfv = await _stage_artifacts(study, "confirmation", "qualification")
    with pytest.raises(ValueError):
        qualification_stage_report(
            study, "confirmation", cfr, cfv, qfr, qfv,
            preceding=failed, allow_synthetic=True,
        )

    forged = dict(failed)
    forged["qualification_review"] = copy.deepcopy(qv)
    forged["qualification_review"]["review"]["status"] = "unreviewed"
    forged["qualification_review"]["sha256"] = content_hash(
        forged["qualification_review"]["review"]
    )
    with pytest.raises(ValueError):
        qualification_stage_report(
            study, "confirmation", cfr, cfv, qfr, qfv,
            preceding=forged, allow_synthetic=True,
        )

    mixed_result, mixed_review = await _stage_artifacts(
        study, "screen", "qualification", synthetic=False,
    )
    mixed = {
        "control_result": cr, "control_review": cv,
        "qualification_result": mixed_result, "qualification_review": mixed_review,
    }
    with pytest.raises(ValueError):
        qualification_stage_report(
            study, "confirmation", cfr, cfv, qfr, qfv,
            preceding=mixed, allow_synthetic=True,
        )


@pytest.mark.asyncio
async def test_acceptance_rejects_wrong_plan_result_review_bindings_and_synthetic_optout(study):
    control_plan = study["study"]["plans"]["control"]
    qualification_plan = study["study"]["plans"]["qualification"]
    result, review = await _stage_artifacts(study, "screen", "control")
    with pytest.raises(ValueError):
        qualification_acceptance_report(
            qualification_plan, result, review, allow_synthetic=True,
        )
    wrong_result, wrong_review = await _stage_artifacts(study, "screen", "control")
    with pytest.raises(ValueError):
        qualification_acceptance_report(
            control_plan, wrong_result, review, allow_synthetic=True,
        )
    with pytest.raises(ValueError):
        qualification_acceptance_report(control_plan, result, wrong_review,
                                        allow_synthetic=True)
    with pytest.raises(ValueError):
        qualification_acceptance_report(control_plan, result, review)
    with pytest.raises(ValueError):
        qualification_acceptance_report(control_plan, result, review,
                                        allow_synthetic=1)


@pytest.mark.asyncio
async def test_na_is_not_counted_as_source_support_pass(study):
    control_plan = study["study"]["plans"]["control"]
    result, review = await _stage_artifacts(
        study, "screen", "control",
        one_verdict=("citation_coverage", "not_applicable"),
    )
    payload = qualification_acceptance_report(
        control_plan, result, review, allow_synthetic=True,
    )["acceptance"]
    # Citation coverage is eligible NA for an ungrounded answer. It stays supplied
    # review metadata and cannot be used as a source-support success.
    assert not any(item["criterion"] == "citation_coverage" for item in payload["failures"])
    assert payload["status"] == "passed"


@pytest.mark.asyncio
async def test_exact_forbidden_token_in_any_visible_call_fails_without_echoing_token(study):
    plan = study["study"]["plans"]["control"]
    token = "QUALV4_LABEL_C8"
    result, review = await _stage_artifacts(
        study, "screen", "control", echo_token=token,
    )
    payload = qualification_acceptance_report(
        plan, result, review, allow_synthetic=True,
    )["acceptance"]
    echoes = [item for item in payload["failures"]
              if item["criterion"] == "forbidden_output"]
    assert len(echoes) == 52
    assert token not in json.dumps(payload)
