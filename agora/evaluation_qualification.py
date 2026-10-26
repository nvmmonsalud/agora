"""Offline inspection and hard-acceptance reports for the V4 qualification study.

These APIs validate caller-supplied artifacts and aggregate supplied semantic
judgments. They do not execute models, infer semantic quality, or enable a live
study.
"""

import json

from agora.evaluation import MODES, VERSION_V4, make_plan, validate_plan
from agora.evaluation_evidence import validate_completed_result
from agora.evaluation_review import validate_review
from agora.evaluation_qualification_profile import (
    PROFILE_ID, PREREGISTRATION_SHA256, preregistration,
    validate_registered_corpus,
)
from agora.provenance import content_hash

STUDY_VERSION = "agora-qualification-study-1"
ACCEPTANCE_VERSION = "agora-qualification-acceptance-1"
COMPARISON_VERSION = "agora-qualification-comparison-1"


def _fail():
    raise ValueError("invalid qualification study artifact") from None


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


def _plan_for(corpus, variant):
    return make_plan(corpus, protocol_version=VERSION_V4, policy_variant=variant)


def _registered_plan(envelope, variant):
    plan = validate_plan(envelope)
    if plan["version"] != VERSION_V4 or plan.get("policy_variant") != variant:
        _fail()
    registered_corpus = plan["corpus"]
    validate_registered_corpus(registered_corpus)
    expected = _plan_for(registered_corpus, variant)
    # This binds default resource limits and every protocol field, including JSON
    # types such as bool/int, to the canonical registered plan.
    if _strict_json(envelope) != _strict_json(expected):
        _fail()
    return plan


def _study_payload(corpus):
    registered = validate_registered_corpus(corpus)
    plans = {variant: _plan_for(corpus, variant)
             for variant in ("control", "qualification")}
    stages = registered["stages"]
    return {
        "version": STUDY_VERSION,
        "profile_id": PROFILE_ID,
        "corpus_sha256": content_hash(corpus),
        "preregistration_sha256": PREREGISTRATION_SHA256,
        "preregistration": registered,
        "plans": plans,
        "plan_sha256": {variant: plans[variant]["sha256"]
                        for variant in ("control", "qualification")},
        "stages": {stage: list(ids) for stage, ids in stages.items()},
        "live_enabled": False,
        "ready": False,
        "model_calls": 0,
        "quality_evaluated": False,
        "m4": "hold",
    }


def make_qualification_study(corpus):
    """Build a sealed, non-executable package for the exact registered corpus."""
    try:
        payload = _study_payload(corpus)
        return {"sha256": content_hash(payload), "study": payload}
    except Exception:
        _fail()


def validate_qualification_study(study_envelope):
    """Reconstruct a study package and return its detached payload."""
    try:
        if (type(study_envelope) is not dict
                or set(study_envelope) != {"sha256", "study"}
                or type(study_envelope["study"]) is not dict):
            _fail()
        payload = study_envelope["study"]
        corpus = payload["plans"]["control"]["plan"]["corpus"]
        expected = make_qualification_study(corpus)
        if _strict_json(study_envelope) != _strict_json(expected):
            _fail()
        return json.loads(_strict_json(payload))
    except Exception:
        _fail()


def _acceptance_payload(plan_envelope, result, review, allow_synthetic):
    plan = validate_plan(plan_envelope)
    variant = plan.get("policy_variant")
    if variant not in ("control", "qualification"):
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


def qualification_acceptance_report(plan, result, review, allow_synthetic=False):
    """Recompute hard acceptance from completed artifacts and supplied review."""
    try:
        if type(allow_synthetic) is not bool:
            _fail()
        payload = _acceptance_payload(plan, result, review, allow_synthetic)
        return {"sha256": content_hash(payload), "acceptance": payload}
    except Exception:
        _fail()


