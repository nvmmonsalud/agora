"""Content-coherence checks for paired V5 answer-focus evidence.

These validators do not establish execution authenticity, account funding, reviewer
independence, semantic truth, provider cost, or an M4 decision.
"""

from agora.evaluation_free_budget import _timestamp
from agora.evaluation_free_evidence import _validate_free_provider_evidence
from agora.evaluation_answer_focus import validate_answer_focus_study, _strict_json
from agora.evaluation_answer_focus_gates import answer_focus_stage_report
from agora.evaluation_answer_focus_budget import (
    policy_budget,
    answer_focus_preflight,
    read_answer_focus_budget,
)
from agora.provenance import content_hash


EXECUTION_VERSION = "agora-answer-focus-execution-1"
_VARIANTS = ("control", "answer-focus")
_EXECUTION_FIELDS = {
    "version", "study_sha256", "budget_sha256", "stage", "synthetic",
    "screen_synthetic",
    "status", "results", "submitted_calls", "requested_output_tokens",
    "started_at", "finished_at", "quality_evaluated", "m4",
    "policy_intervals",
}


def _fail():
    raise ValueError("invalid answer-focus evidence") from None


def _pair_callbacks(study, budget_envelope, variant):
    def budget_reader(plan_envelope, supplied_budget):
        if supplied_budget is not budget_envelope and supplied_budget != budget_envelope:
            _fail()
        return policy_budget(study, budget_envelope, variant)

    def preflight_check(_plan_envelope, supplied_budget, *, now=None):
        if supplied_budget is not budget_envelope and supplied_budget != budget_envelope:
            _fail()
        return answer_focus_preflight(study, budget_envelope, now=now)

    return budget_reader, preflight_check


def _execution_payload(study, budget, execution, journals, allow_synthetic):
    if type(allow_synthetic) is not bool:
        _fail()
    _strict_json(study); _strict_json(budget); _strict_json(execution); _strict_json(journals)
    registered = validate_answer_focus_study(study)
    if (type(execution) is not dict or set(execution) != {"sha256", "execution"}
            or type(execution["sha256"]) is not str
            or type(execution["execution"]) is not dict):
        _fail()
    payload = execution["execution"]
    if set(payload) != _EXECUTION_FIELDS or execution["sha256"] != content_hash(payload):
        _fail()
    if (payload["version"] != EXECUTION_VERSION
            or payload["study_sha256"] != study["sha256"]
            or payload["budget_sha256"] != budget["sha256"]
            or payload["stage"] not in ("screen", "confirmation")
            or type(payload["synthetic"]) is not bool
            or (payload["screen_synthetic"] is not None
                and type(payload["screen_synthetic"]) is not bool)
            or payload["status"] != "completed"
            or payload["quality_evaluated"] is not False
            or payload["m4"] != "hold"
            or type(payload["submitted_calls"]) is not int or payload["submitted_calls"] < 1
            or type(payload["requested_output_tokens"]) is not int
            or payload["requested_output_tokens"] < 1):
        _fail()
    stage = payload["stage"]
    cases = registered["stages"][stage]
    if (type(journals) is not dict or set(journals) != set(_VARIANTS)
            or type(payload["results"]) is not dict
            or set(payload["results"]) != set(_VARIANTS)
            or type(payload["policy_intervals"]) is not dict
            or set(payload["policy_intervals"]) != set(_VARIANTS)
            or any(type(journals[name]) is not list for name in _VARIANTS)
            or any(type(payload["results"][name]) is not dict for name in _VARIANTS)):
        _fail()

    try:
        started = _timestamp(payload["started_at"])
        finished = _timestamp(payload["finished_at"])
    except Exception:
        _fail()
    if finished < started:
        _fail()

    if (type(budget) is not dict or set(budget) != {"sha256", "budget"}
            or type(budget["budget"]) is not dict
            or budget["sha256"] != content_hash(budget["budget"])):
        _fail()
    paired_budget = read_answer_focus_budget(study, budget)
    if paired_budget.stage != stage or paired_budget.case_ids != cases:
        _fail()
    if stage == "screen":
        if paired_budget.screen_synthetic is not None or payload["screen_synthetic"] is not None:
            _fail()
    elif (type(paired_budget.screen_synthetic) is not bool
          or payload["screen_synthetic"] is not payload["synthetic"]
          or payload["screen_synthetic"] is not paired_budget.screen_synthetic):
        _fail()

    summaries = {}
    total_calls = total_requested = 0
    control_finished = answer_focus_started = None
    for variant in _VARIANTS:
        plan = registered["plans"][variant]
        result = payload["results"][variant]
        report = result.get("report") if type(result) is dict else None
        if (type(report) is not dict or report.get("status") != "completed"
                or report.get("synthetic") is not payload["synthetic"]
                or report.get("case_ids") != cases
                or report.get("plan_sha256") != plan["sha256"]
                or report.get("quality_evaluated") is not False):
            _fail()
        reader, preflight = _pair_callbacks(study, budget, variant)
        summary = _validate_free_provider_evidence(
            plan, budget, result, journals[variant], allow_synthetic=allow_synthetic,
            budget_reader=reader, preflight_check=preflight,
        )
        journal = journals[variant]
        if not journal or type(journal[-1]) is not dict:
            _fail()
        ending = journal[-1]
        requested = ending.get("requested_output_tokens")
        calls = summary["submitted_calls"]
        if type(requested) is not int or requested < 1:
            _fail()
        total_calls += calls
        total_requested += requested
        summaries[variant] = {
            "plan_sha256": plan["sha256"], "results_sha256": result["sha256"],
            "submitted_calls": calls, "requested_output_tokens": requested,
            "synthetic": summary["synthetic"],
            "transport_kind": summary["transport_kind"],
        }
        opening = journal[0]
        closing_at = journal[-2].get("submitted_at") if len(journal) >= 2 else None
        try:
            v_started = _timestamp(opening["started_at"])
            v_finished = _timestamp(closing_at)
            interval = payload["policy_intervals"][variant]
            if type(interval) is not dict or set(interval) != {"started_at", "finished_at"}:
                _fail()
            interval_start = _timestamp(interval["started_at"])
            interval_finish = _timestamp(interval["finished_at"])
        except Exception:
            _fail()
        if not (started <= interval_start <= v_started <= v_finished <= interval_finish <= finished):
            _fail()
        if report["elapsed_seconds"] > (interval_finish - interval_start).total_seconds() + 1e-6:
            _fail()
        if variant == "control":
            control_finished = interval_finish
        else:
            answer_focus_started = interval_start

    if (total_calls != payload["submitted_calls"]
            or total_requested != payload["requested_output_tokens"]
            or total_calls > paired_budget.max_calls
            or total_requested > paired_budget.max_requested_output_tokens
            or summaries["control"]["synthetic"] is not summaries["answer-focus"]["synthetic"]):
        _fail()
    if (control_finished is None or answer_focus_started is None
            or control_finished > answer_focus_started):
        _fail()
    return {
        "stage": stage, "synthetic": payload["synthetic"],
        "submitted_calls": total_calls,
        "requested_output_tokens": total_requested,
        "started_at": payload["started_at"], "finished_at": payload["finished_at"],
        "variants": summaries,
    }


