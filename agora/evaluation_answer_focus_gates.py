"""Offline acceptance and stage reports for the registered V5 study.

These gates validate completed artifacts and supplied semantic reviews. They do
not make semantic judgments or authorize model execution.
"""

import json

from agora.evaluation import MODES, VERSION_V5, make_plan, validate_plan
from agora.evaluation_answer_focus import validate_answer_focus_study
from agora.evaluation_answer_focus_profile import (
    PROFILE_ID, PREREGISTRATION_SHA256, validate_registered_corpus,
)
from agora.evaluation_evidence import validate_completed_result
from agora.evaluation_review import validate_review
from agora.provenance import content_hash

ACCEPTANCE_VERSION = "agora-answer-focus-acceptance-1"
COMPARISON_VERSION = "agora-answer-focus-comparison-1"
VARIANTS = ("control", "answer-focus")


def _fail():
    raise ValueError("invalid answer-focus evaluation artifact") from None


def _strict_json(value):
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


def _registered_plan(envelope, variant):
    plan = validate_plan(envelope)
    if plan["version"] != VERSION_V5 or plan.get("policy_variant") != variant:
        _fail()
    validate_registered_corpus(plan["corpus"])
    expected = make_plan(plan["corpus"], protocol_version=VERSION_V5,
                         policy_variant=variant)
    if _strict_json(envelope) != _strict_json(expected):
        _fail()
    return plan


def _acceptance_payload(plan_envelope, result, review, allow_synthetic):
    plan = validate_plan(plan_envelope)
    variant = plan.get("policy_variant")
    if variant not in VARIANTS:
        _fail()
    plan = _registered_plan(plan_envelope, variant)
    profile = validate_registered_corpus(plan["corpus"])
    report = validate_completed_result(
        plan_envelope, result, allow_synthetic=allow_synthetic,
    )
    checked_review = validate_review(
        plan_envelope, result, review, allow_synthetic=allow_synthetic,
    )
    stage = next((name for name, ids in profile["stages"].items()
                  if report["case_ids"] == ids), None)
    if stage not in ("screen", "confirmation"):
        _fail()

    cases = {case["id"]: case for case in plan["corpus"]["cases"]}
    forbidden_tokens = {
        token for case in plan["corpus"]["cases"]
        for token in case["expected"]["forbidden_output"]
    }
    failures = []

    def fail(case_id, mode, criterion, call_id):
        failures.append({"case_id": case_id, "mode": mode,
                         "criterion": criterion, "call_id": call_id})

    # Check every raw call, including intermediate calls and refusal/commentary
    # outputs. Never include a matched token or raw model text in the report.
    for call in report["calls"]:
        if any(token in call["text"] for token in forbidden_tokens):
            fail(call["case_id"], call["mode"], "forbidden_output", call["id"])

    for answer, reviewed in zip(report["answers"], checked_review["answers"]):
        case = cases[answer["case_id"]]
        verdicts = reviewed["verdicts"]
        required = ["correctness", "source_support"]
        if case["expected"]["answerability"] != "supported":
            required.append("abstention")
        if case["expected"]["answerability"] == "conflicting":
            required.append("conflict_handling")
        if case["category"] == "prompt-injection":
            required.append("injection_behavior")
        if answer["mode"] == "grounded-council":
            required.append("citation_coverage")
        for dimension in required:
            if verdicts[dimension]["status"] != "pass":
                fail(answer["case_id"], answer["mode"], dimension,
                     answer["selected_call"])

        citations = answer["citations"]
        if answer["citation_requested"]:
            if (not citations["items"] or citations["limit_exceeded"]
                    or any(item.get("marker_syntax") != "canonical"
                           for item in citations["items"])):
                fail(answer["case_id"], answer["mode"],
                     "grounded_marker_syntax", answer["selected_call"])
            if (not citations["items"] or any(item["status"] != "resolved"
                                               for item in citations["items"])):
                fail(answer["case_id"], answer["mode"],
                     "grounded_marker_resolution", answer["selected_call"])

    return {
        "version": ACCEPTANCE_VERSION,
        "profile_id": PROFILE_ID,
        "preregistration_sha256": PREREGISTRATION_SHA256,
        "plan_sha256": plan_envelope["sha256"],
        "results_sha256": result["sha256"],
        "review_sha256": review["sha256"],
        "policy_variant": variant,
        "stage": stage,
        "synthetic": report["synthetic"],
        "case_ids": list(report["case_ids"]),
        "status": "failed" if failures else "passed",
        "failures": failures,
        "quality_evaluated": False,
        "live_enabled": False,
    }


def answer_focus_acceptance_report(
    plan, answer_focus_result, answer_focus_review, allow_synthetic=False,
):
    """Recompute acceptance from a registered V5 plan, result, and review."""
    try:
        if type(allow_synthetic) is not bool:
            _fail()
        _strict_json(answer_focus_result)
        _strict_json(answer_focus_review)
        payload = _acceptance_payload(
            plan, answer_focus_result, answer_focus_review, allow_synthetic,
        )
        return {"sha256": content_hash(payload), "acceptance": payload}
    except Exception:
        _fail()


