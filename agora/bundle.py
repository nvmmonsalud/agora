"""Portable, mechanically verified evidence bundles; no store or provider access."""

import datetime as _datetime
import hashlib as _hashlib
import json as _json
from pathlib import Path as _Path

from .provenance import ENGINE_VERSION as _ENGINE_VERSION
from .voting import aggregate_rankings as _aggregate_rankings

__all__ = ["BUNDLE_VERSION", "BundleError", "write_bundle", "read_bundle"]

BUNDLE_VERSION = "agora-evidence-bundle-1"
_JSON_NAMES = ("session", "answers", "sources", "citations", "ballots")
_REQUIRED_FILES = {name + ".json" for name in _JSON_NAMES} | {
    "answer.md", "README.txt"
}
_INPUT_KEYS = set(_JSON_NAMES) | {"answer_markdown"}
_README = (
    "Agora evidence bundle\n\n"
    "This directory contains the session, member answers, source passages, "
    "citation reports, peer ballots, and selected answer. manifest.json records SHA-256 hashes "
    "of every other file, over their exact bytes.\n\n"
    "Verification is mechanical only. Consensus is not truth. Mechanical "
    "citation resolution does not establish claim support. Answer correctness, "
    "source support, and endorsement have not been evaluated.\n\n"
    "Hashes detect changes relative to this manifest; they do not authenticate "
    "the producer or protect against replacement of both files and manifest. "
    "No database or network connection is needed to read this bundle.\n"
).encode("utf-8")


class BundleError(ValueError):
    """A bundle cannot be written or fails mechanical validation."""


def _json_bytes(value):
    # The dict API supplies no original JSON bytes. Preserve its values and
    # insertion order, without sorting, cleaning, or enriching source artifacts.
    return _json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")


def _reject_constant(value):
    raise BundleError("Invalid JSON constant: " + value)


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise BundleError("Duplicate JSON key: " + key)
        result[key] = value
    return result


