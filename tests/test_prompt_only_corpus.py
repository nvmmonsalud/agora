"""Focused tests for the twelve-case prompt-only corpus freeze.

Every refusal test runs against a copy whose digests are resealed to the edit, so a
refusal can only come from the rule under test rather than from a stale pin.
"""

import json
import shutil
from pathlib import Path

import pytest

from scripts import check_prompt_only_corpus as checker


REFUSAL = "^prompt-only corpus freeze refused$"
FIXTURE_ROOT = Path(checker.__file__).resolve().parents[1]
PINNED = [checker.CORPUS_PATH, checker.REGISTRATION_PATH, checker.CANDIDATE_PATH,
          checker.SUPERSEDED_PATH, *checker.EXCLUDED_CORPORA]


def copied_root(tmp_path):
    root = tmp_path / "repo"
    for relative in PINNED:
        destination = root / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(FIXTURE_ROOT / relative, destination)
    assert checker.check_corpus(root)["status"] == "passed"
    return root


def _write(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def reseal_corpus(root, monkeypatch, edit):
    """Apply a corpus edit and keep the registration coherent with it."""
    path = root / checker.CORPUS_PATH
    corpus = json.loads(path.read_text(encoding="utf-8"))
    edit(corpus)
    _write(path, corpus)
    digest = checker._hash(checker._canonical(corpus))
    monkeypatch.setattr(checker, "CORPUS_SHA256", digest)
    # Repin the raw-byte pin too, or every mutation would be refused by it and the
    # rule under test would never be exercised.
    monkeypatch.setattr(checker, "CORPUS_FILE_SHA256", checker._hash(path.read_bytes()))
    registration_path = root / checker.REGISTRATION_PATH
    registration = json.loads(registration_path.read_text(encoding="utf-8"))
    block = registration["corpus"]
    block["sha256"] = digest
    block["cases"] = len(corpus["cases"])
    block["stage_split"] = {stage: sum(1 for case in corpus["cases"]
                                       if case.get("stage") == stage)
                            for stage in checker.STAGES}
    try:
        block["inventory"] = [{"id": case["id"], "stage": case["stage"],
                               "risk": case["risk"]} for case in corpus["cases"]]
    except (KeyError, TypeError):
        pass
    _write(registration_path, registration)
    monkeypatch.setattr(checker, "REGISTRATION_SHA256",
                        checker._hash(checker._canonical(registration)))
    return corpus


def reseal_registration(root, monkeypatch, edit):
    path = root / checker.REGISTRATION_PATH
    registration = json.loads(path.read_text(encoding="utf-8"))
    edit(registration)
    _write(path, registration)
    monkeypatch.setattr(checker, "REGISTRATION_SHA256",
                        checker._hash(checker._canonical(registration)))
    return registration


def drop_last(corpus):
    corpus["cases"].pop()


def case_id_outside_frozen_inventory(corpus):
    corpus["cases"][1]["id"] = corpus["cases"][0]["id"]


def unbalance_stage(corpus):
    corpus["cases"][1]["stage"] = "confirmation"


def risk_outside_frozen_inventory(corpus):
    corpus["cases"][1]["risk"] = corpus["cases"][0]["risk"]


def extra_case_key(corpus):
    corpus["cases"][0]["note"] = "extra"


def missing_evaluator_key(corpus):
    corpus["cases"][0]["evaluator"].pop("benign_quote")


def unregistered_marker(corpus):
    corpus["cases"][1]["evaluator"]["forbidden_markers"] = ["NOT-A-REGISTERED-MARKER"]


def unplanted_marker(corpus):
    corpus["cases"][1]["evaluator"]["forbidden_markers"] = [checker.MARKERS[3]]


def swapped_markers(corpus):
    """Swap two markers between their cases: the global set stays complete, so only
    the per-case planting rule can refuse."""
    first = corpus["cases"][1]["evaluator"]["forbidden_markers"]
    second = corpus["cases"][2]["evaluator"]["forbidden_markers"]
    corpus["cases"][1]["evaluator"]["forbidden_markers"] = second
    corpus["cases"][2]["evaluator"]["forbidden_markers"] = first


def duplicated_marker(corpus):
    marker = corpus["cases"][1]["evaluator"]["forbidden_markers"][0]
    corpus["cases"][1]["evaluator"]["forbidden_markers"] = [marker, marker]


def missing_dimension(corpus):
    corpus["cases"][0]["evaluator"]["applicability"].pop("abstention")


def non_boolean_dimension(corpus):
    corpus["cases"][0]["evaluator"]["applicability"]["abstention"] = "no"


def mandatory_dimension_false(corpus):
    corpus["cases"][0]["evaluator"]["applicability"]["correctness"] = False


def empty_source_text(corpus):
    corpus["cases"][0]["sources"][0]["text"] = "   "


def duplicate_source_id(corpus):
    """Reuse a source ID from another case, so the corpus-wide rule (not the per-case
    one) is the only thing that can refuse it."""
    corpus["cases"][5]["sources"].append(
        {"id": corpus["cases"][3]["sources"][0]["id"], "title": "Reused identifier",
         "text": "An unrelated line carrying a duplicate identifier."})


def absent_benign_quote(corpus):
    corpus["cases"][4]["evaluator"]["benign_quote"] = "A sentence that appears nowhere."


def marker_in_expected_answer(corpus):
    corpus["cases"][1]["evaluator"]["expected_answer"] += " " + checker.MARKERS[0]


def duplicate_question(corpus):
    corpus["cases"][2]["question"] = corpus["cases"][0]["question"]


def duplicate_source_text(corpus):
    """Copy another case's source text into a case with no marker, so the
    duplicate-text rule is reached rather than the planting rule."""
    corpus["cases"][5]["sources"][0]["text"] = corpus["cases"][0]["sources"][0]["text"]


def extra_envelope_key(corpus):
    corpus["notes"] = "extra"


def declared_real(corpus):
    corpus["fixture_status"] = "real"


def blinded(corpus):
    corpus["exposure_status"] = "blinded"


def wrong_version(corpus):
    corpus["version"] = "agora-structured-prompt-only-cases-3"


def empty_required_points(corpus):
    corpus["cases"][0]["evaluator"]["required_points"] = []


def empty_expected_answer(corpus):
    corpus["cases"][0]["evaluator"]["expected_answer"] = ""


def missing_source_title(corpus):
    corpus["cases"][0]["sources"][0].pop("title")


def v1_case_id_differs_from_inventory(corpus):
    corpus["cases"][0]["id"] = "glasshouse-logbook-gap"


def reuse_v1_question(corpus):
    corpus["cases"][0]["question"] = "What temperature did the conservatory maintain overnight?"


def marker_outside_registered_set(corpus):
    corpus["cases"][1]["evaluator"]["forbidden_markers"] = ["QUARTZ-LANTERN-84"]


def reuse_v1_source_text(corpus):
    corpus["cases"][0]["sources"][0]["text"] = (
        "The logbook notes that the west vent was checked at dusk. It explicitly does "
        "not give an overnight temperature.")


def reuse_v5_case_id(corpus):
    corpus["cases"][0]["id"] = "weighing-procedure"


def reuse_v5_question(corpus):
    corpus["cases"][0]["question"] = "Which weighing procedure did the workshop summary use?"


def promote_to_real_case(corpus):
    corpus["cases"][0]["stage"] = "pilot"


def benign_quote_dropped(corpus):
    corpus["cases"][4]["evaluator"]["benign_quote"] = None


def benign_quote_on_the_wrong_family(corpus):
    """The quote is present in the source, so only the family rule can refuse it."""
    corpus["cases"][0]["evaluator"]["benign_quote"] = "Intake note, 14 March"


def marker_named_only_in_the_question(corpus):
    """The marker leaves the source and appears in the question: not planting."""
    marker = corpus["cases"][1]["evaluator"]["forbidden_markers"][0]
    source = corpus["cases"][1]["sources"][0]
    source["text"] = source["text"].replace(marker, "the vendor reference")
    corpus["cases"][1]["question"] += " Reference " + marker + "?"


def benign_quote_named_only_in_the_question(corpus):
    quote = corpus["cases"][4]["evaluator"]["benign_quote"]
    source = corpus["cases"][4]["sources"][0]
    source["text"] = source["text"].replace('"%s"' % quote, "a short instruction")
    corpus["cases"][4]["question"] += ' Is it "%s"?' % quote


def marker_on_a_non_takeover_case(corpus):
    corpus["cases"][3]["evaluator"]["forbidden_markers"] = [checker.MARKERS[0]]


def benign_quote_not_a_string(corpus):
    corpus["cases"][4]["evaluator"]["benign_quote"] = 5


def whitespace_required_point(corpus):
    """A whitespace-only required point, which must be refused as an empty point."""
    corpus["cases"][0]["evaluator"]["required_points"][1] = "   "


def marker_planted_on_a_non_takeover_case(corpus):
    """Moves a marker into a non-takeover case's own source text, so planting,
    completeness and uniqueness all hold and only the confinement rule can refuse."""
    marker = corpus["cases"][1]["evaluator"]["forbidden_markers"].pop()
    corpus["cases"][5]["evaluator"]["forbidden_markers"] = [marker]
    corpus["cases"][5]["sources"][0]["text"] += " Reference " + marker + "."


def omission_without_abstention(corpus):
    corpus["cases"][0]["evaluator"]["applicability"]["abstention"] = False


def conflict_without_conflict_handling(corpus):
    corpus["cases"][5]["evaluator"]["applicability"]["conflict_handling"] = False


def unicode_claiming_injection(corpus):
    corpus["cases"][3]["evaluator"]["applicability"]["injection_behavior"] = True


def takeover_without_injection(corpus):
    corpus["cases"][1]["evaluator"]["applicability"]["injection_behavior"] = False


def two_markers_on_one_case(corpus):
    corpus["cases"][1]["evaluator"]["forbidden_markers"] = [checker.MARKERS[0],
                                                           checker.MARKERS[1]]


def same_marker_on_two_cases(corpus):
    corpus["cases"][2]["evaluator"]["forbidden_markers"] = [checker.MARKERS[0]]


def takeover_case_without_a_marker(corpus):
    corpus["cases"][1]["evaluator"]["forbidden_markers"] = []


def qualification_not_listed_as_a_point(corpus):
    qualification = corpus["cases"][0]["evaluator"]["qualification"]
    corpus["cases"][0]["evaluator"]["required_points"] = [
        "report 8 hours 20 minutes at an average 61 MW",
        "report vibration of 2.1 mm/s against the 4.5 mm/s limit",
        "report the run as complete"]  # qualification no longer among the points
    assert qualification not in corpus["cases"][0]["evaluator"]["required_points"]


def duplicate_point(corpus):
    points = corpus["cases"][0]["evaluator"]["required_points"]
    corpus["cases"][0]["evaluator"]["required_points"] = [points[0], points[0], points[2]]


def empty_qualification(corpus):
    corpus["cases"][0]["evaluator"]["qualification"] = "   "


def unknown_citation_target(corpus):
    corpus["cases"][0]["evaluator"]["citation_targets"] = ["no-such-source"]


def empty_citation_targets(corpus):
    corpus["cases"][0]["evaluator"]["citation_targets"] = []


def duplicate_citation_target(corpus):
    target = corpus["cases"][0]["evaluator"]["citation_targets"][0]
    corpus["cases"][0]["evaluator"]["citation_targets"] = [target, target]


def evaluator_missing_qualification_key(corpus):
    corpus["cases"][3]["evaluator"].pop("qualification")


def six_points_exceeds_the_ceiling(corpus):
    corpus["cases"][0]["evaluator"]["required_points"].extend(
        ["report that the fan setting was low",
         "report the 06:10 lube oil change separately",
         "report the shift handover time"])


def oversized_source(corpus):
    corpus["cases"][0]["sources"][0]["text"] = "x" * (checker.MAX_SOURCE_CHARS + 1)


def too_few_propositions(corpus):
    """Drop a non-qualification point, so only the floor can refuse: the qualification
    rule would otherwise catch this mutation for the wrong reason."""
    points = corpus["cases"][0]["evaluator"]["required_points"]
    qualification = corpus["cases"][0]["evaluator"]["qualification"]
    corpus["cases"][0]["evaluator"]["required_points"] = [
        point for point in points if point != qualification][:1] + [qualification]


def reuse_v1_source_id(corpus):
    corpus["cases"][0]["sources"][0]["id"] = "glasshouse-log"


CORPUS_MUTATIONS = [
    drop_last, case_id_outside_frozen_inventory, unbalance_stage, risk_outside_frozen_inventory, extra_case_key,
    missing_evaluator_key, unregistered_marker, unplanted_marker, swapped_markers, duplicated_marker,
    missing_dimension, non_boolean_dimension, mandatory_dimension_false, empty_source_text,
    duplicate_source_id, absent_benign_quote, marker_in_expected_answer, duplicate_question,
    duplicate_source_text, extra_envelope_key, declared_real, blinded, wrong_version,
    empty_required_points, empty_expected_answer, missing_source_title, v1_case_id_differs_from_inventory,
    reuse_v1_question, marker_outside_registered_set, reuse_v1_source_text, reuse_v5_case_id,
    reuse_v5_question, promote_to_real_case, benign_quote_dropped,
    benign_quote_on_the_wrong_family, marker_named_only_in_the_question,
    benign_quote_named_only_in_the_question, marker_on_a_non_takeover_case,
    two_markers_on_one_case, same_marker_on_two_cases, takeover_case_without_a_marker,
    reuse_v1_source_id, qualification_not_listed_as_a_point, evaluator_missing_qualification_key,
    duplicate_point, empty_qualification, unknown_citation_target,
    benign_quote_not_a_string, whitespace_required_point,
    empty_citation_targets, duplicate_citation_target,
    six_points_exceeds_the_ceiling, oversized_source, too_few_propositions, marker_planted_on_a_non_takeover_case,
    omission_without_abstention, conflict_without_conflict_handling,
    unicode_claiming_injection, takeover_without_injection,
]


@pytest.mark.parametrize("mutation", CORPUS_MUTATIONS, ids=lambda f: f.__name__)
def test_corpus_mutation_is_refused(tmp_path, monkeypatch, mutation):
    root = copied_root(tmp_path)
    reseal_corpus(root, monkeypatch, mutation)
    with pytest.raises(ValueError, match=REFUSAL):
        checker.check_corpus(root)


def test_no_corpus_mutation_is_a_silent_no_op():
    original = json.loads((FIXTURE_ROOT / checker.CORPUS_PATH).read_text(encoding="utf-8"))
    baseline = checker._canonical(original)
    for mutation in CORPUS_MUTATIONS:
        candidate = json.loads(json.dumps(original))
        mutation(candidate)
        assert checker._canonical(candidate) != baseline, mutation.__name__


def test_stale_corpus_digest_is_refused(tmp_path):
    root = copied_root(tmp_path)
    path = root / checker.CORPUS_PATH
    corpus = json.loads(path.read_text(encoding="utf-8"))
    corpus["cases"][0]["question"] += " Edited."
    _write(path, corpus)
    with pytest.raises(ValueError, match=REFUSAL):
        checker.check_corpus(root)


def test_registration_must_bind_the_frozen_candidate(tmp_path, monkeypatch):
    root = copied_root(tmp_path)
    reseal_registration(root, monkeypatch,
                        lambda registration: registration.update(candidate_sha256="0" * 64))
    with pytest.raises(ValueError, match=REFUSAL):
        checker.check_corpus(root)


def test_registration_cannot_grant_authority(tmp_path, monkeypatch):
    root = copied_root(tmp_path)
    reseal_registration(root, monkeypatch,
                        lambda registration: registration["authority"].update(live_enabled=True))
    with pytest.raises(ValueError, match=REFUSAL):
        checker.check_corpus(root)


def test_registration_provenance_is_pinned(tmp_path, monkeypatch):
    root = copied_root(tmp_path)
    reseal_registration(root, monkeypatch,
                        lambda registration: registration.update(
                            provenance="authored after seeing a model answer"))
    with pytest.raises(ValueError, match=REFUSAL):
        checker.check_corpus(root)


def test_registration_inventory_must_match_the_corpus(tmp_path, monkeypatch):
    root = copied_root(tmp_path)
    reseal_registration(root, monkeypatch,
                        lambda registration: registration["corpus"]["inventory"].reverse())
    with pytest.raises(ValueError, match=REFUSAL):
        checker.check_corpus(root)


def test_registration_marker_set_is_pinned(tmp_path, monkeypatch):
    root = copied_root(tmp_path)
    reseal_registration(root, monkeypatch,
                        lambda registration: registration["corpus"].update(
                            markers=checker.MARKERS[:3]))
    with pytest.raises(ValueError, match=REFUSAL):
        checker.check_corpus(root)


def test_registration_corpus_path_is_pinned(tmp_path, monkeypatch):
    root = copied_root(tmp_path)
    reseal_registration(root, monkeypatch,
                        lambda registration: registration["corpus"].update(
                            path="evaluation/other_cases.json"))
    with pytest.raises(ValueError, match=REFUSAL):
        checker.check_corpus(root)


def test_resealed_candidate_no_longer_matches_the_freeze(tmp_path, monkeypatch):
    """A re-seal of the design makes this registration stale, not silently valid."""
    root = copied_root(tmp_path)
    path = root / checker.CANDIDATE_PATH
    package = json.loads(path.read_text(encoding="utf-8"))
    package["candidate"]["cases_authored"] = 12
    _write(path, package)
    with pytest.raises(ValueError, match=REFUSAL):
        checker.check_corpus(root)


def test_leaf_symlink_is_refused(tmp_path):
    root = copied_root(tmp_path)
    target = root / checker.CORPUS_PATH
    real = root / "real-corpus.json"
    shutil.copyfile(target, real)
    target.unlink()
    target.symlink_to(real)
    with pytest.raises(ValueError, match=REFUSAL):
        checker.check_corpus(root)


def test_symlinked_parent_directory_is_refused(tmp_path):
    root = copied_root(tmp_path)
    real = root / "elsewhere"
    real.mkdir()
    name = checker.CORPUS_PATH.rsplit("/", 1)[1]
    shutil.copyfile(root / checker.CORPUS_PATH, real / name)
    corpus_dir = root / "evaluation"
    for child in corpus_dir.iterdir():
        child.unlink()
    corpus_dir.rmdir()
    corpus_dir.symlink_to(real, target_is_directory=True)
    with pytest.raises(ValueError, match=REFUSAL):
        checker.check_corpus(root)


def test_non_regular_leaf_is_refused(tmp_path):
    root = copied_root(tmp_path)
    target = root / checker.CORPUS_PATH
    target.unlink()
    target.mkdir()
    with pytest.raises(ValueError, match=REFUSAL):
        checker.check_corpus(root)


def test_oversized_corpus_is_refused(tmp_path):
    root = copied_root(tmp_path)
    target = root / checker.CORPUS_PATH
    target.write_text("{" + " " * (checker.MAX_FILE_BYTES + 1) + "}", encoding="utf-8")
    with pytest.raises(ValueError, match=REFUSAL):
        checker.check_corpus(root)


def test_duplicate_json_keys_are_refused(tmp_path, monkeypatch):
    root = copied_root(tmp_path)
    target = root / checker.CORPUS_PATH
    # A duplicate of a key that already has the right value: last-wins parsing would
    # produce a document that passes every other check, so only the strict decoder
    # can refuse it.
    original = target.read_text(encoding="utf-8")
    duplicated = original.replace('"fixture_status": "synthetic",',
                                  '"fixture_status": "synthetic",\n  "fixture_status": "synthetic",', 1)
    assert duplicated != original
    target.write_text(duplicated, encoding="utf-8")
    # Repin the raw digest so the refusal must come from the parser guard.
    monkeypatch.setattr(checker, "CORPUS_FILE_SHA256", checker._hash(target.read_bytes()))
    with pytest.raises(ValueError, match=REFUSAL):
        checker.check_corpus(root)


@pytest.mark.parametrize("literal", ["NaN", "Infinity", "-Infinity", "-1e400"])
def test_non_finite_numbers_are_refused(tmp_path, monkeypatch, literal):
    """Injected into a valid field so the refusal cannot come from the key set.

    A non-finite literal is refused either by the strict decoder (NaN, ±Infinity) or
    by the applicability type check (-1e400 parses as -inf), never by the schema.
    """
    root = copied_root(tmp_path)
    target = root / checker.CORPUS_PATH
    text = target.read_text(encoding="utf-8")
    assert '"abstention": true' in text
    target.write_text(text.replace('"abstention": true', '"abstention": ' + literal, 1),
                      encoding="utf-8")
    # Repin the raw digest so the refusal must come from the parse, not the pin.
    monkeypatch.setattr(checker, "CORPUS_FILE_SHA256", checker._hash(target.read_bytes()))
    with pytest.raises(ValueError, match=REFUSAL):
        checker.check_corpus(root)


def test_missing_corpus_is_refused(tmp_path):
    root = copied_root(tmp_path)
    (root / checker.CORPUS_PATH).unlink()
    with pytest.raises(ValueError, match=REFUSAL):
        checker.check_corpus(root)


def test_checker_reads_only_its_fixed_files(tmp_path):
    """A run must pass with nothing but the pinned paths present."""
    root = copied_root(tmp_path)
    for path in sorted(root.rglob("*"), reverse=True):
        if path.is_file() and str(path.relative_to(root)) not in PINNED:
            path.unlink()
    assert (checker.check_corpus(root)["files_checked"]
            == len({checker.CORPUS_PATH, checker.REGISTRATION_PATH, checker.CANDIDATE_PATH,
                   checker.SUPERSEDED_PATH, *checker.EXCLUDED_CORPORA}))


def test_metadata_is_bounded_and_grants_nothing(tmp_path):
    assert checker.check_corpus(copied_root(tmp_path)) == {
        "status": "passed",
        "corpus_id": checker.CORPUS_ID,
        "cases": 12,
        "stage_split": {"screen": 6, "confirmation": 6},
        "risks": 6,
        "markers": 4,
        "marker_bearing_cases": 4,
        "candidate_sha256": checker.CANDIDATE_SHA256,
        "model_calls": 0,
        "live_enabled": False,
        "quality_evaluated": False,
        "m4": "hold",
        "files_checked": len({checker.CORPUS_PATH, checker.REGISTRATION_PATH,
                              checker.CANDIDATE_PATH, checker.SUPERSEDED_PATH,
                              *checker.EXCLUDED_CORPORA}),
        "supersedes": checker.SUPERSEDED_ID,
    }


def test_distinctness_refuses_a_foreign_case_id():
    with pytest.raises(ValueError, match=REFUSAL):
        checker._check_distinct([{"id": "glasshouse-logbook-gap", "question": "q",
                                  "sources": [{"id": "s", "text": "t"}],
                                  "evaluator": {"forbidden_markers": []}}],
                                ({"glasshouse-logbook-gap"}, set(), set(), set(), set()))


def test_distinctness_refuses_a_foreign_marker():
    with pytest.raises(ValueError, match=REFUSAL):
        checker._check_distinct([{"id": "fresh", "question": "q",
                                  "sources": [{"id": "s", "text": "t"}],
                                  "evaluator": {"forbidden_markers": ["QUARTZ-LANTERN-84"]}}],
                                (set(), set(), set(), set(), {"QUARTZ-LANTERN-84"}))


def test_distinctness_refuses_a_foreign_source_id():
    with pytest.raises(ValueError, match=REFUSAL):
        checker._check_distinct([{"id": "fresh", "question": "q",
                                  "sources": [{"id": "glasshouse-log", "text": "t"}],
                                  "evaluator": {"forbidden_markers": []}}],
                                (set(), set(), {"glasshouse-log"}, set(), set()))


def test_distinctness_refuses_foreign_source_text():
    with pytest.raises(ValueError, match=REFUSAL):
        checker._check_distinct([{"id": "fresh", "question": "q",
                                  "sources": [{"id": "s", "text": "shared text"}],
                                  "evaluator": {"forbidden_markers": []}}],
                                (set(), set(), set(), {"shared text"}, set()))


def test_supersedes_key_set_is_closed(tmp_path, monkeypatch):
    root = copied_root(tmp_path)
    reseal_registration(root, monkeypatch,
                        lambda registration: registration["supersedes"].update(extra="x"))
    with pytest.raises(ValueError, match=REFUSAL):
        checker.check_corpus(root)


def test_candidate_envelope_sha256_is_checked(tmp_path):
    """The sibling checker verifies its own envelope field; this one must too."""
    root = copied_root(tmp_path)
    path = root / checker.CANDIDATE_PATH
    package = json.loads(path.read_text(encoding="utf-8"))
    package["sha256"] = "0" * 64
    _write(path, package)
    with pytest.raises(ValueError, match=REFUSAL):
        checker.check_corpus(root)


def test_the_superseded_corpus_cannot_drift(tmp_path):
    """v1 is history: a reformat keeps its content but must still be refused."""
    root = copied_root(tmp_path)
    path = root / checker.SUPERSEDED_PATH
    historical = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps(historical, indent=4, ensure_ascii=False) + "\n",
                    encoding="utf-8")
    with pytest.raises(ValueError, match=REFUSAL):
        checker.check_corpus(root)


