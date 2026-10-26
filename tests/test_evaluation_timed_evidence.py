"""Focused synthetic regressions for timed evidence content coherence."""

import copy
import json
from pathlib import Path

import pytest

from agora.evaluation import Completion, execute_plan
from agora.evaluation_answer_focus import make_answer_focus_study
from agora.evaluation_timed_evidence import validate_timed_execution
from agora.evaluation_timing import make_timing_capture
from agora.provenance import content_hash
CORPUS = Path(__file__).resolve().parents[1] / "evaluation/answer_focus_cases_v5.json"


@pytest.fixture
def bundle():
    study = make_answer_focus_study(json.loads(CORPUS.read_text(encoding="utf-8")))
    cases = study["study"]["stages"]["screen"]
    results = {}
    calls = {}
    async def fake(_request):
        return Completion("Synthetic response", 1, 1, 2, "stop")
    async def create():
        for policy in ("control", "answer-focus"):
            plan = study["study"]["plans"][policy]
            results[policy] = await execute_plan(plan, fake, synthetic=True, case_ids=cases)
            calls[policy] = [c for c in results[policy]["report"]["calls"]
                             if c["status"] != "not_run"]
    import asyncio
    asyncio.run(create())

    journal = []
    ticks = {"control": 0, "answer-focus": 400_000_000_000}
    sequence = 0
    for policy in ("control", "answer-focus"):
        for call in calls[policy]:
            sequence += 1
            ticks[policy] += 1
            utc = f"2030-01-{(sequence % 28) + 1:02d}T00:00:00Z"
            at1 = {"clock_domain_id": "fixture-clock", "offset_ns": ticks[policy],
                   "observed_at_utc": utc}
            journal.append({"event": "submission", "policy": policy, "sequence": sequence,
                            "request_sha256": call["request_sha256"], "at": at1})
            ticks[policy] += 1
            at2 = {"clock_domain_id": "fixture-clock", "offset_ns": ticks[policy],
                   "observed_at_utc": "2029-01-01T00:00:00Z"}
            journal.append({"event": "outcome", "policy": policy, "sequence": sequence,
                            "request_sha256": call["request_sha256"],
                            "response_sha256": call["response_sha256"], "text": call["text"],
                            "error_kind": None, "at": at2})

    anchor = {"clock_domain_id": "fixture-clock", "monotonic_ns": 1_000_000,
              "observed_at_utc": "2030-01-01T00:00:00Z"}
    def boundary(offset, utc="2030-01-01T00:00:00Z"):
        return {"clock_domain_id": "fixture-clock", "offset_ns": offset,
                "observed_at_utc": utc}
    timing = make_timing_capture(
        study_sha256=study["sha256"], stage="screen", synthetic=True,
        policy_order=["control", "answer-focus"], anchor=anchor,
        stage_end=boundary(800_000_000_000, "2029-01-01T00:00:00Z"),
        policy_intervals={"control": {"start": boundary(0), "end": boundary(390_000_000_000)},
                          "answer-focus": {"start": boundary(400_000_000_000), "end": boundary(790_000_000_000)}},
        results=results,
    )
    payload = {
        "version": "agora-timed-evaluation-execution-1", "study_sha256": study["sha256"],
        "stage": "screen", "synthetic": True, "simulation_only": True,
        "status": "completed", "stop_reason": None,
        "policy_order": ["control", "answer-focus"], "results": results,
        "timing": timing, "journal_sha256": content_hash(journal), "submitted_calls": 156,
        "requested_output_tokens": 442368, "live_enabled": False,
        "quality_evaluated": False, "m4": "hold",
    }
    execution = {"sha256": content_hash(payload), "execution": payload}
    return study, execution, journal


def reseal(execution):
    execution["sha256"] = content_hash(execution["execution"])


def test_valid_completed_synthetic_bundle_is_redacted_and_allows_utc_jumps(bundle):
    summary = validate_timed_execution(*bundle, allow_synthetic=True)
    assert summary["submitted_calls"] == 156
    assert summary["requested_output_tokens"] == 442368
    assert summary["live_enabled"] is False
    assert "Synthetic response" not in repr(summary)


