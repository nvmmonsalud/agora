"""Pure structural validation for exported evaluation and provider evidence.

Content hashes bind the supplied bytes to one another; they are not signatures
and do not establish provider execution, counter correctness, or semantic truth.
"""

import math
import json
import re

from agora.citations import citation_report
from agora.evaluation import MODES, _request, scoped_cases, validate_plan
from agora.evaluation_budget import _timestamp, preflight, read_budget
from agora.provenance import content_hash


def _fail():
    raise ValueError("invalid evaluation evidence")


def _is_int(value, low=0):
    return type(value) is int and value >= low


def _is_time(value):
    try:
        return _timestamp(value)
    except (TypeError, ValueError, OverflowError):
        _fail()


def _scope(plan, ids):
    try:
        cases = scoped_cases(plan, ids)
    except (ValueError, KeyError, TypeError):
        _fail()
    if ids != [case["id"] for case in cases]:
        _fail()
    return cases


def _expected_calls(plan, cases, actual_calls):
    expected, answers = [], []
    call_index = 0
    for case in cases:
        for mode in MODES:
            members = [plan["members"][-1]] if mode == "single-model" else plan["members"]
            rounds = 1 if mode == "single-model" else 2
            peers = []
            final_id = None
            for round_num in range(1, rounds + 1):
                round_answers = []
                for member in members:
                    call_text = actual_calls[call_index].get("text") if call_index < len(actual_calls) else None
                    request = _request(plan, case, mode, member, round_num, peers)
                    call_id = f'{case["id"]}/{mode}/{round_num}/{member["id"]}'
                    expected.append((call_id, case["id"], mode, round_num, member["id"], request))
                    round_answers.append({"member_id": member["id"], "text": call_text})
                    call_index += 1
                    if member["id"] == "arbiter" and round_num == rounds:
                        final_id = call_id
                peers = round_answers
            answers.append((case, mode, final_id))
    return expected, answers


