"""Offline contract tests for paired V5 answer-focus budget preparation."""

import copy
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from agora.evaluation_answer_focus import make_answer_focus_study
from agora.evaluation_answer_focus_budget import (
    draft_answer_focus_budget, policy_budget, answer_focus_preflight,
    read_answer_focus_budget, seal_answer_focus_budget,
)
from agora.provenance import content_hash

CORPUS_PATH = Path(__file__).resolve().parents[1] / "evaluation" / "answer_focus_cases_v5.json"


@pytest.fixture(scope="module")
def study():
    corpus = json.loads(CORPUS_PATH.read_text(encoding="utf-8"))
    return make_answer_focus_study(corpus)


def _draft(study, tmp_path, *, stage="screen", now=None):
    return draft_answer_focus_budget(
        study, tmp_path / "study-run", stage=stage,
        now=now or datetime(2026, 10, 25, tzinfo=timezone.utc),
    )


def _rehash(budget):
    return {"sha256": content_hash(budget), "budget": budget}


def test_screen_budget_pins_exact_study_stage_and_paired_maxima(study, tmp_path):
    envelope = _draft(study, tmp_path)
    budget = read_answer_focus_budget(study, envelope)
    assert budget.version == "agora-answer-focus-free-budget-1"
    assert budget.study_sha256 == study["sha256"]
    assert budget.preregistration_sha256 == study["study"]["preregistration_sha256"]
    assert budget.plan_sha256 == study["study"]["plan_sha256"]
    assert budget.stage == "screen"
    assert budget.case_ids == study["study"]["stages"]["screen"]
    assert budget.max_calls == 156
    assert budget.max_requested_output_tokens == 442368
    assert budget.screen_evidence_sha256 is None
    assert budget.screen_comparison_sha256 is None
    assert budget.screen_synthetic is None
    assert set(budget.models) == {
        member["model"] for plan in study["study"]["plans"].values()
        for member in plan["plan"]["members"]
    }
    assert "canary_review_verified" not in type(budget).model_fields
    assert "canary_budget_sha256" not in type(budget).model_fields


def test_draft_and_default_preflight_are_explicitly_blocked(study, tmp_path):
    envelope = _draft(study, tmp_path)
    report = answer_focus_preflight(
        study, envelope, now=datetime(2026, 10, 25, tzinfo=timezone.utc),
    )
    assert report["ready"] is False
    assert {"verification_missing", "free_plan_unverified",
            "zero_purchased_balance_unverified", "auto_reload_not_verified_off",
            "account_or_key_binding_evidence_missing"} <= set(report["blockers"])
    assert all(item.startswith(("starter_access_unverified:",
                                "nominal_rates_unverified:"))
               for item in report["blockers"] if ":" in item)
    assert report["live_enabled"] is False
    assert report["quality_evaluated"] is False
    assert report["m4"] == "hold"
    assert report["screen_synthetic"] is None
    assert report["model_calls"] == 0
    assert report["account_accessed"] is False


def test_policy_views_have_half_caps_child_paths_and_independent_data(study, tmp_path):
    envelope = _draft(study, tmp_path)
    control = policy_budget(study, envelope, "control")
    answer_focus = policy_budget(study, envelope, "answer-focus")
    assert control.run_directory == str(tmp_path / "study-run" / "control")
    assert answer_focus.run_directory == str(tmp_path / "study-run" / "answer-focus")
    assert (control.max_calls, answer_focus.max_calls) == (78, 78)
    assert (control.max_requested_output_tokens,
            answer_focus.max_requested_output_tokens) == (221184, 221184)
    assert control.plan_sha256 == study["study"]["plan_sha256"]["control"]
    assert answer_focus.plan_sha256 == study["study"]["plan_sha256"]["answer-focus"]
    control.models["gpt-oss:120b-cloud"].wire_model = "mutated"
    assert answer_focus.models["gpt-oss:120b-cloud"].wire_model != "mutated"
    assert policy_budget(study, envelope, "control").models[
        "gpt-oss:120b-cloud"
    ].wire_model != "mutated"
    with pytest.raises(ValueError):
        policy_budget(study, envelope, "Control")


