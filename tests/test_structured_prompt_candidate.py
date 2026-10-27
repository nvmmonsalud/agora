"""Frozen prompt-only candidate design: identity, tamper refusal and no claims."""

import json
import shutil
from pathlib import Path

import pytest

from scripts import check_structured_candidate as checker


ROOT = Path(__file__).resolve().parents[1]
FILES = (checker.PACKAGE_PATH, checker.DESIGN_PATH, checker.SCOPE_PATH)
REFUSAL = "^prompt-only candidate design refused$"


def copied_root(tmp_path):
    for relative in FILES:
        target = tmp_path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / relative, target)
    return tmp_path


def resealed(root, mutate):
    """Rewrite the package, keep its canonical digest honest, then repin it.

    The pinned digest is part of the contract, so a field-level test must move
    that pin too; otherwise every mutation is refused by the digest alone and the
    field validators are never exercised.
    """
    path = root / checker.PACKAGE_PATH
    envelope = json.loads(path.read_text(encoding="utf-8"))
    mutate(envelope["candidate"])
    envelope["sha256"] = checker._hash(checker._canonical(envelope["candidate"]))
    path.write_text(json.dumps(envelope, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
                    encoding="utf-8")
    return envelope["sha256"]


def test_copied_package_baseline_passes(tmp_path):
    """Without this, a broken fixture would be indistinguishable from a refusal."""
    assert checker.check_candidate(copied_root(tmp_path))["status"] == "passed"


def test_design_package_passes_and_claims_nothing():
    summary = checker.check_candidate(ROOT)
    assert summary == {
        "status": "passed", "design_only": True,
        "candidate_id": "agora-structured-prompt-only-candidate-1",
        "files_checked": 3, "cases_authored": 0, "proposed_cases": 12,
        "proposed_calls_total": 312, "model_calls": 0, "live_enabled": False,
        "ready": False, "quality_evaluated": False, "m4": "hold",
    }


def test_root_default_argument_resolves_the_repository():
    assert checker.check_candidate()["status"] == "passed"


def test_package_is_distinct_from_the_frozen_schema_study():
    candidate = json.loads((ROOT / checker.PACKAGE_PATH).read_text(encoding="utf-8"))["candidate"]
    assert candidate["candidate_id"] != candidate["distinct_from_protocol"]
    assert candidate["distinct_from_protocol"] == "agora-structured-study-protocol-1"
    assert candidate["corpus"]["excluded_corpora"] == [
        "evaluation/structured_response_cases_v1.json",
        "evaluation/answer_focus_cases_v5.json"]
    instruction = candidate["treatment"]["instruction"].lower()
    assert "response_format" not in instruction
    assert "no schema is supplied or enforced" in instruction


def test_prose_instruction_matches_the_frozen_package():
    """The design blockquote and the package string must stay byte-identical."""
    raw = (ROOT / checker.DESIGN_PATH).read_bytes()
    candidate = json.loads((ROOT / checker.PACKAGE_PATH).read_text(encoding="utf-8"))["candidate"]
    assert checker._prose_instruction(raw) == candidate["treatment"]["instruction"]


def test_frozen_scope_arithmetic_is_self_consistent():
    scope = checker.SCOPE
    assert scope["cases"] * scope["variants"] * scope["calls_per_case_variant"] == scope["total_calls"]
    assert scope["screen_calls"] + scope["confirmation_calls"] == scope["total_calls"]
    assert (scope["single_output_tokens"]
            + (scope["calls_per_case_variant"] - 1) * scope["council_call_output_tokens"]
            ) == scope["requested_output_per_case_variant"]
    assert (scope["requested_output_per_case_variant"] * scope["cases"]
            == scope["screen_requested_output_tokens"] == scope["confirmation_requested_output_tokens"])
    assert scope["screen_requested_output_tokens"] * 2 == scope["total_requested_output_tokens"]
    assert scope["selected_per_case_variant"] * scope["cases"] == scope["selected_per_stage"]
    assert scope["selected_per_stage"] * scope["variants"] == scope["total_selected"]
    assert scope["retries"] == 0


MUTATIONS = [
    lambda c: c.update(live_enabled=True),
    lambda c: c.update(ready=True),
    lambda c: c.update(model_calls=1),
    lambda c: c.update(quality_evaluated=True),
    lambda c: c.update(m4="advanced"),
    lambda c: c.update(design_only=False),
    lambda c: c.update(cases_authored=12),
    lambda c: c.update(candidate_id="agora-structured-study-protocol-1"),
    lambda c: c.update(distinct_from_protocol="other-protocol"),
    lambda c: c.update(unchanged_inputs=c["unchanged_inputs"][:-1]),
    lambda c: c.update(unchanged_inputs=["temperature"] + c["unchanged_inputs"][1:]),
    lambda c: c.update(review_dimensions=c["review_dimensions"][:-1]),
    lambda c: c.update(selected_surface={**c["selected_surface"], "prompt-only-json": "raw-text"}),
    lambda c: c["authority"].update(authorizes_execution=True),
    lambda c: c["analysis"].update(causal_claim=True),
    lambda c: c["treatment"].update(forbidden_mechanisms=["response_format"]),
    lambda c: c["treatment"].update(parsing="enforced"),
    lambda c: c["treatment"].update(peer_projection="rendered JSON only"),
    lambda c: c["treatment"]["insertion"].update(separator=""),
    lambda c: c["treatment"]["insertion"].update(applies_to_calls=1),
    lambda c: c["corpus"].update(reuse_v1_case_ids=True),
    lambda c: c["corpus"].update(decision="reuse-registered-cases"),
    lambda c: c["corpus"].update(excluded_case_groups=[]),
    lambda c: c["corpus"].update(
        excluded_corpora=["evaluation/structured_response_cases_v1.json"]),
    lambda c: c["invalid_object_policy"].update(applies_to="both-variants"),
    lambda c: c["invalid_object_policy"].update(control="assessed"),
    lambda c: c["invalid_object_policy"].update(repair=True),
    lambda c: c["invalid_object_policy"].update(strip=True),
    lambda c: c["invalid_object_policy"].update(malformed_records="full parser message"),
    lambda c: c["invalid_object_policy"].update(malformed_affects="content_failure"),
    lambda c: c.update(gates=c["gates"][:-1]),
    lambda c: c.update(gates=["format-conformance-zero-malformed"] + c["gates"][1:]),
    lambda c: c["scope"].update(total_calls=311),
    lambda c: c["scope"].update(retries=1),
    lambda c: c["files"].update({checker.DESIGN_PATH: "0" * 64}),
]


@pytest.mark.parametrize("mutation", MUTATIONS)
def test_any_executable_capability_or_claim_is_refused(tmp_path, monkeypatch, mutation):
    root = copied_root(tmp_path)
    digest = resealed(root, mutation)
    monkeypatch.setattr(checker, "PACKAGE_SHA256", digest)
    with pytest.raises(ValueError, match=REFUSAL):
        checker.check_candidate(root)


def test_no_mutation_is_a_silent_no_op():
    """A mutation that changes nothing would pass while proving nothing."""
    original = json.loads((ROOT / checker.PACKAGE_PATH).read_text(encoding="utf-8"))["candidate"]
    for mutation in MUTATIONS:
        mutated = json.loads(json.dumps(original))
        mutation(mutated)
        assert checker._canonical(mutated) != checker._canonical(original), mutation


def test_edited_instruction_is_refused_even_when_the_package_is_resealed(tmp_path, monkeypatch):
    root = copied_root(tmp_path)

    def edit(candidate):
        instruction = candidate["treatment"]["instruction"] + " Always enforce the schema."
        candidate["treatment"]["instruction"] = instruction
        candidate["treatment"]["instruction_sha256"] = checker._hash(instruction.encode())

    digest = resealed(root, edit)
    monkeypatch.setattr(checker, "PACKAGE_SHA256", digest)
    with pytest.raises(ValueError, match=REFUSAL):
        checker.check_candidate(root)


def rewrite_both_copies(root, monkeypatch, tail):
    """Change the frozen instruction in BOTH the package and the design prose.

    Moving both copies, the files map and every pin leaves only the transport-field
    guard able to refuse, so the test proves the guard and not an earlier digest
    mismatch.
    """
    design = root / checker.DESIGN_PATH
    original = design.read_text(encoding="utf-8")
    updated = original.replace(
        "> the JSON shape may be malformed.",
        f"> the JSON shape may be malformed. {tail}")
    assert updated != original, "guard probe no longer anchors on the design text"
    design.write_text(updated, encoding="utf-8")
    package = root / checker.PACKAGE_PATH
    envelope = json.loads(package.read_text(encoding="utf-8"))
    candidate = envelope["candidate"]
    instruction = candidate["treatment"]["instruction"] + " " + tail
    candidate["treatment"]["instruction"] = instruction
    candidate["treatment"]["instruction_sha256"] = checker._hash(instruction.encode())
    candidate["files"][checker.DESIGN_PATH] = checker._hash(design.read_bytes())
    envelope["sha256"] = checker._hash(checker._canonical(candidate))
    package.write_text(json.dumps(envelope, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
                       encoding="utf-8")
    monkeypatch.setattr(checker, "PACKAGE_SHA256", envelope["sha256"])
    monkeypatch.setattr(checker, "INSTRUCTION_SHA256",
                        candidate["treatment"]["instruction_sha256"])
    monkeypatch.setitem(checker.PINNED_FILES, checker.DESIGN_PATH,
                        candidate["files"][checker.DESIGN_PATH])
    return candidate


def test_transport_field_guard_refuses_when_every_pin_and_the_prose_agree(tmp_path, monkeypatch):
    root = copied_root(tmp_path)
    rewrite_both_copies(root, monkeypatch, "Set response_format for enforcement.")
    with pytest.raises(ValueError, match=REFUSAL):
        checker.check_candidate(root)


def test_prose_drift_is_refused_even_when_every_digest_matches(tmp_path, monkeypatch):
    """Only the prose/package equality can refuse here, so it must be the thing that does."""
    root = copied_root(tmp_path)
    design = root / checker.DESIGN_PATH
    design.write_text(
        design.read_text(encoding="utf-8").replace(
            "the JSON shape may be malformed.", "the JSON shape is always valid."),
        encoding="utf-8")
    package = root / checker.PACKAGE_PATH
    envelope = json.loads(package.read_text(encoding="utf-8"))
    envelope["candidate"]["files"][checker.DESIGN_PATH] = checker._hash(design.read_bytes())
    envelope["sha256"] = checker._hash(checker._canonical(envelope["candidate"]))
    package.write_text(json.dumps(envelope, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
                       encoding="utf-8")
    monkeypatch.setattr(checker, "PACKAGE_SHA256", envelope["sha256"])
    monkeypatch.setitem(checker.PINNED_FILES, checker.DESIGN_PATH,
                        envelope["candidate"]["files"][checker.DESIGN_PATH])
    with pytest.raises(ValueError, match=REFUSAL):
        checker.check_candidate(root)


def test_edited_design_or_scope_document_is_refused(tmp_path):
    for relative in (checker.DESIGN_PATH, checker.SCOPE_PATH):
        root = copied_root(tmp_path / relative.rsplit("/", 1)[-1])
        with open(root / relative, "a", encoding="utf-8") as stream:
            stream.write("\nA later hand-edited promise grants execution.\n")
        with pytest.raises(ValueError, match=REFUSAL):
            checker.check_candidate(root)


def test_resealed_package_still_cannot_pass_a_stale_pin(tmp_path):
    root = copied_root(tmp_path)
    digest = resealed(root, lambda c: c.update(design_only=False))
    assert digest != checker.PACKAGE_SHA256
    with pytest.raises(ValueError, match=REFUSAL):
        checker.check_candidate(root)


@pytest.mark.parametrize("raw", [
    '{"sha256": "x", "sha256": "y", "candidate": {}}',
    '{"sha256": NaN, "candidate": {}}',
    '{"sha256": Infinity, "candidate": {}}',
    '{"sha256": 1e400, "candidate": {}}',
    '{"sha256": "x", "candidate": {}} trailing',
    '[]',
    '{}',
    '',
])
def test_malformed_package_text_is_refused(tmp_path, raw):
    root = copied_root(tmp_path)
    (root / checker.PACKAGE_PATH).write_text(raw, encoding="utf-8")
    with pytest.raises(ValueError, match=REFUSAL):
        checker.check_candidate(root)


def test_symlinked_package_is_refused(tmp_path):
    root = copied_root(tmp_path)
    real = root / checker.PACKAGE_PATH
    elsewhere = tmp_path / "elsewhere.json"
    shutil.move(real, elsewhere)
    real.symlink_to(elsewhere)
    with pytest.raises(ValueError, match=REFUSAL):
        checker.check_candidate(root)


def test_symlinked_parent_directory_is_refused(tmp_path):
    root = copied_root(tmp_path)
    captures = root / "captures"
    real = tmp_path / "captures-real"
    shutil.move(captures, real)
    captures.symlink_to(real)
    with pytest.raises(ValueError, match=REFUSAL):
        checker.check_candidate(root)


def test_non_regular_package_leaf_is_refused(tmp_path):
    root = copied_root(tmp_path)
    package = root / checker.PACKAGE_PATH
    package.unlink()
    package.mkdir()
    with pytest.raises(ValueError, match=REFUSAL):
        checker.check_candidate(root)


def test_oversized_package_is_refused(tmp_path):
    root = copied_root(tmp_path)
    (root / checker.PACKAGE_PATH).write_text(" " * (checker.MAX_FILE_BYTES + 1), encoding="utf-8")
    with pytest.raises(ValueError, match=REFUSAL):
        checker.check_candidate(root)


def test_missing_referenced_document_is_refused(tmp_path):
    root = copied_root(tmp_path)
    (root / checker.DESIGN_PATH).unlink()
    with pytest.raises(ValueError, match=REFUSAL):
        checker.check_candidate(root)


def test_cli_refuses_a_tampered_tree_with_nonzero_exit(tmp_path, capsys):
    root = copied_root(tmp_path)
    resealed(root, lambda c: c.update(ready=True))
    assert checker.main(["--root", str(root)]) == 1
    captured = capsys.readouterr()
    assert captured.err.strip() == "Prompt-only candidate design refused."
    assert captured.out == ""


def test_cli_reports_only_bounded_design_metadata(capsys):
    assert checker.main(["--root", str(ROOT)]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert set(printed) == {
        "status", "design_only", "candidate_id", "files_checked", "cases_authored",
        "proposed_cases", "proposed_calls_total", "model_calls", "live_enabled",
        "ready", "quality_evaluated", "m4",
    }
    assert printed["model_calls"] == 0 and printed["m4"] == "hold"
