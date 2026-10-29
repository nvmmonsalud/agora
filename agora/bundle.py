"""Portable, mechanically verified evidence bundles; no store or provider access."""

import datetime as _datetime
import hashlib as _hashlib
import json as _json
from pathlib import Path as _Path

from .provenance import ENGINE_VERSION as _ENGINE_VERSION

__all__ = ["BUNDLE_VERSION", "BundleError", "write_bundle", "read_bundle"]

BUNDLE_VERSION = "agora-evidence-bundle-1"
_JSON_NAMES = ("session", "answers", "sources", "citations")
_REQUIRED_FILES = {name + ".json" for name in _JSON_NAMES} | {
    "answer.md", "README.txt"
}
_INPUT_KEYS = set(_JSON_NAMES) | {"answer_markdown"}
_README = (
    "Agora evidence bundle\n\n"
    "This directory contains the session, member answers, source passages, "
    "citation report, and council answer. manifest.json records SHA-256 hashes "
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


def _count(container, key):
    value = container.get(key, [])
    return len(value) if isinstance(value, (list, dict)) else 0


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
        manifest = {
            "bundle_version": BUNDLE_VERSION,
            "created_at": _datetime.datetime.now(_datetime.timezone.utc).isoformat(),
            "session_id": bundle_input["session"].get("id"),
            "engine_version": _ENGINE_VERSION,
            "provenance_schema_version": 1,
            "citation_report_version": bundle_input["citations"].get("version"),
            "mechanical_only": True,
            "claim_support": "not_evaluated",
            "counts": {
                "members": _count(bundle_input["session"], "members"),
                "answers": _count(bundle_input["answers"], "answers"),
                "sources": _count(bundle_input["sources"], "sources"),
                "citations": _count(bundle_input["citations"], "items"),
            },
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
        return result
    except (OSError, ValueError, TypeError, RecursionError) as exc:
        if isinstance(exc, BundleError):
            raise
        raise BundleError(f"Cannot read bundle: {exc}") from exc
