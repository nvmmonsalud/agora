"""Pure offline plans and citation-fair requests for the Energy M&A study."""

import copy
import json

from agora.evaluation_energy_ma_profile import PROTOCOL_ID, validate_registration
from agora.evaluation_structured_profile import strict_json
from agora.provenance import content_hash
from agora.sources import attach_context, prepare_sources, source_context


PLAN_VERSION = "agora-energy-ma-plan-1"
STAGES = ("screen", "confirmation")
ARMS = ("single", "council")
COUNCIL_MEMBERS = ("scholar", "sage", "arbiter")


def _fail():
    raise ValueError("invalid Energy M&A offline plan") from None


def _validated_registration(registration, corpus):
    try:
        checked = validate_registration(registration, corpus)
        return checked
    except Exception:
        _fail()


def _source_inputs(case):
    values = []
    source_ids = []
    for source in case["sources"]:
        name = f"{source['source_id']} | {source['role']} | {source['publication_date']}"
        name.encode("utf-8")
        if len(name) > 120:
            _fail()
        values.append({"name": name, "text": source["text"]})
        source_ids.append(source["source_id"])
    return values, source_ids


def _payload(registration, corpus, stage):
    registered = _validated_registration(registration, corpus)
    if type(stage) is not str or stage not in STAGES:
        _fail()
    case_by_id = {case["case_id"]: case for case in corpus["cases"]}
    case_ids = [item["case_id"] for item in registered["cases"] if item["stage"] == stage]
    if len(case_ids) != 6:
        _fail()
    sources = {}
    source_map = {}
    for case_id in case_ids:
        case = case_by_id[case_id]
        values, source_ids = _source_inputs(case)
        prepared = prepare_sources(values)
        sources[case_id] = prepared
        source_map[case_id] = {
            source_id: item["id"] for source_id, item in zip(source_ids, prepared)
        }
    return {
        "version": PLAN_VERSION,
        "protocol_id": PROTOCOL_ID,
        "registration": copy.deepcopy(registered),
        "corpus": copy.deepcopy(corpus),
        "stage": stage,
        "case_ids": case_ids,
        "sources": sources,
        "source_map": source_map,
        "live_enabled": False,
        "ready": False,
        "quality_evaluated": False,
        "can_advance": False,
        "m4": "hold",
    }


def make_plan(registration: dict, corpus: dict, *, stage: str) -> dict:
    """Build a detached, digest-bound stage plan from the frozen registration."""
    try:
        plan = _payload(registration, corpus, stage)
        return {"sha256": content_hash(plan), "plan": plan}
    except Exception:
        _fail()


def validate_plan(envelope: dict) -> dict:
    """Reconstruct a plan from its embedded pinned inputs and return a detached body."""
    try:
        if type(envelope) is not dict or set(envelope) != {"sha256", "plan"}:
            _fail()
        plan = envelope["plan"]
        if type(plan) is not dict:
            _fail()
        expected = make_plan(plan["registration"], plan["corpus"], stage=plan["stage"])
        if strict_json(envelope) != strict_json(expected):
            _fail()
        return json.loads(strict_json(plan))
    except Exception:
        _fail()


def _schedule(plan):
    registration = plan["registration"]
    arm_order = registration["schedule"][f"{plan['stage']}_arm_order"]
    rows = []
    for case_id in plan["case_ids"]:
        for arm in arm_order[case_id]:
            if arm == "single":
                round_num, member_id = 1, "arbiter"
                rows.append({
                    "id": f"{case_id}/{arm}/{round_num}/{member_id}",
                    "case_id": case_id, "arm": arm,
                    "round": round_num, "member_id": member_id,
                })
            elif arm == "council":
                for round_num in (1, 2):
                    for member_id in COUNCIL_MEMBERS:
                        rows.append({
                            "id": f"{case_id}/{arm}/{round_num}/{member_id}",
                            "case_id": case_id, "arm": arm,
                            "round": round_num, "member_id": member_id,
                        })
            else:
                _fail()
    return rows


