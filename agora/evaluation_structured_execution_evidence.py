"""Pure coherence inspection for synthetic structured-study executions."""

from datetime import datetime, timezone
import json
import re

from agora.evaluation_structured_plan import call_schedule, validate_study_plan
from agora.evaluation_structured_profile import strict_json
from agora.evaluation_structured_result import validate_study_result
from agora.provenance import content_hash


EXECUTION_VERSION = "agora-structured-study-execution-1"
TIMING_VERSION = "agora-structured-study-timing-1"
VARIANT_ORDER = ("text-control", "structured-answer")
MAX_NS = (1 << 63) - 1
_HEX = re.compile(r"^[0-9a-f]{64}$")
_ANCHOR_KEYS = {"clock_domain_id", "monotonic_ns", "observed_at_utc"}
_BOUNDARY_KEYS = {"clock_domain_id", "offset_ns", "observed_at_utc"}
_TIMING_KEYS = {
    "version", "registration_sha256", "stage", "synthetic", "variant_order",
    "plan_sha256", "results_sha256", "anchor", "stage_end", "variant_intervals",
}
_EXECUTION_KEYS = {
    "version", "registration_sha256", "stage", "synthetic", "simulation_only",
    "variant_order", "plan_sha256", "status", "stop_reason", "results", "timing",
    "journal_sha256", "submitted_calls", "requested_output_tokens", "live_enabled",
    "can_advance", "quality_evaluated", "m4",
}


def _fail():
    raise ValueError("invalid structured execution evidence") from None


def _digest(value):
    return type(value) is str and _HEX.fullmatch(value) is not None


def _timestamp(value):
    if type(value) is not str or not value or len(value) > 64:
        _fail()
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
    except (TypeError, ValueError):
        _fail()
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        _fail()


def _int64(value):
    if type(value) is not int or not 0 <= value <= MAX_NS:
        _fail()
    return value


def _anchor(value):
    if type(value) is not dict or set(value) != _ANCHOR_KEYS:
        _fail()
    if type(value["clock_domain_id"]) is not str or not 1 <= len(value["clock_domain_id"]) <= 128:
        _fail()
    _int64(value["monotonic_ns"])
    _timestamp(value["observed_at_utc"])
    return value["clock_domain_id"]


def _boundary(value, domain):
    if type(value) is not dict or set(value) != _BOUNDARY_KEYS:
        _fail()
    if value["clock_domain_id"] != domain:
        _fail()
    offset = _int64(value["offset_ns"])
    _timestamp(value["observed_at_utc"])
    return offset


def _validate_timing(envelope, plan_hashes, result_hashes, registration_hash, stage, results):
    if type(envelope) is not dict or set(envelope) != {"sha256", "timing"}:
        _fail()
    body = envelope["timing"]
    if type(body) is not dict or set(body) != _TIMING_KEYS:
        _fail()
    if (not _digest(envelope["sha256"]) or envelope["sha256"] != content_hash(body)
            or body["version"] != TIMING_VERSION
            or body["registration_sha256"] != registration_hash
            or body["stage"] != stage or body["synthetic"] is not True
            or body["variant_order"] != list(VARIANT_ORDER)
            or body["plan_sha256"] != plan_hashes
            or body["results_sha256"] != result_hashes):
        _fail()
    domain = _anchor(body["anchor"])
    stage_end = _boundary(body["stage_end"], domain)
    intervals = body["variant_intervals"]
    if (type(intervals) is not dict or set(intervals) != set(VARIANT_ORDER)
            or stage_end <= 0 or body["anchor"]["monotonic_ns"] + stage_end > MAX_NS):
        _fail()
    starts, ends = {}, {}
    for variant in VARIANT_ORDER:
        interval = intervals[variant]
        if type(interval) is not dict or set(interval) != {"start", "end"}:
            _fail()
        starts[variant] = _boundary(interval["start"], domain)
        ends[variant] = _boundary(interval["end"], domain)
        if starts[variant] >= ends[variant] or ends[variant] > stage_end:
            _fail()
        elapsed = results[variant]["elapsed_ns"]
        if ends[variant] - starts[variant] < elapsed or ends[variant] - starts[variant] > 2_700_000_000_000:
            _fail()
    if ends[VARIANT_ORDER[0]] > starts[VARIANT_ORDER[1]]:
        _fail()
    return domain, stage_end, starts, ends


