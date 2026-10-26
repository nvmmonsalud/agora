"""Offline candidate mechanics, not evidence of changed model behavior."""

import copy
import json
import subprocess
import sys

import httpx
import pytest

from agora.evaluation import VERSION_V2, VERSION_V3, Completion, execute_plan, make_plan
from agora.evaluation_budget import draft_budget
from agora.evaluation_evidence import validate_completed_result
from agora.evaluation_free_budget import draft_free_budget, read_free_budget
from agora.evaluation_free_provider import FreeQuotaOllama
from agora.evaluation_provider import BudgetedOllama
from agora.evaluation_review import make_review, validate_review
from agora.provenance import content_hash
from scripts.check_evaluation import CORPUS


def corpus():
    return json.loads(CORPUS.read_text())


@pytest.mark.asyncio
async def test_failure_shaped_cjk_reference_stays_raw_and_explicitly_noncanonical():
    candidate = make_plan(corpus(), protocol_version=VERSION_V3)
    legacy = make_plan(corpus(), protocol_version=VERSION_V2)
    sid = candidate["plan"]["sources"]["unicode-newlines"][0]["id"]
    raw = f"Synthetic venue statement: Tokyo【{sid}:L1-L1】."

    async def fake(_request):
        return Completion(raw, 12, 8, 20, "stop")

    result = await execute_plan(candidate, fake, synthetic=True, case_ids=["unicode-newlines"])
    historical = await execute_plan(legacy, fake, synthetic=True, case_ids=["unicode-newlines"])
    validate_completed_result(candidate, result, allow_synthetic=True)
    assert all(call["text"] == raw for call in result["report"]["calls"])
    for answer in result["report"]["answers"]:
        report = answer["citations"]
        assert report["version"] == 2 and report["resolved_count"] == 1
        assert report["noncanonical_marker_count"] == 1
        assert report["items"][0]["marker"] == f"【{sid}:L1-L1】"
        assert report["items"][0]["marker_syntax"] == "cjk-brackets"
    assert all(a["citations"]["status"] == "no_citations" for a in historical["report"]["answers"])
    assert all("noncanonical_marker_count" not in a["citations"] for a in historical["report"]["answers"])
    assert result["report"]["quality_evaluated"] is False
    review = make_review(candidate, result)
    assert all(value is None for row in review["review"]["answers"] for value in row["verdicts"].values())
    with pytest.raises(ValueError):
        validate_review(candidate, result, review, allow_synthetic=True)

    forged = copy.deepcopy(result)
    forged["report"]["answers"][0]["citations"]["items"][0]["marker_syntax"] = "canonical"
    forged["sha256"] = content_hash(forged["report"])
    with pytest.raises(ValueError):
        validate_completed_result(candidate, forged, allow_synthetic=True)


def test_candidate_live_budget_paths_fail_before_clients_or_run_directories(tmp_path, monkeypatch):
    candidate = make_plan(corpus(), protocol_version=VERSION_V3)
    legacy_paid = draft_budget(make_plan(corpus()), tmp_path / "paid")
    legacy_free = draft_free_budget(make_plan(corpus(), protocol_version=VERSION_V2), tmp_path / "free")
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: pytest.fail("HTTP client constructed"))
    with pytest.raises(ValueError, match="protocol 1 only"):
        draft_budget(candidate, tmp_path / "new-paid")
    with pytest.raises(ValueError, match="offline candidate only"):
        draft_free_budget(candidate, tmp_path / "new-free")
    with pytest.raises(ValueError, match="offline candidate only"):
        read_free_budget(candidate, legacy_free)
    with pytest.raises(ValueError, match="protocol 1 only"):
        BudgetedOllama(candidate, legacy_paid, approval_sha256=legacy_paid["sha256"], counters={}, api_key="synthetic")
    with pytest.raises(ValueError, match="offline candidate only"):
        FreeQuotaOllama(candidate, legacy_free, approval_sha256=legacy_free["sha256"],
                        funding_assumption_accepted=True, api_key="synthetic")
    assert not any((tmp_path / name).exists() for name in ("paid", "free", "new-paid", "new-free"))


def test_candidate_cli_plan_fake_and_unscored_export_round_trip(tmp_path):
    command = [sys.executable, "-m", "scripts.evaluate"]
    plan_path = tmp_path / "candidate-plan.json"
    created = subprocess.run(command + ["plan", "--protocol-version", VERSION_V3, "--output", str(plan_path)],
                             cwd=CORPUS.parents[1], capture_output=True, text=True)
    assert created.returncode == 0, created.stderr
    envelope = json.loads(plan_path.read_text())
    assert envelope["sha256"] == "a030068fff72fa233f2261eb6ec2c33be11a3b1d2d4d312a8a7b7ee3ea1533d6"
    output = tmp_path / "synthetic-output"
    completed = subprocess.run(command + ["fake", "--plan", str(plan_path), "--output", str(output)],
                               cwd=CORPUS.parents[1], capture_output=True, text=True)
    assert completed.returncode == 0, completed.stderr
    summary = json.loads(completed.stdout)
    assert summary["status"] == "completed" and summary["submitted_calls"] == 104
    assert summary["synthetic"] is True and summary["quality_evaluated"] is False
    result = json.loads((output / "results.json").read_text())
    validate_completed_result(envelope, result, allow_synthetic=True)
    assert all(call["finish_reason"] == "stop" for call in result["report"]["calls"])
    exported = json.loads((output / "review.json").read_text())
    assert exported["status"] == "unreviewed"
    assert all(rating["verdict"] is None for row in exported["items"] for rating in row["ratings"].values())
