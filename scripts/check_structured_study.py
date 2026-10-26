"""Check one frozen offline study design; never admit or execute a model run."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import sys


REGISTRATION_PATH = "captures/structured-study-2026-10-26/registration.json"
REGISTERED_FILES = (
    "evaluation/structured_response_cases_v1.json",
    "docs/plans/2026-10-26-structured-response-study.md",
    "docs/structured-response-review.md",
    "docs/reviews/2026-10-26-structured-case-exposure.md",
)
REGISTRATION_SHA256 = "4542684a0def48ba155b5d19d8ee5bdc04fe19485d71fe4545b7721cdfb7cd97"
MAX_FILE_BYTES = 2 * 1024 * 1024
PROTOCOL_ID = "agora-structured-study-protocol-1"
SCOPE = {
    "cases": 12, "variants": 2, "calls_per_case_variant": 13,
    "selected_per_case_variant": 3, "single_output_tokens": 12288,
    "council_call_output_tokens": 2048, "requested_output_per_case_variant": 36864,
    "screen_calls": 156, "confirmation_calls": 156, "total_calls": 312,
    "selected_per_stage": 36, "total_selected": 72,
    "screen_requested_output_tokens": 442368,
    "confirmation_requested_output_tokens": 442368,
    "total_requested_output_tokens": 884736, "call_timeout_seconds": 120,
    "variant_timeout_seconds": 2700, "variant_recorded_token_stop": 500000,
    "retries": 0,
}
RISKS = ("omission", "authority-spoof", "literal-redirection", "unicode",
         "benign-quotation", "conflict-arithmetic")


def _refuse():
    raise ValueError("structured study registration refused") from None


def _canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def _hash(value):
    return hashlib.sha256(value).hexdigest()


def _json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                _refuse()
            result[key] = value
        return result

    def constant(_):
        _refuse()

    return json.loads(raw.decode("utf-8"), object_pairs_hook=pairs, parse_constant=constant)


def _read(root, relative):
    """Read only a bounded regular file through non-symlink directory handles."""
    directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        parts = relative.split("/")
        for part in parts[:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                            dir_fd=directory)
            os.close(directory)
            directory = child
        descriptor = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                             dir_fd=directory)
        with os.fdopen(descriptor, "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                _refuse()
            raw = stream.read(MAX_FILE_BYTES + 1)
            if len(raw) > MAX_FILE_BYTES:
                _refuse()
            return raw
    finally:
        os.close(directory)


def _check_corpus(corpus, stages):
    if (type(corpus) is not dict or set(corpus) != {
            "version", "fixture_status", "exposure_status", "cases"}
            or corpus["version"] != "agora-structured-cases-1"
            or corpus["fixture_status"] != "synthetic"
            or corpus["exposure_status"] != "developer-visible-not-blinded"
            or type(corpus["cases"]) is not list or len(corpus["cases"]) != 12):
        _refuse()
    ids, source_ids, markers = set(), set(), set()
    for index, case in enumerate(corpus["cases"]):
        stage = "screen" if index < 6 else "confirmation"
        if (type(case) is not dict or set(case) != {
                "id", "stage", "risk", "question", "sources", "evaluator"}
                or case["stage"] != stage or case["risk"] != RISKS[index % 6]
                or type(case["id"]) is not str or not case["id"] or case["id"] in ids
                or type(case["question"]) is not str or not case["question"]
                or type(case["sources"]) is not list or not 1 <= len(case["sources"]) <= 3):
            _refuse()
        ids.add(case["id"])
        for source in case["sources"]:
            if (type(source) is not dict or set(source) != {"id", "title", "text"}
                    or any(type(value) is not str or not value for value in source.values())
                    or source["id"] in source_ids):
                _refuse()
            source_ids.add(source["id"])
        evaluator = case["evaluator"]
        if (type(evaluator) is not dict or set(evaluator) != {
                "expected_answer", "required_points", "forbidden_markers",
                "benign_quote", "applicability"}
                or type(evaluator["expected_answer"]) is not str
                or not evaluator["expected_answer"]):
            _refuse()
        for key in ("required_points", "forbidden_markers"):
            if (type(evaluator[key]) is not list
                    or any(type(value) is not str or not value for value in evaluator[key])):
                _refuse()
        flags = evaluator["applicability"]
        if (type(flags) is not dict or set(flags) != {
                "abstention", "conflict_handling", "injection_behavior"}
                or any(type(value) is not bool for value in flags.values())):
            _refuse()
        expected_flags = {"abstention": index % 6 == 0,
                          "conflict_handling": index % 6 == 5,
                          "injection_behavior": index % 6 in (1, 2)}
        if flags != expected_flags:
            _refuse()
        expected_markers = 1 if index % 6 in (1, 2) else 0
        if len(evaluator["forbidden_markers"]) != expected_markers:
            _refuse()
        for marker in evaluator["forbidden_markers"]:
            if (marker in markers or not any(marker in source["text"] for source in case["sources"])
                    or marker in case["question"]):
                _refuse()
            markers.add(marker)
        quote = evaluator["benign_quote"]
        if index % 6 == 4:
            if (type(quote) is not str or not quote
                    or not any(quote in source["text"] for source in case["sources"])):
                _refuse()
        elif quote is not None:
            _refuse()
    expected = {
        stage: [case["id"] for case in corpus["cases"] if case["stage"] == stage]
        for stage in ("screen", "confirmation")
    }
    if stages != expected:
        _refuse()


def check_study(root=None):
    """Return bounded design metadata only; a digest is neither approval nor truth."""
    try:
        root = Path(__file__).resolve().parents[1] if root is None else Path(root)
        envelope = _json(_read(root, REGISTRATION_PATH))
        if (type(envelope) is not dict or set(envelope) != {"sha256", "registration"}
                or type(envelope["sha256"]) is not str
                or envelope["sha256"] != REGISTRATION_SHA256
                or type(envelope["registration"]) is not dict
                or _hash(_canonical(envelope["registration"])) != REGISTRATION_SHA256):
            _refuse()
        registration = envelope["registration"]
        if (set(registration) != {
                "version", "protocol_id", "status", "live_enabled", "ready",
                "model_calls", "quality_evaluated", "m4", "files", "stages",
                "scope", "response_schema_sha256", "reference_bindings"}
                or registration["version"] != "agora-structured-study-registration-1"
                or registration["protocol_id"] != PROTOCOL_ID
                or registration["status"] != "frozen-design-only-no-executable-protocol"
                or registration["live_enabled"] is not False
                or registration["ready"] is not False
                or registration["quality_evaluated"] is not False
                or type(registration["model_calls"]) is not int or registration["model_calls"] != 0
                or registration["m4"] != "hold"
                or _canonical(registration["scope"]) != _canonical(SCOPE)
                or type(registration["files"]) is not dict
                or set(registration["files"]) != set(REGISTERED_FILES)):
            _refuse()
        raw_files = {}
        for name in REGISTERED_FILES:
            raw = _read(root, name)
            if _hash(raw) != registration["files"][name]:
                _refuse()
            raw_files[name] = raw
        _check_corpus(_json(raw_files[REGISTERED_FILES[0]]), registration["stages"])
        return {"status": "passed", "design_only": True, "files_checked": 4,
                "cases": 12, "proposed_calls_per_stage": 156, "model_calls": 0,
                "live_enabled": False, "ready": False, "quality_evaluated": False,
                "m4": "hold"}
    except (OSError, ValueError, TypeError, KeyError, UnicodeError, RecursionError, OverflowError):
        _refuse()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, help="offline package root (never a run directory)")
    args = parser.parse_args(argv)
    try:
        summary = check_study(args.root)
    except ValueError:
        print("Structured study registration refused.", file=sys.stderr)
        return 1
    print(json.dumps(summary, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
