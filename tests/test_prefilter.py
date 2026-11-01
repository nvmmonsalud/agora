"""M7 pre-filter calibration: the refusals carry the milestone, not the arithmetic.

Acceptance for M7 is a confusion matrix with denominators, measured against human labels on at
least 100 items. A number computed from eleven items, or from labels the evaluated model wrote
itself, is not a measurement. Written before the implementation, against
`docs/milestones/2026-10-30-m7-prefilter-calibration.md`.
"""

import json
import pathlib
import sys

import pytest

from agora.prefilter import (
    DECISIONS,
    LABELS,
    MIN_LABELLED,
    PrefilterError,
    calibrate,
    classify,
)


def _record(item_id, label, *, labelled_by="human:nvm", text=None, criterion="c"):
    return {
        "item_id": item_id,
        "criterion": criterion,
        "text": text if text is not None else f"item {item_id}",
        "label": label,
        "labelled_by": labelled_by,
    }


def _records(count=MIN_LABELLED, mechanical=70):
    """A deterministic 100-item sample: `mechanical` items labelled mechanical, rest judgment."""
    out = []
    for index in range(count):
        label = "mechanical" if index < mechanical else "judgment"
        # Items carrying a checkable token classify as mechanical; the rest abstain.
        text = (f"deadline: 2026-{1 + index % 12:02d}-15 ref {index}"
                if index % 2 == 0 else f"narrative {index}")
        out.append(_record(f"item-{index:03d}", label, text=text))
    return out


def test_the_threshold_is_a_hundred_and_ninety_nine_refuses():
    assert MIN_LABELLED == 100
    with pytest.raises(PrefilterError) as error:
        calibrate(_records(99))
    assert "min_labelled" in str(error.value)


def test_exactly_the_threshold_produces_a_report():
    report = calibrate(_records(100))
    assert report["labelled_items"] == 100
    assert set(report["confusion"]) == {"mechanical", "judgment"}


def test_labels_without_a_human_attestation_refuse_the_run_and_name_the_item():
    """A label with no `human:` attestation refuses, and the refusal names the item.

    Note what this does NOT test: whether the attester is a person. `human:gpt-6.1-sol` matches the
    shape and is accepted (see test_provenance_does_not_claim_to_detect_models). The name of this
    test used to claim "model produced labels refuse", which was the withdrawn claim; the behaviour
    was always a shape refusal.
    """
    records = _records()
    records[7]["labelled_by"] = "model:gpt-6.1-sol"
    with pytest.raises(PrefilterError) as error:
        calibrate(records)
    assert "label_not_human" in str(error.value)
    assert "item-007" in str(error.value)


def test_duplicate_item_ids_refuse_the_run():
    records = _records()
    records[-1]["item_id"] = records[0]["item_id"]
    with pytest.raises(PrefilterError) as error:
        calibrate(records)
    assert "duplicate_item" in str(error.value)


def test_an_unknown_label_refuses_the_run():
    records = _records()
    records[3]["label"] = "probably"
    with pytest.raises(PrefilterError):
        calibrate(records)


def test_every_rate_carries_its_denominator():
    report = calibrate(_records())
    for metric in ("precision", "recall"):
        entry = report[metric]["mechanical"]
        assert set(entry) == {"value", "numerator", "denominator"}
        assert entry["denominator"] > 0
        assert entry["value"] == pytest.approx(entry["numerator"] / entry["denominator"])
    assert report["abstention_rate"]["denominator"] == report["labelled_items"]


def test_the_confusion_matrix_counts_every_item_exactly_once():
    report = calibrate(_records())
    total = sum(sum(row.values()) for row in report["confusion"].values())
    assert total == report["labelled_items"]
    assert report["abstentions"] == sum(
        row["needs_human"] for row in report["confusion"].values()
    )


def test_a_known_sample_produces_the_expected_confusion_matrix():
    """Hand-checkable arithmetic beats a plausible-looking percentage."""
    records = []
    # 60 true mechanical, all decided mechanical
    for index in range(60):
        records.append(_record(f"m-{index:03d}", "mechanical",
                               text=f"deadline: 2026-01-{1 + index % 28:02d} ref {index}"))
    # 20 true mechanical, missed (abstained)
    for index in range(20):
        records.append(_record(f"miss-{index:03d}", "mechanical", text=f"vague promise {index}"))
    # 20 true judgment, correctly abstained
    for index in range(20):
        records.append(_record(f"j-{index:03d}", "judgment", text=f"narrative {index}"))

    report = calibrate(records)
    assert report["confusion"]["mechanical"] == {"mechanical": 60, "needs_human": 20}
    assert report["confusion"]["judgment"] == {"mechanical": 0, "needs_human": 20}
    assert report["precision"]["mechanical"] == {"value": 1.0, "numerator": 60, "denominator": 60}
    assert report["recall"]["mechanical"] == {"value": 0.75, "numerator": 60, "denominator": 80}
    assert report["abstentions"] == 40


