"""Pure offline plan and request construction for the registered structured study."""

import copy
import json

from agora.evaluation import MODES, _request
from agora.evaluation_answer_focus import validate_answer_focus_study
from agora.evaluation_structured import response_schema
from agora.evaluation_structured_profile import (
    CORPUS_CONTENT_SHA256, FORMAT_INSTRUCTION, PROTOCOL_ID,
    REGISTRATION_SHA256, RESPONSE_SCHEMA_SHA256, strict_json,
)
from agora.provenance import content_hash
from agora.sources import prepare_sources


PLAN_VERSION = "agora-structured-study-plan-1"
VARIANTS = ("text-control", "structured-answer")
STAGES = ("screen", "confirmation")


def _fail():
    raise ValueError("invalid structured study plan") from None


def _registration(registration):
    try:
        if type(registration) is not dict or set(registration) != {"sha256", "registration"}:
            _fail()
        body = registration["registration"]
        if (type(body) is not dict or content_hash(body) != REGISTRATION_SHA256
                or registration["sha256"] != REGISTRATION_SHA256
                or body.get("protocol_id") != PROTOCOL_ID):
            _fail()
        return copy.deepcopy(body)
    except Exception:
        _fail()


def _validate_inputs(registration, corpus, reference_study):
    # Enforce JSON-native exact types before reading nested fields or hashing.
    strict_json(registration)
    strict_json(corpus)
    strict_json(reference_study)
    registered = _registration(registration)
    try:
        if content_hash(corpus) != CORPUS_CONTENT_SHA256:
            _fail()
        if content_hash(response_schema()) != RESPONSE_SCHEMA_SHA256:
            _fail()
        reference = validate_answer_focus_study(reference_study)
        for field, binding in (
            ("members", "members_sha256"), ("prompts", "prompts_sha256"),
            ("source_policy", "source_policy_sha256"),
            ("citation_policy", "citation_policy_sha256"),
            ("protocol", "protocol_sha256"),
        ):
            if content_hash(reference["plans"]["answer-focus"]["plan"][field]) != registered["reference_bindings"][binding]:
                _fail()
        plan = reference["plans"]["answer-focus"]["plan"]
        if reference_study.get("sha256") != registered["reference_bindings"]["historical_study_sha256"]:
            _fail()
        if reference["plan_sha256"]["answer-focus"] != registered["reference_bindings"]["historical_answer_focus_plan_sha256"]:
            _fail()
        return registered, reference, plan
    except Exception:
        _fail()


def _payload(registration, corpus, reference_study, variant, stage):
    registered, reference, reference_plan = _validate_inputs(registration, corpus, reference_study)
    if type(variant) is not str or variant not in VARIANTS or type(stage) is not str or stage not in STAGES:
        _fail()
    case_ids = registered["stages"][stage]
    cases = {item["id"]: item for item in corpus["cases"]}
    sources = {
        case_id: prepare_sources([{"name": source["title"], "text": source["text"]}
                                  for source in cases[case_id]["sources"]])
        for case_id in case_ids
    }
    treatment = variant == "structured-answer"
    return {
        "version": PLAN_VERSION, "protocol_id": PROTOCOL_ID,
        "registration": copy.deepcopy(registration), "corpus": copy.deepcopy(corpus),
        "reference_study": copy.deepcopy(reference_study), "variant": variant,
        "stage": stage, "case_ids": list(case_ids),
        "members": copy.deepcopy(reference_plan["members"]),
        "protocol": copy.deepcopy(reference_plan["protocol"]),
        "prompts": copy.deepcopy(reference_plan["prompts"]),
        "source_policy": copy.deepcopy(reference_plan["source_policy"]),
        "citation_policy": copy.deepcopy(reference_plan["citation_policy"]),
        "sources": sources, "format_instruction": FORMAT_INSTRUCTION if treatment else "",
        "response_schema": response_schema() if treatment else None,
        "live_enabled": False, "ready": False, "quality_evaluated": False, "m4": "hold",
    }


