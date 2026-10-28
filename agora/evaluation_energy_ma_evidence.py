"""Reconstruct completed synthetic Energy M&A evidence from its journal."""

import base64
import copy
import json

from agora.evaluation_energy_ma_execution import EXECUTION_VERSION, MAX_CALL_NS, MAX_STAGE_NS, MAX_TOKENS, TIMING_VERSION
from agora.evaluation_energy_ma_plan import build_request, call_schedule, validate_plan
from agora.evaluation_energy_ma_result import assemble_result, validate_result
from agora.evaluation_structured import capture_response
from agora.evaluation_structured_profile import strict_json
from agora.provenance import content_hash


def _fail():
    raise ValueError("invalid Energy M&A execution evidence") from None


def _boundary(value, domain):
    keys = {"clock_domain_id", "offset_ns", "observed_at_utc"}
    if type(value) is not dict or set(value) != keys or value["clock_domain_id"] != domain:
        _fail()
    offset = value["offset_ns"]
    if type(offset) is not int or offset < 0 or offset > (1 << 63) - 1:
        _fail()
    if type(value["observed_at_utc"]) is not str:
        _fail()
    try:
        from datetime import datetime, timezone
        dt = datetime.fromisoformat(value["observed_at_utc"].replace("Z", "+00:00"))
        if dt.tzinfo is None or dt.utcoffset() != timezone.utc.utcoffset(dt):
            _fail()
    except Exception:
        _fail()
    return offset


def _timing(plan, body, result):
    envelope = body["timing"]
    if (type(envelope) is not dict or set(envelope) != {"sha256", "timing"}
            or type(envelope["timing"]) is not dict
            or envelope["sha256"] != content_hash(envelope["timing"])):
        _fail()
    timing = envelope["timing"]
    keys = {"version", "domain_id", "plan_sha256", "result_sha256", "stage", "synthetic",
            "anchor", "stage_end", "case_arm_intervals"}
    if (set(timing) != keys or timing["version"] != TIMING_VERSION or timing["synthetic"] is not True
            or timing["plan_sha256"] != plan["sha256"] or timing["result_sha256"] != body["result"]["sha256"]
            or timing["stage"] != plan["plan"]["stage"]):
        _fail()
    domain = timing["domain_id"]
    anchor = timing["anchor"]
    if type(domain) is not str or not domain or type(anchor) is not dict:
        _fail()
    if set(anchor) != {"clock_domain_id", "monotonic_ns", "observed_at_utc"} or anchor["clock_domain_id"] != domain:
        _fail()
    origin = anchor["monotonic_ns"]
    if type(origin) is not int or not 0 <= origin <= (1 << 63) - 1:
        _fail()
    from datetime import datetime, timezone
    try:
        anchor_utc = anchor["observed_at_utc"]
        if type(anchor_utc) is not str or len(anchor_utc) > 64:
            _fail()
        parsed_anchor_utc = datetime.fromisoformat(anchor_utc.replace("Z", "+00:00"))
        if parsed_anchor_utc.tzinfo is None or parsed_anchor_utc.utcoffset() != timezone.utc.utcoffset(parsed_anchor_utc):
            _fail()
    except Exception:
        _fail()
    stage_end = _boundary(timing["stage_end"], domain)
    if stage_end <= 0 or stage_end > MAX_STAGE_NS:
        _fail()
    intervals = timing["case_arm_intervals"]
    if type(intervals) is not dict or set(intervals) != set(plan["plan"]["case_ids"]):
        _fail()
    measured = {}
    for case_id in plan["plan"]["case_ids"]:
        arms = intervals[case_id]
        if type(arms) is not dict or set(arms) != {"single", "council"}:
            _fail()
        measured[case_id] = {}
        for arm in ("single", "council"):
            interval = arms[arm]
            if type(interval) is not dict or set(interval) != {"start", "end"}:
                _fail()
            start = _boundary(interval["start"], domain)
            end = _boundary(interval["end"], domain)
            if start >= end or end > stage_end or end - start > MAX_STAGE_NS:
                _fail()
            measured[case_id][arm] = end - start
    if not result or measured is None:
        _fail()
    return stage_end, measured


