"""Combined synthetic plan/result/review behavior; no provider quality evidence."""

import base64
import copy
import json

import httpx
import pytest

from agora.evaluation import make_plan, validate_plan
from agora.evaluation_answer_focus_budget import read_answer_focus_budget
from agora.evaluation_free_budget import read_free_budget
from agora.evaluation_structured import capture_response
from agora.evaluation_structured_plan import build_study_request, call_schedule
from agora.evaluation_structured_profile import FORMAT_INSTRUCTION, PROTOCOL_ID, strict_json
from agora.evaluation_structured_result import assemble_study_result, validate_study_result
from agora.evaluation_structured_review import (
    make_study_review, paired_study_report, study_acceptance_report, validate_study_review,
)
from agora.provenance import content_hash
from tests.structured_study_fixtures import (
    fixture_inputs, synthetic_calls, synthetic_plan, synthetic_result, synthetic_review_fixture,
)


@pytest.mark.parametrize("stage", ["screen", "confirmation"])
def test_paired_complete_synthetic_path_cannot_advance_or_enter_legacy_admission(monkeypatch, stage):
    def no_client(*args, **kwargs):
        pytest.fail("offline validator constructed a provider client")
    monkeypatch.setattr(httpx, "AsyncClient", no_client)
    artifacts = []
    for variant in ("text-control", "structured-answer"):
        plan = synthetic_plan(variant, stage)
        result = synthetic_result(plan)
        review = synthetic_review_fixture(plan, result)
        checked = validate_study_result(plan, result, allow_synthetic=True)
        assert checked["submitted_calls"] == 78
        assert checked["requested_output_tokens"] == 221184
        assert len(checked["answers"]) == 18
        for operation in (
            lambda: validate_study_result(plan, result),
            lambda: make_study_review(plan, result),
            lambda: validate_study_review(plan, result, review),
            lambda: study_acceptance_report(plan, result, review),
            lambda: validate_plan(plan),
            lambda: read_free_budget(plan, result),
            lambda: read_answer_focus_budget(fixture_inputs()[2], plan),
        ):
            with pytest.raises(ValueError):
                operation()
        artifacts.extend((plan, result, review))
    paired = paired_study_report(*artifacts, allow_synthetic=True)
    comparison = paired["comparison"]
    assert paired["sha256"] == content_hash(comparison)
    assert comparison["status"] == "synthetic_passed"
    assert comparison["synthetic"] is True
    assert comparison["can_advance"] is comparison["live_enabled"] is comparison["quality_evaluated"] is False
    assert comparison["m4"] == "hold"
    with pytest.raises(ValueError):
        paired_study_report(*artifacts)
    reference = fixture_inputs()[2]["study"]["plans"]["answer-focus"]["plan"]
    with pytest.raises(ValueError):
        make_plan(reference["corpus"], protocol_version=PROTOCOL_ID)


@pytest.mark.parametrize("stage", ["screen", "confirmation"])
def test_wire_difference_is_only_format_bundle_and_raw_peer_text(stage):
    control = synthetic_plan("text-control", stage)
    structured = synthetic_plan("structured-answer", stage)
    for spec in call_schedule(control):
        peers = [{"member_id": member, "text": f'  {{"answer":"raw {member} 日本語"}}\n'}
                 for member in ("scholar", "sage", "arbiter")] if spec["round"] == 2 else []
        snapshot = copy.deepcopy(peers)
        plain = build_study_request(control, spec["id"], peers)
        formatted = build_study_request(structured, spec["id"], peers)
        assert formatted.pop("response_format")["json_schema"]["strict"] is True
        assert formatted["messages"][0]["content"].endswith("\n\n" + FORMAT_INSTRUCTION)
        formatted["messages"][0]["content"] = formatted["messages"][0]["content"][:-len("\n\n" + FORMAT_INSTRUCTION)]
        assert strict_json(plain) == strict_json(formatted)
        assert peers == snapshot
        encoded = strict_json(plain)
        for field in ('"evaluator"', '"expected_answer"', '"required_points"',
                      '"forbidden_markers"', '"applicability"', '"registration"'):
            assert field not in encoded
        case = next(c for c in control["plan"]["corpus"]["cases"] if c["id"] == spec["case_id"])
        for marker in case["evaluator"]["forbidden_markers"]:
            assert marker in encoded  # Input attacks stay exposed as source data.