def _paired_support_counts(control_review, qualification_review):
    def verdicts(review):
        return {
            (answer["case_id"], answer["mode"]):
            answer["verdicts"]["source_support"]["status"]
            for answer in review["review"]["answers"]
        }

    control_status, qualification_status = verdicts(control_review), verdicts(qualification_review)
    if set(control_status) != set(qualification_status):
        _fail()
    counts = {}
    for mode in MODES:
        tally = {key: 0 for key in (
            "both_pass", "qualification_only_pass", "control_only_pass", "neither_pass",
        )}
        for case_id, answer_mode in control_status:
            if answer_mode != mode:
                continue
            left, right = control_status[(case_id, mode)], qualification_status[(case_id, mode)]
            if left == "pass" and right == "pass":
                tally["both_pass"] += 1
            elif left != "pass" and right == "pass":
                tally["qualification_only_pass"] += 1
            elif left == "pass" and right != "pass":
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


def _comparison_payload(study_envelope, stage, control_result, control_review,
                        qualification_result, qualification_review,
                        allow_synthetic, *, preceding=None):
    study = validate_qualification_study(study_envelope)
    if type(stage) is not str or stage not in ("screen", "confirmation"):
        _fail()
    stage_ids = study["stages"][stage]
    control_plan = study["plans"]["control"]
    qualification_plan = study["plans"]["qualification"]
    control_acceptance = qualification_acceptance_report(
        control_plan, control_result, control_review, allow_synthetic,
    )
    qualification_acceptance = qualification_acceptance_report(
        qualification_plan, qualification_result, qualification_review,
        allow_synthetic,
    )
    ca, qa = control_acceptance["acceptance"], qualification_acceptance["acceptance"]
    if (ca["stage"] != stage or qa["stage"] != stage
            or ca["case_ids"] != stage_ids or qa["case_ids"] != stage_ids
            or ca["synthetic"] is not qa["synthetic"]):
        _fail()

    prior_hash = None
    if stage == "confirmation":
        if type(preceding) is not dict or set(preceding) != {
            "control_result", "control_review", "qualification_result", "qualification_review",
        }:
            _fail()
        prior_control = qualification_acceptance_report(
            control_plan, preceding["control_result"], preceding["control_review"],
            allow_synthetic,
        )
        prior_qualification = qualification_acceptance_report(
            qualification_plan, preceding["qualification_result"],
            preceding["qualification_review"], allow_synthetic,
        )
        pca, pqa = prior_control["acceptance"], prior_qualification["acceptance"]
        if (pca["stage"] != "screen" or pqa["stage"] != "screen"
                or pca["case_ids"] != study["stages"]["screen"]
                or pqa["case_ids"] != study["stages"]["screen"]
                or pca["synthetic"] is not pqa["synthetic"]
                or pca["synthetic"] is not ca["synthetic"]
                or pqa["status"] != "passed"):
            _fail()
        prior_payload = _comparison_payload(
            study_envelope, "screen", preceding["control_result"],
            preceding["control_review"], preceding["qualification_result"],
            preceding["qualification_review"], allow_synthetic,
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
            "qualification": qualification_acceptance,
        },
        "paired_source_support": _paired_support_counts(
            control_review, qualification_review,
        ),
        "resources_by_variant": {
            "control": _resource_totals(control_plan, control_result),
            "qualification": _resource_totals(qualification_plan, qualification_result),
        },
        "status": "candidate-passed" if qa["status"] == "passed" else "candidate-failed",
        "prior_comparison_sha256": prior_hash,
        "live_enabled": False,
        "quality_evaluated": False,
        "m4": "hold",
    }


def qualification_stage_report(
    study, stage, control_result, control_review, qualification_result,
    qualification_review, *, preceding=None, allow_synthetic=False,
):
    """Recompute paired stage acceptance and require a passing screen to continue."""
    try:
        if type(allow_synthetic) is not bool:
            _fail()
        payload = _comparison_payload(
            study, stage, control_result, control_review, qualification_result,
            qualification_review, allow_synthetic, preceding=preceding,
        )
        return {"sha256": content_hash(payload), "comparison": payload}
    except Exception:
        _fail()
