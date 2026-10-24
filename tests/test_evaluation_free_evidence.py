"""Free evidence/CLI integration uses fake HTTP and synthetic review fixtures."""

import copy
import json
import subprocess
import sys

import httpx
import pytest

from agora.evaluation import make_plan
from agora.evaluation_evidence import validate_execution_evidence
from agora.evaluation_free_evidence import validate_free_canary, validate_free_provider_evidence
from agora.evaluation_free_provider import run_free_quota
from agora.evaluation_review import combine_evidence, make_skeptic_plan
from agora.provenance import content_hash
from scripts.check_evaluation import CORPUS
from tests.test_evaluation_free_provider import completed_canary, reply, reviewed, reviewed_remaining


@pytest.fixture
async def scopes(tmp_path):
    plan = make_plan(json.loads(CORPUS.read_text()))
    canary = await completed_canary(plan, tmp_path / "canary")
    budget = reviewed_remaining(plan, tmp_path / "remaining", canary)
    result = await run_free_quota(
        plan, budget, approval_sha256=budget["sha256"], funding_assumption_accepted=True,
        api_key="synthetic-key", transport=httpx.MockTransport(reply), canary_evidence=canary,
    )
    remaining = {"budget": budget, "result": result,
                 "journal": [json.loads(line) for line in (tmp_path / "remaining" / "calls.jsonl").read_text().splitlines()],
                 "review": reviewed(plan, result)}
    return plan, canary, remaining, tmp_path


@pytest.mark.asyncio
async def test_free_inspection_does_not_open_files_create_paths_or_construct_clients(scopes, monkeypatch):
    plan, canary, _, _ = scopes
    monkeypatch.setattr("pathlib.Path.open", lambda *a, **k: pytest.fail("file opened"))
    monkeypatch.setattr("pathlib.Path.mkdir", lambda *a, **k: pytest.fail("path created"))
    monkeypatch.setattr(httpx, "AsyncClient", lambda **k: pytest.fail("client constructed"))
    checked = validate_free_provider_evidence(
        plan, canary["budget"], canary["result"], canary["journal"], allow_synthetic=True,
    )
    assert checked["submitted_calls"] == 13


@pytest.mark.asyncio
async def test_free_dispatch_and_three_arm_comparison_keep_nominal_usage_distinct(scopes):
    plan, canary, remaining, _ = scopes
    for scope in (canary, remaining):
        summary = validate_execution_evidence(
            plan, scope["budget"], scope["result"], scope["journal"], allow_synthetic=True,
        )
        assert summary["funding_kind"] == "free-starter-quota"
        assert "known_cost_nusd" not in summary
        assert summary["cash_charges_verified"] is False
    comparison = combine_evidence(plan, [canary, remaining], allow_synthetic=True)
    assert comparison["funding_kind"] == "free-starter-quota"
    assert comparison["cash_charges_verified"] is False
    assert [arm["submitted_calls"] for arm in comparison["arms"]] == [8, 48, 48]
    assert [arm["recorded_tokens"] for arm in comparison["arms"]] == [304, 1824, 1824]
    assert all("known_nominal_usage_nusd" in arm and "known_cost_nusd" not in arm for arm in comparison["arms"])
    assert sum(arm["known_nominal_usage_nusd"] for arm in comparison["arms"]) == sum(
        scope["result"]["report"]["budget_accounting"]["known_nominal_usage_nusd"]
        for scope in (canary, remaining)
    )
    with pytest.raises(ValueError):
        combine_evidence(plan, [canary, remaining])
    with pytest.raises(ValueError):
        make_skeptic_plan(plan, [canary, remaining], hypothesis="Fixture only", case_ids=["supported-price"])


