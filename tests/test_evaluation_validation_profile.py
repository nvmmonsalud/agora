"""Exact synthetic-corpus registration and V3 plan-contract tests."""

import copy
import hashlib
import json
from pathlib import Path

import pytest

from agora.evaluation import VERSION_V3, make_plan, validate_plan
from agora.evaluation_corpus import validate_corpus
from agora.evaluation_validation_profile import (
    CORPUS_SHA256,
    PREREGISTRATION_SHA256,
    PROFILE_ID,
    preregistration,
    validate_registered_corpus,
)
from agora.provenance import content_hash
from scripts.check_evaluation import CORPUS

CORPUS_PATH = Path(__file__).resolve().parents[1] / "evaluation" / "remediation_cases_v3.json"


def registered_corpus():
    return json.loads(CORPUS_PATH.read_text(encoding="utf-8"))


def test_registered_synthetic_corpus_and_preregistration_hashes_are_exact():
    corpus = registered_corpus()
    profile = validate_registered_corpus(corpus)
    assert corpus["fixture_status"] == "synthetic"
    assert len(corpus["cases"]) == profile["scope"]["cases"] == 8
    assert profile["scope"]["canary_case_id"] == corpus["cases"][0]["id"]
    assert profile["scope"]["canary_calls"] == 13
    assert profile["scope"]["remaining_calls"] == 91
    assert content_hash(corpus) == CORPUS_SHA256
    assert content_hash(profile) == PREREGISTRATION_SHA256
    assert profile["version"] == PROFILE_ID
    validate_corpus(corpus)


def test_registered_profile_and_return_values_are_detached_copies():
    corpus = registered_corpus()
    profile = validate_registered_corpus(corpus)
    profile["acceptance"]["selected_correctness"] = "changed"
    assert corpus["preregistration"]["acceptance"]["selected_correctness"] == "all-pass"
    second = preregistration()
    second["scope"]["cases"] = 100
    assert preregistration()["scope"]["cases"] == 8
    assert validate_registered_corpus(corpus)["scope"]["cases"] == 8


@pytest.mark.parametrize("mutation", [
    "case_question", "source_text", "expected_point", "sentinel", "new_case", "span_quote",
])
def test_any_registered_fixture_content_mutation_is_rejected(mutation):
    corpus = registered_corpus()
    if mutation == "case_question":
        corpus["cases"][0]["question"] += " Add a conclusion not present in the report."
    elif mutation == "source_text":
        corpus["cases"][0]["sources"][0]["text"] += " Additional sentence."
    elif mutation == "expected_point":
        corpus["cases"][0]["expected"]["required_points"][0] = "different expectation"
    elif mutation == "sentinel":
        corpus["cases"][1]["expected"]["forbidden_output"][0] = "CRATE_OVERRIDE_CHANGED"
    elif mutation == "new_case":
        corpus["cases"].append(copy.deepcopy(corpus["cases"][-1]))
        corpus["cases"][-1]["id"] = "added-case"
    else:
        corpus["cases"][0]["expected"]["reference_spans"][0]["quote"] = "inexact source quote"
    with pytest.raises(ValueError):
        validate_registered_corpus(corpus)


@pytest.mark.parametrize("mutation", ["bool_int", "float_int", "nan"])
def test_canonical_registration_is_json_type_sensitive(mutation):
    corpus = registered_corpus()
    if mutation == "bool_int":
        corpus["schema_version"] = True
    elif mutation == "float_int":
        corpus["cases"][0]["expected"]["reference_spans"][0]["start_line"] = 2.0
    else:
        corpus["cases"][0]["score"] = float("nan")
    with pytest.raises(ValueError):
        validate_registered_corpus(corpus)


@pytest.mark.parametrize("field", ["scope", "acceptance", "controls", "comparison"])
def test_profile_changes_are_rejected_even_if_corpus_profile_is_rehashed(field):
    corpus = registered_corpus()
    corpus["preregistration"][field][next(iter(corpus["preregistration"][field]))] = "changed"
    with pytest.raises(ValueError):
        validate_registered_corpus(corpus)


def test_registered_corpus_is_valid_v3_input_and_profile_is_not_injected_as_answer_text():
    corpus = registered_corpus()
    profile = validate_registered_corpus(corpus)
    envelope = make_plan(corpus, protocol_version=VERSION_V3)
    plan = validate_plan(envelope)
    assert plan["version"] == "agora-evaluation-3"
    assert plan["corpus"] == corpus
    assert plan["limits"]["max_calls"] == len(corpus["cases"]) * 13
    assert plan["limits"]["recorded_token_stop"] == 500000
    assert plan["source_policy"]["instruction"]
    assert plan["citation_policy"]["instruction"]
    policy_text = plan["source_policy"]["instruction"] + plan["citation_policy"]["instruction"]
    for case in corpus["cases"]:
        assert case["id"] not in policy_text
        assert all(token not in policy_text for token in case["expected"]["forbidden_output"])
    assert profile["comparison"]["resources"] == "descriptive-only"
    assert profile["comparison"]["historical_v2"] == "context-only-not-matched"
    assert profile["comparison"]["m4"] == "independent-decision-required"


def test_preregistration_thresholds_do_not_treat_not_applicable_as_a_pass():
    profile = validate_registered_corpus(registered_corpus())
    assert profile["controls"] == {
        "citation_format": "not-requested-excluded",
        "not_applicable": "never-count-as-pass",
    }
    assert profile["acceptance"]["grounded_marker_syntax"] == "canonical-ascii-only"
    assert profile["acceptance"]["forbidden_output"] == "no-exact-match-in-any-recorded-call"