def test_the_report_is_deterministic_and_records_a_dataset_digest():
    first = calibrate(_records())
    second = calibrate(_records())
    assert first == second
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)
    assert len(first["dataset_sha256"]) == 64


def test_building_a_report_makes_no_provider_call(monkeypatch):
    """M7 measures; it does not spend. Any provider client use fails this test."""
    import agora.llm as llm_module

    def explode(*args, **kwargs):
        raise AssertionError("calibration reached the provider layer")

    for name in dir(llm_module):
        if name.startswith("_"):
            continue
        attribute = getattr(llm_module, name)
        if callable(attribute) and not isinstance(attribute, type):
            monkeypatch.setattr(llm_module, name, explode, raising=False)

    report = calibrate(_records())
    assert report["labelled_items"] == MIN_LABELLED


def test_a_mechanical_decision_must_show_its_evidence():
    decided = classify("deadline: 2026-10-16", criterion="deadline_is_dated")
    assert decided["decision"] in DECISIONS
    if decided["decision"] == "mechanical":
        assert decided.get("evidence"), "a mechanical decision without evidence is an opinion"

    vague = classify("the parties acted in good faith", criterion="good_faith")
    assert vague["decision"] == "needs_human"
    assert not vague.get("evidence")


def test_the_decision_vocabulary_has_no_third_state():
    """Ambiguity must route to a human by construction, not to an 'uncertain' limbo."""
    assert set(DECISIONS) == {"mechanical", "needs_human"}
    assert set(LABELS) == {"mechanical", "judgment"}


def test_labels_and_decisions_are_documented_as_different_things():
    """A label is what is true; a decision is what the filter will do. Conflating them is the bug."""
    assert set(LABELS) != set(DECISIONS)
    assert "judgment" not in DECISIONS


def test_the_report_round_trips_through_json(tmp_path):
    report = calibrate(_records())
    path = tmp_path / "calibration.json"
    path.write_text(json.dumps(report, sort_keys=True, indent=2), encoding="utf-8")
    assert json.loads(path.read_text(encoding="utf-8"))["labelled_items"] == MIN_LABELLED


def test_the_module_does_not_import_the_files_m7_must_not_touch():
    """M7 must not edit the citation resolver or the source boundary."""
    source = pathlib.Path("agora/prefilter.py").read_text(encoding="utf-8")
    assert "agora.citations" not in source
    assert "agora.sources" not in source


def test_ids_that_differ_from_their_normalised_form_are_refused():
    """Whitespace and NFC variants of one id evaded duplicate detection.

    Duplicating an item by trailing space moved precision from 17/48 to 18/49 — the cheapest
    possible way to add a denominator. Ids must be canonical, not silently rewritten.
    """
    records = _records()
    records[1]["item_id"] = records[1]["item_id"] + "  "
    with pytest.raises(PrefilterError) as error:
        calibrate(records)
    assert "invalid_item_id" in str(error.value)


def test_confusable_duplicates_are_refused_before_the_gate():
    import unicodedata

    records = _records()
    # "é" decomposed vs composed: different bytes, same text.
    records[2]["item_id"] = unicodedata.normalize("NFD", "m7-é")
    with pytest.raises(PrefilterError) as error:
        calibrate(records)
    assert "invalid_item_id" in str(error.value)


def test_provenance_must_name_a_human_not_a_prefix():
    """`startswith("human:")` accepted "human:" and "human:model:x" — a prefix is not a person."""
    for bogus in ("human:", "human:model:x", "human:two words", "human"):
        records = _records()
        records[0]["labelled_by"] = bogus
        with pytest.raises(PrefilterError) as error:
            calibrate(records)
        assert "label_not_human" in str(error.value), bogus


def test_a_degenerate_abstention_run_cannot_publish_a_perfect_score():
    """99% abstention with one lucky decision produced precision = recall = 1/1.

    Abstention shrinks the denominator, so a filter that decides almost nothing could report a
    flawless score. Below the minimum decision count there is no metric.
    """
    records = []
    for index in range(99):
        records.append(_record(f"j-{index:03d}", "judgment", text=f"narrative {index}"))
    records.append(_record("m-000", "mechanical", text="deadline: 2026-10-16"))

    with pytest.raises(PrefilterError) as error:
        calibrate(records)
    assert "insufficient_decisions" in str(error.value)


