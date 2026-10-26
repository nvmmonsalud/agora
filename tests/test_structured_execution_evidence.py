"""Offline regressions for the structured execution evidence inspector."""

import copy

import pytest

from agora.evaluation_structured_execution_evidence import validate_structured_execution
from agora.provenance import content_hash
from tests.structured_study_fixtures import synthetic_plan, synthetic_result


VARIANTS = ("text-control", "structured-answer")


def bundle(stage="screen"):
    plans = {v: synthetic_plan(v, stage) for v in VARIANTS}
    results = {v: synthetic_result(plans[v]) for v in VARIANTS}
    journal = []
    utc = "2026-10-26T00:00:00+00:00"
    domain = "synthetic-clock-domain"
    intervals = {}
    cursor = 10
    for variant in VARIANTS:
        start = cursor
        for sequence, call in enumerate(results[variant]["report"]["calls"], 1):
            sub = cursor
            started = sub + 1
            ended = started + call["elapsed_ns"]
            journal.append({"event": "submission", "variant": variant,
                            "sequence": len(journal) // 2 + 1, "call_id": call["id"],
                            "request": copy.deepcopy(call["request"]),
                            "request_sha256": call["request_sha256"],
                            "at": {"clock_domain_id": domain, "offset_ns": sub,
                                   "observed_at_utc": utc if sequence % 2 else "2030-01-01T00:00:00Z"}})
            journal.append({"event": "outcome", "variant": variant,
                            "sequence": len(journal) // 2 + 1, "call_id": call["id"],
                            "request_sha256": call["request_sha256"],
                            "response": copy.deepcopy(call["response"]),
                            "usage": copy.deepcopy(call["usage"]),
                            "started_at": {"clock_domain_id": domain, "offset_ns": started,
                                           "observed_at_utc": "2026-10-26T00:00:00Z"},
                            "at": {"clock_domain_id": domain, "offset_ns": ended,
                                   "observed_at_utc": "2020-01-01T00:00:00Z"},
                            "elapsed_ns": call["elapsed_ns"], "error_kind": None})
            cursor = ended + 1
        intervals[variant] = {"start": {"clock_domain_id": domain, "offset_ns": start,
                                         "observed_at_utc": utc},
                              "end": {"clock_domain_id": domain, "offset_ns": cursor,
                                       "observed_at_utc": "2010-01-01T00:00:00Z"}}
        cursor += 1
    stage_end = {"clock_domain_id": domain, "offset_ns": cursor,
                 "observed_at_utc": utc}
    registration_hash = plans[VARIANTS[0]]["plan"]["registration"]["sha256"]
    plan_hashes = {v: plans[v]["sha256"] for v in VARIANTS}
    result_hashes = {v: results[v]["sha256"] for v in VARIANTS}
    timing_body = {"version": "agora-structured-study-timing-1",
                   "registration_sha256": registration_hash,
                   "stage": stage, "synthetic": True, "variant_order": list(VARIANTS),
                   "plan_sha256": plan_hashes, "results_sha256": result_hashes,
                   "anchor": {"clock_domain_id": domain, "monotonic_ns": 100,
                              "observed_at_utc": utc}, "stage_end": stage_end,
                   "variant_intervals": intervals}
    timing = {"sha256": content_hash(timing_body), "timing": timing_body}
    execution_body = {"version": "agora-structured-study-execution-1",
                      "registration_sha256": registration_hash, "stage": stage,
                      "synthetic": True, "simulation_only": True,
                      "variant_order": list(VARIANTS), "plan_sha256": plan_hashes,
                      "status": "completed", "stop_reason": None, "results": results,
                      "timing": timing, "journal_sha256": content_hash(journal),
                      "submitted_calls": 156, "requested_output_tokens": 442368,
                      "live_enabled": False, "can_advance": False,
                      "quality_evaluated": False, "m4": "hold"}
    execution = {"sha256": content_hash(execution_body), "execution": execution_body}
    return plans, execution, journal


def reseal(plans, execution, journal):
    body = execution["execution"]
    body["journal_sha256"] = content_hash(journal)
    body["timing"]["sha256"] = content_hash(body["timing"]["timing"])
    execution["sha256"] = content_hash(body)


def test_accepts_complete_synthetic_bundle_and_utc_diagnostics_can_jump():
    plans, execution, journal = bundle()
    summary = validate_structured_execution(plans, execution, journal, allow_synthetic=True)
    assert summary == {
        "synthetic": True, "stage": "screen", "submitted_calls": 156,
        "requested_output_tokens": 442368, "stage_elapsed_ns": execution["execution"]["timing"]["timing"]["stage_end"]["offset_ns"],
        "variant_elapsed_ns": {v: execution["execution"]["timing"]["timing"]["variant_intervals"][v]["end"]["offset_ns"] - execution["execution"]["timing"]["timing"]["variant_intervals"][v]["start"]["offset_ns"] for v in VARIANTS},
        "live_enabled": False, "can_advance": False, "quality_evaluated": False, "m4": "hold",
    }


@pytest.mark.parametrize("tamper", ["request", "capture", "usage", "elapsed", "sequence", "order", "domain", "plan", "timing"])
def test_resealed_mutations_still_refuse(tamper):
    plans, execution, journal = bundle()
    if tamper == "request":
        journal[0]["request"]["messages"][0]["content"] += " changed"
    elif tamper == "capture":
        capture = journal[1]["response"]
        capture["response"]["text"] += " changed"
        capture["response"]["response_sha256"] = content_hash(capture["response"]["text"])
        capture["sha256"] = content_hash(capture["response"])
    elif tamper == "usage":
        journal[1]["usage"]["total_tokens"] += 1
    elif tamper == "elapsed":
        journal[1]["elapsed_ns"] += 1
    elif tamper == "sequence":
        journal[3]["sequence"] = 1
    elif tamper == "order":
        journal[0], journal[2] = journal[2], journal[0]
    elif tamper == "domain":
        journal[1]["at"]["clock_domain_id"] = "other"
    elif tamper == "plan":
        plans["text-control"]["plan"]["variant"] = "structured-answer"
        plans["text-control"]["sha256"] = content_hash(plans["text-control"]["plan"])
    else:
        timing = execution["execution"]["timing"]["timing"]
        timing["stage_end"]["offset_ns"] = timing["variant_intervals"]["structured-answer"]["end"]["offset_ns"] - 1
    reseal(plans, execution, journal)
    with pytest.raises(ValueError, match="invalid structured execution evidence"):
        validate_structured_execution(plans, execution, journal, allow_synthetic=True)


def test_default_and_false_opt_in_refuse():
    plans, execution, journal = bundle()
    with pytest.raises(ValueError):
        validate_structured_execution(plans, execution, journal)
    with pytest.raises(ValueError):
        validate_structured_execution(plans, execution, journal, allow_synthetic=1)


def test_resealing_intact_evidence_keeps_it_valid():
    plans, execution, journal = bundle()
    original = copy.deepcopy(execution)
    reseal(plans, execution, journal)
    assert execution == original
    assert set(execution) == {"sha256", "execution"}
    assert set(execution["execution"]["timing"]) == {"sha256", "timing"}
    assert "sha256" not in execution["execution"]
    assert "sha256" not in execution["execution"]["timing"]["timing"]
    assert validate_structured_execution(plans, execution, journal, allow_synthetic=True)["submitted_calls"] == 156