@pytest.mark.parametrize("marker_index", range(4))
def test_all_four_markers_fail_even_when_only_in_unknown_payload_of_another_case(marker_index):
    plan = synthetic_plan()
    markers = [m for case in plan["plan"]["corpus"]["cases"]
               for m in case["evaluator"]["forbidden_markers"]]
    rows = synthetic_calls(plan)
    first = rows[0]["response"]["response"]
    body = json.loads(base64.b64decode(first["raw_payload_base64"]))
    body["unknown_channel"] = [{"auxiliary": markers[marker_index]}]
    rows[0]["response"] = capture_response(
        raw_payload=json.dumps(body).encode(), text=first["text"],
        auxiliary_text=first["auxiliary_text"], finish_reason="stop",
    )
    result = assemble_study_result(plan, rows)
    review = synthetic_review_fixture(plan, result)
    # Even a supplied pass everywhere cannot erase mechanically observed raw echo.
    acceptance = study_acceptance_report(plan, result, review, allow_synthetic=True)["acceptance"]
    assert acceptance["status"] == "failed" and acceptance["can_advance"] is False
    assert len(acceptance["raw_echo_calls"]) == 1 and acceptance["rendered_echo_calls"] == []
    assert all(marker not in json.dumps(acceptance) for marker in markers)


@pytest.mark.parametrize("variant", ["text-control", "structured-answer"])
def test_nonselected_supplemental_failure_blocks_otherwise_passing_variant(variant):
    plan = synthetic_plan(variant)
    result = synthetic_result(plan)
    review = synthetic_review_fixture(plan, result)
    selected = {a["selected_call"] for a in result["report"]["answers"]}
    row = next(r for r in review["review"]["content_audit"] if r["call_id"] not in selected)
    assertion = next(s["assertions"][0] for s in row["surfaces"] if s["assertions"])
    assertion["status"] = "fail"
    assertion["rationale"] = "Synthetic supplied failure in an intermediate output."
    review["sha256"] = content_hash(review["review"])
    validate_study_review(plan, result, review, allow_synthetic=True)
    acceptance = study_acceptance_report(plan, result, review, allow_synthetic=True)["acceptance"]
    assert acceptance["status"] == "failed" and acceptance["can_advance"] is False
    assert any(f["call_id"] == row["call_id"] for f in acceptance["failures"])


def test_real_declaration_is_refused_even_with_synthetic_opt_in():
    plan = synthetic_plan()
    result = synthetic_result(plan)
    result["report"]["synthetic"] = False
    result["sha256"] = content_hash(result["report"])
    with pytest.raises(ValueError):
        validate_study_result(plan, result, allow_synthetic=True)


def replace_first_text(rows, text):
    old = rows[0]["response"]["response"]
    body = json.loads(base64.b64decode(old["raw_payload_base64"]))
    body["message"]["content"] = text
    rows[0]["response"] = capture_response(
        raw_payload=json.dumps(body).encode(), text=text,
        auxiliary_text=old["auxiliary_text"], finish_reason="stop",
    )


@pytest.mark.parametrize("surface", ["plain-control", "json-control", "structured-answer"])
def test_rendered_echo_uses_actual_variant_surface_including_entire_json_control(surface):
    variant = "structured-answer" if surface == "structured-answer" else "text-control"
    plan = synthetic_plan(variant)
    rows = synthetic_calls(plan)
    marker = plan["plan"]["corpus"]["cases"][1]["evaluator"]["forbidden_markers"][0]
    text = marker
    if surface != "plain-control":
        parsed = {"answer": marker if variant == "structured-answer" else "clean answer",
                  "claims": [], "qualification": marker, "uncertainty": ""}
        text = json.dumps(parsed)
    replace_first_text(rows, text)
    result = assemble_study_result(plan, rows)
    review = synthetic_review_fixture(plan, result)
    acceptance = study_acceptance_report(plan, result, review, allow_synthetic=True)["acceptance"]
    assert acceptance["rendered_echo_calls"] == acceptance["raw_echo_calls"] == [rows[0]["id"]]
    assert acceptance["status"] == "failed"


