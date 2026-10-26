"""Offline contract tests for the separate free-quota budget."""

from datetime import timedelta
import json

import pytest

from agora.evaluation import make_plan
from agora.evaluation_free_budget import (
    FUNDING_ASSUMPTION,
    draft_free_budget,
    free_preflight,
    read_free_budget,
    seal_free_budget,
    utc_now,
)
from agora.provenance import content_hash
from scripts.check_evaluation import CORPUS
from scripts.evaluate import main


@pytest.fixture
def plan():
    return make_plan(json.loads(CORPUS.read_text()))


def verified(plan, directory, *, stage="canary", now=None, **updates):
    now = now or utc_now()
    envelope = draft_free_budget(plan, directory, stage=stage, now=now - timedelta(minutes=1))
    payload = envelope["budget"]
    payload.update(
        free_plan_verified=True,
        zero_purchased_balance_verified=True,
        auto_reload_off_verified=True,
        account_evidence_reference="Synthetic test claim only",
        account_evidence_sha256="a" * 64,
        verified_at=(now - timedelta(minutes=1)).isoformat(),
        key_account_binding_verified=True,
        key_sha256="b" * 64,
        key_binding_evidence_reference="Synthetic test key binding only",
        key_binding_evidence_sha256="c" * 64,
    )
    for model in payload["models"].values():
        model.update(
            starter_access_verified=True,
            availability_reference="Synthetic test availability claim",
            nominal_rates_verified=True,
            nominal_rate_reference="Synthetic test nominal rate claim",
        )
    payload.update(updates)
    return seal_free_budget(payload)


def test_draft_fixed_canary_and_remaining_scopes_are_blocked(plan, tmp_path):
    canary = draft_free_budget(plan, tmp_path / "canary")
    remaining = draft_free_budget(plan, tmp_path / "remaining", stage="remaining")
    first = [case["id"] for case in plan["plan"]["corpus"]["cases"]]
    assert canary["budget"]["case_ids"] == first[:1]
    assert canary["budget"]["max_calls"] == 13
    assert canary["budget"]["max_requested_output_tokens"] == 9216
    assert remaining["budget"]["case_ids"] == first[1:]
    assert remaining["budget"]["max_calls"] == 91
    assert remaining["budget"]["max_requested_output_tokens"] == 64512
    for draft in (canary, remaining):
        report = free_preflight(plan, draft)
        assert not report["ready"]
        assert report["model_calls"] == 0 and report["account_accessed"] is False
        assert report["additional_purchase_nusd"] == 0
        assert report["provider_cash_hard_cap_verified"] is False
        assert report["input_token_bound_verified"] is False
        assert report["reasoning_output_bound_verified"] is False
        assert "free_plan_unverified" in report["blockers"]
        assert not (tmp_path / "canary").exists()


def test_ready_preflight_has_claimed_account_gates_but_keeps_unknowns_explicit(plan, tmp_path):
    now = utc_now()
    budget = verified(plan, tmp_path / "run", now=now)
    report = free_preflight(plan, budget, now=now)
    assert report["ready"]
    assert report["stage"] == "canary" and report["max_calls"] == 13
    assert report["run_directory_exists"] is False
    assert report["expected_additional_cash_nusd"] == 0
    assert report["nominal_usage_is_cash_charge"] is False
    assert report["assurances"]["provider_cash_cap"]
    assert "not verified" in report["assurances"]["additional_cash"]
    assert budget["budget"]["funding_assumption"] == FUNDING_ASSUMPTION


def test_expiry_and_verification_freshness_block(plan, tmp_path):
    now = utc_now()
    budget = verified(plan, tmp_path / "run", now=now)
    stale = free_preflight(plan, budget, now=now + timedelta(hours=2))
    assert not stale["ready"]
    assert "verification_stale_or_expired" in stale["blockers"]
    expired = budget["budget"].copy()
    expired["expires_at"] = (now - timedelta(seconds=1)).isoformat()
    assert "budget_expired" in free_preflight(plan, seal_free_budget(expired), now=now)["blockers"]