@pytest.mark.asyncio
async def test_free_journal_rehashed_forgeries_are_rejected(scopes):
    plan, canary, _, _ = scopes
    for mutate in (
        lambda journal: journal[0].update(key_sha256="0" * 64),
        lambda journal: journal[0].update(funding_assumption_accepted=False),
        lambda journal: journal[1].update(number=True),
        lambda journal: journal[1]["wire_request"].update(temperature=False),
        lambda journal: journal[2].update(nominal_usage_nusd=0),
        lambda journal: journal[1].update(submitted_at="2000-01-01T00:00:00+00:00"),
        lambda journal: journal.pop(2),
    ):
        journal = copy.deepcopy(canary["journal"])
        mutate(journal)
        with pytest.raises(ValueError, match="invalid free evaluation evidence"):
            validate_free_provider_evidence(
                plan, canary["budget"], canary["result"], journal, allow_synthetic=True,
            )
    result = copy.deepcopy(canary["result"])
    journal = copy.deepcopy(canary["journal"])
    result["report"]["budget_accounting"]["cash_charges_verified"] = True
    journal[-1]["cash_charges_verified"] = True
    result["sha256"] = content_hash(result["report"])
    with pytest.raises(ValueError):
        validate_free_provider_evidence(plan, canary["budget"], result, journal, allow_synthetic=True)


@pytest.mark.asyncio
async def test_free_fake_label_and_usage_source_changes_do_not_promote_custom_transport(scopes):
    plan, canary, _, _ = scopes
    result = copy.deepcopy(canary["result"])
    result["report"]["synthetic"] = False
    for call in result["report"]["calls"]:
        call["usage_source"] = "provider"
    result["sha256"] = content_hash(result["report"])
    with pytest.raises(ValueError):
        validate_free_provider_evidence(plan, canary["budget"], result, canary["journal"])


@pytest.mark.asyncio
async def test_free_remaining_hashes_do_not_replace_independent_review(scopes):
    plan, canary, remaining, _ = scopes
    assert validate_free_canary(plan, remaining["budget"], canary, allow_synthetic=True)["submitted_calls"] == 13
    broken = copy.deepcopy(canary)
    broken["review"]["review"]["attestation"]["independent"] = False
    broken["review"]["sha256"] = content_hash(broken["review"]["review"])
    with pytest.raises(ValueError):
        validate_free_canary(plan, remaining["budget"], broken, allow_synthetic=True)
    with pytest.raises(ValueError):
        validate_free_canary(plan, remaining["budget"], canary)


@pytest.mark.asyncio
async def test_free_skeptic_planning_does_not_invent_a_token_cost_bound(scopes, monkeypatch):
    import agora.evaluation_review as review_api

    plan, canary, remaining, _ = scopes
    summary = combine_evidence(plan, [canary, remaining], allow_synthetic=True)
    # Only exercise the post-baseline planning branch. The fixture is synthetic;
    # the public path above still rejects it as an actual reviewed baseline.
    monkeypatch.setattr(review_api, "combine_evidence", lambda *a, **k: {**summary, "synthetic": False})
    proposed = make_skeptic_plan(
        plan, [canary, remaining], hypothesis="Synthetic planning branch only", case_ids=["supported-price"],
    )
    assert proposed["sha256"] == content_hash(proposed["plan"])
    assert proposed["plan"]["marginal_cost_upper_bound_nusd"] is None
    assert "unknown" in proposed["plan"]["marginal_cost_basis"]
    assert proposed["plan"]["live_enabled"] is False


@pytest.mark.asyncio
async def test_free_inspection_and_comparison_cli_use_explicit_tagged_contract(scopes):
    _, canary, remaining, folder = scopes
    for name, scope in (("canary", canary), ("remaining", remaining)):
        (folder / (name + "-review.json")).write_text(json.dumps(scope["review"]))
    command = [sys.executable, "-m", "scripts.evaluate"]
    repo = CORPUS.parents[1]
    inspected = subprocess.run(
        command + ["inspect-run", "--directory", str(folder / "canary"), "--allow-synthetic"],
        cwd=repo, capture_output=True, text=True,
    )
    assert inspected.returncode == 0, inspected.stderr
    summary = json.loads(inspected.stdout)
    assert summary["funding_kind"] == "free-starter-quota" and "known_cost_nusd" not in summary
    compared = subprocess.run(command + [
        "compare", "--canary", str(folder / "canary"), "--canary-review", str(folder / "canary-review.json"),
        "--remaining", str(folder / "remaining"), "--remaining-review", str(folder / "remaining-review.json"),
        "--output", str(folder / "comparison.json"), "--allow-synthetic",
    ], cwd=repo, capture_output=True, text=True)
    assert compared.returncode == 0, compared.stderr
    summary = json.loads((folder / "comparison.json").read_text())
    assert summary["funding_kind"] == "free-starter-quota"
    assert all("known_cost_nusd" not in arm for arm in summary["arms"])
