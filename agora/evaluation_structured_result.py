"""Strict completed synthetic result construction for the offline structured study."""

import copy
import json

from agora.citations import citation_report
from agora.evaluation_structured import parse_response, _validated_capture
from agora.evaluation_structured_plan import (
    _request_for, _schedule, validate_study_plan,
)
from agora.evaluation_structured_profile import strict_json, strict_loads
from agora.provenance import content_hash


RESULT_VERSION = "agora-structured-study-result-1"
_CALL_KEYS = {"id", "request", "response", "usage", "elapsed_ns"}
_USAGE_KEYS = {"prompt_tokens", "completion_tokens", "total_tokens"}
_MAX_BODY_BYTES = 2 * 1024 * 1024
_MAX_CALL_NS = 120_000_000_000
_MAX_BATCH_NS = 2_700_000_000_000


def _fail():
    raise ValueError("invalid structured study result") from None


def _raw_payload(response, max_text_bytes):
    try:
        if (type(response) is not dict or type(response.get("response")) is not dict
                or type(response["response"].get("raw_payload_base64")) is not str
                or len(response["response"]["raw_payload_base64"]) > 4 * ((_MAX_BODY_BYTES + 2) // 3)
                or type(response["response"].get("text")) is not str
                or len(response["response"]["text"].encode("utf-8")) > max_text_bytes):
            _fail()
        capture, payload = _validated_capture(response)
        if len(payload) > _MAX_BODY_BYTES:
            _fail()
        decoded = payload.decode("utf-8", errors="strict")
        parsed = strict_loads(decoded)
        if type(parsed) is not dict:
            _fail()
        if (capture["finish_reason"] != "stop" or not capture["text"]
                or len(capture["text"].encode("utf-8")) > max_text_bytes):
            _fail()
        return capture, payload
    except Exception:
        _fail()


def _checked_calls(plan, calls):
    schedule = _schedule(plan)
    if type(calls) is not list or len(calls) != len(schedule):
        _fail()
    texts = {}
    output = []
    totals = {"tokens": 0, "elapsed_ns": 0, "requested": 0}
    historical_limits = plan["reference_study"]["study"]["plans"]["answer-focus"]["plan"]["limits"]
    for supplied, scheduled in zip(calls, schedule):
        if type(supplied) is not dict or set(supplied) != _CALL_KEYS:
            _fail()
        if type(supplied["id"]) is not str or supplied["id"] != scheduled["id"]:
            _fail()
        usage = supplied["usage"]
        if (type(usage) is not dict or set(usage) != _USAGE_KEYS
                or any(type(usage[k]) is not int or usage[k] < 0 for k in _USAGE_KEYS)
                or usage["prompt_tokens"] + usage["completion_tokens"] != usage["total_tokens"]):
            _fail()
        request = supplied["request"]
        if type(request) is not dict:
            _fail()
        request_bytes = len(strict_json(request).encode("utf-8"))
        if request_bytes > historical_limits["max_request_bytes"]:
            _fail()
        prior = []
        if scheduled["round"] == 2:
            for member_id in ("scholar", "sage", "arbiter"):
                peer_id = f"{scheduled['case_id']}/{scheduled['mode']}/1/{member_id}"
                prior.append({"member_id": member_id, "text": texts[peer_id]})
        expected_request = _request_for(plan, scheduled, prior)
        if strict_json(request) != strict_json(expected_request):
            _fail()
        capture, payload = _raw_payload(supplied["response"], historical_limits["max_response_bytes"])
        is_treatment = plan["variant"] == "structured-answer"
        parsed = parse_response(supplied["response"]) if is_treatment else None
        elapsed = supplied["elapsed_ns"]
        if type(elapsed) is not int or elapsed <= 0 or elapsed > _MAX_CALL_NS:
            _fail()
        token_ceiling = plan["protocol"][
            "single_output_tokens" if scheduled["mode"] == "single-model"
            else "council_call_output_tokens"
        ]
        if usage["completion_tokens"] > token_ceiling:
            _fail()
        totals["tokens"] += usage["total_tokens"]
        totals["elapsed_ns"] += elapsed
        totals["requested"] += token_ceiling
        if totals["tokens"] >= 500_000 or totals["elapsed_ns"] > _MAX_BATCH_NS:
            _fail()
        texts[scheduled["id"]] = capture["text"]
        output.append({
            **copy.deepcopy(supplied),
            "request_sha256": content_hash(request),
            "rendered_text": parsed["answer"] if parsed is not None else capture["text"],
            "rendered_sha256": content_hash(parsed["answer"] if parsed is not None else capture["text"]),
            "parsed": copy.deepcopy(parsed),
        })
    return output, totals


def _answers(plan, calls):
    selected = {call["id"]: call for call in calls}
    answers = []
    for case_id in plan["case_ids"]:
        for mode in ("single-model", "ordinary-council", "grounded-council"):
            member = "arbiter"
            round_num = 1 if mode == "single-model" else 2
            call_id = f"{case_id}/{mode}/{round_num}/{member}"
            row = selected[call_id]
            citations = citation_report(
                row["rendered_text"], sources=plan["sources"][case_id],
                source_status="captured",
                provenance={"status": "captured", "snapshot": {"citation_policy": plan["citation_policy"]}},
                response_status="completed",
            )
            answers.append({
                "case_id": case_id, "mode": mode, "selected_call": call_id,
                "answer_sha256": row["rendered_sha256"],
                "citation_requested": mode == "grounded-council", "citations": citations,
            })
    return answers


def _assemble(plan, calls):
    checked, totals = _checked_calls(plan, calls)
    return {
        "version": RESULT_VERSION, "plan_sha256": content_hash(plan),
        "synthetic": True, "status": "completed", "case_ids": list(plan["case_ids"]),
        "calls": checked, "answers": _answers(plan, checked),
        "submitted_calls": len(checked), "requested_output_tokens": totals["requested"],
        "recorded_tokens": totals["tokens"], "elapsed_ns": totals["elapsed_ns"],
        "quality_evaluated": False, "live_enabled": False, "m4": "hold",
    }


def assemble_study_result(plan_envelope, calls):
    """Validate and assemble a complete result from caller-supplied synthetic rows."""
    try:
        plan = validate_study_plan(plan_envelope)
        report = _assemble(plan, calls)
        return {"sha256": content_hash(report), "report": json.loads(strict_json(report))}
    except Exception:
        _fail()


def validate_study_result(plan_envelope, result_envelope, *, allow_synthetic=False):
    """Reconstruct a completed result; explicit literal opt-in is mandatory."""
    try:
        if allow_synthetic is not True:
            _fail()
        plan = validate_study_plan(plan_envelope)
        if (type(result_envelope) is not dict or set(result_envelope) != {"sha256", "report"}
                or type(result_envelope["report"]) is not dict):
            _fail()
        strict_json(result_envelope)
        report = result_envelope["report"]
        if (report.get("synthetic") is not True or report.get("status") != "completed"
                or result_envelope["sha256"] != content_hash(report)):
            _fail()
        rows = [{key: row[key] for key in _CALL_KEYS} for row in report["calls"]]
        expected = _assemble(plan, rows)
        if strict_json(report) != strict_json(expected):
            _fail()
        return json.loads(strict_json(report))
    except Exception:
        _fail()
