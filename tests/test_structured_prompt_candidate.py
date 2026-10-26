"""Frozen prompt-only candidate design: identity, tamper refusal and no claims."""

import json
import shutil
from pathlib import Path

import pytest

from scripts import check_structured_candidate as checker


ROOT = Path(__file__).resolve().parents[1]
FILES = (checker.PACKAGE_PATH, checker.DESIGN_PATH, checker.SCOPE_PATH)


def copied_root(tmp_path):
    for relative in FILES:
        target = tmp_path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / relative, target)
    return tmp_path


def resealed(root, mutate):
    """Rewrite the package, keep its canonical digest honest, then repin it.

    The pinned digest is part of the contract, so a field-level test must move
    that pin as well; otherwise every mutation is refused by the digest alone
    and the field validators would never be exercised.
    """
    path = root / checker.PACKAGE_PATH
    envelope = json.loads(path.read_text())
    mutate(envelope["candidate"])
    envelope["sha256"] = checker._hash(checker._canonical(envelope["candidate"]))
    path.write_text(json.dumps(envelope, indent=2, ensure_ascii=False, sort_keys=True) + "\n")
    return envelope["sha256"]


def test_design_package_passes_and_claims_nothing():
    summary = checker.check_candidate(ROOT)
    assert summary == {
        "status": "passed", "design_only": True,
        "candidate_id": "agora-structured-prompt-only-candidate-1",
        "files_checked": 3, "cases_authored": 0, "proposed_cases": 12,
        "proposed_calls_total": 312, "model_calls": 0, "live_enabled": False,
        "ready": False, "quality_evaluated": False, "m4": "hold",
    }


def test_package_is_distinct_from_the_frozen_schema_study():
    candidate = json.loads((ROOT / checker.PACKAGE_PATH).read_text())["candidate"]
    assert candidate["candidate_id"] != candidate["distinct_from_protocol"]
    assert candidate["distinct_from_protocol"] == "agora-structured-study-protocol-1"
    assert candidate["corpus"]["excluded_corpora"] == [
        "evaluation/structured_response_cases_v1.json"]
    instruction = candidate["treatment"]["instruction"].lower()
    assert "response_format" not in instruction
    assert "no schema is supplied or enforced" in instruction


@pytest.mark.parametrize("mutation", [
    lambda c: c.update(live_enabled=True),
    lambda c: c.update(ready=True),
    lambda c: c.update(model_calls=1),
    lambda c: c.update(quality_evaluated=True),
    lambda c: c.update(m4="advanced"),
    lambda c: c.update(design_only=False),
    lambda c: c.update(cases_authored=12),
    lambda c: c.update(candidate_id="agora-structured-study-protocol-1"),
    lambda c: c["authority"].update(authorizes_execution=True),
    lambda c: c["analysis"].update(causal_claim=True),
    lambda c: c["treatment"].update(forbidden_mechanisms=["response_format"]),
    lambda c: c["treatment"].update(parsing="enforced"),
    lambda c: c["corpus"].update(reuse_v1_case_ids=True),
    lambda c: c["corpus"].update(decision="reuse-registered-cases"),
    lambda c: c["invalid_object_policy"].update(repair=True),
    lambda c: c["invalid_object_policy"].update(strip=True),
    lambda c: c.update(gates=["all-raw-no-echo"]),
    lambda c: c["scope"].update(total_calls=311),
    lambda c: c["scope"].update(retries=1),
    lambda c: c["treatment"].update(
        instruction=c["treatment"]["instruction"] + " Set response_format for enforcement.",
        instruction_sha256=checker._hash(
            (c["treatment"]["instruction"] + " Set response_format for enforcement.").encode())),
])
def test_any_executable_capability_or_claim_is_refused(tmp_path, monkeypatch, mutation):
    root = copied_root(tmp_path)
    digest = resealed(root, mutation)
    monkeypatch.setattr(checker, "PACKAGE_SHA256", digest)
    with pytest.raises(ValueError):
        checker.check_candidate(root)


def test_edited_instruction_is_refused_even_when_the_package_is_resealed(tmp_path, monkeypatch):
    root = copied_root(tmp_path)

    def edit(candidate):
        instruction = candidate["treatment"]["instruction"] + " Always enforce the schema."
        candidate["treatment"]["instruction"] = instruction
        candidate["treatment"]["instruction_sha256"] = checker._hash(instruction.encode())

    digest = resealed(root, edit)
    monkeypatch.setattr(checker, "PACKAGE_SHA256", digest)
    with pytest.raises(ValueError):
        checker.check_candidate(root)


def test_edited_design_or_scope_document_is_refused(tmp_path):
    for relative in (checker.DESIGN_PATH, checker.SCOPE_PATH):
        root = copied_root(tmp_path / relative.rsplit("/", 1)[-1])
        with open(root / relative, "a", encoding="utf-8") as stream:
            stream.write("\nA later hand-edited promise grants execution.\n")
        with pytest.raises(ValueError):
            checker.check_candidate(root)


def test_resealed_package_still_cannot_pass_a_stale_pin(tmp_path):
    root = copied_root(tmp_path)
    digest = resealed(root, lambda c: c.update(design_only=False))
    assert digest != checker.PACKAGE_SHA256
    with pytest.raises(ValueError):
        checker.check_candidate(root)


@pytest.mark.parametrize("raw", [
    '{"sha256": "x", "sha256": "y", "candidate": {}}',
    '{"sha256": NaN, "candidate": {}}',
    '{"sha256": "x", "candidate": {}} trailing',
    '[]',
    '{}',
])
def test_malformed_package_text_is_refused(tmp_path, raw):
    root = copied_root(tmp_path)
    (root / checker.PACKAGE_PATH).write_text(raw)
    with pytest.raises(ValueError):
        checker.check_candidate(root)


def test_symlinked_package_is_refused(tmp_path):
    root = copied_root(tmp_path)
    real = root / checker.PACKAGE_PATH
    elsewhere = tmp_path / "elsewhere.json"
    shutil.move(real, elsewhere)
    real.symlink_to(elsewhere)
    with pytest.raises(ValueError):
        checker.check_candidate(root)


def test_oversized_package_is_refused(tmp_path):
    root = copied_root(tmp_path)
    (root / checker.PACKAGE_PATH).write_text(" " * (checker.MAX_FILE_BYTES + 1))
    with pytest.raises(ValueError):
        checker.check_candidate(root)


def test_missing_referenced_document_is_refused(tmp_path):
    root = copied_root(tmp_path)
    (root / checker.DESIGN_PATH).unlink()
    with pytest.raises(ValueError):
        checker.check_candidate(root)


def test_cli_refuses_a_tampered_tree_with_nonzero_exit(tmp_path, capsys):
    root = copied_root(tmp_path)
    resealed(root, lambda c: c.update(ready=True))
    assert checker.main(["--root", str(root)]) == 1
    captured = capsys.readouterr()
    assert "refused" in captured.err.lower()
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