def validate_completed_result(envelope, result, *, allow_synthetic=False):
    """Validate a completed result against its frozen plan and return its report."""
    try:
        plan = validate_plan(envelope)
        if (not isinstance(result, dict) or set(result) != {"sha256", "report"}
                or not isinstance(result["report"], dict)
                or result["sha256"] != content_hash(result["report"])
                or type(allow_synthetic) is not bool):
            _fail()
        report = result["report"]
        required = {"version", "plan_sha256", "case_ids", "synthetic", "quality_evaluated",
                    "status", "stop_reason", "elapsed_seconds", "submitted_calls",
                    "recorded_tokens", "usage_incomplete_calls", "calls", "answers"}
        if set(report) - (required | {"budget_sha256", "budget_accounting"}) or not required <= set(report):
            _fail()
        if (type(report["version"]) is not str or report["version"] != plan["version"]
                or report["plan_sha256"] != envelope["sha256"]
                or report["quality_evaluated"] is not False or report["status"] != "completed"
                or report["stop_reason"] is not None or type(report["synthetic"]) is not bool
                or (report["synthetic"] and not allow_synthetic)
                or not isinstance(report["elapsed_seconds"], (int, float))
                or isinstance(report["elapsed_seconds"], bool)
                or not math.isfinite(report["elapsed_seconds"]) or report["elapsed_seconds"] < 0):
            _fail()
        cases = _scope(plan, report["case_ids"])
        calls = report["calls"]
        if not isinstance(calls, list):
            _fail()
        expected, expected_answers = _expected_calls(plan, cases, calls)
        if not isinstance(calls, list) or len(calls) != len(expected):
            _fail()
        total = 0
        call_fields = {
            "id", "case_id", "mode", "round", "member_id", "request", "request_sha256",
            "status", "text", "response_sha256", "elapsed_seconds", "usage", "usage_source", "error",
        }
        requires_stop = plan["protocol"].get("finish_policy") == "require-stop"
        if requires_stop:
            call_fields.add("finish_reason")
        for call, spec in zip(calls, expected):
            call_id, case_id, mode, rnd, member, request = spec
            if (not isinstance(call, dict) or set(call) != call_fields
                    or (requires_stop and call.get("finish_reason") != "stop")
                    or type(call["round"]) is not int
                    or (call["id"], call["case_id"], call["mode"], call["round"], call["member_id"])
                    != (call_id, case_id, mode, rnd, member)
                    or call["request"] != request or content_hash(call["request"]) != content_hash(request)
                    or call["request_sha256"] != content_hash(call["request"])
                    or len(json.dumps(request, ensure_ascii=False).encode("utf-8")) > plan["limits"]["max_request_bytes"]
                    or call["status"] != "completed" or call["error"] is not None
                    or call["usage_source"] != ("synthetic" if report["synthetic"] else "provider")
                    or not isinstance(call["text"], str) or not call["text"].strip()
                    or len(call["text"].encode("utf-8")) > plan["limits"]["max_response_bytes"]
                    or call["response_sha256"] != content_hash(call["text"])
                    or not isinstance(call["elapsed_seconds"], (int, float))
                    or isinstance(call["elapsed_seconds"], bool) or not math.isfinite(call["elapsed_seconds"])
                    or call["elapsed_seconds"] < 0):
                _fail()
            usage = call["usage"]
            if (not isinstance(usage, dict) or set(usage) != {"prompt_tokens", "completion_tokens", "total_tokens"}
                    or any(not _is_int(usage[k]) for k in usage)
                    or usage["prompt_tokens"] + usage["completion_tokens"] != usage["total_tokens"]
                    or usage["completion_tokens"] > request["max_tokens"]):
                _fail()
            total += usage["total_tokens"]
        if (not _is_int(report["submitted_calls"]) or report["submitted_calls"] != len(calls)
                or not _is_int(report["recorded_tokens"]) or report["recorded_tokens"] != total
                or not _is_int(report["usage_incomplete_calls"]) or report["usage_incomplete_calls"] != 0
                or total >= plan["limits"]["recorded_token_stop"]):
            _fail()
        # Calls are sequential and each measured interval lies inside the batch
        # interval. Allow a microsecond for floating-point summation, without
        # treating these local timings as provider latency guarantees.
        if report["elapsed_seconds"] + 1e-6 < sum(call["elapsed_seconds"] for call in calls):
            _fail()
        if "budget_sha256" in report and (not isinstance(report["budget_sha256"], str)
                or re.fullmatch(r"[0-9a-f]{64}", report["budget_sha256"]) is None):
            _fail()
        if "budget_accounting" in report:
            accounting = report["budget_accounting"]
            if not isinstance(accounting, dict) or accounting.get("submitted_calls") != len(calls):
                _fail()
        by_id = {call["id"]: call for call in calls}
        answers = report["answers"]
        if not isinstance(answers, list) or len(answers) != len(expected_answers):
            _fail()
        for answer, (case, mode, selected_id) in zip(answers, expected_answers):
            selected = by_id[selected_id]
            sources = plan["sources"][case["id"]]
            expected_citations = citation_report(
                selected["text"], sources=sources, source_status="captured",
                provenance={"status": "captured", "snapshot": {"citation_policy": plan["citation_policy"]}},
                response_status="completed",
            )
            if (not isinstance(answer, dict) or set(answer) != {"case_id", "mode", "selected_call", "citation_requested", "citations"}
                    or answer["case_id"] != case["id"] or answer["mode"] != mode
                    or answer["selected_call"] != selected_id
                    or answer["citation_requested"] is not (mode == "grounded-council")
                    or content_hash(answer["citations"]) != content_hash(expected_citations)):
                _fail()
        return report
    except ValueError as exc:
        if str(exc) == "invalid evaluation evidence":
            raise
        raise ValueError("invalid evaluation evidence") from None
    except Exception:
        _fail()