def validate_structured_execution(plans, execution, journal, *, allow_synthetic=False):
    """Reconstruct and validate a complete synthetic execution's bindings.

    This checks internal coherence only. Hashes and declared synthetic provenance
    do not establish authenticity, quality, funding, admission, or M4 clearance.
    """
    try:
        if allow_synthetic is not True:
            _fail()
        strict_json(plans)
        if type(plans) is not dict or set(plans) != set(VARIANT_ORDER):
            _fail()
        plan_envelopes = {variant: json.loads(strict_json(plans[variant])) for variant in VARIANT_ORDER}
        plan_bodies = {variant: validate_study_plan(plan_envelopes[variant]) for variant in VARIANT_ORDER}
        first = plan_bodies[VARIANT_ORDER[0]]
        if any(plan_bodies[v]["variant"] != v for v in VARIANT_ORDER):
            _fail()
        if any((plan_bodies[v]["stage"], plan_bodies[v]["registration"]["sha256"],
                plan_bodies[v]["case_ids"]) != (first["stage"], first["registration"]["sha256"],
                                                 first["case_ids"]) for v in VARIANT_ORDER):
            _fail()
        stage = first["stage"]
        registration_hash = first["registration"]["sha256"]
        plan_hashes = {v: plan_envelopes[v]["sha256"] for v in VARIANT_ORDER}

        if type(execution) is not dict or set(execution) != {"sha256", "execution"}:
            _fail()
        body = execution["execution"]
        if type(body) is not dict or set(body) != _EXECUTION_KEYS:
            _fail()
        strict_json(execution)
        if (not _digest(execution["sha256"]) or execution["sha256"] != content_hash(body)
                or body["version"] != EXECUTION_VERSION
                or body["registration_sha256"] != registration_hash or body["stage"] != stage
                or body["synthetic"] is not True or body["simulation_only"] is not True
                or body["variant_order"] != list(VARIANT_ORDER)
                or body["plan_sha256"] != plan_hashes or body["status"] != "completed"
                or body["stop_reason"] is not None or body["live_enabled"] is not False
                or body["can_advance"] is not False or body["quality_evaluated"] is not False
                or body["m4"] != "hold"):
            _fail()
        if type(body["results"]) is not dict or set(body["results"]) != set(VARIANT_ORDER):
            _fail()
        reports = {v: validate_study_result(plan_envelopes[v], body["results"][v], allow_synthetic=True)
                   for v in VARIANT_ORDER}
        result_hashes = {v: body["results"][v]["sha256"] for v in VARIANT_ORDER}
        domain, stage_end, starts, ends = _validate_timing(
            body["timing"], plan_hashes, result_hashes, registration_hash, stage, reports)

        if type(journal) is not list or len(journal) != 312:
            _fail()
        strict_json(journal)
        if body["journal_sha256"] != content_hash(journal) or not _digest(body["journal_sha256"]):
            _fail()
        submitted = 0
        requested = 0
        cursors = {v: starts[v] for v in VARIANT_ORDER}
        total_sequence = 0
        for variant in VARIANT_ORDER:
            schedule = call_schedule(plan_envelopes[variant])
            calls = reports[variant]["calls"]
            if len(schedule) != 78 or len(calls) != 78:
                _fail()
            for index, spec in enumerate(schedule):
                submission, outcome = journal[total_sequence * 2:total_sequence * 2 + 2]
                total_sequence += 1
                submitted += 1
                if type(submission) is not dict or set(submission) != {
                    "event", "variant", "sequence", "call_id", "request", "request_sha256", "at"
                }:
                    _fail()
                if (submission["event"] != "submission" or submission["variant"] != variant
                        or type(submission["sequence"]) is not int or submission["sequence"] != submitted
                        or submission["call_id"] != spec["id"]):
                    _fail()
                call = calls[index]
                if (submission["request"] != call["request"]
                        or strict_json(submission["request"]) != strict_json(call["request"])
                        or submission["request_sha256"] != call["request_sha256"]
                        or submission["request_sha256"] != content_hash(call["request"])):
                    _fail()
                if type(outcome) is not dict or set(outcome) != {
                    "event", "variant", "sequence", "call_id", "request_sha256", "response",
                    "usage", "started_at", "at", "elapsed_ns", "error_kind",
                }:
                    _fail()
                if (outcome["event"] != "outcome" or outcome["variant"] != variant
                        or type(outcome["sequence"]) is not int or outcome["sequence"] != submitted
                        or outcome["call_id"] != spec["id"]
                        or outcome["request_sha256"] != call["request_sha256"]
                        or outcome["response"] != call["response"]
                        or outcome["usage"] != call["usage"]
                        or outcome["error_kind"] is not None):
                    _fail()
                if strict_json(outcome["response"]) != strict_json(call["response"]) or strict_json(outcome["usage"]) != strict_json(call["usage"]):
                    _fail()
                elapsed = outcome["elapsed_ns"]
                if type(elapsed) is not int or elapsed <= 0 or elapsed != call["elapsed_ns"]:
                    _fail()
                started = _boundary(outcome["started_at"], domain)
                ended = _boundary(outcome["at"], domain)
                submitted_at = _boundary(submission["at"], domain)
                if ended - started != elapsed or not (cursors[variant] <= submitted_at <= started < ended <= ends[variant]):
                    _fail()
                cursors[variant] = ended
                requested += call["request"]["max_tokens"]
            if cursors[variant] > ends[variant]:
                _fail()
        if (type(body["submitted_calls"]) is not int or body["submitted_calls"] != 156
                or type(body["requested_output_tokens"]) is not int
                or body["requested_output_tokens"] != requested or requested != 442368):
            _fail()
        return {
            "synthetic": True, "stage": stage, "submitted_calls": 156,
            "requested_output_tokens": requested, "stage_elapsed_ns": stage_end,
            "variant_elapsed_ns": {v: ends[v] - starts[v] for v in VARIANT_ORDER},
            "live_enabled": False, "can_advance": False,
            "quality_evaluated": False, "m4": "hold",
        }
    except Exception:
        _fail()