def test_confirmation_budget_schema_binds_both_prior_screen_hashes(study, tmp_path):
    envelope = _draft(study, tmp_path)
    payload = copy.deepcopy(envelope["budget"])
    payload.update(
        stage="confirmation",
        case_ids=study["study"]["stages"]["confirmation"],
        max_calls=156,
        max_requested_output_tokens=442368,
        screen_evidence_sha256="a" * 64,
        screen_comparison_sha256="b" * 64,
        screen_synthetic=True,
    )
    sealed = seal_answer_focus_budget(payload)
    checked = read_answer_focus_budget(study, sealed)
    assert checked.stage == "confirmation"
    assert checked.max_calls == 156
    assert checked.max_requested_output_tokens == 442368
    assert checked.screen_evidence_sha256 == "a" * 64
    assert checked.screen_comparison_sha256 == "b" * 64
    assert checked.screen_synthetic is True


@pytest.mark.parametrize("mutation", [
    lambda b: b.update(stage="remaining"),
    lambda b: b.update(max_calls=True),
    lambda b: b.update(max_requested_output_tokens=442368.0),
    lambda b: b.update(additional_purchase_nusd=False),
    lambda b: b.update(provider_cash_hard_cap_verified=0),
    lambda b: b.update(plan_sha256={"control": "a" * 64}),
    lambda b: b.update(case_ids=list(reversed(b["case_ids"]))),
    lambda b: b.update(canary_review_verified=False),
    lambda b: b.update(screen_evidence_sha256="not-a-hash"),
    lambda b: b.update(screen_synthetic=0),
])
def test_reader_rejects_scope_type_and_legacy_field_tampering(study, tmp_path, mutation):
    original = _draft(study, tmp_path)
    changed = copy.deepcopy(original["budget"])
    mutation(changed)
    with pytest.raises(ValueError) as exc:
        read_answer_focus_budget(study, _rehash(changed))
    assert exc.value.__cause__ is None


def test_reader_rejects_wrong_study_or_outer_digest(study, tmp_path):
    envelope = _draft(study, tmp_path)
    with pytest.raises(ValueError):
        read_answer_focus_budget({"sha256": "0" * 64, "study": {}}, envelope)
    altered = copy.deepcopy(envelope)
    altered["budget"]["stage"] = "confirmation"
    with pytest.raises(ValueError):
        read_answer_focus_budget(study, altered)


@pytest.mark.parametrize("label", [None, True, False])
def test_confirmation_requires_explicit_screen_synthetic_label(study, tmp_path, label):
    payload = copy.deepcopy(_draft(study, tmp_path)["budget"])
    payload.update(
        stage="confirmation",
        case_ids=study["study"]["stages"]["confirmation"],
        max_calls=156, max_requested_output_tokens=442368,
        screen_evidence_sha256="a" * 64,
        screen_comparison_sha256="b" * 64,
        screen_synthetic=label,
    )
    if label is None:
        with pytest.raises(ValueError):
            read_answer_focus_budget(study, _rehash(payload))
    else:
        assert read_answer_focus_budget(study, _rehash(payload)).screen_synthetic is label


def test_confirmation_draft_requires_validated_screen_bundle_dependency(study, tmp_path):
    with pytest.raises(ValueError) as exc:
        draft_answer_focus_budget(
            study, tmp_path / "confirmation", stage="confirmation",
            screen_evidence={"budget": {}, "execution": {}, "journals": {}, "reviews": {}},
            now=datetime(2026, 10, 25, tzinfo=timezone.utc),
        )
    assert exc.value.__cause__ is None


def test_screen_refuses_any_claimed_prior_evidence_and_non_bool_label(study, tmp_path):
    with pytest.raises(ValueError):
        draft_answer_focus_budget(study, tmp_path / "screen", screen_evidence={})
    with pytest.raises(ValueError):
        draft_answer_focus_budget(study, tmp_path / "screen", allow_synthetic=1)


def test_budget_entrypoints_reject_nested_non_json_types(study, tmp_path):
    envelope = _draft(study, tmp_path)
    malformed = copy.deepcopy(envelope)
    malformed["budget"]["account_evidence_reference"] = ("tuple", "not-json")
    malformed["sha256"] = content_hash(malformed["budget"])
    with pytest.raises(ValueError) as exc:
        read_answer_focus_budget(study, malformed)
    assert exc.value.__cause__ is None

    payload = copy.deepcopy(envelope["budget"])
    payload["account_evidence_reference"] = ("tuple", "not-json")
    with pytest.raises(ValueError) as exc:
        seal_answer_focus_budget(payload)
    assert exc.value.__cause__ is None
