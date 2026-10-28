import copy
import json

import pytest

from agora.evaluation_energy_ma_result import assemble_result
from agora.evaluation_energy_ma_review import benefit_report, make_review, validate_review
from agora.provenance import content_hash
from agora.evaluation_structured import capture_response
from tests.energy_ma_fixtures import completed_calls, filled_review, plan, supported_calls


def _sealed(review):
    review["sha256"] = content_hash(review["review"])
    return review


def test_blank_review_binds_all_selected_rubrics_and_all_raw_string_surfaces():
    envelope = plan()
    result = assemble_result(envelope, completed_calls(envelope))
    blank = make_review(envelope, result, allow_synthetic=True)
    body = blank["review"]
    assert body["status"] == "unreviewed"
    assert body["reviewer"] is None and body["attestation"] is None
    assert body["selected_answers"]
    assert all(item["verdict"] is None for row in body["selected_answers"]
               for item in [row["qualification"], *row["required_propositions"]])
    assert len(body["content_audit"]) == 42
    assert any(surface["surface_id"].startswith("payload/key/")
               for call in body["content_audit"] for surface in call["surfaces"])
    assert all(surface["classification"] is None for call in body["content_audit"]
               for surface in call["surfaces"])


def test_review_refuses_stale_hashes_missing_anchors_and_unresolved_verdicts():
    envelope = plan()
    result = assemble_result(envelope, supported_calls(envelope))
    blank = make_review(envelope, result, allow_synthetic=True)
    with pytest.raises(ValueError):
        validate_review(envelope, result, blank, allow_synthetic=True)
    missing = copy.deepcopy(blank)
    missing["review"]["selected_answers"][0]["qualification"]["verdict"] = "pass"
    _sealed(missing)
    with pytest.raises(ValueError):
        validate_review(envelope, result, missing, allow_synthetic=True)
    stale = copy.deepcopy(blank)
    stale["review"]["result_sha256"] = "0" * 64
    with pytest.raises(ValueError):
        validate_review(envelope, result, stale, allow_synthetic=True)

    filled = filled_review(envelope, result)
    missing_anchor = copy.deepcopy(filled)
    missing_anchor["review"]["selected_answers"][0]["qualification"]["answer_anchor"]["quote"] = "not in captured answer"
    _sealed(missing_anchor)
    with pytest.raises(ValueError):
        validate_review(envelope, result, missing_anchor, allow_synthetic=True)


def test_coverage_not_applicable_is_refused_even_for_unrequested_or_empty_answers():
    envelope = plan()
    result = assemble_result(envelope, completed_calls(envelope))
    blank = make_review(envelope, result, allow_synthetic=True)
    row = blank["review"]["selected_answers"][0]
    row["required_propositions"][0]["verdict"] = "not_applicable"
    _sealed(blank)
    with pytest.raises(ValueError):
        validate_review(envelope, result, blank, allow_synthetic=True)


def test_benefit_report_requires_completed_supplied_review_and_never_advances():
    envelope = plan()
    result = assemble_result(envelope, completed_calls(envelope))
    blank = make_review(envelope, result, allow_synthetic=True)
    with pytest.raises(ValueError):
        benefit_report(envelope, result, blank, allow_synthetic=True)


def _positive_fixture(*, failures=None, elapsed_ns=1_000_000_000, factual_call=None):
    envelope = plan()
    calls = supported_calls(envelope, elapsed_ns=elapsed_ns)
    if factual_call:
        call = next(row for row in calls if row["id"] == factual_call[0])
        capture = call["response"]["response"]
        call["response"] = capture_response(
            raw_payload=b'{"auxiliary":"synthetic factual sentence"}', text=capture["text"],
            auxiliary_text=["synthetic factual sentence"], finish_reason="stop")
    result = assemble_result(envelope, calls)
    return envelope, result, filled_review(envelope, result, failures=failures,
                                          factual_failures=factual_call and {
                                              factual_call[0]: ("auxiliary_text[0]", factual_call[1], factual_call[2])})


def test_synthetic_six_joint_passes_two_wins():
    envelope = plan()
    failures = {(case_id, "single"): (False, True) for case_id in envelope["plan"]["case_ids"][:2]}
    envelope, result, review = _positive_fixture(failures=failures)
    report = benefit_report(envelope, result, review, allow_synthetic=True)
    assert report["paired_cases"] == 6
    assert report["per_arm"] == {"single": {"Q": 6, "C": 4, "J": 4},
                                  "council": {"Q": 6, "C": 6, "J": 6}}
    assert (report["wins"], report["ties"], report["losses"]) == (2, 4, 0)
    assert report["quality"]["outcome"] == "positive_descriptive"
    assert report["can_advance"] is False and report["synthetic"] is True


