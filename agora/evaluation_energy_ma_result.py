"""Synthetic-only completed result assembly for the Energy M&A offline study."""

import copy
import hashlib
import json

from agora.citations import citation_report
from agora.evaluation_energy_ma_plan import build_request, call_schedule, validate_plan
from agora.evaluation_structured import _validated_capture
from agora.evaluation_structured_profile import strict_json, strict_loads
from agora.provenance import content_hash


RESULT_VERSION = "agora-energy-ma-result-1"
_CALL_KEYS = {"id", "request", "response", "usage", "elapsed_ns"}
_USAGE_KEYS = {"prompt_tokens", "completion_tokens", "total_tokens"}
_MAX_STAGE_TOKENS = 500_000
_MAX_CALL_NS = 120_000_000_000
_MAX_STAGE_NS = 5_400_000_000_000
_MAX_PAYLOAD_BYTES = 2_097_152


def _fail():
    raise ValueError("invalid Energy M&A offline result") from None


def _payload(response, max_text_bytes, max_payload_bytes):
    try:
        if type(response) is not dict or set(response) != {"sha256", "response"}:
            _fail()
        body = response["response"]
        if type(body) is not dict:
            _fail()
        encoded = body.get("raw_payload_base64")
        if type(encoded) is not str:
            _fail()
        raw_limit = min(max_payload_bytes, _MAX_PAYLOAD_BYTES)
        encoded_limit = 4 * ((raw_limit + 2) // 3)
        if len(encoded) > encoded_limit:
            _fail()
        if (type(body.get("text")) is not str
                or len(body["text"].encode("utf-8")) > max_text_bytes
                or type(body.get("auxiliary_text")) is not list
                or len(body["auxiliary_text"]) > 4096
                or any(type(item) is not str for item in body["auxiliary_text"])
                or any(len(item.encode("utf-8")) > max_text_bytes for item in body["auxiliary_text"])):
            _fail()
        if (len(body["text"].encode("utf-8"))
                + sum(len(item.encode("utf-8")) for item in body["auxiliary_text"]) > max_payload_bytes):
            _fail()
        capture, raw = _validated_capture(response)
        if len(raw) > max_payload_bytes or len(raw) > _MAX_PAYLOAD_BYTES:
            _fail()
        parsed = strict_loads(raw.decode("utf-8", errors="strict"))
        if type(parsed) is not dict or capture["finish_reason"] != "stop":
            _fail()
        return capture, raw
    except Exception:
        _fail()


def _rubric(plan, case_id):
    case = next((item for item in plan["corpus"]["cases"] if item["case_id"] == case_id), None)
    if case is None:
        _fail()
    evaluation = case["evaluation"]
    items = [{"item_id": "qualification", "statement": evaluation["qualification"]["statement"],
              "source_spans": evaluation["qualification"]["citation_spans"]}]
    items.extend({"item_id": item["proposition_id"], "statement": item["statement"],
                  "source_spans": item["citation_spans"]}
                 for item in evaluation["required_propositions"])
    return items


def _assemble(plan, calls):
    schedule = call_schedule({"sha256": content_hash(plan), "plan": plan})
    if type(calls) is not list or len(calls) != len(schedule) or len(schedule) != 42:
        _fail()
    texts = {}
    completed = []
    totals = {"tokens": 0, "elapsed_ns": 0, "requested_output_tokens": 0}
    settings = plan["registration"]["request_settings"]
    for supplied, row in zip(calls, schedule):
        if totals["tokens"] >= _MAX_STAGE_TOKENS:
            _fail()
        if type(supplied) is not dict or set(supplied) != _CALL_KEYS:
            _fail()
        if type(supplied["id"]) is not str or supplied["id"] != row["id"]:
            _fail()
        usage = supplied["usage"]
        if (type(usage) is not dict or set(usage) != _USAGE_KEYS
                or any(type(usage[key]) is not int or usage[key] < 0 for key in _USAGE_KEYS)
                or usage["prompt_tokens"] + usage["completion_tokens"] != usage["total_tokens"]):
            _fail()
        peers = []
        if row["arm"] == "council" and row["round"] == 2:
            peers = [{"member_id": member, "text": texts[f"{row['case_id']}/council/1/{member}"]}
                     for member in ("scholar", "sage", "arbiter")]
        request = supplied["request"]
        if type(request) is not dict:
            _fail()
        if len(strict_json(request).encode("utf-8")) > settings["max_request_bytes"]:
            _fail()
        expected = build_request({"sha256": content_hash(plan), "plan": plan}, row["id"], peers)
        if strict_json(request) != strict_json(expected):
            _fail()
        capture, raw = _payload(supplied["response"], settings["max_response_text_bytes"],
                                settings["max_payload_bytes"])
        elapsed = supplied["elapsed_ns"]
        if type(elapsed) is not int or elapsed <= 0 or elapsed > _MAX_CALL_NS:
            _fail()
        cap = (plan["registration"]["resources"]["single_output_tokens"]
               if row["arm"] == "single"
               else plan["registration"]["resources"]["council_call_output_tokens"])
        if usage["completion_tokens"] > cap:
            _fail()
        totals["tokens"] += usage["total_tokens"]
        totals["elapsed_ns"] += elapsed
        totals["requested_output_tokens"] += cap
        if totals["tokens"] > _MAX_STAGE_TOKENS or totals["elapsed_ns"] > _MAX_STAGE_NS:
            _fail()
        texts[row["id"]] = capture["text"]
        completed.append({**copy.deepcopy(supplied), "request_sha256": content_hash(request),
                          "raw_payload_sha256": hashlib.sha256(raw).hexdigest()})

    by_id = {call["id"]: call for call in completed}
    answers = []
    for case_id in plan["case_ids"]:
        for arm, round_num in (("single", 1), ("council", 2)):
            call_id = f"{case_id}/{arm}/{round_num}/arbiter"
            call = by_id[call_id]
            citations = citation_report(
                call["response"]["response"]["text"], sources=plan["sources"][case_id],
                source_status="captured",
                provenance={"status": "captured", "snapshot": {"citation_policy": plan["registration"]["policies"]["citation"]}},
                response_status="completed",
            )
            answers.append({"case_id": case_id, "arm": arm, "selected_call": call_id,
                            "answer_sha256": content_hash(call["response"]["response"]["text"]),
                            "citation_requested": True, "citations": citations,
                            "rubric": _rubric(plan, case_id)})
    return {
        "version": RESULT_VERSION, "plan_sha256": content_hash(plan), "synthetic": True,
        "status": "completed", "stage": plan["stage"], "case_ids": list(plan["case_ids"]),
        "calls": completed, "answers": answers, "submitted_calls": 42,
        "requested_output_tokens": totals["requested_output_tokens"],
        "recorded_tokens": totals["tokens"], "elapsed_ns_lower_bound": totals["elapsed_ns"],
        "timing_status": "supplied_lower_bound_not_measured",
        "quality_evaluated": False, "live_enabled": False, "ready": False,
        "can_advance": False, "m4": "hold",
    }


def assemble_result(plan: dict, calls: list[dict]) -> dict:
    """Assemble a complete result from exact reconstructed fake call rows."""
    try:
        checked_plan = validate_plan(plan)
        body = _assemble(checked_plan, calls)
        return {"sha256": content_hash(body), "result": json.loads(strict_json(body))}
    except Exception:
        _fail()


def validate_result(plan: dict, result: dict, *, allow_synthetic: bool = False) -> dict:
    """Reconstruct a self-sealed result; synthetic inspection requires literal opt-in."""
    try:
        if allow_synthetic is not True:
            _fail()
        checked_plan = validate_plan(plan)
        strict_json(result)
        if (type(result) is not dict or set(result) != {"sha256", "result"}
                or type(result["result"]) is not dict
                or result["sha256"] != content_hash(result["result"])):
            _fail()
        body = result["result"]
        if body.get("synthetic") is not True or body.get("status") != "completed":
            _fail()
        rows = [{key: call[key] for key in _CALL_KEYS} for call in body["calls"]]
        expected = _assemble(checked_plan, rows)
        if strict_json(body) != strict_json(expected):
            _fail()
        return json.loads(strict_json(body))
    except Exception:
        _fail()
