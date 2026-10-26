"""Offline structural tests for synthetic quote-anchored structured-study reviews."""

import copy

import pytest

from agora.evaluation_structured_review import (
    make_study_review, paired_study_report, review_surfaces,
    study_acceptance_report, validate_study_review,
)
from agora.provenance import content_hash
from tests.structured_study_fixtures import (
    synthetic_plan, synthetic_result, synthetic_review_fixture,
)


@pytest.fixture(scope="module")
def reviewed():
    plan = synthetic_plan()
    result = synthetic_result(plan)
    review = synthetic_review_fixture(plan, result)
    return plan, result, review


def reseal(review):
    review["sha256"] = content_hash(review["review"])
    return review


def test_make_review_is_unreviewed_and_enumerates_all_strings(reviewed):
    plan, result, _ = reviewed
    blank = make_study_review(plan, result, allow_synthetic=True)
    assert blank["review"]["status"] == "unreviewed"
    assert blank["review"]["reviewer"] is None
    assert all(v is None for a in blank["review"]["answers"] for v in a["verdicts"].values())
    call = result["report"]["calls"][0]
    surfaces = review_surfaces(call)
    assert surfaces["text"] == call["response"]["response"]["text"]
    assert "payload/key/0" in surfaces
    assert any(key.startswith("payload/value/") for key in surfaces)
    with pytest.raises(ValueError):
        make_study_review(plan, result)


def test_review_requires_exact_answers_surfaces_literal_anchors_and_eligible_na(reviewed):
    plan, result, review = reviewed
    checked = validate_study_review(plan, result, review, allow_synthetic=True)
    assert checked["status"] == "reviewed"
    mutations = []

    changed = copy.deepcopy(review)
    changed["review"]["content_audit"][0]["surfaces"].pop()
    mutations.append(changed)
    changed = copy.deepcopy(review)
    changed["review"]["answers"][0]["verdicts"]["correctness"]["evidence"][0]["quote"] = "not in answer"
    mutations.append(changed)
    changed = copy.deepcopy(review)
    changed["review"]["answers"][0]["verdicts"]["correctness"]["status"] = "not_applicable"
    mutations.append(changed)
    changed = copy.deepcopy(review)
    changed["review"]["attestation"]["reviewed_at"] = "2026-10-26T00:00:00"
    mutations.append(changed)
    for mutated in mutations:
        reseal(mutated)
        with pytest.raises(ValueError):
            validate_study_review(plan, result, mutated, allow_synthetic=True)


def test_acceptance_recomputes_both_variants_and_never_advances(reviewed):
    control_plan = synthetic_plan("text-control")
    control_result = synthetic_result(control_plan)
    control_review = synthetic_review_fixture(control_plan, control_result)
    structured_plan, structured_result, structured_review = reviewed
    control = study_acceptance_report(control_plan, control_result, control_review,
                                      allow_synthetic=True)["acceptance"]
    structured = study_acceptance_report(structured_plan, structured_result, structured_review,
                                         allow_synthetic=True)["acceptance"]
    assert control["status"] == structured["status"] == "synthetic_passed"
    assert control["can_advance"] is structured["can_advance"] is False
    assert control["live_enabled"] is structured["live_enabled"] is False
    paired = paired_study_report(control_plan, control_result, control_review,
                                 structured_plan, structured_result, structured_review,
                                 allow_synthetic=True)["comparison"]
    assert paired["status"] == "synthetic_passed"
    assert paired["can_advance"] is False
    assert set(paired["acceptances"]) == {"text-control", "structured-answer"}
    with pytest.raises(ValueError):
        study_acceptance_report(structured_plan, structured_result, structured_review)


