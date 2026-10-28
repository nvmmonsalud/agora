"""Check the frozen Energy M&A study registration without running a study."""

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import stat
import sys

from agora.evaluation_energy_ma_profile import (
    CORPUS_CONTENT_SHA256,
    CORPUS_ID,
    CORPUS_SHA256,
    REGISTRATION_CONTENT_SHA256,
    validate_registration,
)

REGISTRATION_RELATIVE = "captures/energy-ma-study-2026-10-28/registration.json"
CORPUS_RELATIVE = "evaluation/energy_ma_cases_v1.json"
MAX_REGISTRATION_BYTES = 256 * 1024
MAX_CORPUS_BYTES = 1024 * 1024


def _reject_constant(value):
    raise ValueError(f"non-finite JSON number: {value}")


def _object_without_duplicates(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def strict_loads(raw):
    """Parse bounded JSON text/bytes with duplicate-key and non-finite rejection."""
    try:
        if type(raw) is bytes:
            text = raw.decode("utf-8", errors="strict")
        elif type(raw) is str:
            text = raw
        else:
            raise ValueError("JSON input must be UTF-8 bytes or text")
        value = json.loads(text, object_pairs_hook=_object_without_duplicates, parse_constant=_reject_constant)
        if not _is_finite_json(value):
            raise ValueError
        return value
    except (UnicodeError, json.JSONDecodeError, RecursionError, ValueError):
        raise ValueError("invalid strict JSON") from None


def _is_finite_json(value, depth=0):
    if depth > 64:
        return False
    kind = type(value)
    if kind is dict:
        return all(type(key) is str and _is_finite_json(item, depth + 1) for key, item in value.items())
    if kind is list:
        return all(_is_finite_json(item, depth + 1) for item in value)
    if kind is float:
        return math.isfinite(value)
    return kind in (str, int, bool, type(None))


def strict_json(value):
    """Serialize native finite JSON using the registration's canonical encoding."""
    if not _is_finite_json(value):
        raise ValueError("JSON values must be finite and native")
    try:
        return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError, RecursionError) as exc:
        raise ValueError("invalid strict JSON value") from exc


def _read_bounded(root, relative, maximum):
    """Read a bounded regular file through non-symlink directory descriptors."""
    if type(relative) is not str or type(maximum) is not int or maximum < 0:
        raise ValueError("invalid study input path or size bound")
    if relative.startswith("/"):
        raise ValueError("input path escapes study root")
    parts = relative.split("/")
    if not parts or any(part in ("", ".", "..") for part in parts):
        raise ValueError("input path escapes study root")

    directory = None
    descriptor = None
    try:
        directory = os.open(
            os.fspath(Path(root).absolute()),
            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
        )
        for part in parts[:-1]:
            child = os.open(
                part,
                os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                dir_fd=directory,
            )
            os.close(directory)
            directory = child

        descriptor = os.open(
            parts[-1],
            os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
            dir_fd=directory,
        )
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("study input is not a regular file")
        if info.st_size > maximum:
            raise ValueError("study input exceeds byte limit")
        with os.fdopen(descriptor, "rb") as handle:
            descriptor = None
            data = handle.read(maximum + 1)
        if len(data) > maximum:
            raise ValueError("study input exceeds byte limit")
        return data
    except OSError as exc:
        raise ValueError("symlink, non-directory, or unavailable study input refused") from exc
    finally:
        if descriptor is not None:
            os.close(descriptor)
        if directory is not None:
            os.close(directory)


def load_inputs(root=None, registration_relative=REGISTRATION_RELATIVE, corpus_relative=CORPUS_RELATIVE):
    """Read only the two frozen files, with path, symlink, and byte-size bounds."""
    if root is None:
        root = Path(__file__).resolve().parents[1]
    registration_raw = _read_bounded(root, registration_relative, MAX_REGISTRATION_BYTES)
    corpus_raw = _read_bounded(root, corpus_relative, MAX_CORPUS_BYTES)
    if hashlib.sha256(corpus_raw).hexdigest() != CORPUS_SHA256:
        raise ValueError("registered corpus bytes changed")
    registration = strict_loads(registration_raw)
    corpus = strict_loads(corpus_raw)
    validate_registration(registration, corpus)
    if registration.get("corpus_content_sha256") != CORPUS_CONTENT_SHA256:
        raise ValueError("registered corpus content changed")
    if registration.get("registration_content_sha256") != REGISTRATION_CONTENT_SHA256:
        raise ValueError("registration identity changed")
    return registration, corpus


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)
    try:
        registration, corpus = load_inputs()
        validate_registration(registration, corpus)
    except ValueError:
        print("Energy M&A study registration refused.", file=sys.stderr)
        return 1
    print(json.dumps({
        "status": "valid-offline-design-only",
        "protocol_id": registration["protocol_id"],
        "corpus_id": CORPUS_ID,
        "cases": len(corpus["cases"]),
        "model_calls": 0,
        "live_enabled": False,
        "quality_evaluated": False,
        "m4": "hold",
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