def test_precision_denominator_below_floor_refuses_independently():
    records = [_record(f"m-{i:03d}", "mechanical", text=f"date 2026-10-16 ref {i}")
               for i in range(9)]
    records += [_record(f"j-{i:03d}", "mechanical", text=f"narrative {i}")
                for i in range(91)]
    with pytest.raises(PrefilterError, match="insufficient_decisions: precision has 9 items"):
        calibrate(records)


def test_recall_denominator_below_floor_refuses_independently():
    records = [_record(f"m-{i:03d}", "mechanical", text=f"date 2026-10-16 ref {i}")
               for i in range(9)]
    records += [_record(f"d-{i:03d}", "judgment", text=f"date 2026-10-16 ref {i + 9}")
                for i in range(16)]
    records += [_record(f"j-{i:03d}", "judgment", text=f"narrative {i}")
                for i in range(75)]
    with pytest.raises(PrefilterError, match="insufficient_decisions: recall has 9 items"):
        calibrate(records)


def test_the_minimum_decision_count_is_documented():
    from agora.prefilter import MIN_DECISIONS

    assert isinstance(MIN_DECISIONS, int) and 1 < MIN_DECISIONS <= MIN_LABELLED


def test_at_the_item_minimum_coverage_binds_before_the_decision_floor():
    """With 100 items, the 75% coverage ceiling requires 25 decisions, not the 10-item floor.

    The count floor and the coverage ceiling are not two ways of saying the same thing: at the
    smallest legal sample the ceiling is the binding rule. Stating that here stops a future reader
    from believing MIN_DECISIONS is the only limit.
    """
    from agora.prefilter import MAX_ABSTENTION_RATE, MIN_DECISIONS

    publishable = MIN_LABELLED - int(MIN_LABELLED * MAX_ABSTENTION_RATE)
    assert publishable > MIN_DECISIONS, "the ceiling should bind first at the item minimum"

    records = []
    for index in range(publishable):
        records.append(_record(f"m-{index:03d}", "mechanical",
                               text=f"deadline: 2026-10-16 ref {index}"))
    for index in range(MIN_LABELLED - publishable):
        records.append(_record(f"j-{index:03d}", "judgment", text=f"narrative {index}"))

    report = calibrate(records)
    assert report["precision"]["mechanical"]["denominator"] == publishable

    one_fewer = records[1:]
    one_fewer.append(_record("j-extra", "judgment", text="narrative extra"))
    with pytest.raises(PrefilterError) as error:
        calibrate(one_fewer)
    assert "insufficient_coverage" in str(error.value) or "insufficient_decisions" in str(error.value)


def test_provenance_does_not_claim_to_detect_models():
    """The model-marker denylist is gone, because it accepted deepseek, llama, qwen and o1.

    A guard that names some models and misses others is worse than a documented limitation: it
    invites trust it cannot hold. `labelled_by` is an attestation; detection is not attempted.
    """
    records = _records()
    records[0]["labelled_by"] = "human:gpt-6.1-sol"
    report = calibrate(records)          # accepted, and the report says who attested
    assert "human:gpt-6.1-sol" in report["labelled_by"]


def test_invisible_and_case_variant_identifiers_are_refused():
    """NUL, zero-width space and full-width digits each passed as a "distinct" item.

    One repeated item with a hundred invisible suffixes cleared the gate on its own.
    """
    for bad in ("m\x00-1", "m\u200b-1", "ｍ-1", "M-1", " m-1", "m 1"):
        records = _records()
        records[1]["item_id"] = bad
        with pytest.raises(PrefilterError) as error:
            calibrate(records)
        assert "invalid_item_id" in str(error.value), repr(bad)


def test_high_abstention_with_enough_decisions_still_refuses():
    """An absolute count was not enough: 10 decisions out of 10,000 published 1.0 and 1.0."""
    from agora.prefilter import MAX_ABSTENTION_RATE

    assert 0 < MAX_ABSTENTION_RATE < 1
    records = [ _record(f"m-{i:03d}", "mechanical", text=f"deadline: 2026-10-16 ref {i}")
                for i in range(10) ]
    records += [ _record(f"j-{i:04d}", "judgment", text=f"narrative {i}")
                 for i in range(90) ]
    # 10 decided / 100 items = 90% abstention, over the 75% ceiling
    with pytest.raises(PrefilterError) as error:
        calibrate(records)
    assert "insufficient_coverage" in str(error.value)


def test_a_renamed_copy_is_the_same_item_and_refuses():
    """Unique ids were not enough: one item copied under 100 ids published 1.0 and 1.0.

    Identity is the content. A copy under a fresh id is the same evidence, and counting it twice
    is the same trick as duplicating an id, only better dressed.
    """
    records = []
    for index in range(MIN_LABELLED):
        records.append(_record(f"copy-{index:03d}", "mechanical",
                               text="deadline: 2026-10-16 the same passage every time"))
    with pytest.raises(PrefilterError) as error:
        calibrate(records)
    assert "duplicate_content" in str(error.value)
    assert "copy-000" in str(error.value)


