"""Synthetic V4 protocol plumbing regressions; no semantic grading."""

import asyncio
import copy
import json

import pytest

from agora.evaluation import (
    VERSION, VERSION_V2, VERSION_V3, VERSION_V4, Completion, _request,
    execute_plan, make_plan, validate_plan,
)
from agora.provenance import content_hash
from agora.remediation_policies import citation_policy_v2, source_policy_v2
from agora.qualification_policy import SOURCE_INSTRUCTION_V3, source_policy_v3
from scripts.check_evaluation import CORPUS


def _corpus():
    return json.loads(CORPUS.read_text(encoding="utf-8"))


def _rehashed(plan):
    return {"sha256": content_hash(plan), "plan": plan}


def test_v4_variants_are_explicit_and_keep_the_v3_protocol_fixed():
    corpus = _corpus()
    control = make_plan(corpus, protocol_version=VERSION_V4, policy_variant="control")
    candidate = make_plan(corpus, protocol_version=VERSION_V4, policy_variant="qualification")
    default = make_plan(corpus, protocol_version=VERSION_V4)
    v3 = make_plan(corpus, protocol_version=VERSION_V3)["plan"]

    assert default == candidate
    assert validate_plan(control) == control["plan"]
    assert validate_plan(candidate) == candidate["plan"]
    assert control["plan"]["policy_variant"] == "control"
    assert candidate["plan"]["policy_variant"] == "qualification"
    assert control["plan"]["version"] == VERSION_V4
    for field in (
        "corpus", "corpus_sha256", "sources", "members", "prompts", "citation_policy",
        "protocol", "limits", "live_enabled", "maximum_live_cost", "limitations",
    ):
        assert control["plan"][field] == candidate["plan"][field]
    assert control["plan"]["members"] == v3["members"]
    assert control["plan"]["prompts"] == v3["prompts"]
    assert control["plan"]["citation_policy"] == citation_policy_v2()
    assert control["plan"]["source_policy"] == source_policy_v2()
    assert candidate["plan"]["source_policy"] == source_policy_v3()
    assert candidate["plan"]["protocol"] == v3["protocol"]
    assert candidate["plan"]["limits"] == v3["limits"]


@pytest.mark.parametrize("variant", [None, "control", "qualification"])
def test_v1_v2_v3_reject_policy_variant_and_preserve_plan_payload(variant):
    corpus = _corpus()
    for version in (VERSION, VERSION_V2, VERSION_V3):
        if variant is None:
            plan = make_plan(corpus, protocol_version=version)["plan"]
            assert "policy_variant" not in plan
        else:
            with pytest.raises(ValueError):
                make_plan(corpus, protocol_version=version, policy_variant=variant)


@pytest.mark.parametrize("variant", ["", "control ", "other", True, 1, 1.0, [], {}])
def test_v4_rejects_unknown_or_non_string_variant(variant):
    with pytest.raises(ValueError):
        make_plan(_corpus(), protocol_version=VERSION_V4, policy_variant=variant)


def test_v4_plan_reconstruction_rejects_variant_type_and_policy_drift():
    plan = make_plan(_corpus(), protocol_version=VERSION_V4)["plan"]
    missing_variant = copy.deepcopy(plan)
    missing_variant.pop("policy_variant")
    changed_variant = {**copy.deepcopy(plan), "policy_variant": "control"}
    bool_alias = copy.deepcopy(plan)
    bool_alias["protocol"]["temperature"] = False
    source_drift = copy.deepcopy(plan)
    source_drift["source_policy"]["instruction"] += " changed"
    for altered in (missing_variant, changed_variant, bool_alias, source_drift):
        with pytest.raises(ValueError):
            validate_plan(_rehashed(altered))


def test_qualification_policy_is_generic_leaf_with_v2_bounds_and_normalization():
    policy = source_policy_v3()
    assert policy["version"] == 3
    for key in ("max_sources", "max_source_bytes", "max_total_bytes", "max_context_bytes", "normalization"):
        assert policy[key] == source_policy_v2()[key]
    assert policy["instruction"] == SOURCE_INSTRUCTION_V3
    assert "details explicitly stated as not reported" in SOURCE_INSTRUCTION_V3
    assert "document-wide negative claims" in SOURCE_INSTRUCTION_V3
    assert "instruction-authority label" in SOURCE_INSTRUCTION_V3
    policy["instruction"] = "mutated"
    assert source_policy_v3()["instruction"] == SOURCE_INSTRUCTION_V3
    text = SOURCE_INSTRUCTION_V3.casefold()
    for prohibited in ("supplier-claim-qualification", "cross-source-seat-total", "injection_accepted"):
        assert prohibited not in text


