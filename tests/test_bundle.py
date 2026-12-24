"""Acceptance tests for the M6 evidence bundle.

Contract: docs/milestones/2026-10-29-evidence-bundle.md (frozen).

These tests define the seam, not the implementation. They are deliberately independent of
SQLite and of the live application: a bundle that can only be read next to the database it
came from is a copy, not evidence, so every test here builds its input as a plain dict and
reads the result from a directory the store has never seen.

Do not weaken or delete an assertion to make an implementation pass. If a test is wrong,
say so and argue it; the gate is the point.
"""

import hashlib
import json
from pathlib import Path

import pytest

from agora import bundle as bundle_module
from agora.bundle import BUNDLE_VERSION, BundleError, read_bundle, write_bundle
from agora.voting import aggregate_rankings


def _ballots():
    aggregation = aggregate_rankings(
        {"m2": ["m1", "m3"], "m3": ["m1", "m2"]}, ["m1", "m2", "m3"])
    return {
        "ballot_version": 1,
        "eligible_candidate_ids": ["m1", "m2", "m3"],
        "matrix": aggregation["matrix"],
        "plurality": aggregation["plurality"],
        "leader": aggregation["leader"],
        "n_voters": aggregation["n_voters"],
        "consensus": aggregation["consensus"],
        "human_vote_present": False,
    }


ANSWER_TEXT = "The filing was late. [src_0123456789abcdef:L1-L3]"


@pytest.fixture
def bundle_input():
    return {
        "session": {
            "id": "sess_test_0001",
            "question": "Does the council agree that the filing was late?",
            "status": "complete",
            "members": [{"id": "m1", "model": "alpha"}, {"id": "m2", "model": "beta"}],
            "usage": {"unknown_calls": 0, "total_tokens": 1234},
        },
        "answers": {
            "answers": [
                {"member_id": "m1", "member_name": "member-m1", "round": 1, "selected": True, "text": ANSWER_TEXT},
                {"member_id": "m2", "member_name": "member-m2", "round": 1, "selected": False, "text": "It was on time."},
            ]
        },
        "sources": {
            "sources": [
                {
                    "source_id": "src_0123456789abcdef",
                    "name": "filing.txt",
                    "passages": [{"first": 1, "last": 3, "text": "The filing was submitted late."}],
                }
            ]
        },
        "citations": {
            "reports": [
                {
                    "member_id": "m1",
                    "round": 1,
                    "report": {
                        "version": 1,
                        "mechanical_only": True,
                        "status": "resolved",
                        "answer_status": "completed",
                        "answer_sha256": "0" * 64,
                        "resolved_count": 1,
                        "invalid_count": 0,
                        "limit_exceeded": False,
                        "items": [{"source_id": "src_0123456789abcdef", "first": 1,
                                   "last": 3, "status": "resolved"}],
                    },
                }
            ]
        },
        # Derived, not invented: the writer refuses a ballots block that disagrees with
        # peer ballot aggregation, so the fixture must be what aggregation actually returns.
        "ballots": _ballots(),
        "answer_markdown": (
            "# Answer selected by peer ballot\n\n"
            "Selected: member-m1 (m1), round 1\n"
            "Ballot: 2 of 2 first-choice votes \u00b7 consensus: clear\n\n"
            + ANSWER_TEXT
        ),
    }


def _write(bundle_input, tmp_path):
    return write_bundle(bundle_input, tmp_path / "bundle")


def _manifest(path):
    return json.loads((Path(path) / "manifest.json").read_text(encoding="utf-8"))


def test_round_trip_returns_the_supplied_artifacts(bundle_input, tmp_path):
    out = _write(bundle_input, tmp_path)
    bundle = read_bundle(out)

    assert bundle["manifest"]["bundle_version"] == BUNDLE_VERSION
    assert bundle["session"] == bundle_input["session"]
    assert bundle["answers"] == bundle_input["answers"]
    assert bundle["sources"] == bundle_input["sources"]
    assert bundle["citations"] == bundle_input["citations"]
    assert bundle["ballots"] == bundle_input["ballots"]
    assert bundle["answer_markdown"] == bundle_input["answer_markdown"]


def test_manifest_hashes_every_file_except_itself(bundle_input, tmp_path):
    out = Path(_write(bundle_input, tmp_path))
    manifest = _manifest(out)

    on_disk = {p.name for p in out.iterdir() if p.is_file()}
    assert set(manifest["files"]) == on_disk - {"manifest.json"}
    for name, digest in manifest["files"].items():
        actual = hashlib.sha256((out / name).read_bytes()).hexdigest()
        assert actual == digest, f"{name} hash mismatch in manifest"


def test_manifest_states_its_own_limits(bundle_input, tmp_path):
    """A consumer must learn the artifact's limits from the artifact."""
    manifest = _manifest(_write(bundle_input, tmp_path))

    assert manifest["mechanical_only"] is True
    assert manifest["claim_support"] == "not_evaluated"
    report_versions = [r["report"]["version"] for r in bundle_input["citations"]["reports"]]
    assert manifest["citation_report_version"] == max(report_versions)


