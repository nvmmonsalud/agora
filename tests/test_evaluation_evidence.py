"""Structural artifact checks; synthetic fixtures do not prove provider truth."""

import copy
import json
from datetime import timedelta

import httpx
import pytest

from agora.evaluation import Completion, execute_plan, make_plan
from agora.evaluation_budget import draft_budget, seal_budget, utc_now
from agora.evaluation_evidence import validate_completed_result, validate_provider_evidence
from agora.evaluation_provider import InputCounter, run_budgeted
from agora.provenance import content_hash
from scripts.check_evaluation import CORPUS


@pytest.fixture
def plan():
    return make_plan(json.loads(CORPUS.read_text(encoding="utf-8")))


async def completed(plan):
    async def fake(_request):
        return Completion("Synthetic answer", 12, 8, 20)

    return await execute_plan(plan, fake, synthetic=True, case_ids=[plan["plan"]["corpus"]["cases"][0]["id"]])


@pytest.mark.asyncio
async def test_complete_synthetic_result_requires_explicit_opt_in(plan):
    result = await completed(plan)
    with pytest.raises(ValueError):
        validate_completed_result(plan, result)
    report = validate_completed_result(plan, result, allow_synthetic=True)
    assert report["submitted_calls"] == 13
    assert report["recorded_tokens"] == 260
    assert report["case_ids"] == [plan["plan"]["corpus"]["cases"][0]["id"]]


@pytest.mark.asyncio
async def test_rehashed_peer_transcript_drift_is_reconstructed_and_rejected(plan):
    result = await completed(plan)
    forged = copy.deepcopy(result)
    round_two = next(c for c in forged["report"]["calls"]
                     if c["mode"] == "ordinary-council" and c["round"] == 2)
    round_two["request"]["messages"][-1]["content"] += "\nforged peer instructions"
    round_two["request_sha256"] = content_hash(round_two["request"])
    forged["sha256"] = content_hash(forged["report"])
    with pytest.raises(ValueError, match="invalid evaluation evidence"):
        validate_completed_result(plan, forged, allow_synthetic=True)


@pytest.mark.asyncio
async def test_rehashed_json_boolean_request_alias_is_rejected(plan):
    result = await completed(plan)
    forged = copy.deepcopy(result)
    forged["report"]["calls"][0]["request"]["temperature"] = False
    forged["report"]["calls"][0]["request_sha256"] = content_hash(forged["report"]["calls"][0]["request"])
    forged["sha256"] = content_hash(forged["report"])
    with pytest.raises(ValueError):
        validate_completed_result(plan, forged, allow_synthetic=True)


@pytest.mark.asyncio
async def test_rehashed_incorrect_request_digest_is_rejected(plan):
    result = await completed(plan)
    forged = copy.deepcopy(result)
    forged["report"]["calls"][0]["request_sha256"] = "0" * 64
    forged["sha256"] = content_hash(forged["report"])
    with pytest.raises(ValueError):
        validate_completed_result(plan, forged, allow_synthetic=True)


@pytest.mark.asyncio
@pytest.mark.parametrize("field,value", [("recorded_tokens", 260.0), ("submitted_calls", True)])
async def test_aggregate_json_numeric_aliases_are_rejected(plan, field, value):
    result = await completed(plan)
    forged = copy.deepcopy(result)
    forged["report"][field] = value
    forged["sha256"] = content_hash(forged["report"])
    with pytest.raises(ValueError):
        validate_completed_result(plan, forged, allow_synthetic=True)


@pytest.mark.asyncio
async def test_complete_status_cannot_hide_retrospective_token_stop(plan):
    result = await completed(plan)
    forged = copy.deepcopy(result)
    usage = forged["report"]["calls"][0]["usage"]
    usage.update(prompt_tokens=100_000, completion_tokens=0, total_tokens=100_000)
    forged["report"]["recorded_tokens"] += 99_980
    forged["sha256"] = content_hash(forged["report"])
    with pytest.raises(ValueError):
        validate_completed_result(plan, forged, allow_synthetic=True)


@pytest.mark.asyncio
async def test_rehashed_batch_latency_cannot_be_less_than_sequential_call_time(plan):
    result = await completed(plan)
    forged = copy.deepcopy(result)
    for call in forged["report"]["calls"]:
        call["elapsed_seconds"] = 0.01
    forged["report"]["elapsed_seconds"] = 0
    forged["sha256"] = content_hash(forged["report"])
    with pytest.raises(ValueError):
        validate_completed_result(plan, forged, allow_synthetic=True)