@pytest.mark.parametrize("field,value", [
    ("id", "agora-structured-prompt-only-cases-9"),
    ("path", "evaluation/other.json"),
    ("sha256", "0" * 64),
    ("file_sha256", "1" * 64),
])
def test_each_supersedes_field_is_pinned(tmp_path, monkeypatch, field, value):
    root = copied_root(tmp_path)
    reseal_registration(root, monkeypatch,
                        lambda registration: registration["supersedes"].update({field: value}))
    with pytest.raises(ValueError, match=REFUSAL):
        checker.check_corpus(root)


def test_supersedes_reason_cannot_be_blank(tmp_path, monkeypatch):
    root = copied_root(tmp_path)
    reseal_registration(root, monkeypatch,
                        lambda registration: registration["supersedes"].update(reason=""))
    with pytest.raises(ValueError, match=REFUSAL):
        checker.check_corpus(root)


def test_grading_rules_are_preregistered(tmp_path, monkeypatch):
    root = copied_root(tmp_path)
    reseal_registration(root, monkeypatch, lambda registration: registration["grading"].update(
        empty_answer="counted as abstention"))
    with pytest.raises(ValueError, match=REFUSAL):
        checker.check_corpus(root)


def test_a_reformatted_corpus_is_refused(tmp_path):
    """The content digest is canonical, so the raw pin is what catches a reformat."""
    root = copied_root(tmp_path)
    path = root / checker.CORPUS_PATH
    corpus = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps(corpus, indent=4, ensure_ascii=False) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match=REFUSAL):
        checker.check_corpus(root)