def validate_execution(plan: dict, execution: dict, journal: list[dict], *, allow_synthetic: bool = False) -> dict:
    """Rebuild the result and per-packet intervals from exact completed journal rows."""
    try:
        if allow_synthetic is not True:
            _fail()
        checked = validate_plan(plan)
        request_settings = checked["registration"]["request_settings"]
        strict_json(execution)
        strict_json(journal)
        if (type(execution) is not dict or set(execution) != {"sha256", "execution"}
                or type(execution["execution"]) is not dict
                or execution["sha256"] != content_hash(execution["execution"])):
            _fail()
        body = execution["execution"]
        expected_keys = {"version", "plan_sha256", "stage", "synthetic", "simulation_only", "status",
                         "stop_reason", "result", "timing", "journal_sha256", "submitted_calls",
                         "requested_output_tokens", "live_enabled", "ready", "quality_evaluated",
                         "can_advance", "m4"}
        if (set(body) != expected_keys or body["version"] != EXECUTION_VERSION or body["synthetic"] is not True
                or body["simulation_only"] is not True or body["status"] != "completed"
                or body["stop_reason"] is not None or body["plan_sha256"] != plan["sha256"]
                or body["stage"] != checked["stage"] or body["live_enabled"] is not False
                or body["ready"] is not False or body["quality_evaluated"] is not False
                or body["can_advance"] is not False or body["m4"] != "hold"):
            _fail()
        if (type(journal) is not list or len(journal) != 84
                or body["journal_sha256"] != content_hash(journal)):
            _fail()
        rows = call_schedule(plan)
        calls = []
        calls_by_id = {}
        totals = 0
        cursors = {}
        arm_first = {}
        arm_last = {}
        global_cursor = 0
        requested_total = 0
        for index, row in enumerate(rows):
            submission, outcome = journal[index * 2:index * 2 + 2]
            if type(submission) is not dict or set(submission) != {
                "event", "sequence", "call_id", "arm", "case_id", "request", "request_sha256", "at"}:
                _fail()
            if (submission["event"] != "submission" or type(submission["sequence"]) is not int
                    or submission["sequence"] != index + 1
                    or submission["call_id"] != row["id"] or submission["arm"] != row["arm"]
                    or submission["case_id"] != row["case_id"]):
                _fail()
            if totals >= MAX_TOKENS:
                _fail()
            request = submission["request"]
            if type(request) is not dict or submission["request_sha256"] != content_hash(request):
                _fail()
            peers = []
            if row["arm"] == "council" and row["round"] == 2:
                peers = [{"member_id": member, "text": calls_by_id[f"{row['case_id']}/council/1/{member}"]["response"]["response"]["text"]}
                         for member in ("scholar", "sage", "arbiter")]
            expected = build_request(plan, row["id"], peers)
            if strict_json(request) != strict_json(expected):
                _fail()
            if type(request.get("max_tokens")) is not int or request["max_tokens"] <= 0:
                _fail()
            requested_total += request["max_tokens"]
            if type(outcome) is not dict or set(outcome) != {
                "event", "sequence", "call_id", "request_sha256", "capture", "raw_returned",
                "usage", "started_at", "at", "elapsed_ns", "error_kind"}:
                _fail()
            if (outcome["event"] != "outcome" or type(outcome["sequence"]) is not int
                    or outcome["sequence"] != index + 1
                    or outcome["call_id"] != row["id"] or outcome["request_sha256"] != submission["request_sha256"]
                    or outcome["error_kind"] is not None):
                _fail()
            raw = outcome["raw_returned"]
            if type(raw) is not dict or set(raw) != {"raw_payload_base64", "text", "auxiliary_text", "finish_reason", "usage"}:
                _fail()
            encoded = raw["raw_payload_base64"]
            max_payload_bytes = request_settings["max_payload_bytes"]
            max_text_bytes = request_settings["max_response_text_bytes"]
            if (type(encoded) is not str
                    or len(encoded) > 4 * ((max_payload_bytes + 2) // 3)
                    or len(encoded) % 4 != 0
                    or (len(encoded) // 4) * 3 - len(encoded) + len(encoded.rstrip("=")) > max_payload_bytes
                    or type(raw["text"]) is not str
                    or len(raw["text"].encode("utf-8")) > max_text_bytes
                    or type(raw["auxiliary_text"]) is not list
                    or len(raw["auxiliary_text"]) > 4096
                    or any(type(item) is not str or len(item.encode("utf-8")) > max_text_bytes
                           for item in raw["auxiliary_text"])
                    or len(raw["text"].encode("utf-8"))
                    + sum(len(item.encode("utf-8")) for item in raw["auxiliary_text"]) > max_payload_bytes):
                _fail()
            raw_bytes = base64.b64decode(encoded, validate=True)
            if len(raw_bytes) > max_payload_bytes:
                _fail()
            rebuilt = capture_response(raw_payload=raw_bytes, text=raw["text"],
                                       auxiliary_text=raw["auxiliary_text"], finish_reason=raw["finish_reason"])
            if strict_json(rebuilt) != strict_json(outcome["capture"]):
                _fail()
            usage = outcome["usage"]
            if type(usage) is not dict or set(usage) != {"prompt_tokens", "completion_tokens", "total_tokens"}:
                _fail()
            receipt_usage = raw["usage"]
            if (type(receipt_usage) is not dict or set(receipt_usage) != {
                    "prompt_tokens", "completion_tokens", "total_tokens"}
                    or any(type(receipt_usage[key]) is not int or receipt_usage[key] < 0
                           for key in ("prompt_tokens", "completion_tokens", "total_tokens"))
                    or strict_json(receipt_usage) != strict_json(usage)):
                _fail()
            if usage["prompt_tokens"] + usage["completion_tokens"] != usage["total_tokens"]:
                _fail()
            totals += usage["total_tokens"]
            if totals > MAX_TOKENS:
                _fail()
            elapsed = outcome["elapsed_ns"]
            if type(elapsed) is not int or elapsed <= 0 or elapsed > MAX_CALL_NS:
                _fail()
            domain = execution["execution"]["timing"]["timing"]["domain_id"]
            start = _boundary(outcome["started_at"], domain)
            end = _boundary(outcome["at"], domain)
            submit = _boundary(submission["at"], domain)
            if end - start != elapsed or not global_cursor <= submit <= start < end:
                _fail()
            global_cursor = end
            key = (row["case_id"], row["arm"])
            if key in cursors and submit < cursors[key]:
                _fail()
            cursors[key] = end
            arm_first.setdefault(key, copy.deepcopy(submission["at"]))
            arm_last[key] = copy.deepcopy(outcome["at"])
            calls.append({"id": row["id"], "request": request, "response": outcome["capture"],
                          "usage": receipt_usage, "elapsed_ns": elapsed})
            calls_by_id[row["id"]] = calls[-1]
        result = assemble_result(plan, calls)
        if strict_json(result) != strict_json(body["result"]):
            _fail()
        result_body = validate_result(plan, body["result"], allow_synthetic=True)
        stage_elapsed, intervals = _timing(plan, body, result_body)
        if not global_cursor <= stage_elapsed or stage_elapsed > MAX_STAGE_NS:
            _fail()
        if (body["submitted_calls"] != 42 or type(body["submitted_calls"]) is not int
                or body["requested_output_tokens"] != result_body["requested_output_tokens"]
                or type(body["requested_output_tokens"]) is not int
                or body["requested_output_tokens"] != requested_total):
            _fail()
        for (case_id, arm), first in arm_first.items():
            interval = body["timing"]["timing"]["case_arm_intervals"][case_id][arm]
            if interval["start"] != first or interval["end"] != arm_last[(case_id, arm)]:
                _fail()
        return {"synthetic": True, "stage": checked["stage"], "submitted_calls": 42,
                "requested_output_tokens": result_body["requested_output_tokens"],
                "stage_elapsed_ns": stage_elapsed, "case_arm_elapsed_ns": intervals,
                "synthetic": True, "live_enabled": False, "ready": False,
                "quality_evaluated": False, "can_advance": False, "m4": "hold"}
    except Exception:
        _fail()
