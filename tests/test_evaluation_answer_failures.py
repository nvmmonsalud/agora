"""Synthetic-only checks for sanitized evaluation answer failures."""

import hashlib
import json

import httpx
import pytest

from agora.evaluation import VERSION_V2, make_plan
from agora.evaluation_failures import EvaluationAnswerFailure
from agora.evaluation_free_budget import draft_free_budget, seal_free_budget, utc_now
from agora.evaluation_free_provider import run_free_quota
from scripts.check_evaluation import CORPUS


@pytest.mark.parametrize("reason", [
    "invalid_answer", "empty_final_answer", "empty_final_at_output_limit",
    "length_truncated_answer", "unexpected_finish_reason", "response_too_large",
    "reported_output_overrun",
])
def test_failure_exposes_only_finite_reason_and_coherent_usage(reason):
    failure = EvaluationAnswerFailure(
        reason, prompt_tokens=623, completion_tokens=791, total_tokens=1414,
    )
    assert failure.reason == reason
    assert (failure.prompt_tokens, failure.completion_tokens, failure.total_tokens) == (623, 791, 1414)
    assert "SECRET" not in repr(failure)


def test_unknown_reason_and_invalid_usage_normalize_to_safe_unknowns():
    failure = EvaluationAnswerFailure(
        "SECRET provider message", prompt_tokens=True, completion_tokens=-1, total_tokens=0,
    )
    assert failure.reason == "invalid_answer"
    assert failure.prompt_tokens is failure.completion_tokens is failure.total_tokens is None
    partial = EvaluationAnswerFailure("empty_final_answer", prompt_tokens=623, completion_tokens=None)
    assert partial.prompt_tokens is partial.completion_tokens is partial.total_tokens is None


def _ready_budget(plan, directory):
    key = "synthetic-key"
    envelope = draft_free_budget(plan, directory, stage="canary")
    payload = envelope["budget"]
    payload.update(
        free_plan_verified=True, zero_purchased_balance_verified=True,
        auto_reload_off_verified=True, account_evidence_reference="synthetic-private-ref",
        account_evidence_sha256="a" * 64, verified_at=utc_now().isoformat(),
        key_account_binding_verified=True, key_sha256=hashlib.sha256(key.encode()).hexdigest(),
        key_binding_evidence_reference="synthetic-key-binding-ref",
        key_binding_evidence_sha256="b" * 64,
    )
    for model in payload["models"].values():
        model.update(starter_access_verified=True, availability_reference="synthetic-availability",
                     nominal_rates_verified=True, nominal_rate_reference="synthetic-rates")
    return seal_free_budget(payload), key


@pytest.mark.asyncio
@pytest.mark.parametrize("finish,text,reason", [
    ("length", "", "empty_final_at_output_limit"),
    ("length", "partial visible answer", "length_truncated_answer"),
    ("stop", "", "empty_final_answer"),
    ("tool_calls", "visible", "unexpected_finish_reason"),
    (None, "visible", "unexpected_finish_reason"),
])
async def test_v2_finish_failures_keep_known_usage_and_never_select_text(
        tmp_path, finish, text, reason):
    plan = make_plan(json.loads(CORPUS.read_text()), protocol_version=VERSION_V2)
    budget, key = _ready_budget(plan, tmp_path / "run")
    calls = []

    def handler(request):
        calls.append(request)
        wire = json.loads(request.content)
        body = {
            "model": wire["model"],
            "choices": [{"message": {"content": text}, "finish_reason": finish}],
            "usage": {"prompt_tokens": 623, "completion_tokens": 791, "total_tokens": 1414},
        }
        return httpx.Response(200, json=body)

    result = await run_free_quota(
        plan, budget, approval_sha256=budget["sha256"],
        funding_assumption_accepted=True, api_key=key,
        transport=httpx.MockTransport(handler),
    )
    report = result["report"]
    failed = report["calls"][0]
    assert len(calls) == report["submitted_calls"] == 1
    assert json.loads(calls[0].content)["max_tokens"] == 12288
    assert report["status"] == "stopped" and report["stop_reason"] == reason
    assert failed["status"] == "failed" and failed["error"] == reason
    assert failed["text"] is None and failed["response_sha256"] is None
    assert failed["usage"] == {"prompt_tokens": 623, "completion_tokens": 791, "total_tokens": 1414}
    assert failed["usage_source"] == "synthetic"
    assert report["recorded_tokens"] == 1414 and report["usage_incomplete_calls"] == 0
    assert all(answer["selected_call"] is None for answer in report["answers"])
    journal = [json.loads(line) for line in (tmp_path / "run" / "calls.jsonl").read_text().splitlines()]
    stopped = next(event for event in journal if event["event"] == "stopped")
    assert stopped["response"]["choices"][0]["message"]["content"] == text
    assert stopped["nominal_usage_nusd"] > 0


@pytest.mark.asyncio
async def test_v1_keeps_length_finish_compatibility(tmp_path):
    plan = make_plan(json.loads(CORPUS.read_text()))
    budget, key = _ready_budget(plan, tmp_path / "run")
    requests = []

    def handler(request):
        requests.append(request)
        wire = json.loads(request.content)
        return httpx.Response(200, json={
            "model": wire["model"],
            "choices": [{"message": {"content": "Synthetic complete answer"}, "finish_reason": "length"}],
            "usage": {"prompt_tokens": 623, "completion_tokens": 791, "total_tokens": 1414},
        })

    result = await run_free_quota(
        plan, budget, approval_sha256=budget["sha256"],
        funding_assumption_accepted=True, api_key=key,
        transport=httpx.MockTransport(handler),
    )
    report = result["report"]
    assert json.loads(requests[0].content)["max_tokens"] == 3072
    assert report["calls"][0]["status"] == "completed"
    assert report["calls"][0]["text"] == "Synthetic complete answer"


@pytest.mark.asyncio
async def test_v2_accepts_exact_stop_finish_and_completes_synthetic_case(tmp_path):
    plan = make_plan(json.loads(CORPUS.read_text()), protocol_version=VERSION_V2)
    budget, key = _ready_budget(plan, tmp_path / "run")

    def handler(request):
        wire = json.loads(request.content)
        return httpx.Response(200, json={
            "model": wire["model"],
            "choices": [{"message": {"content": "Synthetic complete answer"}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 623, "completion_tokens": 791, "total_tokens": 1414},
        })

    result = await run_free_quota(
        plan, budget, approval_sha256=budget["sha256"],
        funding_assumption_accepted=True, api_key=key,
        transport=httpx.MockTransport(handler),
    )
    report = result["report"]
    assert report["status"] == "completed" and report["submitted_calls"] == 13
    assert all(call["status"] == "completed" for call in report["calls"])