@pytest.mark.asyncio
async def test_selected_answer_and_citation_report_are_recomputed(plan):
    result = await completed(plan)
    forged = copy.deepcopy(result)
    forged["report"]["answers"][0]["citations"]["resolved_count"] = 99
    forged["sha256"] = content_hash(forged["report"])
    with pytest.raises(ValueError):
        validate_completed_result(plan, forged, allow_synthetic=True)


@pytest.mark.asyncio
async def test_incomplete_batch_rejected_even_with_correct_digest(plan):
    result = await completed(plan)
    forged = copy.deepcopy(result)
    forged["report"]["status"] = "stopped"
    forged["sha256"] = content_hash(forged["report"])
    with pytest.raises(ValueError):
        validate_completed_result(plan, forged, allow_synthetic=True)


@pytest.mark.asyncio
async def test_changing_only_synthetic_label_does_not_promote_result(plan):
    result = await completed(plan)
    forged = copy.deepcopy(result)
    forged["report"]["synthetic"] = False
    forged["sha256"] = content_hash(forged["report"])
    with pytest.raises(ValueError):
        validate_completed_result(plan, forged)


@pytest.mark.asyncio
async def test_provider_journal_checks_reservation_order_hashes_and_totals(plan, tmp_path):
    result = await completed(plan)
    now = utc_now()
    draft = draft_budget(plan, str(tmp_path / "run"), case_ids=result["report"]["case_ids"], now=now)
    payload = draft["budget"]
    payload.update({
        "account_mode": "token-credits", "account_reference": "synthetic fixture",
        "verified_at": now.isoformat(), "expires_at": (now + timedelta(hours=1)).isoformat(),
        "available_credit_nusd": 100_000_000, "allowance_nusd": 100_000_000,
    })
    for config in payload["models"].values():
        config.update({"model_and_rates_verified": True, "input_accounting_verified": True,
                       "output_includes_reasoning_verified": True,
                       "counter_id": "fixture-counter", "verification_reference": "fixture"})
    budget = seal_budget(payload)
    opening = {"event": "budget", "version": 1, "transport_kind": "custom", "synthetic": True,
               "started_at": now.isoformat(), "budget_sha256": budget["sha256"], "plan_sha256": plan["sha256"]}
    journal = [opening]
    known = requested = 0
    calls = result["report"]["calls"]
    for number, call in enumerate(calls, 1):
        wire = copy.deepcopy(call["request"])
        model, config = next((m, c) for m, c in budget["budget"]["models"].items()
                             if plan["plan"]["members"] and m == call["request"]["model"])
        wire["model"] = config["wire_model"]
        input_bound = 20
        reserve = input_bound * config["input_nusd_per_token"] + wire["max_tokens"] * config["output_nusd_per_token"]
        reserved_at = now.isoformat()
        entry = {"number": number, "planned_request_sha256": call["request_sha256"],
                 "wire_request": wire, "wire_request_sha256": content_hash(wire),
                 "input_token_bound": input_bound, "counter_id": config["counter_id"],
                 "reserved_nusd": reserve, "reserved_at": reserved_at,
                 "cost_nusd": None, "status": "reserved", "response": None}
        usage = {"prompt_tokens": 12, "completion_tokens": 8, "total_tokens": 20}
        cost = 12 * config["input_nusd_per_token"] + 8 * config["output_nusd_per_token"]
        response = {"model": config["wire_model"], "usage": usage,
                    "choices": [{"message": {"content": call["text"]}}]}
        journal.extend([{"event": "reservation", **entry},
                        {"event": "outcome", **entry, "status": "reconciled",
                         "cost_nusd": cost, "response": response}])
        known += cost
        requested += wire["max_tokens"]
    summary = {"accounted_nusd": known, "known_cost_nusd": known,
               "uncertain_reserved_nusd": 0, "allowance_nusd": payload["allowance_nusd"],
               "allowance_exceeded": False, "submitted_calls": len(calls),
               "requested_output_tokens": requested, "stopped": False, "stop_reason": None,
               "assurance": "fixture", "cost_basis": "fixture"}
    result = copy.deepcopy(result)
    result["report"]["budget_sha256"] = budget["sha256"]
    result["report"]["budget_accounting"] = summary
    result["sha256"] = content_hash(result["report"])
    journal.append({"event": "summary", **summary})
    assert validate_provider_evidence(plan, budget, result, journal, allow_synthetic=True)["known_cost_nusd"] == known
    damaged = copy.deepcopy(journal)
    damaged[2]["reserved_nusd"] += 1
    with pytest.raises(ValueError):
        validate_provider_evidence(plan, budget, result, damaged, allow_synthetic=True)

    stale = copy.deepcopy(journal)
    stale[3]["reserved_at"] = (now - timedelta(seconds=1)).isoformat()
    stale[4]["reserved_at"] = stale[3]["reserved_at"]
    with pytest.raises(ValueError):
        validate_provider_evidence(plan, budget, result, stale, allow_synthetic=True)

    unverified_payload = copy.deepcopy(budget["budget"])
    next(iter(unverified_payload["models"].values()))["model_and_rates_verified"] = False
    unverified_budget = seal_budget(unverified_payload)
    unverified_result = copy.deepcopy(result)
    unverified_result["report"]["budget_sha256"] = unverified_budget["sha256"]
    unverified_result["sha256"] = content_hash(unverified_result["report"])
    unverified_journal = copy.deepcopy(journal)
    unverified_journal[0]["budget_sha256"] = unverified_budget["sha256"]
    with pytest.raises(ValueError):
        validate_provider_evidence(plan, unverified_budget, unverified_result,
                                   unverified_journal, allow_synthetic=True)

    low_payload = copy.deepcopy(budget["budget"])
    low_payload["allowance_nusd"] = known
    low_budget = seal_budget(low_payload)
    low_result = copy.deepcopy(result)
    low_result["report"]["budget_sha256"] = low_budget["sha256"]
    low_result["report"]["budget_accounting"]["allowance_nusd"] = known
    low_result["sha256"] = content_hash(low_result["report"])
    low_journal = copy.deepcopy(journal)
    low_journal[0]["budget_sha256"] = low_budget["sha256"]
    low_journal[-1]["allowance_nusd"] = known
    with pytest.raises(ValueError):
        validate_provider_evidence(plan, low_budget, low_result, low_journal, allow_synthetic=True)

    wire_alias = copy.deepcopy(journal)
    wire_alias[1]["wire_request"]["temperature"] = False
    with pytest.raises(ValueError):
        validate_provider_evidence(plan, budget, result, wire_alias, allow_synthetic=True)


