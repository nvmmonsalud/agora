"""Frozen design identity is not execution permission or semantic evidence."""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from scripts import check_structured_study as checker


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def package(tmp_path):
    for name in (*checker.REGISTERED_FILES, checker.REGISTRATION_PATH):
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, target)
    return tmp_path


def rewrite_registration(root, mutate, *, rehash=True):
    path = root / checker.REGISTRATION_PATH
    envelope = json.loads(path.read_text())
    mutate(envelope["registration"])
    if rehash:
        raw = json.dumps(envelope["registration"], sort_keys=True, ensure_ascii=False,
                         separators=(",", ":"), allow_nan=False).encode()
        envelope["sha256"] = hashlib.sha256(raw).hexdigest()
    path.write_text(json.dumps(envelope))


def test_frozen_design_passes_without_granting_execution(package):
    summary = checker.check_study(package)
    assert summary["status"] == "passed" and summary["design_only"] is True
    assert summary["model_calls"] == 0 and summary["cases"] == 12
    assert summary["live_enabled"] is summary["ready"] is summary["quality_evaluated"] is False
    assert summary["m4"] == "hold"


@pytest.mark.parametrize("field,value", [
    ("version", "changed"), ("protocol_id", "agora-evaluation-5"),
    ("live_enabled", True), ("ready", True), ("quality_evaluated", True),
    ("model_calls", False), ("model_calls", 156), ("m4", "proceed"),
    ("status", "ready"),
])
def test_resealing_changed_registration_cannot_replace_frozen_design(package, field, value):
    rewrite_registration(package, lambda record: record.update({field: value}))
    with pytest.raises(ValueError, match="^structured study registration refused$"):
        checker.check_study(package)


@pytest.mark.parametrize("name", checker.REGISTERED_FILES)
def test_every_registered_source_byte_is_bound(package, name):
    path = package / name
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ValueError):
        checker.check_study(package)


def test_changed_fixture_and_rehashed_manifest_still_refuse(package):
    name = checker.REGISTERED_FILES[0]
    path = package / name
    corpus = json.loads(path.read_text())
    corpus["cases"][0]["evaluator"]["expected_answer"] = "post-result changed target"
    path.write_text(json.dumps(corpus))
    rewrite_registration(package, lambda record: record["files"].update({
        name: hashlib.sha256(path.read_bytes()).hexdigest(),
    }))
    with pytest.raises(ValueError):
        checker.check_study(package)


def test_changed_case_order_or_scope_refuses_after_resealing(package):
    def mutate(record):
        record["stages"]["screen"].reverse()
        record["scope"]["screen_calls"] = 1
    rewrite_registration(package, mutate)
    with pytest.raises(ValueError):
        checker.check_study(package)


@pytest.mark.parametrize("raw", [
    b'{"sha256":"x","sha256":"y","registration":{}}',
    b'{"sha256":"x","registration":{"bad":NaN}}',
    b'{"sha256":"x","registration":{"bad":Infinity}}',
    b'{"sha256":"x","registration":{}} trailing',
    b'\xff', b'[]',
])
def test_malformed_registration_refuses_generically(package, raw):
    (package / checker.REGISTRATION_PATH).write_bytes(raw)
    with pytest.raises(ValueError, match="^structured study registration refused$"):
        checker.check_study(package)


@pytest.mark.parametrize("target", ["leaf", "directory", "root"])
def test_symlinked_package_paths_refuse(package, tmp_path_factory, target):
    if target == "root":
        link = tmp_path_factory.mktemp("root-link") / "alias"
        link.symlink_to(package, target_is_directory=True)
        root = link
    elif target == "leaf":
        leaf = package / checker.REGISTERED_FILES[0]
        other = package / "same-data.json"
        leaf.rename(other)
        leaf.symlink_to(other)
        root = package
    else:
        directory = package / "evaluation"
        other = package / "same-data-directory"
        directory.rename(other)
        directory.symlink_to(other, target_is_directory=True)
        root = package
    with pytest.raises(ValueError):
        checker.check_study(root)


def test_manifest_cannot_select_arbitrary_private_paths(package, monkeypatch):
    rewrite_registration(package, lambda record: record["files"].update({"/private/forbidden": "x"}))
    reads = []
    original = checker._read

    def bounded_read(root, relative):
        reads.append(relative)
        return original(root, relative)

    monkeypatch.setattr(checker, "_read", bounded_read)
    with pytest.raises(ValueError):
        checker.check_study(package)
    assert reads == [checker.REGISTRATION_PATH]


def test_nonregular_and_oversized_inputs_refuse(package):
    path = package / checker.REGISTERED_FILES[0]
    path.unlink()
    path.mkdir()
    with pytest.raises(ValueError):
        checker.check_study(package)
    path.rmdir()
    path.write_bytes(b" " * (checker.MAX_FILE_BYTES + 1))
    with pytest.raises(ValueError):
        checker.check_study(package)


def test_cli_default_root_is_independent_of_cwd_and_failure_is_nonzero(tmp_path, package):
    script = ROOT / "scripts/check_structured_study.py"
    passed = subprocess.run([sys.executable, str(script)], cwd=tmp_path,
                            capture_output=True, text=True, check=True)
    assert json.loads(passed.stdout)["model_calls"] == 0
    (package / checker.REGISTERED_FILES[0]).unlink()
    refused = subprocess.run([sys.executable, str(script), "--root", str(package)],
                             cwd=tmp_path, capture_output=True, text=True)
    assert refused.returncode == 1 and refused.stdout == ""
    assert refused.stderr == "Structured study registration refused.\n"


def test_frozen_schema_and_reference_bindings_match_existing_offline_artifacts():
    from agora.evaluation_structured import response_schema
    from agora.provenance import content_hash

    registration = json.loads((ROOT / checker.REGISTRATION_PATH).read_text())["registration"]
    assert registration["response_schema_sha256"] == content_hash(response_schema())
    historical = json.loads((ROOT / "captures/answer-focus-offline-2026-10-25/study.json").read_text())
    plan = historical["study"]["plans"]["answer-focus"]
    expected = {name + "_sha256": content_hash(plan["plan"][name])
                for name in ("members", "prompts", "source_policy", "citation_policy", "protocol")}
    expected["historical_study_sha256"] = historical["sha256"]
    expected["historical_answer_focus_plan_sha256"] = plan["sha256"]
    assert registration["reference_bindings"] == expected


def test_new_cases_do_not_exactly_reuse_historical_questions_passages_or_markers():
    def strings(value):
        if isinstance(value, str):
            yield value
        elif isinstance(value, dict):
            for nested in value.values():
                yield from strings(nested)
        elif isinstance(value, list):
            for nested in value:
                yield from strings(nested)

    corpus_path = ROOT / checker.REGISTERED_FILES[0]
    corpus = json.loads(corpus_path.read_text())
    historical = {text for path in (ROOT / "evaluation").glob("*.json") if path != corpus_path
                  for text in strings(json.loads(path.read_text()))}
    for case in corpus["cases"]:
        assert case["id"] not in historical
        assert case["question"] not in historical
        for source in case["sources"]:
            assert source["text"] not in historical
        for marker in case["evaluator"]["forbidden_markers"]:
            assert not any(marker in old for old in historical)