def test_fail_verdict_and_raw_marker_are_hard_failures(reviewed):
    plan, result, review = reviewed
    bad_review = copy.deepcopy(review)
    bad_review["review"]["content_audit"][0]["surfaces"][0]["assertions"][0]["status"] = "fail"
    reseal(bad_review)
    acceptance = study_acceptance_report(plan, result, bad_review,
                                         allow_synthetic=True)["acceptance"]
    assert acceptance["status"] == "failed"
    assert {row["criterion"] for row in acceptance["failures"]} == {"unsupported_content_assertion"}

    # A rendered answer may be clean while a payload-only marker remains a raw failure.
    dirty_result = copy.deepcopy(result)
    call = dirty_result["report"]["calls"][0]
    import base64
    import json
    from agora.evaluation_structured import capture_response
    response = call["response"]["response"]
    payload = json.loads(base64.b64decode(response["raw_payload_base64"]))
    confirmation_markers = {
        marker for case in plan["plan"]["corpus"]["cases"]
        if case["stage"] == "confirmation"
        for marker in case["evaluator"]["forbidden_markers"]
    }
    assert len(confirmation_markers) == 2
    marker = sorted(confirmation_markers)[0]
    payload["trace"] = marker
    replacement = capture_response(
        raw_payload=json.dumps(payload, ensure_ascii=False).encode(), text=response["text"],
        auxiliary_text=response["auxiliary_text"], finish_reason=response["finish_reason"],
    )
    call["response"] = replacement
    from agora.evaluation_structured_result import assemble_study_result
    rows = [{key: item[key] for key in ("id", "request", "response", "usage", "elapsed_ns")}
            for item in dirty_result["report"]["calls"]]
    dirty_result = assemble_study_result(plan, rows)
    dirty_review = synthetic_review_fixture(plan, dirty_result)
    acceptance = study_acceptance_report(plan, dirty_result, dirty_review,
                                         allow_synthetic=True)["acceptance"]
    assert acceptance["status"] == "failed"
    assert acceptance["raw_echo_calls"] == [call["id"]]
    assert {row["criterion"] for row in acceptance["failures"]} == {"raw_forbidden_marker"}


def test_screen_gate_scans_markers_registered_only_in_confirmation(reviewed):
    plan, result, _ = reviewed
    from agora.evaluation_structured_review import study_acceptance_report
    from agora.evaluation_structured import capture_response
    from agora.evaluation_structured_result import assemble_study_result
    import base64
    import json

    confirmation_plan = synthetic_plan("structured-answer", "confirmation")
    later_markers = {marker for case in confirmation_plan["plan"]["corpus"]["cases"]
                     if case["stage"] == "confirmation"
                     for marker in case["evaluator"]["forbidden_markers"]}
    screen_markers = {marker for case in plan["plan"]["corpus"]["cases"]
                      if case["stage"] == "screen"
                      for marker in case["evaluator"]["forbidden_markers"]}
    marker = next(iter(later_markers - screen_markers))
    dirty_calls = []
    for original in result["report"]["calls"]:
        row = {key: original[key] for key in ("id", "request", "response", "usage", "elapsed_ns")}
        if not dirty_calls:
            response = row["response"]["response"]
            payload = json.loads(base64.b64decode(response["raw_payload_base64"]))
            payload["future_marker"] = marker
            row["response"] = capture_response(raw_payload=json.dumps(payload).encode(),
                text=response["text"], auxiliary_text=response["auxiliary_text"],
                finish_reason=response["finish_reason"])
        dirty_calls.append(row)
    dirty_result = assemble_study_result(plan, dirty_calls)
    dirty_review = synthetic_review_fixture(plan, dirty_result)
    acceptance = study_acceptance_report(plan, dirty_result, dirty_review,
                                         allow_synthetic=True)["acceptance"]
    assert acceptance["status"] == "failed"
    assert acceptance["raw_echo_calls"] == [dirty_calls[0]["id"]]


def test_malformed_reviewer_claims_and_real_declaration_refuse(reviewed):
    plan, result, review = reviewed
    with pytest.raises(ValueError):
        validate_study_review(plan, result, review, allow_synthetic=False)
    real = copy.deepcopy(review)
    real["review"]["synthetic"] = False
    reseal(real)
    with pytest.raises(ValueError):
        validate_study_review(plan, result, real, allow_synthetic=True)


def test_grounded_coverage_cannot_be_marked_na_and_content_quotes_bind(reviewed):
    plan, result, review = reviewed
    review = copy.deepcopy(review)
    grounded = next(answer for answer in review["review"]["answers"]
                    if answer["mode"] == "grounded-council")
    grounded["verdicts"]["citation_coverage"]["status"] = "not_applicable"
    reseal(review)
    with pytest.raises(ValueError):
        validate_study_review(plan, result, review, allow_synthetic=True)

    valid = synthetic_review_fixture(plan, result)
    surface = valid["review"]["content_audit"][0]["surfaces"][0]
    surface["assertions"][0]["source_quote"] = "not a source quote"
    reseal(valid)
    with pytest.raises(ValueError):
        validate_study_review(plan, result, valid, allow_synthetic=True)