@pytest.mark.asyncio
async def test_fake_http_provider_export_validates_and_wire_model_substitution_fails(plan, tmp_path):
    run_path = tmp_path / "provider-run"
    now = utc_now()
    payload = draft_budget(plan, str(run_path), case_ids=["supported-price"], now=now)["budget"]
    payload.update(account_mode="token-credits", account_reference="synthetic fixture",
                   verified_at=now.isoformat(), available_credit_nusd=100_000_000,
                   allowance_nusd=100_000_000)
    for config in payload["models"].values():
        config.update(model_and_rates_verified=True, input_accounting_verified=True,
                      output_includes_reasoning_verified=True, counter_id="fixture-counter",
                      verification_reference="fixture")
    budget = seal_budget(payload)
    counters = {config["wire_model"]: InputCounter("fixture-counter", lambda _request: 20)
                for config in payload["models"].values()}

    async def handler(request):
        incoming = json.loads(request.content)
        body = {"model": incoming["model"],
                "usage": {"prompt_tokens": 20, "completion_tokens": 8, "total_tokens": 28},
                "choices": [{"message": {"content": "HTTP fixture answer"}}]}
        return httpx.Response(200, json=body)

    result = await run_budgeted(
        plan, budget, approval_sha256=budget["sha256"], counters=counters,
        api_key="synthetic-key", transport=httpx.MockTransport(handler),
    )
    journal = [json.loads(line) for line in (run_path / "calls.jsonl").read_text().splitlines()]
    summary = validate_provider_evidence(plan, budget, result, journal, allow_synthetic=True)
    assert summary["transport_kind"] == "custom" and summary["submitted_calls"] == 13

    tampered = copy.deepcopy(journal)
    reservation = tampered[1]
    other_wire = next(c["wire_model"] for m, c in payload["models"].items()
                      if m != result["report"]["calls"][0]["request"]["model"])
    reservation["wire_request"]["model"] = other_wire
    reservation["wire_request_sha256"] = content_hash(reservation["wire_request"])
    tampered[2]["wire_request"]["model"] = other_wire
    tampered[2]["wire_request_sha256"] = reservation["wire_request_sha256"]
    with pytest.raises(ValueError):
        validate_provider_evidence(plan, budget, result, tampered, allow_synthetic=True)