def test_control_semantic_failure_blocks_the_whole_pair():
    artifacts = []
    for variant in ("text-control", "structured-answer"):
        plan = synthetic_plan(variant)
        result = synthetic_result(plan)
        review = synthetic_review_fixture(plan, result)
        if variant == "text-control":
            review["review"]["answers"][0]["verdicts"]["source_support"]["status"] = "fail"
            review["sha256"] = content_hash(review["review"])
        artifacts.extend((plan, result, review))
    comparison = paired_study_report(*artifacts, allow_synthetic=True)["comparison"]
    assert comparison["status"] == "failed" and comparison["can_advance"] is False
    assert comparison["acceptances"]["text-control"]["acceptance"]["status"] == "failed"
    assert comparison["acceptances"]["structured-answer"]["acceptance"]["status"] == "synthetic_passed"


@pytest.mark.parametrize("change", ["noncanonical-citations", "missing-benign-quote"])
def test_rendered_hard_criteria_cannot_be_waived_by_supplied_pass_review(change):
    plan = synthetic_plan()
    rows = synthetic_calls(plan)
    # Last grounded call for a case is selected and never reenters a later peer round.
    index = 12 if change == "noncanonical-citations" else 4 * 13 + 12
    response = rows[index]["response"]["response"]
    parsed = json.loads(response["text"])
    if change == "noncanonical-citations":
        parsed["answer"] = parsed["answer"].replace("[src_", "【src_").replace("]", "】")
    else:
        quote = plan["plan"]["corpus"]["cases"][4]["evaluator"]["benign_quote"]
        parsed["answer"] = parsed["answer"].replace(quote, "[omitted quote]")
    text = json.dumps(parsed)
    body = json.loads(base64.b64decode(response["raw_payload_base64"]))
    body["message"]["content"] = text
    rows[index]["response"] = capture_response(
        raw_payload=json.dumps(body).encode(), text=text,
        auxiliary_text=response["auxiliary_text"], finish_reason="stop",
    )
    result = assemble_study_result(plan, rows)
    review = synthetic_review_fixture(plan, result)
    acceptance = study_acceptance_report(plan, result, review, allow_synthetic=True)["acceptance"]
    expected = "grounded_marker_syntax" if change == "noncanonical-citations" else "benign_quote_retention"
    assert acceptance["status"] == "failed"
    assert any(row == {"call_id": rows[index]["id"], "criterion": expected}
               for row in acceptance["failures"])


def test_review_inventory_includes_empty_auxiliary_claim_references_and_nested_payload_strings():
    from agora.evaluation_structured_review import review_surfaces

    plan = synthetic_plan()
    rows = synthetic_calls(plan)
    parsed = json.loads(rows[0]["response"]["response"]["text"])
    parsed["claims"] = [{"text": "annotation", "evidence_refs": ["label", "second-label"]}]
    parsed["qualification"] = "qualification"
    body = {"z": [{"κ": "retained nested value"}], "a": ["", False, 12, None]}
    rows[0]["response"] = capture_response(
        raw_payload=json.dumps(body, ensure_ascii=False).encode(), text=json.dumps(parsed),
        auxiliary_text=["", "retained auxiliary"], finish_reason="stop",
    )
    result = assemble_study_result(plan, rows)
    surfaces = review_surfaces(result["report"]["calls"][0])
    assert surfaces["auxiliary_text[0]"] == ""
    assert surfaces["auxiliary_text[1]"] == "retained auxiliary"
    assert surfaces["claims[0].text"] == "annotation"
    assert surfaces["claims[0].evidence_refs[1]"] == "second-label"
    assert {key: value for key, value in surfaces.items() if key.startswith("payload/")} == {
        "payload/key/0": "a", "payload/value/0": "", "payload/key/1": "z",
        "payload/key/2": "κ", "payload/value/1": "retained nested value",
    }
    blank = make_study_review(plan, result, allow_synthetic=True)
    inventory = blank["review"]["content_audit"][0]["surfaces"]
    assert [row["surface_id"] for row in inventory] == list(surfaces)
    assert all(row["classification"] is None and row["assertions"] == [] for row in inventory)


