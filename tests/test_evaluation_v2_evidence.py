"""Synthetic V2 protocol/provider/evidence integration; no live artifacts."""

import copy
import json
import subprocess
import sys

import httpx
import pytest

from agora.evaluation import VERSION_V2, make_plan
from agora.evaluation_evidence import validate_completed_result, validate_execution_evidence
from agora.evaluation_free_evidence import validate_free_provider_evidence
from agora.evaluation_free_provider import run_free_quota
from agora.evaluation_review import combine_evidence, make_skeptic_plan
from agora.provenance import content_hash
from scripts.check_evaluation import CORPUS
from tests.test_evaluation_free_provider import completed_canary, reply, reviewed, reviewed_remaining


@pytest.fixture
async def scopes(tmp_path):
    plan = make_plan(json.loads(CORPUS.read_text()), protocol_version=VERSION_V2)
    canary = await completed_canary(plan, tmp_path / "canary")
    budget = reviewed_remaining(plan, tmp_path / "remaining", canary)
    result = await run_free_quota(
        plan, budget, approval_sha256=budget["sha256"], funding_assumption_accepted=True,
        api_key="synthetic-key", transport=httpx.MockTransport(reply), canary_evidence=canary,
    )
    remaining = {"budget": budget, "result": result,
                 "journal": [json.loads(line) for line in (tmp_path / "remaining" / "calls.jsonl").read_text().splitlines()],
                 "review": reviewed(plan, result)}
    return plan, canary, remaining


@pytest.mark.asyncio
async def test_complete_v2_scopes_validate_and_preserve_equal_requested_output(scopes):
    plan, canary, remaining = scopes
    assert [scope["result"]["report"]["submitted_calls"] for scope in (canary, remaining)] == [13, 91]
    assert [scope["result"]["report"]["budget_accounting"]["requested_output_tokens"]
            for scope in (canary, remaining)] == [36864, 258048]
    for scope in (canary, remaining):
        summary = validate_execution_evidence(
            plan, scope["budget"], scope["result"], scope["journal"], allow_synthetic=True,
        )
        assert summary["funding_kind"] == "free-starter-quota"
        assert all(call["finish_reason"] == "stop" for call in scope["result"]["report"]["calls"])
    for mode in ("single-model", "ordinary-council", "grounded-council"):
        assert sum(call["request"]["max_tokens"]
                   for scope in (canary, remaining) for call in scope["result"]["report"]["calls"]
                   if call["mode"] == mode) == 98304
    summary = combine_evidence(plan, [canary, remaining], allow_synthetic=True)
    assert [arm["submitted_calls"] for arm in summary["arms"]] == [8, 48, 48]
    assert all("known_nominal_usage_nusd" in arm and "known_cost_nusd" not in arm for arm in summary["arms"])
    with pytest.raises(ValueError):
        combine_evidence(plan, [canary, remaining])


@pytest.mark.asyncio
async def test_v2_finish_policy_is_checked_in_results_and_provider_journal(scopes):
    plan, canary, _ = scopes
    result = copy.deepcopy(canary["result"])
    result["report"]["calls"][0]["finish_reason"] = "length"
    result["sha256"] = content_hash(result["report"])
    with pytest.raises(ValueError):
        validate_completed_result(plan, result, allow_synthetic=True)
    journal = copy.deepcopy(canary["journal"])
    journal[2]["response"]["choices"][0]["finish_reason"] = "length"
    with pytest.raises(ValueError):
        validate_free_provider_evidence(plan, canary["budget"], canary["result"], journal, allow_synthetic=True)


@pytest.mark.asyncio
async def test_v2_skeptic_proposal_inherits_reasoning_headroom_without_cash_bound(scopes, monkeypatch):
    import agora.evaluation_review as review_api
    plan, canary, remaining = scopes
    summary = combine_evidence(plan, [canary, remaining], allow_synthetic=True)
    # Exercise only planning arithmetic; public real-baseline gating still rejects
    # these synthetic fixtures, as checked above.
    monkeypatch.setattr(review_api, "combine_evidence", lambda *a, **k: {**summary, "synthetic": False})
    proposed = make_skeptic_plan(plan, [canary, remaining], hypothesis="Synthetic fixture only", case_ids=["supported-price"])
    assert proposed["plan"]["output_tokens_each"] == 2048
    assert proposed["plan"]["max_requested_output_tokens"] == 4096
    assert proposed["plan"]["marginal_cost_upper_bound_nusd"] is None
    assert proposed["plan"]["live_enabled"] is False


def test_offline_fake_cli_completes_v2_with_explicit_finish_metadata(tmp_path):
    plan = make_plan(json.loads(CORPUS.read_text()), protocol_version=VERSION_V2)
    plan_path = tmp_path / "plan.json"
    plan_path.write_text(json.dumps(plan))
    output = tmp_path / "fake"
    process = subprocess.run(
        [sys.executable, "-m", "scripts.evaluate", "fake", "--plan", str(plan_path), "--output", str(output)],
        cwd=CORPUS.parents[1], capture_output=True, text=True,
    )
    assert process.returncode == 0, process.stderr
    summary = json.loads(process.stdout)
    assert summary["synthetic"] is True and summary["status"] == "completed"
    assert summary["submitted_calls"] == 104
    result = json.loads((output / "results.json").read_text())
    assert validate_completed_result(plan, result, allow_synthetic=True)["submitted_calls"] == 104
