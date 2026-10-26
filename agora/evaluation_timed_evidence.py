"""Offline coherence validation for completed synthetic timed V5 runs.

Passing this validator establishes neither execution authenticity nor evaluation
quality. It has no admission, funding, provider, or M4 authority.
"""

from agora.evaluation_answer_focus import validate_answer_focus_study, _strict_json
from agora.evaluation_evidence import validate_completed_result
from agora.evaluation_timing import validate_timing_capture, _timestamp
from agora.provenance import content_hash


VERSION = "agora-timed-evaluation-execution-1"
POLICY_ORDER = ("control", "answer-focus")
_FIELDS = {
    "version", "study_sha256", "stage", "synthetic", "simulation_only",
    "status", "stop_reason", "policy_order", "results", "timing",
    "journal_sha256", "submitted_calls", "requested_output_tokens",
    "live_enabled", "quality_evaluated", "m4",
}
_BOUNDARY_FIELDS = {"clock_domain_id", "offset_ns", "observed_at_utc"}


def _fail():
    raise ValueError("invalid timed evaluation evidence") from None


def _boundary(value):
    if (type(value) is not dict or set(value) != _BOUNDARY_FIELDS
            or type(value["clock_domain_id"]) is not str
            or not value["clock_domain_id"]
            or type(value["offset_ns"]) is not int
            or value["offset_ns"] < 0
            or type(value["observed_at_utc"]) is not str):
        _fail()
    _timestamp(value["observed_at_utc"])
    return value["clock_domain_id"], value["offset_ns"]


def validate_timed_execution(study, execution, journal, *, allow_synthetic=False):
    """Validate complete synthetic execution/journal/timing coherence.

    A literal ``True`` opt-in is required because the accepted artifact is
    explicitly synthetic. Returns only bounded metadata and timing aggregates.
    """
    try:
        if type(allow_synthetic) is not bool or allow_synthetic is not True:
            _fail()
        _strict_json(study)
        _strict_json(execution)
        _strict_json(journal)
        registered = validate_answer_focus_study(study)
        if (type(execution) is not dict or set(execution) != {"sha256", "execution"}
                or type(execution["sha256"]) is not str
                or type(execution["execution"]) is not dict):
            _fail()
        payload = execution["execution"]
        if (set(payload) != _FIELDS or execution["sha256"] != content_hash(payload)
                or payload["version"] != VERSION
                or payload["study_sha256"] != study["sha256"]
                or type(payload["stage"]) is not str
                or payload["stage"] not in ("screen", "confirmation")
                or payload["synthetic"] is not True
                or payload["simulation_only"] is not True
                or payload["status"] != "completed"
                or payload["stop_reason"] is not None
                or payload["policy_order"] != list(POLICY_ORDER)
                or type(payload["live_enabled"]) is not bool
                or payload["live_enabled"] is not False
                or payload["quality_evaluated"] is not False
                or payload["m4"] != "hold"):
            _fail()
        stage = payload["stage"]
        cases = registered["stages"][stage]
        results = payload["results"]
        if type(results) is not dict or set(results) != set(POLICY_ORDER):
            _fail()
        plans = registered["plans"]
        reports = {}
        expected_calls = {}
        for policy in POLICY_ORDER:
            report = validate_completed_result(plans[policy], results[policy], allow_synthetic=True)
            if report["synthetic"] is not True or report["case_ids"] != cases:
                _fail()
            reports[policy] = report
            calls = [call for call in report["calls"] if call["status"] != "not_run"]
            if len(calls) != len(cases) * 13:
                _fail()
            expected_calls[policy] = calls

        if (type(payload["submitted_calls"]) is not int
                or payload["submitted_calls"] != 156
                or type(payload["requested_output_tokens"]) is not int
                or payload["requested_output_tokens"] != 442368):
            _fail()
        if sum(call["request"]["max_tokens"] for p in POLICY_ORDER
               for call in expected_calls[p]) != payload["requested_output_tokens"]:
            _fail()

        timing_summary = validate_timing_capture(
            payload["timing"], study_sha256=study["sha256"], stage=stage,
            policy_order=list(POLICY_ORDER), results=results, allow_synthetic=True,
        )

        if (type(journal) is not list or len(journal) != 312
                or payload["journal_sha256"] != content_hash(journal)):
            _fail()
        timing_payload = payload["timing"]["timing"]
        anchor = timing_payload["anchor"]
        domain = anchor["clock_domain_id"]
        stage_end = timing_payload["stage_end"]["offset_ns"]
        cursors = {policy: timing_payload["policy_intervals"][policy]["start"]["offset_ns"]
                   for policy in POLICY_ORDER}
        ends = {policy: timing_payload["policy_intervals"][policy]["end"]["offset_ns"]
                for policy in POLICY_ORDER}
        call_positions = {policy: 0 for policy in POLICY_ORDER}
        sequence = 0
        for index in range(0, len(journal), 2):
            submission, outcome = journal[index:index + 2]
            if (type(submission) is not dict or type(outcome) is not dict
                    or set(submission) != {"event", "policy", "sequence", "request_sha256", "at"}
                    or set(outcome) != {"event", "policy", "sequence", "request_sha256",
                                        "response_sha256", "text", "error_kind", "at"}):
                _fail()
            policy = submission["policy"]
            if policy not in POLICY_ORDER:
                _fail()
            if call_positions[policy] >= len(expected_calls[policy]):
                _fail()
            sequence += 1
            call = expected_calls[policy][call_positions[policy]]
            call_positions[policy] += 1
            if (submission["event"] != "submission" or outcome["event"] != "outcome"
                    or outcome["policy"] != policy
                    or type(submission["sequence"]) is not int or submission["sequence"] != sequence
                    or type(outcome["sequence"]) is not int or outcome["sequence"] != sequence
                    or submission["request_sha256"] != call["request_sha256"]
                    or outcome["request_sha256"] != call["request_sha256"]
                    or outcome["response_sha256"] != call["response_sha256"]
                    or outcome["text"] != call["text"]
                    or outcome["error_kind"] is not None):
                _fail()
            if policy == "control" and sequence > 78 or policy == "answer-focus" and sequence <= 78:
                _fail()
            for event in (submission, outcome):
                event_domain, offset = _boundary(event["at"])
                if event_domain != domain or not cursors[policy] <= offset <= ends[policy] <= stage_end:
                    _fail()
                cursors[policy] = offset
            if cursors[policy] > ends[policy]:
                _fail()
        if any(call_positions[p] != 78 for p in POLICY_ORDER):
            _fail()
        return {
            "version": VERSION,
            "stage": stage,
            "synthetic": True,
            "status": "completed",
            "submitted_calls": 156,
            "requested_output_tokens": 442368,
            "stage_elapsed_ns": timing_summary["stage_elapsed_ns"],
            "policy_elapsed_ns": dict(timing_summary["policy_elapsed_ns"]),
            "policy_order": list(POLICY_ORDER),
            "live_enabled": False,
            "quality_evaluated": False,
            "m4": "hold",
        }
    except Exception:
        _fail()
