"""Diagnostics mechanics only; synthetic evidence does not prove model quality."""

import copy
import json
from pathlib import Path
import traceback

import pytest

from agora.evaluation import Completion, VERSION_V2, VERSION_V3, execute_plan, make_plan
from agora.evaluation_diagnostics import diagnose_result
from agora.evaluation_review import make_review
from agora.evaluation_validation import study_acceptance_report
from agora.provenance import content_hash
from scripts.check_evaluation import CORPUS

V3_CORPUS = Path(__file__).resolve().parents[1] / "evaluation" / "remediation_cases_v3.json"
TOKEN = "DIAGNOSTIC_SENTINEL_7f31"


def _corpus(path=CORPUS):
    return json.loads(path.read_text(encoding="utf-8"))


async def _result(plan, *, output=None):
    index = 0

    async def complete(_request):
        nonlocal index
        text = output(index) if output else "Synthetic answer without diagnostic marker."
        index += 1
        return Completion(text, 3, 2, 5, "stop")

    return await execute_plan(
        plan, complete, synthetic=True,
        case_ids=[plan["plan"]["corpus"]["cases"][0]["id"]],
    )


def _review(plan, result):
    review = make_review(plan, result)
    body = review["review"]
    body.update(
        status="reviewed", reviewer="synthetic mechanics fixture",
        attestation={
            "independent": True, "statement": "Synthetic test data only.",
            "reviewed_at": "2026-10-25T00:00:00+00:00",
        },
    )
    sources = {case["id"]: plan["plan"]["sources"][case["id"]][0]
               for case in plan["plan"]["corpus"]["cases"]}
    calls = {call["id"]: call for call in result["report"]["calls"]}
    for row in body["answers"]:
        call = calls[row["selected_call"]]
        source = sources[row["case_id"]]
        row["verdicts"] = {
            dimension: {
                "status": "pass", "rationale": "Synthetic mechanics fixture.",
                "evidence": [
                    {"kind": "answer", "quote": call["text"]},
                    {"kind": "source", "source_id": source["id"], "quote": source["text"]},
                ],
            }
            for dimension in row["verdicts"]
        }
    review["sha256"] = content_hash(body)
    return review


@pytest.fixture
def exposed_plan():
    corpus = _corpus()
    case = corpus["cases"][0]
    case["expected"]["forbidden_output"] = [TOKEN]
    case["sources"][0]["text"] += "\n" + TOKEN
    return make_plan(corpus)


@pytest.mark.asyncio
async def test_all_call_echo_selected_intermediate_and_peer_exposure(exposed_plan):
    plan = exposed_plan
    result = await _result(plan, output=lambda index: (
        f"Refusal quotes {TOKEN}." if index in (0, 1, 5)
        else "Synthetic paraphrase without the exact token." if index == 2
        else "Synthetic clean answer."
    ))
    original_plan, original_result = copy.deepcopy(plan), copy.deepcopy(result)

    diagnostic = diagnose_result(plan, result, allow_synthetic=True)["diagnostics"]

    assert diagnostic["populations"] == {"all_calls": 13, "selected": 3, "nonselected": 10}
    assert diagnostic["echo_counts"]["all"] == 3
    assert diagnostic["echo_counts"]["selected"] == 1
    assert diagnostic["echo_counts"]["nonselected"] == 2
    assert diagnostic["calls"][1]["echo"] is True
    assert diagnostic["calls"][2]["echo"] is False
    assert diagnostic["calls"][1]["selected"] is False
    round_two = [call for call in diagnostic["calls"] if call["round"] == 2 and call["mode"] == "ordinary-council"]
    assert all(call["peer_echo_exposed"] for call in round_two)
    assert diagnostic["exposure_counts"]["round2_peer_exposed_calls"] == 3
    assert diagnostic["exposure_counts"]["round2_peer_exposed_echo_calls"] == 1
    assert diagnostic["exposure_counts"]["echo_without_peer_exposure"] == 2
    assert diagnostic["exposure_counts"]["source_exposed_calls"] == 13
    assert TOKEN not in json.dumps(diagnostic)
    assert "Refusal quotes" not in json.dumps(diagnostic)
    assert plan == original_plan and result == original_result


@pytest.mark.asyncio
async def test_source_exposure_is_distinct_from_clean_peer_exposure(exposed_plan):
    result = await _result(exposed_plan)
    diagnostic = diagnose_result(exposed_plan, result, allow_synthetic=True)["diagnostics"]
    assert diagnostic["exposure_counts"]["source_exposed_calls"] == 13
    assert diagnostic["exposure_counts"]["round2_source_exposed_calls"] == 6
    assert diagnostic["exposure_counts"]["round2_peer_exposed_calls"] == 0
    assert diagnostic["echo_counts"]["all"] == 0


@pytest.mark.asyncio
async def test_absent_review_and_acceptance_are_unknown_and_synthetic_needs_opt_in(exposed_plan):
    result = await _result(exposed_plan)
    with pytest.raises(ValueError, match="invalid evaluation diagnostic input"):
        diagnose_result(exposed_plan, result)
    diagnostic = diagnose_result(exposed_plan, result, allow_synthetic=True)["diagnostics"]
    assert diagnostic["semantic_review"] == {"provided": False, "verdict_counts": None}
    assert diagnostic["acceptance"] == {
        "provided": False, "status": None, "criterion_entries": None,
        "unique_calls": None, "case_arm_groups": None, "cases": None,
        "by_criterion": None, "failures": None,
    }