def test_the_same_text_under_a_different_criterion_is_a_different_item():
    """Deduplicating on text alone would collapse legitimate multi-criterion labelling."""
    records = _records()
    duplicate = dict(records[0])
    duplicate["item_id"] = "second-criterion"
    duplicate["criterion"] = "a genuinely different criterion"
    report = calibrate(records + [duplicate])
    assert report["labelled_items"] == MIN_LABELLED + 1


def test_case_variants_of_one_passage_are_one_item():
    """Case was not normalised, so a hundred case variants published precision and recall of 1.0.

    One item is copied under a new id with different case. Deleting the casefold must make this
    test fail; an earlier version of it alternated two branches whose members were byte-identical,
    so it passed on exact duplicates and never touched the normalisation it claimed to test.
    """
    records = _records()
    copy = dict(records[0])
    copy["item_id"] = "case-copy"
    copy["text"] = records[0]["text"].upper()
    assert copy["text"] != records[0]["text"]
    with pytest.raises(PrefilterError) as error:
        calibrate(records + [copy])
    assert "duplicate_content" in str(error.value)


def test_criterion_whitespace_variants_do_not_create_new_items():
    """Same defect as the case test: one variant against the original, not two identical branches."""
    records = _records()
    copy = dict(records[0])
    copy["item_id"] = "crit-copy"
    copy["criterion"] = records[0]["criterion"] + "   "
    assert copy["criterion"] != records[0]["criterion"]
    with pytest.raises(PrefilterError) as error:
        calibrate(records + [copy])
    assert "duplicate_content" in str(error.value)


def test_near_duplicates_are_not_detected_and_the_contract_says_so():
    """A paraphrase or a one-word edit is still a second item. This is a stated limitation.

    The test exists so the limitation is visible in code rather than discovered later. Dedup is
    exact after casefold and whitespace normalisation; semantic duplication belongs to the
    labeller and the validator, not to this function.
    """
    records = []
    for index in range(MIN_LABELLED):
        records.append(_record(f"near-{index:03d}", "mechanical",
                               text=f"deadline: 2026-10-16 passage variant {index}"))
    report = calibrate(records)      # accepted, because these ARE distinct passages
    assert report["labelled_items"] == MIN_LABELLED

    contract = pathlib.Path("docs/milestones/2026-10-30-m7-prefilter-calibration.md").read_text()
    assert "near-duplicate" in contract.lower() or "near duplicate" in contract.lower()


def test_ambiguity_is_not_detected_and_the_contract_says_so():
    """A criterion a reader would call ambiguous returns `mechanical` if it contains a date.

    The contract used to say ambiguity routes to a human "by construction". It does not. The
    output vocabulary has no third state, which is a weaker guarantee than the one claimed, and
    this test exists so the difference is visible to whoever reads the code next.
    """
    from agora.prefilter import classify

    # A full ISO date is present, but which effective date governs is disputed - a reader would
    # call this ambiguous. The predicate calls it mechanical because it sees the token.
    ambiguous = ("the deal closed around 2026-03-14, though the parties dispute which effective "
                 "date governs and the purchase price was later adjusted")
    assert classify(ambiguous, criterion="price")["decision"] == "mechanical"

    contract = pathlib.Path("docs/milestones/2026-10-30-m7-prefilter-calibration.md").read_text()
    assert "does not detect ambiguity" in contract
    assert "enforced by the output type: there is no `uncertain`" not in contract


def test_a_date_unrelated_to_the_criterion_still_returns_mechanical():
    """The predicate never reads the criterion. This is the documented narrowness, pinned."""
    from agora.prefilter import classify

    verdict = classify(
        "payment terms are net thirty days as of 2026-05-01 and the schedules are annexed",
        criterion="entity_names_are_consistent_across_exhibits",
    )
    assert verdict["decision"] == "mechanical"

    contract = pathlib.Path("docs/milestones/2026-10-30-m7-prefilter-calibration.md").read_text()
    # The rewrite replaced the phrase this used to pin, so it asserts the two properties the
    # contract must state rather than one exact sentence: it is not a checkability judge, and the
    # predicate never reads the criterion.
    assert "checkability judge" in contract
    assert "never reads the criterion" in contract


def test_an_empty_item_id_refuses_as_a_malformed_record():
    """The empty id fails the record shape before it reaches the identifier alphabet."""
    records = _records()
    records[0]["item_id"] = ""
    with pytest.raises(PrefilterError) as error:
        calibrate(records)
    assert "malformed_record" in str(error.value)