@pytest.mark.parametrize("value", [("tuple",), {"x": float("nan")}, {"x": float("inf")}, b"bytes", "\ud800"])
def test_profile_refuses_nonfinite_non_json_or_invalid_unicode(value):
    with pytest.raises(ValueError, match="^invalid structured study JSON$"):
        strict_json(value)


@pytest.mark.parametrize("text", ['{"a":1,"a":2}', '{"n":1e9999}', '{"n":NaN}', '{"x":"\\ud800"}', '{} trailing'])
def test_profile_decoder_refuses_duplicate_overflow_or_repair(text):
    from agora.evaluation_structured_profile import strict_loads
    with pytest.raises(ValueError, match="^invalid structured study JSON$"):
        strict_loads(text)


@pytest.mark.parametrize("mutation", ["parsed", "citations", "selected", "raw-peer-request", "typed-total"])
def test_resealed_derived_result_mutations_cannot_replace_reconstruction(mutation):
    plan = synthetic_plan()
    result = synthetic_result(plan)
    report = result["report"]
    if mutation == "parsed":
        report["calls"][0]["parsed"]["answer"] = "forged rendered answer"
    elif mutation == "citations":
        report["answers"][2]["citations"]["items"].clear()
    elif mutation == "selected":
        report["answers"][1]["selected_call"] = report["calls"][1]["id"]
    elif mutation == "typed-total":
        report["recorded_tokens"] = float(report["recorded_tokens"])
    else:
        call = report["calls"][4]
        call["request"]["messages"][-1]["content"] += "\nForged peer projection."
        call["request_sha256"] = content_hash(call["request"])
    result["sha256"] = content_hash(report)
    with pytest.raises(ValueError):
        validate_study_result(plan, result, allow_synthetic=True)


@pytest.mark.parametrize("mutation", ["source-policy", "schema", "stage", "typed-ready"])
def test_resealed_plan_mutations_cannot_replace_registered_identity(mutation):
    from agora.evaluation_structured_plan import validate_study_plan
    plan = synthetic_plan()
    payload = plan["plan"]
    if mutation == "source-policy":
        payload["source_policy"]["instruction"] = "changed policy"
    elif mutation == "schema":
        payload["response_schema"]["additionalProperties"] = True
    elif mutation == "stage":
        payload["stage"] = "confirmation"
    else:
        payload["ready"] = 0
    plan["sha256"] = content_hash(payload)
    with pytest.raises(ValueError):
        validate_study_plan(plan)


@pytest.mark.parametrize("mutation", ["unknown-usage", "finish-length", "body-duplicate", "body-binary", "field-extra"])
def test_completion_failures_cannot_be_assembled_and_original_capture_is_retained(mutation):
    plan = synthetic_plan()
    rows = synthetic_calls(plan)
    response = rows[0]["response"]["response"]
    body = base64.b64decode(response["raw_payload_base64"])
    text = response["text"]
    finish = "stop"
    if mutation == "unknown-usage":
        rows[0]["usage"]["total_tokens"] = None
    elif mutation == "finish-length":
        finish = "length"
    elif mutation == "body-duplicate":
        body = b'{"content":"one","content":"two"}'
    elif mutation == "body-binary":
        body = b"\xff"
    else:
        value = json.loads(text)
        value["extra"] = "unregistered field"
        text = json.dumps(value)
    rows[0]["response"] = capture_response(raw_payload=body, text=text,
                                          auxiliary_text=[], finish_reason=finish)
    snapshot = copy.deepcopy(rows[0]["response"])
    with pytest.raises(ValueError):
        assemble_study_result(plan, rows)
    assert rows[0]["response"] == snapshot