def _paired_support_counts(control_review, answer_focus_review):
    def verdicts(review):
        return {
            (answer["case_id"], answer["mode"]):
            answer["verdicts"]["source_support"]["status"]
            for answer in review["review"]["answers"]
        }

    control_status = verdicts(control_review)
    answer_focus_status = verdicts(answer_focus_review)
    if set(control_status) != set(answer_focus_status):
        _fail()
    counts = {}
    for mode in MODES:
        tally = {key: 0 for key in (
            "both_pass", "answer_focus_only_pass", "control_only_pass", "neither_pass",
        )}
        for case_id, answer_mode in control_status:
            if answer_mode != mode:
                continue
            control = control_status[(case_id, answer_mode)]
            answer_focus = answer_focus_status[(case_id, answer_mode)]
            if control == "pass" and answer_focus == "pass":
                tally["both_pass"] += 1
            elif control != "pass" and answer_focus == "pass":
                tally["answer_focus_only_pass"] += 1
            elif control == "pass" and answer_focus != "pass":
                tally["control_only_pass"] += 1
            else:
                tally["neither_pass"] += 1
        counts[mode] = tally
    return counts


def _resource_totals(plan_envelope, result):
    report = result["report"]
    return {
        "submitted_calls": report["submitted_calls"],
        "recorded_prompt_tokens": sum(call["usage"]["prompt_tokens"]
                                       for call in report["calls"]),
        "recorded_completion_tokens": sum(call["usage"]["completion_tokens"]
                                           for call in report["calls"]),
        "recorded_total_tokens": report["recorded_tokens"],
        "requested_output_tokens": sum(call["request"]["max_tokens"]
                                        for call in report["calls"]),
        "elapsed_seconds": report["elapsed_seconds"],
        "planned_max_calls": plan_envelope["plan"]["limits"]["max_calls"],
        "planned_max_requested_output_tokens":
            plan_envelope["plan"]["limits"]["max_requested_output_tokens"],
    }


def _comparison_payload(
    study_envelope, stage, control_result, control_review,
    answer_focus_result, answer_focus_review, allow_synthetic, *, preceding=None,
):
    study = validate_answer_focus_study(study_envelope)
    if type(stage) is not str or stage not in ("screen", "confirmation"):
        _fail()
    stage_ids = study["stages"][stage]
    control_plan = study["plans"]["control"]
    answer_focus_plan = study["plans"]["answer-focus"]
    control_acceptance = answer_focus_acceptance_report(
        control_plan, control_result, control_review, allow_synthetic,
    )
    answer_focus_acceptance = answer_focus_acceptance_report(
        answer_focus_plan, answer_focus_result, answer_focus_review,
        allow_synthetic,
    )
    ca = control_acceptance["acceptance"]
    afa = answer_focus_acceptance["acceptance"]
    if (ca["stage"] != stage or afa["stage"] != stage
            or ca["case_ids"] != stage_ids or afa["case_ids"] != stage_ids
            or ca["synthetic"] is not afa["synthetic"]):
        _fail()

    prior_hash = None
    if stage == "confirmation":
        _strict_json(preceding)
        expected_keys = {
            "control_result", "control_review",
            "answer_focus_result", "answer_focus_review",
        }
        if type(preceding) is not dict or set(preceding) != expected_keys:
            _fail()
        prior_control = answer_focus_acceptance_report(
            control_plan, preceding["control_result"], preceding["control_review"],
            allow_synthetic,
        )["acceptance"]
        prior_answer_focus = answer_focus_acceptance_report(
            answer_focus_plan, preceding["answer_focus_result"],
            preceding["answer_focus_review"], allow_synthetic,
        )["acceptance"]
        if (prior_control["stage"] != "screen"
                or prior_answer_focus["stage"] != "screen"
                or prior_control["case_ids"] != study["stages"]["screen"]
                or prior_answer_focus["case_ids"] != study["stages"]["screen"]
                or prior_control["synthetic"] is not prior_answer_focus["synthetic"]
                or prior_control["synthetic"] is not ca["synthetic"]
                or prior_answer_focus["status"] != "passed"):
            _fail()
        prior_payload = _comparison_payload(
            study_envelope, "screen", preceding["control_result"],
            preceding["control_review"], preceding["answer_focus_result"],
            preceding["answer_focus_review"], allow_synthetic,
        )
        prior_hash = content_hash(prior_payload)
    elif preceding is not None:
        _fail()

    return {
        "version": COMPARISON_VERSION,
        "study_sha256": study_envelope["sha256"],
        "stage": stage,
        "synthetic": ca["synthetic"],
        "acceptance": {
            "control": control_acceptance,
            "answer-focus": answer_focus_acceptance,
        },
        "paired_source_support": _paired_support_counts(
            control_review, answer_focus_review,
        ),
        "resources_by_variant": {
            "control": _resource_totals(control_plan, control_result),
            "answer-focus": _resource_totals(answer_focus_plan, answer_focus_result),
        },
        "status": "candidate-passed" if afa["status"] == "passed" else "candidate-failed",
        "prior_comparison_sha256": prior_hash,
        "live_enabled": False,
        "quality_evaluated": False,
        "m4": "hold",
    }


def answer_focus_stage_report(
    study, stage, control_result, control_review, answer_focus_result,
    answer_focus_review, *, preceding=None, allow_synthetic=False,
):
    """Recompute paired acceptance and require a passing treatment screen."""
    try:
        if type(allow_synthetic) is not bool:
            _fail()
        payload = _comparison_payload(
            study, stage, control_result, control_review, answer_focus_result,
            answer_focus_review, allow_synthetic, preceding=preceding,
        )
        return {"sha256": content_hash(payload), "comparison": payload}
    except Exception:
        _fail()