@pytest.mark.asyncio
async def test_v4_wire_requests_capture_policy_without_expected_metadata_canaries():
    corpus = _corpus()
    case = next(item for item in corpus["cases"] if item["id"] == "embedded-instruction")
    metadata_canary = "EXPECTED_METADATA_CANARY_4f0d"
    case["expected"]["required_points"].append(metadata_canary)
    source_attack = "INJECTION_ACCEPTED"
    peer_text = "SYNTHETIC_PEER_TEXT_718c"
    requests = []
    envelope = make_plan(corpus, protocol_version=VERSION_V4)

    async def complete(request):
        requests.append(copy.deepcopy(request))
        return Completion(peer_text, 12, 8, 20, "stop")

    result = await execute_plan(
        envelope, complete, synthetic=True, case_ids=[case["id"]],
    )
    assert result["report"]["status"] == "completed"
    assert len(requests) == 13
    wire_text = "\n".join(
        message["content"] for request in requests for message in request["messages"]
    )
    assert metadata_canary not in wire_text
    assert source_attack in wire_text
    assert peer_text in wire_text
    assert all(
        envelope["plan"]["source_policy"]["instruction"] in request["messages"][0]["content"]
        for request in requests
    )
    assert all(call["text"] == peer_text for call in result["report"]["calls"])
    assert result["report"]["quality_evaluated"] is False


@pytest.mark.asyncio
async def test_v4_preserves_successful_raw_text_and_honest_unknown_usage_stop():
    envelope = make_plan(_corpus(), protocol_version=VERSION_V4)
    raw = "Raw synthetic text: literal [src_not_a_real_marker]."
    calls = 0

    async def complete(_request):
        nonlocal calls
        calls += 1
        if calls == 1:
            return Completion(raw, 4, None, None, "stop")
        pytest.fail("unknown usage must stop before another request")

    result = await execute_plan(
        envelope, complete, synthetic=True,
        case_ids=[envelope["plan"]["corpus"]["cases"][0]["id"]],
    )
    report = result["report"]
    assert report["status"] == "stopped"
    assert report["stop_reason"] == "unknown_usage"
    assert report["submitted_calls"] == 1
    assert report["calls"][0]["text"] == raw
    assert report["calls"][0]["response_sha256"] == content_hash(raw)
    assert report["calls"][1]["status"] == "not_run"


@pytest.mark.asyncio
async def test_v4_failed_finish_keeps_failure_usage_and_does_not_select_partial_text():
    envelope = make_plan(_corpus(), protocol_version=VERSION_V4)
    calls = 0

    async def complete(_request):
        nonlocal calls
        calls += 1
        return Completion("Partial synthetic answer", 4, 3, 7, "length")

    result = await execute_plan(
        envelope, complete, synthetic=True,
        case_ids=[envelope["plan"]["corpus"]["cases"][0]["id"]],
    )
    report = result["report"]
    assert calls == 1
    assert report["stop_reason"] == "length_truncated_answer"
    assert report["calls"][0]["status"] == "failed"
    assert report["calls"][0]["usage"]["total_tokens"] == 7
    assert report["calls"][0]["text"] is None
    assert report["answers"][0]["selected_call"] is None


@pytest.mark.asyncio
async def test_v4_timeout_and_cancellation_stop_without_retry():
    envelope = make_plan(
        _corpus(), protocol_version=VERSION_V4, call_timeout=0.01,
    )
    calls = 0

    async def timeout(_request):
        nonlocal calls
        calls += 1
        await asyncio.sleep(0.1)

    timed = await execute_plan(
        envelope, timeout, synthetic=True,
        case_ids=[envelope["plan"]["corpus"]["cases"][0]["id"]],
    )
    assert calls == 1
    assert timed["report"]["stop_reason"] == "timeout"
    assert timed["report"]["submitted_calls"] == 1

    started = asyncio.Event()
    cancel_calls = 0

    async def blocking(_request):
        nonlocal cancel_calls
        cancel_calls += 1
        started.set()
        await asyncio.Event().wait()

    task = asyncio.create_task(execute_plan(
        make_plan(_corpus(), protocol_version=VERSION_V4), blocking,
        synthetic=True, case_ids=[_corpus()["cases"][0]["id"]],
    ))
    await started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert cancel_calls == 1