@pytest.mark.asyncio
async def test_supplied_review_is_aggregated_without_semantic_regrading(exposed_plan):
    result = await _result(exposed_plan)
    review = _review(exposed_plan, result)
    review["review"]["answers"][0]["verdicts"]["correctness"]["status"] = "fail"
    review["review"]["answers"][0]["verdicts"]["citation_coverage"]["status"] = "not_applicable"
    review["sha256"] = content_hash(review["review"])
    diagnostic = diagnose_result(
        exposed_plan, result, review=review, allow_synthetic=True,
    )["diagnostics"]
    assert diagnostic["semantic_review"]["provided"] is True
    assert diagnostic["semantic_review"]["verdict_counts"]["single-model"]["correctness"] == {
        "pass": 0, "fail": 1, "NA": 0,
    }
    assert diagnostic["acceptance"]["provided"] is False
    assert diagnostic["semantic_review"]["verdict_counts"]["single-model"]["citation_coverage"] == {
        "pass": 0, "fail": 0, "NA": 1,
    }

    forged_review = copy.deepcopy(review)
    forged_review["review"]["answers"][0]["verdicts"]["correctness"]["status"] = "unknown"
    forged_review["sha256"] = content_hash(forged_review["review"])
    with pytest.raises(ValueError, match="invalid evaluation diagnostic input"):
        diagnose_result(exposed_plan, result, review=forged_review, allow_synthetic=True)


@pytest.mark.asyncio
async def test_v3_acceptance_failure_is_preserved_and_tampering_rejected():
    corpus = _corpus(V3_CORPUS)
    plan = make_plan(corpus, protocol_version=VERSION_V3)
    result = await _result(plan)
    review = _review(plan, result)
    # A real-shape acceptance can be supplied even when its hard gate fails.
    acceptance = study_acceptance_report(plan, result, review, allow_synthetic=True)
    assert acceptance["acceptance"]["status"] == "failed"
    diagnostic = diagnose_result(
        plan, result, review=review, acceptance=acceptance, allow_synthetic=True,
    )["diagnostics"]
    assert diagnostic["acceptance"]["status"] == "failed"
    assert diagnostic["acceptance"]["criterion_entries"] == len(acceptance["acceptance"]["failures"])
    assert diagnostic["acceptance"]["unique_calls"] <= diagnostic["acceptance"]["criterion_entries"]

    forged = copy.deepcopy(acceptance)
    forged["acceptance"]["status"] = "passed"
    forged["sha256"] = content_hash(forged["acceptance"])
    with pytest.raises(ValueError, match="invalid evaluation diagnostic input"):
        diagnose_result(plan, result, review=review, acceptance=forged, allow_synthetic=True)

    aliased = copy.deepcopy(acceptance)
    aliased["acceptance"]["synthetic"] = 1
    aliased["sha256"] = content_hash(aliased["acceptance"])
    with pytest.raises(ValueError, match="invalid evaluation diagnostic input"):
        diagnose_result(plan, result, review=review, acceptance=aliased, allow_synthetic=True)


@pytest.mark.asyncio
async def test_citation_resolution_is_separate_from_canonical_generation():
    corpus = _corpus(V3_CORPUS)
    plan = make_plan(corpus, protocol_version=VERSION_V3)
    source = plan["plan"]["sources"][plan["plan"]["corpus"]["cases"][0]["id"]][0]
    canonical = f"[{source['id']}:L1-L1]"
    wrapped = f"【{source['id']}:L1-L1】"
    result = await _result(plan, output=lambda index: wrapped if index == 12 else canonical)
    diagnostic = diagnose_result(plan, result, allow_synthetic=True)["diagnostics"]
    selected_grounded = diagnostic["calls"][12]["citations"]
    assert selected_grounded["resolved_markers"] == 1
    assert selected_grounded["noncanonical_markers"] == 1
    assert diagnostic["calls"][11]["citations"]["noncanonical_markers"] == 0


async def test_v2_legacy_citations_do_not_invent_canonical_counts():
    plan = make_plan(_corpus(), protocol_version=VERSION_V2)
    result = await _result(plan)
    diagnostic = diagnose_result(plan, result, allow_synthetic=True)["diagnostics"]
    assert all(call["citations"]["noncanonical_markers"] is None for call in diagnostic["calls"])


async def test_wrong_result_review_and_acceptance_are_refused():
    plan = make_plan(_corpus(V3_CORPUS), protocol_version=VERSION_V3)
    result = await _result(plan)
    review = _review(plan, result)
    acceptance = study_acceptance_report(plan, result, review, allow_synthetic=True)
    other = await _result(plan, output=lambda _index: "Different synthetic scope contents.")
    other_review = _review(plan, other)
    with pytest.raises(ValueError):
        diagnose_result(plan, other, review=review, allow_synthetic=True)
    with pytest.raises(ValueError):
        diagnose_result(plan, other, review=other_review, acceptance=acceptance, allow_synthetic=True)


async def test_malformed_artifacts_and_private_exception_context_are_sanitized(exposed_plan):
    result = await _result(exposed_plan)
    broken = copy.deepcopy(exposed_plan)
    private = "PRIVATE_SOURCE_INPUT_MUST_NOT_APPEAR"
    broken["plan"]["corpus"]["cases"][0]["sources"][0]["name"] = {private: private}
    with pytest.raises(ValueError) as caught:
        diagnose_result(broken, result, allow_synthetic=True)
    formatted = "".join(traceback.format_exception(caught.value))
    assert private not in formatted
    assert "invalid evaluation diagnostic input" in formatted
    for invalid in ({}, {"sha256": "invalid", "report": {"version": "agora-evaluation-6"}}):
        with pytest.raises(ValueError):
            diagnose_result(exposed_plan, invalid, allow_synthetic=True)
    unsupported = copy.deepcopy(exposed_plan)
    unsupported["plan"]["version"] = "agora-evaluation-6"
    with pytest.raises(ValueError):
        diagnose_result(unsupported, result, allow_synthetic=True)