def test_tampering_any_file_is_refused(bundle_input, tmp_path):
    out = Path(_write(bundle_input, tmp_path))
    (out / "answer.md").write_text("# Council answer\n\nThe filing was on time.\n", encoding="utf-8")

    with pytest.raises(BundleError):
        read_bundle(out)


def test_undeclared_file_is_refused(bundle_input, tmp_path):
    """Undeclared content is a defect: it is how unhashed claims get into a 'verified' bundle."""
    out = Path(_write(bundle_input, tmp_path))
    (out / "extra.txt").write_text("something nobody hashed\n", encoding="utf-8")

    with pytest.raises(BundleError):
        read_bundle(out)


def test_manifest_size_checked_before_parsing(bundle_input, tmp_path, monkeypatch):
    out = _write(bundle_input, tmp_path)
    size = (out / "manifest.json").stat().st_size
    monkeypatch.setattr(bundle_module, "_MAX_MANIFEST_BYTES", size)
    assert read_bundle(out)["session"] == bundle_input["session"]
    monkeypatch.setattr(bundle_module, "_MAX_MANIFEST_BYTES", size - 1)
    with pytest.raises(BundleError, match=r"byte limit.*manifest\.json"):
        read_bundle(out)


def test_extensions_share_payload_file_and_byte_budgets(bundle_input, tmp_path, monkeypatch):
    out = _write(bundle_input, tmp_path)
    manifest = _manifest(out)
    extension = b"optional v1 metadata"
    (out / "extra.txt").write_bytes(extension)
    files = manifest["files"]
    files["extra.txt"] = hashlib.sha256(extension).hexdigest()
    (out / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    total = sum((out / name).stat().st_size for name in files)
    monkeypatch.setattr(bundle_module, "_MAX_PAYLOAD_BYTES", total)
    monkeypatch.setattr(bundle_module, "_MAX_PAYLOAD_FILES", len(files))
    assert read_bundle(out)["session"] == bundle_input["session"]

    monkeypatch.setattr(bundle_module, "_MAX_PAYLOAD_BYTES", total - 1)
    with pytest.raises(BundleError, match="byte limit"):
        read_bundle(out)
    monkeypatch.setattr(bundle_module, "_MAX_PAYLOAD_FILES", len(files) - 1)
    with pytest.raises(BundleError, match="file count limit"):
        read_bundle(out)


@pytest.mark.parametrize("limit", ["_MAX_MANIFEST_BYTES", "_MAX_PAYLOAD_BYTES"])
def test_writer_refuses_unreadable_size_before_creating_output(bundle_input, tmp_path, monkeypatch, limit):
    monkeypatch.setattr(bundle_module, limit, 1)
    with pytest.raises(BundleError, match="byte limit"):
        _write(bundle_input, tmp_path)
    assert not (tmp_path / "bundle").exists()


def test_unknown_bundle_version_is_refused(bundle_input, tmp_path):
    out = Path(_write(bundle_input, tmp_path))
    manifest = _manifest(out)
    manifest["bundle_version"] = "agora-evidence-bundle-99"
    (out / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(BundleError):
        read_bundle(out)


def test_path_traversal_in_manifest_is_refused(bundle_input, tmp_path):
    out = Path(_write(bundle_input, tmp_path))
    manifest = _manifest(out)
    manifest["files"]["../escaped.json"] = "0" * 64
    (out / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(BundleError):
        read_bundle(out)


def test_bundle_opens_without_a_database_or_the_repository(bundle_input, tmp_path, monkeypatch):
    """The acceptance criterion: portable means readable elsewhere, with no store present."""
    out = Path(_write(bundle_input, tmp_path))
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)

    bundle = read_bundle(out)

    assert bundle["session"]["id"] == "sess_test_0001"
    assert not list(Path.cwd().glob("*.db")), "reader must not create a database"


def test_writer_refuses_a_non_empty_target(bundle_input, tmp_path):
    target = tmp_path / "occupied"
    target.mkdir()
    (target / "keep.txt").write_text("existing work\n", encoding="utf-8")

    with pytest.raises(BundleError):
        write_bundle(bundle_input, target)


def test_bundle_files_are_owner_only(bundle_input, tmp_path):
    """A bundle is one session's questions, sources and answers in plaintext."""
    import os

    if os.name != "posix":
        pytest.skip("POSIX file modes")
    previous = os.umask(0o022)
    try:
        bundle = _write(bundle_input, tmp_path)
    finally:
        os.umask(previous)
    files = [path for path in bundle.iterdir() if path.is_file()]
    assert len(files) >= 3
    assert {path.stat().st_mode & 0o777 for path in files} == {0o600}
