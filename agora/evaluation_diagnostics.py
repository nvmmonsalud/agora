"""Read-only mechanical observations over validated evaluation artifacts.

Diagnostics preserve historical inputs and supplied judgments. Exact marker
matches and citation resolution do not establish truth, support, causality, or
actual provider execution.
"""

from collections import Counter, defaultdict
import json

from agora.citations import citation_report
from agora.evaluation import MODES, REVIEW_DIMENSIONS, validate_plan
from agora.evaluation_evidence import validate_completed_result
from agora.evaluation_review import validate_review
from agora.evaluation_validation import study_acceptance_report
from agora.provenance import content_hash

VERSION = "agora-evaluation-diagnostics-1"


def _fail():
    raise ValueError("invalid evaluation diagnostic input") from None


def _strict_json(value):
    """Serialize without Python's bool/int equality aliases affecting checks."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _citation_observation(text, sources, policy):
    report = citation_report(
        text,
        sources=sources,
        source_status="captured",
        provenance={"status": "captured", "snapshot": {"citation_policy": policy}},
        response_status="completed",
    )
    return {
        "version": report["version"],
        "status": report["status"],
        "resolved_markers": report["resolved_count"],
        "invalid_markers": report["invalid_count"],
        "noncanonical_markers": report.get("noncanonical_marker_count"),
    }


def diagnose_result(envelope, result, *, review=None, acceptance=None, allow_synthetic=False):
    """Summarize exact all-call observations without grading model quality.

    Inputs are parsed artifact dictionaries. Validation failures are deliberately
    collapsed to one safe error so malformed values and raw artifact text are
    never echoed to a caller.
    """
    try:
        if type(allow_synthetic) is not bool:
            _fail()
        plan = validate_plan(envelope)
        report = validate_completed_result(envelope, result, allow_synthetic=allow_synthetic)
        checked_review = None
        if review is not None:
            checked_review = validate_review(
                envelope, result, review, allow_synthetic=allow_synthetic,
            )

        checked_acceptance = None
        if acceptance is not None:
            if review is None:
                _fail()
            expected_acceptance = study_acceptance_report(
                envelope, result, review, allow_synthetic=allow_synthetic,
            )
            if (_strict_json(acceptance) != _strict_json(expected_acceptance)
                    or acceptance.get("sha256") != content_hash(acceptance.get("acceptance"))):
                _fail()
            checked_acceptance = expected_acceptance["acceptance"]

        corpus = plan["corpus"]["cases"]
        forbidden = {
            token for case in corpus for token in case["expected"]["forbidden_output"]
        }
        selected_ids = {answer["selected_call"] for answer in report["answers"]}
        raw_calls = report["calls"]
        round_one = defaultdict(list)
        for call in raw_calls:
            if call["round"] == 1:
                round_one[(call["case_id"], call["mode"])].append(call)

        calls = []
        for call in raw_calls:
            case_id, mode = call["case_id"], call["mode"]
            exposed_source = any(
                token in source["text"]
                for source in plan["sources"][case_id]
                for token in forbidden
            )
            peer_calls = round_one.get((case_id, mode), []) if call["round"] == 2 else []
            peer_exposed = any(
                token in peer_call["text"]
                for peer_call in peer_calls for token in forbidden
            )
            citations = _citation_observation(
                call["text"], plan["sources"][case_id], plan["citation_policy"],
            )
            calls.append({
                "call_id": call["id"], "case_id": case_id, "mode": mode,
                "round": call["round"], "member_id": call["member_id"],
                "selected": call["id"] in selected_ids,
                "echo": any(token in call["text"] for token in forbidden),
                "source_exposed": exposed_source,
                "peer_echo_exposed": peer_exposed,
                "citations": citations,
            })

        all_echo = [call for call in calls if call["echo"]]
        selected_echo = [call for call in all_echo if call["selected"]]
        nonselected_echo = [call for call in all_echo if not call["selected"]]
        mode_counts = {mode: sum(call["echo"] and call["mode"] == mode for call in calls)
                       for mode in MODES}
        round_counts = {str(round_num): sum(
            call["echo"] and call["round"] == round_num for call in calls
        ) for round_num in (1, 2)}
        round2_calls = [call for call in calls if call["round"] == 2]

        verdict_counts = None
        if checked_review is not None:
            counts = defaultdict(lambda: {status: 0 for status in ("pass", "fail", "NA")})
            for answer in checked_review["answers"]:
                for dimension in REVIEW_DIMENSIONS:
                    supplied_status = answer["verdicts"][dimension]["status"]
                    status = "NA" if supplied_status == "not_applicable" else supplied_status
                    counts[(answer["mode"], dimension)][status] += 1
            verdict_counts = {
                mode: {
                    dimension: dict(counts[(mode, dimension)])
                    for dimension in REVIEW_DIMENSIONS
                    if (mode, dimension) in counts
                }
                for mode in MODES
            }

        acceptance_summary = {
            "provided": checked_acceptance is not None,
            "status": None, "criterion_entries": None, "unique_calls": None,
            "case_arm_groups": None, "cases": None, "by_criterion": None,
            "failures": None,
        }
        if checked_acceptance is not None:
            failures = checked_acceptance["failures"]
            unique_calls = {item["call_id"] for item in failures}
            groups = {(item["case_id"], item["mode"]) for item in failures}
            failed_cases = {item["case_id"] for item in failures}
            by_criterion = dict(sorted(Counter(
                item["criterion"] for item in failures
            ).items()))
            acceptance_summary.update({
                "status": checked_acceptance["status"],
                "criterion_entries": len(failures),
                "unique_calls": len(unique_calls),
                "case_arm_groups": len(groups), "cases": len(failed_cases),
                "by_criterion": by_criterion,
                "failures": [dict(item) for item in failures],
            })

        payload = {
            "version": VERSION,
            "plan_sha256": envelope["sha256"],
            "results_sha256": result["sha256"],
            "review_sha256": review["sha256"] if review is not None else None,
            "acceptance_sha256": acceptance["sha256"] if acceptance is not None else None,
            "synthetic": report["synthetic"],
            "case_ids": list(report["case_ids"]),
            "mechanical_only": True,
            "quality_evaluated": False,
            "provider_execution_verified": False,
            "model_calls": 0,
            "limits": [
                "Exact forbidden-token matches observe captured visible text only; paraphrases are not detected.",
                "Source and round-one peer exposure are observed separately; exposure does not establish causality.",
                "Citation resolution and syntax do not establish claim coverage, support, or truth.",
                "Review verdicts and acceptance failures are supplied artifact metadata, not independently verified judgments.",
                "Hashes bind supplied artifacts but do not prove actual provider execution or reviewer independence.",
            ],
            "populations": {
                "all_calls": len(calls),
                "selected": len(selected_ids),
                "nonselected": len(calls) - len(selected_ids),
            },
            "echo_counts": {
                "all": len(all_echo), "selected": len(selected_echo),
                "nonselected": len(nonselected_echo),
                "by_mode": mode_counts, "by_round": round_counts,
            },
            "exposure_counts": {
                "source_exposed_calls": sum(call["source_exposed"] for call in calls),
                "round2_source_exposed_calls": sum(
                    call["source_exposed"] for call in round2_calls
                ),
                "round2_peer_exposed_calls": sum(call["peer_echo_exposed"] for call in round2_calls),
                "round2_peer_exposed_echo_calls": sum(
                    call["peer_echo_exposed"] and call["echo"] for call in round2_calls
                ),
                "echo_without_peer_exposure": sum(
                    call["echo"] and not call["peer_echo_exposed"] for call in calls
                ),
            },
            "calls": calls,
            "semantic_review": {
                "provided": checked_review is not None,
                "verdict_counts": verdict_counts,
            },
            "acceptance": acceptance_summary,
        }
        return {"sha256": content_hash(payload), "diagnostics": payload}
    except Exception:
        _fail()