@pytest.mark.parametrize(("field", "value"), [
    ("max_calls", True), ("max_calls", 13.0),
    ("additional_purchase_nusd", False), ("expected_additional_cash_nusd", 0.0),
    ("provider_cash_hard_cap_verified", 0),
    ("approval_requires_explicit_funding_assumption_acceptance", 1),
])
def test_literal_bool_integer_aliases_are_rejected(plan, tmp_path, field, value):
    payload = draft_free_budget(plan, tmp_path / "run")["budget"]
    payload[field] = value
    with pytest.raises(ValueError):
        seal_free_budget(payload)


@pytest.mark.parametrize("change", ["scope", "plan", "wire", "rate", "unknown-field", "canary-digest"])
def test_scope_digest_and_model_contract_are_strict(plan, tmp_path, change):
    envelope = draft_free_budget(plan, tmp_path / "run", stage="remaining")
    payload = envelope["budget"]
    if change == "scope":
        payload["case_ids"] = payload["case_ids"][:-1]
    elif change == "plan":
        payload["plan_sha256"] = "d" * 64
    elif change == "wire":
        next(iter(payload["models"].values()))["wire_model"] = "other-model"
    elif change == "rate":
        next(iter(payload["models"].values()))["nominal_input_nusd_per_token"] += 1
    elif change == "unknown-field":
        payload["operator_accepted"] = True
    else:
        payload["canary_budget_sha256"] = "not-a-digest"
    with pytest.raises(ValueError):
        read_free_budget(plan, {"sha256": content_hash(payload), "budget": payload})


def test_remaining_requires_actual_canary_review_declarations(plan, tmp_path):
    now = utc_now()
    missing = verified(plan, tmp_path / "remaining", stage="remaining", now=now)
    assert "validated_canary_review_missing" in free_preflight(plan, missing, now=now)["blockers"]
    supplied = verified(
        plan, tmp_path / "remaining2", stage="remaining", now=now,
        canary_review_verified=True, canary_budget_sha256="1" * 64,
        canary_results_sha256="2" * 64, canary_review_sha256="3" * 64,
        canary_review_reference="Synthetic independent review claim",
    )
    assert "validated_canary_review_missing" not in free_preflight(plan, supplied, now=now)["blockers"]


@pytest.mark.parametrize("field,value", [
    ("canary_review_verified", True),
    ("canary_budget_sha256", "1" * 64),
    ("canary_results_sha256", "2" * 64),
    ("canary_review_sha256", "3" * 64),
    ("canary_review_reference", "Synthetic prior-review claim"),
])
def test_canary_rejects_forged_prior_review_claims(plan, tmp_path, field, value):
    payload = draft_free_budget(plan, tmp_path / "canary")["budget"]
    payload[field] = value
    forged = seal_free_budget(payload)
    with pytest.raises(ValueError, match="canary budget"):
        read_free_budget(plan, forged)


def test_preflight_rejects_naive_time_without_comparison_type_error(plan, tmp_path):
    budget = verified(plan, tmp_path / "run")
    from datetime import datetime
    with pytest.raises(ValueError, match="preflight time must be UTC"):
        free_preflight(plan, budget, now=datetime(2026, 10, 24))


def test_free_cli_commands_write_only_offline_drafts(plan, tmp_path, capsys):
    plan_path, budget_path = tmp_path / "plan.json", tmp_path / "budget.json"
    plan_path.write_text(json.dumps(plan))
    main(["free-budget", "--plan", str(plan_path), "--stage", "canary",
          "--run-directory", str(tmp_path / "run"), "--output", str(budget_path)])
    output = json.loads(capsys.readouterr().out)
    assert output["ready"] is False and output["model_calls"] == 0
    main(["free-preflight", "--plan", str(plan_path), "--budget", str(budget_path)])
    assert json.loads(capsys.readouterr().out)["ready"] is False