def validate_answer_focus_execution(study, budget, execution, journals, *, allow_synthetic=False):
    """Validate a completed control/answer_focus run and both provider journals."""
    try:
        return _execution_payload(study, budget, execution, journals, allow_synthetic)
    except Exception:
        _fail()


def validate_answer_focus_screen(study, screen_evidence, *, allow_synthetic=False):
    """Validate the full supplied screen bundle and require candidate hard pass."""
    try:
        if type(allow_synthetic) is not bool:
            _fail()
        _strict_json(study); _strict_json(screen_evidence)
        registered = validate_answer_focus_study(study)
        if (type(screen_evidence) is not dict
                or set(screen_evidence) != {"budget", "execution", "journals", "reviews"}
                or type(screen_evidence["reviews"]) is not dict
                or set(screen_evidence["reviews"]) != set(_VARIANTS)):
            _fail()
        budget = screen_evidence["budget"]
        parsed = read_answer_focus_budget(study, budget)
        if parsed.stage != "screen":
            _fail()
        execution = validate_answer_focus_execution(
            study, budget, screen_evidence["execution"], screen_evidence["journals"],
            allow_synthetic=allow_synthetic,
        )
        if execution["stage"] != "screen":
            _fail()
        report = answer_focus_stage_report(
            study, "screen",
            screen_evidence["execution"]["execution"]["results"]["control"],
            screen_evidence["reviews"]["control"],
            screen_evidence["execution"]["execution"]["results"]["answer-focus"],
            screen_evidence["reviews"]["answer-focus"],
            allow_synthetic=allow_synthetic,
        )
        comparison = report["comparison"]
        if comparison["status"] != "candidate-passed":
            _fail()
        if (parsed.screen_evidence_sha256 is not None
                or parsed.screen_comparison_sha256 is not None):
            _fail()
        return {
            "screen_evidence_sha256": content_hash(screen_evidence),
            "screen_comparison_sha256": report["sha256"],
            "synthetic": execution["synthetic"], "stage": "screen",
            "status": comparison["status"],
            "submitted_calls": execution["submitted_calls"],
            "requested_output_tokens": execution["requested_output_tokens"],
            "comparison": comparison,
        }
    except Exception:
        _fail()