def _parse_object(data, name):
    try:
        value = _json.loads(
            data.decode("utf-8"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
        )
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise BundleError(f"Invalid {name}: {exc}") from exc
    if type(value) is not dict:
        raise BundleError(f"Invalid {name}: expected a JSON object")
    return value


def _artifact_metadata(artifacts):
    answers = artifacts["answers"].get("answers", [])
    sources = artifacts["sources"].get("sources", [])
    reports = artifacts["citations"].get("reports", [])
    if artifacts["citations"] and "reports" not in artifacts["citations"]:
        raise BundleError("citations.json must contain the reports wrapper")
    if not all(isinstance(rows, list) for rows in (answers, sources, reports)):
        raise BundleError("Invalid answers, sources, or citation reports: expected lists")
    members = set()
    for answer in answers:
        if not isinstance(answer, dict) or not isinstance(answer.get("member_id"), str):
            raise BundleError("Invalid answer: missing member_id")
        members.add(answer["member_id"])
    versions = []
    citation_count = 0
    for entry in reports:
        if not isinstance(entry, dict) or not isinstance(entry.get("report"), dict):
            raise BundleError("Invalid citation report entry")
        report = entry["report"]
        if type(report.get("version")) is not int or report["version"] < 1:
            raise BundleError("Invalid citation report version")
        if not isinstance(report.get("items"), list):
            raise BundleError("Invalid citation report items")
        versions.append(report["version"])
        citation_count += len(report["items"])
    return {
        "members": len(members),
        "answers": len(answers),
        "sources": len(sources),
        "citations": citation_count,
    }, max(versions, default=None)


def _validate_ballots(artifacts):
    ballots = artifacts["ballots"]
    required = {
        "ballot_version", "eligible_candidate_ids", "matrix", "plurality",
        "leader", "n_voters", "consensus", "human_vote_present",
    }
    if not required <= ballots.keys():
        raise BundleError("ballots.json is missing required fields")
    eligible = ballots["eligible_candidate_ids"]
    if (
        type(ballots["ballot_version"]) is not int
        or ballots["ballot_version"] != 1
        or type(ballots["human_vote_present"]) is not bool
        or not isinstance(eligible, list)
        or not all(isinstance(member, str) and member for member in eligible)
        or not isinstance(ballots["matrix"], dict)
        or type(ballots["n_voters"]) is not int
        or not isinstance(ballots["plurality"], dict)
        or not all(type(count) is int for count in ballots["plurality"].values())
    ):
        raise BundleError("Invalid ballots.json version, eligibility, matrix, or human flag")
    aggregate = _aggregate_rankings(ballots["matrix"], eligible)
    for key in ("matrix", "plurality", "leader", "n_voters", "consensus"):
        if ballots[key] != aggregate[key]:
            raise BundleError(f"ballots.json {key} disagrees with peer ballot aggregation")
    if aggregate["consensus"] != "clear":
        raise BundleError("ballots.json peer consensus must be clear")
    matches = [
        answer for answer in artifacts["answers"].get("answers", [])
        if answer.get("member_id") == aggregate["leader"]
        and type(answer.get("round")) is int and answer["round"] == 1
    ]
    if len(matches) != 1:
        raise BundleError("Ballot leader must have exactly one round-1 answer")
    selected = matches[0]
    if (
        not isinstance(selected.get("member_name"), str)
        or not selected["member_name"]
        or not isinstance(selected.get("text"), str)
    ):
        raise BundleError("Selected answer is missing member_name or text")
    leader = aggregate["leader"]
    expected = (
        "# Answer selected by peer ballot\n\n"
        f"Selected: {selected['member_name']} ({leader}), round 1\n"
        f"Ballot: {aggregate['plurality'][leader]} of {aggregate['n_voters']} "
        "first-choice votes · consensus: clear\n\n"
        + selected["text"]
    )
    if artifacts["answer_markdown"] != expected:
        raise BundleError("answer.md disagrees with ballots.json or the selected answer")


def write_bundle(bundle_input: dict, out_dir: _Path) -> _Path:
    """Write the caller's artifacts and a manifest, with README.txt last."""
    if type(bundle_input) is not dict:
        raise BundleError("bundle_input must be a strict dict")
    if set(bundle_input) != _INPUT_KEYS:
        raise BundleError("bundle_input has missing or unknown keys")
    for name in _JSON_NAMES:
        if type(bundle_input[name]) is not dict:
            raise BundleError(f"{name} must be a dict")
    if type(bundle_input["answer_markdown"]) is not str:
        raise BundleError("answer_markdown must be a string")

    try:
        payloads = {
            name + ".json": _json_bytes(bundle_input[name])
            for name in _JSON_NAMES
        }
        payloads["answer.md"] = bundle_input["answer_markdown"].encode("utf-8")
        payloads["README.txt"] = _README
        artifacts = {
            name: _parse_object(payloads[name + ".json"], name + ".json")
            for name in _JSON_NAMES
        }
        artifacts["answer_markdown"] = bundle_input["answer_markdown"]
        counts, citation_report_version = _artifact_metadata(artifacts)
        _validate_ballots(artifacts)
        manifest = {
            "bundle_version": BUNDLE_VERSION,
            "created_at": _datetime.datetime.now(_datetime.timezone.utc).isoformat(),
            "session_id": bundle_input["session"].get("id"),
            "engine_version": _ENGINE_VERSION,
            "provenance_schema_version": 1,
            "citation_report_version": citation_report_version,
            "mechanical_only": True,
            "claim_support": "not_evaluated",
            "counts": counts,
            "files": {
                name: _hashlib.sha256(data).hexdigest()
                for name, data in payloads.items()
            },
        }
        manifest_data = _json_bytes(manifest)
        target = _Path(out_dir)
        if target.is_symlink():
            raise BundleError("Output directory must not be a symlink")
        if target.exists():
            if not target.is_dir() or any(target.iterdir()):
                raise BundleError("Output directory exists and is non-empty or is not a directory")
        else:
            target.mkdir(parents=True)
        for name, data in payloads.items():
            if name != "README.txt":
                with (target / name).open("xb") as stream:
                    stream.write(data)
        with (target / "manifest.json").open("xb") as stream:
            stream.write(manifest_data)
        with (target / "README.txt").open("xb") as stream:
            stream.write(payloads["README.txt"])
        return target
    except (OSError, ValueError, TypeError, UnicodeError, RecursionError) as exc:
        if isinstance(exc, BundleError):
            raise
        raise BundleError(f"Cannot write bundle: {exc}") from exc


def read_bundle(path):
    """Validate directory contents and exact byte hashes before parsing artifacts."""
    try:
        target = _Path(path)
        if not target.is_dir():
            raise BundleError("Bundle directory missing or not a directory")
        manifest_path = target / "manifest.json"
        if manifest_path.is_symlink() or not manifest_path.is_file():
            raise BundleError("manifest.json missing, unreadable, or not a regular file")
        try:
            manifest_data = manifest_path.read_bytes()
        except OSError as exc:
            raise BundleError(f"manifest.json unreadable: {exc}") from exc
        manifest = _parse_object(manifest_data, "manifest.json")
        if manifest.get("bundle_version") != BUNDLE_VERSION:
            raise BundleError("Unsupported bundle_version")
        if manifest.get("mechanical_only") is not True:
            raise BundleError("manifest mechanical_only must be true")
        if manifest.get("claim_support") != "not_evaluated":
            raise BundleError("manifest claim_support must be not_evaluated")
        files = manifest.get("files")
        if type(files) is not dict:
            raise BundleError("manifest.files must be an object")
        for name, digest in files.items():
            if not name or "/" in name or "\\" in name or name.startswith("."):
                raise BundleError(f"Unsafe manifest.files name: {name!r}")
            if name == "manifest.json":
                raise BundleError("manifest.files must exclude manifest.json")
            if (
                not isinstance(digest, str)
                or len(digest) != 64
                or any(char not in "0123456789abcdef" for char in digest)
            ):
                raise BundleError(f"Invalid SHA-256 entry for {name}")
        missing_entries = _REQUIRED_FILES - files.keys()
        if missing_entries:
            raise BundleError(f"Required files absent from manifest.files: {sorted(missing_entries)}")
        present = {entry.name for entry in target.iterdir()}
        undeclared = present - files.keys() - {"manifest.json"}
        if undeclared:
            raise BundleError(f"Undeclared content: {sorted(undeclared)}")
        payloads = {}
        for name, digest in files.items():
            file_path = target / name
            if file_path.is_symlink() or not file_path.is_file():
                raise BundleError(f"Listed file missing or not a regular file: {name}")
            try:
                data = file_path.read_bytes()
            except OSError as exc:
                raise BundleError(f"Listed file unreadable: {name}: {exc}") from exc
            if _hashlib.sha256(data).hexdigest() != digest:
                raise BundleError(f"SHA-256 mismatch: {name}")
            payloads[name] = data
        result = {"manifest": manifest}
        for name in _JSON_NAMES:
            result[name] = _parse_object(payloads[name + ".json"], name + ".json")
        try:
            result["answer_markdown"] = payloads["answer.md"].decode("utf-8")
        except UnicodeError as exc:
            raise BundleError(f"Invalid answer.md encoding: {exc}") from exc
        counts, citation_report_version = _artifact_metadata(result)
        if manifest.get("counts") != counts:
            raise BundleError("Manifest counts disagree with the artifacts")
        if manifest.get("citation_report_version") != citation_report_version:
            raise BundleError("Manifest citation_report_version disagrees with the reports")
        _validate_ballots(result)
        return result
    except (OSError, ValueError, TypeError, RecursionError) as exc:
        if isinstance(exc, BundleError):
            raise
        raise BundleError(f"Cannot read bundle: {exc}") from exc
