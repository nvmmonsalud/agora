"""Offline compatibility and resource-contract tests for protocol V2."""

import copy
import json

import pytest

from agora.evaluation import (
    VERSION, VERSION_V2, Completion, execute_plan, make_plan, validate_plan,
)
from agora.evaluation_budget import draft_budget
from agora.evaluation_failures import EvaluationAnswerFailure
from agora.evaluation_free_budget import (
    VERSION_V2 as FREE_VERSION_V2, draft_free_budget, read_free_budget,
)
from agora.provenance import content_hash
from scripts.check_evaluation import CORPUS


@pytest.fixture
def corpus():
    return json.loads(CORPUS.read_text(encoding="utf-8"))


def test_v1_default_digest_and_limits_remain_frozen(corpus):
    plan = make_plan(corpus)
    assert VERSION == "agora-evaluation-1"
    assert plan["sha256"] == "d5e75ee4b1905b25d940b93674f2bc2c45ed99d916f7f10927c07c41b6cf928e"
    assert validate_plan(plan) == plan["plan"]
    assert type(plan["plan"]["limits"]["call_timeout"]) is float
    assert type(plan["plan"]["limits"]["batch_timeout"]) is float


def test_v2_plan_has_explicit_policy_and_equal_aggregate_allowances(corpus):
    envelope = make_plan(corpus, protocol_version=VERSION_V2)
    plan = validate_plan(envelope)
    assert plan["protocol"]["reasoning_policy"] == "provider-default"
    assert plan["protocol"]["finish_policy"] == "require-stop"
    assert plan["protocol"]["single_output_tokens"] == 12288
    assert plan["protocol"]["council_call_output_tokens"] == 2048
    assert plan["limits"]["max_requested_output_tokens"] == 294912
    assert plan["limits"]["call_timeout"] == 120.0
    assert plan["limits"]["batch_timeout"] == 2700.0
    assert plan["limits"]["recorded_token_stop"] == 500000
    cases = plan["corpus"]["cases"]
    assert plan["limits"]["max_requested_output_tokens"] // len(cases) == 36864
    assert 7 * 36864 == 258048
    assert 8 * 36864 == 294912
    with pytest.raises(ValueError):
        make_plan(corpus, protocol_version="unknown")


def test_v2_free_budgets_derive_scope_ceiling_and_reject_crossed_protocol(corpus, tmp_path):
    v1 = make_plan(corpus)
    v2 = make_plan(corpus, protocol_version=VERSION_V2)
    canary = draft_free_budget(v2, tmp_path / "v2-canary")
    remaining = draft_free_budget(v2, tmp_path / "v2-remaining", stage="remaining")
    assert canary["budget"]["version"] == FREE_VERSION_V2
    assert canary["budget"]["max_requested_output_tokens"] == 36864
    assert remaining["budget"]["max_requested_output_tokens"] == 258048
    assert read_free_budget(v2, canary).case_ids == canary["budget"]["case_ids"]
    with pytest.raises(ValueError):
        draft_budget(v2, tmp_path / "paid")
    crossed = copy.deepcopy(canary)
    crossed["budget"]["plan_sha256"] = v1["sha256"]
    crossed["sha256"] = content_hash(crossed["budget"])
    with pytest.raises(ValueError):
        read_free_budget(v1, crossed)
    for field, bad_value in (("max_calls", 14), ("max_requested_output_tokens", 36865)):
        mutated = copy.deepcopy(canary)
        mutated["budget"][field] = bad_value
        mutated["sha256"] = content_hash(mutated["budget"])
        with pytest.raises(ValueError):
            read_free_budget(v2, mutated)
    aliased = copy.deepcopy(canary)
    aliased["budget"]["max_calls"] = 13.0
    aliased["sha256"] = content_hash(aliased["budget"])
    with pytest.raises(ValueError):
        read_free_budget(v2, aliased)


@pytest.mark.asyncio
async def test_known_usage_from_failed_answer_is_recorded_without_partial_selection(corpus):
    plan = make_plan(corpus, protocol_version=VERSION_V2)
    seen = 0

    async def complete(_request):
        nonlocal seen
        seen += 1
        if seen == 1:
            return Completion("Synthetic completed answer", 300, 323, 623, "stop")
        raise EvaluationAnswerFailure(
            "length_truncated_answer", prompt_tokens=400, completion_tokens=391,
            total_tokens=791,
        )

    result = await execute_plan(plan, complete, synthetic=True, case_ids=["supported-price"])
    report = result["report"]
    assert report["status"] == "stopped"
    assert report["submitted_calls"] == 2
    assert report["recorded_tokens"] == 1414
    assert report["usage_incomplete_calls"] == 0
    failed = report["calls"][1]
    assert failed["status"] == "failed"
    assert failed["usage"]["total_tokens"] == 791
    assert failed["usage_source"] == "synthetic"
    assert failed["text"] is None and failed["response_sha256"] is None
    council = next(answer for answer in report["answers"] if answer["mode"] == "ordinary-council")
    assert council["selected_call"] is None and council["citations"] is None


@pytest.mark.asyncio
async def test_v2_length_completion_keeps_usage_once_and_never_selects_partial_text(corpus):
    plan = make_plan(corpus, protocol_version=VERSION_V2)

    async def complete(_request):
        return Completion("partial answer", 400, 391, 791, "length")

    result = await execute_plan(plan, complete, synthetic=True, case_ids=["supported-price"])
    report = result["report"]
    assert report["submitted_calls"] == 1
    assert report["recorded_tokens"] == 791
    assert report["usage_incomplete_calls"] == 0
    call = report["calls"][0]
    assert call["status"] == "failed" and call["error"] == "length_truncated_answer"
    assert call["text"] is None and call["response_sha256"] is None
    assert report["answers"][0]["selected_call"] is None


@pytest.mark.asyncio
async def test_finish_reason_is_auditable_only_in_v2_call_records(corpus):
    async def complete(_request):
        return Completion("Synthetic complete answer", 12, 8, 20, "stop")

    v1 = await execute_plan(make_plan(corpus), complete, synthetic=True, case_ids=["supported-price"])
    v2 = await execute_plan(
        make_plan(corpus, protocol_version=VERSION_V2), complete,
        synthetic=True, case_ids=["supported-price"],
    )
    assert all("finish_reason" not in call for call in v1["report"]["calls"])
    assert all(call["finish_reason"] == "stop" for call in v2["report"]["calls"])