def call_schedule(envelope: dict) -> list[dict]:
    """Return every call in the registered case and counterbalanced arm order."""
    try:
        return copy.deepcopy(_schedule(validate_plan(envelope)))
    except Exception:
        _fail()


def _task_text(case, prompt):
    """Project only public task fields, excluding evaluator-only case metadata."""
    if type(case) is not dict or type(prompt) is not str:
        _fail()
    cutoff, question = case.get("cutoff"), case.get("question")
    if type(cutoff) is not str or type(question) is not str:
        _fail()
    return f"{prompt}\nCutoff: {cutoff}\nQuestion: {question}"


def _peer_text(registration, peers):
    strict_json(peers)
    settings = registration["request_settings"]
    projection = settings["peer_projection"]
    expected_ids = list(COUNCIL_MEMBERS)
    if type(peers) is not list or len(peers) != len(expected_ids):
        _fail()
    projected = []
    for item, member_id in zip(peers, expected_ids):
        if (type(item) is not dict or set(item) != set(projection)
                or type(item.get("member_id")) is not str or item["member_id"] != member_id
                or type(item.get("text")) is not str):
            _fail()
        item["text"].encode("utf-8")
        projected.append({key: item[key] for key in projection})
    json_options = settings["peer_json"]
    separators = json_options["separators"]
    return json.dumps(
        projected,
        ensure_ascii=json_options["ensure_ascii"],
        sort_keys=json_options["sort_keys"],
        separators=(separators[0], separators[1]),
        allow_nan=False,
    )


def _build_request(plan, row, peers):
    registration = plan["registration"]
    settings = registration["request_settings"]
    case = next(case for case in plan["corpus"]["cases"] if case["case_id"] == row["case_id"])
    member = next(member for member in registration["roster"] if member["id"] == row["member_id"])
    if row["arm"] == "single":
        if row["round"] != 1 or row["member_id"] != "arbiter" or peers != []:
            _fail()
        prompt = registration["prompts"]["single"]
        max_tokens = registration["resources"]["single_output_tokens"]
    elif row["arm"] == "council":
        if row["round"] == 1:
            if row["member_id"] not in COUNCIL_MEMBERS or peers != []:
                _fail()
            prompt = registration["prompts"]["round1"]
        elif row["round"] == 2:
            if row["member_id"] not in COUNCIL_MEMBERS:
                _fail()
            prompt = registration["prompts"]["round2"] + _peer_text(registration, peers)
        else:
            _fail()
        max_tokens = registration["resources"]["council_call_output_tokens"]
    else:
        _fail()
    task = _task_text(case, prompt)
    request = {
        "model": member["model"],
        "temperature": settings["temperature"],
        "max_tokens": max_tokens,
        "stream": settings["stream"],
        "messages": [
            {"role": "system", "content": member["persona"]},
            {"role": "user", "content": task},
        ],
    }
    context = source_context(plan["sources"][row["case_id"]])
    request = attach_context(
        request,
        context,
        registration["policies"]["citation"]["instruction"],
        source_instruction=registration["policies"]["source"]["instruction"],
    )
    if len(strict_json(request).encode("utf-8")) > settings["max_request_bytes"]:
        _fail()
    return request


def build_request(envelope: dict, call_id: str, peers: list[dict]) -> dict:
    """Rebuild one exact provider request; round two accepts complete raw peers only."""
    try:
        plan = validate_plan(envelope)
        if type(call_id) is not str:
            _fail()
        row = next((row for row in _schedule(plan) if row["id"] == call_id), None)
        if row is None or type(peers) is not list:
            _fail()
        if row["arm"] == "council" and row["round"] == 2:
            pass
        elif peers != []:
            _fail()
        return _build_request(plan, row, copy.deepcopy(peers))
    except Exception:
        _fail()
