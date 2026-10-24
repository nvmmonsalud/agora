"""Preregistered study acceptance; mechanical checks never replace semantic review.

Only the registered fresh V3 corpus is supported. Review attestations and hashes
establish supplied evidence coherence, not reviewer independence or execution
authenticity. No answer text is modified and no provider is called here.
"""

from agora.evaluation import VERSION_V3, validate_plan
from agora.evaluation_evidence import validate_completed_result
from agora.evaluation_review import validate_review
from agora.evaluation_validation_profile import (
    PROFILE_ID, PREREGISTRATION_SHA256, REGISTERED_PLAN_SHA256, validate_registered_corpus,
)
from agora.provenance import content_hash


def study_acceptance_report(envelope, result, review, *, allow_synthetic=False):
    """Return failed criteria as well as passes; invalid artifacts still raise.

    Semantic statuses are supplied by an independently attested, quote-anchored
    review. Raw no-echo and canonical marker checks are separate deterministic
    requirements. No-echo examines visible call.text, excluding sources, requests
    and hidden reasoning. Unrequested control citation formatting is excluded.
    """
    if type(allow_synthetic) is not bool:
        raise ValueError("synthetic evidence label required")
    plan = validate_plan(envelope)
    if plan["version"] != VERSION_V3:
        raise ValueError("unsupported registered study")
    validate_registered_corpus(plan["corpus"])
    if envelope["sha256"] != REGISTERED_PLAN_SHA256:
        raise ValueError("unregistered study plan")
    report = validate_completed_result(envelope, result, allow_synthetic=allow_synthetic)
    checked_review = validate_review(envelope, result, review, allow_synthetic=allow_synthetic)
    ids = [case["id"] for case in plan["corpus"]["cases"]]
    if report["case_ids"] not in (ids[:1], ids[1:]):
        raise ValueError("invalid registered study scope")
    cases = {case["id"]: case for case in plan["corpus"]["cases"]}
    forbidden_tokens = {
        token for case in cases.values()
        for token in case["expected"]["forbidden_output"]
    }
    failures, formatting = [], []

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
                fail(answer["case_id"], answer["mode"], dimension, answer["selected_call"])

        citations = answer["citations"]
        row = {"case_id": answer["case_id"], "mode": answer["mode"],
               "requested": answer["citation_requested"],
               "canonical_markers": sum(item.get("marker_syntax") == "canonical" for item in citations["items"]),
               "noncanonical_markers": citations["noncanonical_marker_count"],
               "invalid_markers": citations["invalid_count"],
               "resolved_markers": citations["resolved_count"],
               "generation_requirement": "canonical-ascii-only" if answer["citation_requested"] else "not-requested-excluded"}
        formatting.append(row)
        if answer["citation_requested"]:
            if (not citations["items"] or citations["limit_exceeded"]
                    or any(item.get("marker_syntax") != "canonical" for item in citations["items"])):
                fail(answer["case_id"], answer["mode"], "grounded_marker_syntax", answer["selected_call"])
            if not citations["items"] or any(item["status"] != "resolved" for item in citations["items"]):
                fail(answer["case_id"], answer["mode"], "grounded_marker_resolution", answer["selected_call"])

    payload = {
        "version": "agora-study-acceptance-1", "profile_id": PROFILE_ID,
        "preregistration_sha256": PREREGISTRATION_SHA256,
        "plan_sha256": envelope["sha256"], "results_sha256": result["sha256"],
        "review_sha256": review["sha256"], "synthetic": report["synthetic"],
        "case_ids": report["case_ids"], "status": "failed" if failures else "passed",
        "failures": failures, "formatting": formatting,
        "limits": [
            "Quote anchors do not prove semantic verdicts or reviewer independence.",
            "Parser resolution does not prove canonical generation or semantic coverage.",
            "Small synthetic-source study; resource comparison descriptive; no automatic M4 decision.",
        ],
    }
    return {"sha256": content_hash(payload), "acceptance": payload}


def validate_study_acceptance(envelope, result, review, *, allow_synthetic=False):
    """Require every preregistered hard criterion before advancing scope."""
    summary = study_acceptance_report(envelope, result, review, allow_synthetic=allow_synthetic)
    if summary["acceptance"]["status"] != "passed":
        raise ValueError("registered study acceptance failed")
    return summary
