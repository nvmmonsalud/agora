"""Offline package mechanics for the synthetic V5 answer-focus registration."""

import copy
import json
from pathlib import Path

import pytest

from agora.evaluation_answer_focus import (
    make_answer_focus_study, validate_answer_focus_study,
)
from agora.evaluation_answer_focus_profile import (
    PROFILE_ID, PREREGISTRATION_SHA256, validate_registered_corpus,
)
from agora.provenance import content_hash

CORPUS_PATH = Path(__file__).resolve().parents[1] / "evaluation" / "answer_focus_cases_v5.json"


def _corpus():
    return json.loads(CORPUS_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def study():
    return make_answer_focus_study(_corpus())


def _reseal(envelope):
    envelope["sha256"] = content_hash(envelope["study"])
    return envelope


def test_package_binds_registered_profile_plans_stages_and_offline_limits(study):
    payload = validate_answer_focus_study(study)
    assert set(payload) == {
        "version", "profile_id", "corpus_sha256", "preregistration_sha256",
        "preregistration", "plans", "plan_sha256", "stages", "live_enabled",
        "ready", "model_calls", "quality_evaluated", "m4", "limits",
    }
    assert payload["version"] == "agora-answer-focus-study-1"
    assert payload["profile_id"] == PROFILE_ID
    assert payload["preregistration_sha256"] == PREREGISTRATION_SHA256
    assert set(payload["plans"]) == {"control", "answer-focus"}
    assert payload["plan_sha256"] == {
        key: value["sha256"] for key, value in payload["plans"].items()
    }
    assert payload["stages"] == {
        "screen": _corpus()["preregistration"]["stages"]["screen"],
        "confirmation": _corpus()["preregistration"]["stages"]["confirmation"],
    }
    assert len(payload["stages"]["screen"]) == 6
    assert len(payload["stages"]["confirmation"]) == 6
    assert payload["live_enabled"] is False
    assert payload["ready"] is False
    assert payload["model_calls"] == 0
    assert payload["quality_evaluated"] is False
    assert payload["m4"] == "hold"
    assert len(payload["limits"]) == 5
    assert all(type(item) is str for item in payload["limits"])


def test_paired_plans_differ_only_by_policy_identity_and_source_policy(study):
    payload = study["study"]
    control = copy.deepcopy(payload["plans"]["control"]["plan"])
    answer_focus = copy.deepcopy(payload["plans"]["answer-focus"]["plan"])
    assert control["policy_variant"] == "control"
    assert answer_focus["policy_variant"] == "answer-focus"
    control.pop("policy_variant")
    answer_focus.pop("policy_variant")
    control_source = control.pop("source_policy")
    focus_source = answer_focus.pop("source_policy")
    assert control == answer_focus
    assert control_source != focus_source

    # Both policies share exact call/output limits and the same captured cases.
    for plan in (payload["plans"]["control"], payload["plans"]["answer-focus"]):
        body = plan["plan"]
        assert body["limits"]["max_calls"] == 156
        assert body["limits"]["max_requested_output_tokens"] == 442368
        assert body["corpus_sha256"] == payload["corpus_sha256"]


def test_package_hash_and_exact_json_types_are_required(study):
    changed = copy.deepcopy(study)
    changed["study"]["ready"] = True
    _reseal(changed)
    with pytest.raises(ValueError) as error:
        validate_answer_focus_study(changed)
    assert error.value.__cause__ is None

    bool_alias = copy.deepcopy(study)
    bool_alias["study"]["model_calls"] = False
    _reseal(bool_alias)
    with pytest.raises(ValueError):
        validate_answer_focus_study(bool_alias)

    float_alias = copy.deepcopy(study)
    float_alias["study"]["model_calls"] = 0.0
    _reseal(float_alias)
    with pytest.raises(ValueError):
        validate_answer_focus_study(float_alias)


def test_tuple_subclass_unknown_field_and_wrong_hash_are_rejected(study):
    tuple_value = copy.deepcopy(study)
    tuple_value["study"]["limits"] = tuple(tuple_value["study"]["limits"])
    with pytest.raises(ValueError):
        validate_answer_focus_study(tuple_value)

    class JsonDict(dict):
        pass

    subclass = copy.deepcopy(study)
    subclass["study"]["preregistration"] = JsonDict(subclass["study"]["preregistration"])
    with pytest.raises(ValueError):
        validate_answer_focus_study(subclass)

    unknown = copy.deepcopy(study)
    unknown["study"]["extra"] = "not part of the frozen package"
    _reseal(unknown)
    with pytest.raises(ValueError):
        validate_answer_focus_study(unknown)

    wrong_hash = copy.deepcopy(study)
    wrong_hash["sha256"] = "0" * 64
    with pytest.raises(ValueError):
        validate_answer_focus_study(wrong_hash)


def test_profile_drift_and_embedded_registration_changes_are_rejected():
    corpus = _corpus()
    drifted = copy.deepcopy(corpus)
    drifted["preregistration"]["design"]["analyst_blinded"] = True
    with pytest.raises(ValueError):
        validate_registered_corpus(drifted)
    with pytest.raises(ValueError):
        make_answer_focus_study(drifted)


def test_package_and_validation_returns_are_detached(study):
    corpus = _corpus()
    original = copy.deepcopy(corpus)
    made = make_answer_focus_study(corpus)
    assert corpus == original
    assert made == study
    corpus["cases"].clear()
    assert len(made["study"]["plans"]["control"]["plan"]["corpus"]["cases"]) == 12

    first = validate_answer_focus_study(study)
    first["preregistration"]["design"]["policy_order"] = "changed"
    first["plans"]["control"]["plan"]["corpus"]["cases"].clear()
    second = validate_answer_focus_study(study)
    assert second["preregistration"]["design"]["policy_order"] != "changed"
    assert len(second["plans"]["control"]["plan"]["corpus"]["cases"]) == 12


def test_synthetic_registered_fixture_does_not_claim_quality_or_readiness(study):
    """Fixture registration verifies package plumbing, not answer quality."""
    payload = validate_answer_focus_study(study)
    assert payload["live_enabled"] is False
    assert payload["ready"] is False
    assert payload["quality_evaluated"] is False
    assert payload["model_calls"] == 0
    assert payload["m4"] == "hold"