def validate_provider_evidence(envelope, budget_envelope, result, journal, *, allow_synthetic=False):
    """Validate result, manifest accounting journal, and their cross-bindings."""
    report = validate_completed_result(envelope, result, allow_synthetic=allow_synthetic)
    try:
        budget = read_budget(envelope, budget_envelope)
        if report["case_ids"] != budget.case_ids or report.get("budget_sha256") != budget_envelope["sha256"]:
            _fail()
        if not isinstance(journal, list) or len(journal) != len(report["calls"]) * 2 + 2:
            _fail()
        opening, *rest = journal
        if (not isinstance(opening, dict) or set(opening) != {
                    "event", "version", "transport_kind", "synthetic", "started_at", "budget_sha256", "plan_sha256"}
                or opening.get("event") != "budget"
                or opening.get("version") != 1 or opening.get("budget_sha256") != budget_envelope["sha256"]
                or opening.get("plan_sha256") != envelope["sha256"]
                or opening.get("transport_kind") not in {"direct-http", "custom"}
                or type(opening.get("synthetic")) is not bool
                or opening["synthetic"] != report["synthetic"]
                or (opening["transport_kind"] == "custom") != report["synthetic"]):
            _fail()
        started = _is_time(opening.get("started_at"))
        verified = _is_time(budget.verified_at) if budget.verified_at else None
        expiry = _is_time(budget.expires_at)
        if (type(opening.get("version")) is not int or verified is None or not verified <= started < expiry):
            _fail()
        if (opening["transport_kind"] == "direct-http" and allow_synthetic and report["synthetic"]):
            _fail()
        preflight_at_start = preflight(envelope, budget_envelope, now=started)
        if any(reason != "run_directory_exists" for reason in preflight_at_start["blockers"]):
            _fail()
        pairs = list(zip(rest[:-1:2], rest[1:-1:2]))
        summary_event = rest[-1]
        calls = report["calls"]
        known = requested = 0
        previous_reserved = started
        for number, ((reservation, outcome), call) in enumerate(zip(pairs, calls), 1):
            reservation_fields = {"event", "number", "planned_request_sha256", "wire_request",
                                  "wire_request_sha256", "input_token_bound", "counter_id",
                                  "reserved_nusd", "cost_nusd", "status", "response", "reserved_at"}
            if (set(reservation) != reservation_fields or set(outcome) != reservation_fields
                    or reservation.get("event") != "reservation" or outcome.get("event") != "outcome"
                    or reservation.get("cost_nusd") is not None or reservation.get("status") != "reserved"
                    or reservation.get("response") is not None):
                _fail()
            wire = call["request"].copy()
            model = wire.get("model")
            cfg = budget.models.get(model)
            if cfg is None:
                _fail()
            wire["model"] = cfg.wire_model
            count, reserve = reservation.get("input_token_bound"), reservation.get("reserved_nusd")
            reserved_at = _is_time(reservation.get("reserved_at"))
            shared_fields = ("number", "planned_request_sha256", "wire_request",
                             "wire_request_sha256", "input_token_bound", "counter_id",
                             "reserved_nusd", "reserved_at")
            if (not verified <= started <= previous_reserved <= reserved_at < expiry
                    or type(reservation.get("number")) is not int or reservation.get("number") != number
                    or type(outcome.get("number")) is not int
                    or reservation.get("counter_id") != cfg.counter_id or not _is_int(count, 1)
                    or count > budget.max_input_tokens or not _is_int(reserve)
                    or reservation.get("planned_request_sha256") != call["request_sha256"]
                    or reservation.get("wire_request") != wire
                    or content_hash(reservation.get("wire_request")) != content_hash(wire)
                    or reservation.get("wire_request_sha256") != content_hash(wire)
                    or wire.get("model") != cfg.wire_model
                    or reserve != count * cfg.input_nusd_per_token + wire["max_tokens"] * cfg.output_nusd_per_token
                    or known + reserve > budget.allowance_nusd
                    or not _is_int(outcome.get("reserved_nusd")) or outcome["reserved_nusd"] != reserve
                    or outcome.get("wire_request") is None
                    or content_hash(outcome.get("wire_request")) != content_hash(wire)
                    or outcome.get("status") != "reconciled"
                    or any(content_hash(outcome.get(key)) != content_hash(reservation.get(key))
                           for key in shared_fields)):
                _fail()
            previous_reserved = reserved_at
            response = outcome.get("response")
            if (not isinstance(response, dict) or response.get("model") != cfg.wire_model
                    or not _is_int(outcome.get("cost_nusd"))):
                _fail()
            usage = response.get("usage")
            counts = [usage.get(k) for k in ("prompt_tokens", "completion_tokens", "total_tokens")] if isinstance(usage, dict) else []
            choices = response.get("choices")
            if (len(counts) != 3 or any(not _is_int(x) for x in counts) or sum(counts[:2]) != counts[2]
                    or counts[0] > count or counts[1] > wire["max_tokens"]
                    or counts != [call["usage"]["prompt_tokens"], call["usage"]["completion_tokens"], call["usage"]["total_tokens"]]
                    or not isinstance(choices, list) or len(choices) != 1
                    or not isinstance(choices[0], dict) or not isinstance(choices[0].get("message"), dict)
                    or choices[0]["message"].get("content") != call["text"]
                    or not call["text"].strip() or choices[0]["message"].get("tool_calls")):
                _fail()
            cost = counts[0] * cfg.input_nusd_per_token + counts[1] * cfg.output_nusd_per_token
            if outcome["cost_nusd"] != cost:
                _fail()
            known += cost
            requested += wire["max_tokens"]
        if (set(summary_event) != {"event", "accounted_nusd", "known_cost_nusd", "uncertain_reserved_nusd",
                                   "allowance_nusd", "allowance_exceeded", "submitted_calls", "stopped",
                                   "requested_output_tokens", "stop_reason", "assurance", "cost_basis"}
                or summary_event.get("event") != "summary" or summary_event.get("submitted_calls") != len(calls)
                or not _is_int(summary_event.get("known_cost_nusd")) or summary_event.get("known_cost_nusd") != known
                or not _is_int(summary_event.get("accounted_nusd")) or summary_event.get("accounted_nusd") != known
                or not _is_int(summary_event.get("requested_output_tokens")) or summary_event.get("requested_output_tokens") != requested
                or not _is_int(summary_event.get("uncertain_reserved_nusd")) or summary_event.get("uncertain_reserved_nusd") != 0
                or type(summary_event.get("stopped")) is not bool or summary_event.get("stopped") is not False
                or type(summary_event.get("allowance_exceeded")) is not bool or summary_event.get("allowance_exceeded") is not False
                or type(summary_event.get("allowance_nusd")) is not int
                or summary_event.get("allowance_nusd") != budget.allowance_nusd
                or summary_event.get("stop_reason") is not None
                or type(summary_event.get("submitted_calls")) is not int
                or known > budget.allowance_nusd or requested > budget.max_requested_output_tokens):
            _fail()
        accounting = report.get("budget_accounting")
        expected_accounting = {key: value for key, value in summary_event.items() if key != "event"}
        if (not isinstance(accounting, dict) or content_hash(accounting) != content_hash(expected_accounting)):
            _fail()
        return {"plan_sha256": envelope["sha256"], "budget_sha256": budget_envelope["sha256"],
                "results_sha256": result["sha256"], "case_ids": list(report["case_ids"]),
                "synthetic": report["synthetic"], "submitted_calls": len(calls),
                "recorded_tokens": report["recorded_tokens"], "known_cost_nusd": known,
                "transport_kind": opening["transport_kind"], "assurance_limits": [
                    "Hashes and declarations establish content coherence, not authenticity or actual provider execution.",
                    "Provider counters, usage, rates, and billing truth are not independently verified.",
                    "Mechanical citation checks do not establish source support or factual truth."]}
    except Exception:
        _fail()


def validate_execution_evidence(envelope, budget_envelope, result, journal, *, allow_synthetic=False):
    """Dispatch explicit funding contracts without treating Free usage as paid cost."""
    if not isinstance(budget_envelope, dict) or not isinstance(budget_envelope.get("budget"), dict):
        _fail()
    version = budget_envelope["budget"].get("version")
    if type(version) is str and version in {
        "agora-free-quota-budget-1", "agora-free-quota-budget-2", "agora-free-quota-budget-3",
    }:
        from agora.evaluation_free_evidence import validate_free_provider_evidence
        return validate_free_provider_evidence(
            envelope, budget_envelope, result, journal, allow_synthetic=allow_synthetic,
        )
    if type(version) is int and version == 1:
        return {**validate_provider_evidence(
            envelope, budget_envelope, result, journal, allow_synthetic=allow_synthetic,
        ), "funding_kind": "token-credits", "cash_charges_verified": False}
    _fail()