def make_study_plan(registration, corpus, reference_study, *, variant, stage="screen"):
    """Build a detached exact plan; supplied artifacts are never request content."""
    try:
        payload = _payload(registration, corpus, reference_study, variant, stage)
        return {"sha256": content_hash(payload), "plan": json.loads(strict_json(payload))}
    except Exception:
        _fail()


def validate_study_plan(envelope):
    """Reconstruct and validate the plan identity and all embedded artifacts."""
    try:
        if type(envelope) is not dict or set(envelope) != {"sha256", "plan"}:
            _fail()
        plan = envelope["plan"]
        if type(plan) is not dict:
            _fail()
        expected = make_study_plan(
            plan["registration"], plan["corpus"], plan["reference_study"],
            variant=plan["variant"], stage=plan["stage"],
        )
        if strict_json(envelope) != strict_json(expected):
            _fail()
        return json.loads(strict_json(plan))
    except Exception:
        _fail()


def _schedule(plan):
    rows = []
    for case_id in plan["case_ids"]:
        rows.append({"id": f"{case_id}/single-model/1/arbiter", "case_id": case_id,
                     "mode": "single-model", "round": 1, "member_id": "arbiter"})
        for mode in MODES[1:]:
            for round_num in (1, 2):
                for member_id in ("scholar", "sage", "arbiter"):
                    rows.append({"id": f"{case_id}/{mode}/{round_num}/{member_id}",
                                 "case_id": case_id, "mode": mode,
                                 "round": round_num, "member_id": member_id})
    return rows


def call_schedule(envelope):
    """Return all calls in frozen case, mode, round and member order."""
    try:
        return copy.deepcopy(_schedule(validate_study_plan(envelope)))
    except Exception:
        _fail()


def _request_for(plan, row, peers):
    case = next(c for c in plan["corpus"]["cases"] if c["id"] == row["case_id"])
    member = next(m for m in plan["members"] if m["id"] == row["member_id"])
    legacy_plan = {
        "prompts": plan["prompts"], "protocol": plan["protocol"],
        "sources": plan["sources"], "source_policy": plan["source_policy"],
        "citation_policy": plan["citation_policy"], "version": "agora-evaluation-5",
    }
    request = _request(legacy_plan, {"id": row["case_id"], "question": case["question"]},
                       row["mode"], member, row["round"], peers)
    if plan["variant"] == "structured-answer":
        request["messages"][0]["content"] += "\n\n" + plan["format_instruction"]
        request["response_format"] = {
            "type": "json_schema", "json_schema": {
                "name": "agora_answer", "strict": True,
                "schema": copy.deepcopy(plan["response_schema"]),
            },
        }
    historical_limits = plan["reference_study"]["study"]["plans"]["answer-focus"]["plan"]["limits"]
    if len(strict_json(request).encode("utf-8")) > historical_limits["max_request_bytes"]:
        _fail()
    return request


def build_study_request(envelope, call_id, peers):
    """Rebuild one V5-compatible request from raw peer text only."""
    try:
        plan = validate_study_plan(envelope)
        if type(call_id) is not str:
            _fail()
        row = next((r for r in _schedule(plan) if r["id"] == call_id), None)
        if row is None or type(peers) is not list:
            _fail()
        expected_ids = [m for m in ("scholar", "sage", "arbiter")
                        if row["round"] == 2 and row["mode"] != "single-model"]
        if len(peers) != len(expected_ids):
            _fail()
        for item, member_id in zip(peers, expected_ids):
            if (type(item) is not dict or set(item) != {"member_id", "text"}
                    or type(item["member_id"]) is not str or item["member_id"] != member_id
                    or type(item["text"]) is not str):
                _fail()
            item["text"].encode("utf-8")
        return _request_for(plan, row, copy.deepcopy(peers))
    except Exception:
        _fail()