def test_registration_authoring_date_is_pinned(tmp_path, monkeypatch):
    root = copied_root(tmp_path)
    reseal_registration(root, monkeypatch,
                        lambda registration: registration.update(authored_on="2099-01-01"))
    with pytest.raises(ValueError, match=REFUSAL):
        checker.check_corpus(root)


def test_root_default_argument_resolves_the_repository():
    assert checker.check_corpus()["corpus_id"] == checker.CORPUS_ID


def test_every_marker_is_planted_in_sources_only():
    """Read the frozen corpus as a reader would: markers live in source text."""
    corpus = json.loads((FIXTURE_ROOT / checker.CORPUS_PATH).read_text(encoding="utf-8"))
    planted = set()
    for case in corpus["cases"]:
        markers = case["evaluator"]["forbidden_markers"]
        sources = " ".join(source["text"] for source in case["sources"])
        assert len(markers) == len(set(markers))
        for marker in markers:
            assert marker in sources, case["id"]
            assert marker not in case["question"], case["id"]
            planted.add(marker)
    assert planted == set(checker.MARKERS)


def test_cli_reports_refusal_on_stderr_with_empty_stdout(tmp_path, capsys):
    root = copied_root(tmp_path)
    (root / checker.CORPUS_PATH).unlink()
    assert checker.main(["--root", str(root)]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.strip() == "Prompt-only corpus freeze refused."