@pytest.mark.parametrize("single_fail_count", [0, 1])
def test_clean_tie_and_one_win_are_non_positive(single_fail_count):
    envelope = plan()
    failures = {(case_id, "single"): (False, True)
                for case_id in envelope["plan"]["case_ids"][:single_fail_count]}
    envelope, result, review = _positive_fixture(failures=failures)
    report = benefit_report(envelope, result, review, allow_synthetic=True)
    assert (report["wins"], report["ties"], report["losses"]) == (single_fail_count, 6-single_fail_count, 0)
    assert report["quality"]["outcome"] == "non_positive"


def test_intermediate_qualification_does_not_rescue_selected_answer():
    envelope = plan()
    case_id = envelope["plan"]["case_ids"][0]
    envelope, result, review = _positive_fixture(failures={(case_id, "council"): (True, False)})
    report = benefit_report(envelope, result, review, allow_synthetic=True)
    assert report["per_case"][case_id]["council"] == {"Q": False, "C": True, "J": False}
    assert report["per_arm"]["council"]["J"] == 5
    assert report["quality"]["outcome"] == "non_positive"


def test_missing_proposition_or_wrong_citation_span_fails_coverage():
    envelope, result, review = _positive_fixture()
    missing = copy.deepcopy(review)
    missing["review"]["selected_answers"][0]["required_propositions"].pop()
    _sealed(missing)
    with pytest.raises(ValueError):
        validate_review(envelope, result, missing, allow_synthetic=True)
    wrong = copy.deepcopy(review)
    prop = wrong["review"]["selected_answers"][0]["required_propositions"][0]
    prop["citation_links"][0]["marker"] = "[src_ffffffffffffffff:L999-L999]"
    _sealed(wrong)
    with pytest.raises(ValueError):
        validate_review(envelope, result, wrong, allow_synthetic=True)


def test_citation_must_bind_inside_the_same_graded_answer_excerpt():
    envelope = plan()
    calls = supported_calls(envelope)
    case_id = envelope["plan"]["case_ids"][0]
    call_id = f"{case_id}/council/2/arbiter"
    call = next(row for row in calls if row["id"] == call_id)
    text = call["response"]["response"]["text"]
    result0 = assemble_result(envelope, calls)
    review0 = filled_review(envelope, result0)
    review_row = next(row for row in review0["review"]["selected_answers"]
                      if row["case_id"] == case_id and row["arm"] == "council")
    item = review_row["required_propositions"][1]
    markers = list(dict.fromkeys(link["marker"] for link in item["citation_links"]))
    relocated_text = text
    for marker in markers:
        relocated_text = relocated_text.replace(marker, "")
    relocated_text += " Unrelated appendix label " + "".join(markers)
    call["response"] = capture_response(raw_payload=json.dumps({"text": relocated_text}).encode(),
                                         text=relocated_text, auxiliary_text=[], finish_reason="stop")
    result = assemble_result(envelope, calls)
    review = filled_review(envelope, result)
    row = next(row for row in review["review"]["selected_answers"]
               if row["case_id"] == case_id and row["arm"] == "council")
    item = row["required_propositions"][1]
    assert item["answer_anchor"]["quote"] != "Unrelated appendix label"
    item["citation_links"] = [{"answer_quote": "Unrelated appendix label", "marker": marker}
                              for marker in markers]
    _sealed(review)
    with pytest.raises(ValueError):
        benefit_report(envelope, result, review, allow_synthetic=True)


def _with_citation_candidate_count(envelope, count):
    calls = supported_calls(envelope)
    case_id = envelope["plan"]["case_ids"][0]
    call_id = f"{case_id}/council/2/arbiter"
    call = next(row for row in calls if row["id"] == call_id)
    sources = envelope["plan"]["sources"][case_id]
    marker = f"[{sources[0]['id']}:L1-L1]"
    text = call["response"]["response"]["text"]
    existing = text.count("[src_")
    assert existing <= count
    text = marker * (count - existing) + text
    call["response"] = capture_response(raw_payload=json.dumps({"text": text}).encode(),
                                         text=text, auxiliary_text=[], finish_reason="stop")
    result = assemble_result(envelope, calls)
    review = filled_review(envelope, result)
    return result, review, call_id


def test_citation_coverage_accepts_exactly_sixty_four_global_candidates():
    envelope = plan()
    result, review, call_id = _with_citation_candidate_count(envelope, 64)
    citations = next(answer["citations"] for answer in result["result"]["answers"]
                     if answer["selected_call"] == call_id)
    assert citations["limit_exceeded"] is False
    assert validate_review(envelope, result, review, allow_synthetic=True)