def test_synthetic_inspection_requires_literal_opt_in(bundle):
    with pytest.raises(ValueError, match="invalid timed evaluation evidence"):
        validate_timed_execution(*bundle)
    with pytest.raises(ValueError):
        validate_timed_execution(*bundle, allow_synthetic=1)


@pytest.mark.parametrize("field,value", [
    ("version", "future"), ("stage", "other"), ("synthetic", False),
    ("simulation_only", False), ("status", "stopped"), ("stop_reason", "cancelled"),
    ("live_enabled", True), ("quality_evaluated", True), ("m4", "advance"),
    ("submitted_calls", True), ("requested_output_tokens", 442367),
])
def test_execution_scope_or_identity_tampering_is_rejected(bundle, field, value):
    study, execution, journal = copy.deepcopy(bundle)
    execution["execution"][field] = value
    reseal(execution)
    with pytest.raises(ValueError):
        validate_timed_execution(study, execution, journal, allow_synthetic=True)


def test_hash_raw_text_and_event_order_tampering_are_rejected(bundle):
    for change in ("hash", "text", "order"):
        study, execution, journal = copy.deepcopy(bundle)
        if change == "hash":
            journal[1]["response_sha256"] = "0" * 64
        elif change == "text":
            journal[1]["text"] = "forged private output"
        else:
            journal[0], journal[1] = journal[1], journal[0]
        execution["execution"]["journal_sha256"] = content_hash(journal)
        reseal(execution)
        with pytest.raises(ValueError, match="invalid timed evaluation evidence"):
            validate_timed_execution(study, execution, journal, allow_synthetic=True)


def test_missing_event_duplicate_sequence_and_result_tampering_are_rejected(bundle):
    for mutation in ("missing", "sequence", "result-hash", "result-text"):
        study, execution, journal = copy.deepcopy(bundle)
        if mutation == "missing":
            journal.pop()
        elif mutation == "sequence":
            journal[2]["sequence"] = journal[0]["sequence"]
            journal[3]["sequence"] = journal[0]["sequence"]
        elif mutation == "result-hash":
            execution["execution"]["results"]["control"]["sha256"] = "0" * 64
        else:
            result = execution["execution"]["results"]["control"]
            result["report"]["calls"][0]["text"] = "tampered call output"
            result["report"]["calls"][0]["response_sha256"] = content_hash("tampered call output")
            result["sha256"] = content_hash(result["report"])
        execution["execution"]["journal_sha256"] = content_hash(journal)
        reseal(execution)
        with pytest.raises(ValueError, match="invalid timed evaluation evidence"):
            validate_timed_execution(study, execution, journal, allow_synthetic=True)


def test_overlap_domain_utc_and_nonfinite_are_rejected(bundle):
    for mutate in ("overlap", "domain", "utc", "nan"):
        study, execution, journal = copy.deepcopy(bundle)
        if mutate == "overlap":
            journal[2]["at"]["offset_ns"] = journal[1]["at"]["offset_ns"] - 1
        elif mutate == "domain":
            journal[0]["at"]["clock_domain_id"] = "another-clock"
        elif mutate == "utc":
            journal[0]["at"]["observed_at_utc"] = "not-a-date"
        else:
            execution["execution"]["timing"]["timing"]["stage_end"]["offset_ns"] = float("nan")
            execution["execution"]["timing"]["sha256"] = content_hash(
                execution["execution"]["timing"]["timing"])
        execution["execution"]["journal_sha256"] = content_hash(journal)
        reseal(execution)
        try:
            validate_timed_execution(study, execution, journal, allow_synthetic=True)
        except ValueError:
            continue
        pytest.fail(f"mutation was accepted: {mutate}")


def test_timing_overrun_or_unknown_timing_version_is_rejected(bundle):
    for mutation in ("overrun", "version"):
        study, execution, journal = copy.deepcopy(bundle)
        timing = execution["execution"]["timing"]
        if mutation == "overrun":
            timing["timing"]["policy_intervals"]["control"]["end"]["offset_ns"] = 1
        else:
            timing["timing"]["version"] = "unknown-timing"
        timing["sha256"] = content_hash(timing["timing"])
        reseal(execution)
        with pytest.raises(ValueError, match="invalid timed evaluation evidence"):
            validate_timed_execution(study, execution, journal, allow_synthetic=True)