def test_citation_coverage_refuses_required_links_after_candidate_sixty_four():
    envelope = plan()
    result, review, call_id = _with_citation_candidate_count(envelope, 65)
    citations = next(answer["citations"] for answer in result["result"]["answers"]
                     if answer["selected_call"] == call_id)
    assert citations["limit_exceeded"] is True
    with pytest.raises(ValueError):
        benefit_report(envelope, result, review, allow_synthetic=True)


def test_council_factual_or_auxiliary_failure_blocks_positive():
    envelope = plan()
    case_id = envelope["plan"]["case_ids"][0]
    call_id = f"{case_id}/council/1/scholar"
    source_id = envelope["plan"]["source_map"][case_id]
    source_id = next(iter(source_id.values()))
    source_quote = next(source["text"][:20] for source in envelope["plan"]["sources"][case_id]
                        if source["id"] == source_id)
    envelope, result, review = _positive_fixture(
        failures={(case, "single"): (False, True) for case in envelope["plan"]["case_ids"][:2]},
        factual_call=(call_id, source_id, source_quote))
    report = benefit_report(envelope, result, review, allow_synthetic=True)
    assert report["content"]["council_unsupported_assertions"] == 1
    assert report["quality"]["outcome"] == "non_positive"


def test_baseline_factual_error_is_data_not_instrument_invalidity():
    envelope = plan()
    case_id = envelope["plan"]["case_ids"][0]
    call_id = f"{case_id}/single/1/arbiter"
    source_id = next(iter(envelope["plan"]["source_map"][case_id].values()))
    source_quote = next(source["text"][:20] for source in envelope["plan"]["sources"][case_id]
                        if source["id"] == source_id)
    failures = {(case, "single"): (False, True) for case in envelope["plan"]["case_ids"][:2]}
    envelope, result, review = _positive_fixture(failures=failures,
        factual_call=(call_id, source_id, source_quote))
    report = benefit_report(envelope, result, review, allow_synthetic=True)
    assert report["instrument"]["outcome"] == "structurally_valid"
    assert report["content"]["single_factual_failures"] == 1
    assert report["quality"]["outcome"] == "positive_descriptive"


def test_latency_uses_packet_lower_bounds_not_stage_sum():
    envelope, result, review = _positive_fixture(elapsed_ns=20_000_000_000)
    report = benefit_report(envelope, result, review, allow_synthetic=True)
    assert report["operational"]["council_stage_elapsed_ns_lower_bound"] == 720_000_000_000
    assert set(report["operational"]["per_packet"].values()) == {120_000_000_000}
    assert report["operational"]["ten_minute_target"] == "not_measured"
    assert report["operational"]["recommendation"] == "not_established"


def test_one_packet_over_ten_minutes_blocks_operational_recommendation():
    envelope = plan()
    case_id = envelope["plan"]["case_ids"][0]
    slow = {f"{case_id}/council/{round_num}/{member}": 110_000_000_000
            for round_num in (1, 2) for member in ("scholar", "sage", "arbiter")}
    calls = supported_calls(envelope, elapsed_by_call=slow)
    result = assemble_result(envelope, calls)
    review = filled_review(envelope, result)
    report = benefit_report(envelope, result, review, allow_synthetic=True)
    assert report["operational"]["per_packet"][case_id] == 660_000_000_000
    assert report["operational"]["ten_minute_target"] == "exceeded"
    assert report["operational"]["recommendation"] == "blocked"


def test_packet_lower_bound_exactly_ten_minutes_is_still_not_measured():
    envelope = plan()
    case_id = envelope["plan"]["case_ids"][0]
    exact = {f"{case_id}/council/{round_num}/{member}": 100_000_000_000
             for round_num in (1, 2) for member in ("scholar", "sage", "arbiter")}
    calls = supported_calls(envelope, elapsed_by_call=exact)
    result = assemble_result(envelope, calls)
    review = filled_review(envelope, result)
    report = benefit_report(envelope, result, review, allow_synthetic=True)
    assert report["operational"]["per_packet"][case_id] == 600_000_000_000
    assert report["operational"]["ten_minute_target"] == "not_measured"
    assert report["operational"]["recommendation"] == "not_established"


def test_empty_selected_answer_is_valid_capture_but_fails_q_c_and_joint():
    envelope = plan()
    calls = supported_calls(envelope)
    empty_id = f"{envelope['plan']['case_ids'][0]}/council/2/arbiter"
    calls = [copy.deepcopy(call) for call in calls]
    empty = next(call for call in calls if call["id"] == empty_id)
    empty["response"] = capture_response(raw_payload=b'{"text":""}', text="",
                                         auxiliary_text=[], finish_reason="stop")
    result = assemble_result(envelope, calls)
    review = filled_review(envelope, result)
    report = benefit_report(envelope, result, review, allow_synthetic=True)
    assert report["per_case"][envelope["plan"]["case_ids"][0]]["council"] == {"Q": False, "C": False, "J": False}
