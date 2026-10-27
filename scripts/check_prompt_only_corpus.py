"""Check the frozen twelve-case prompt-only corpus; never admit or execute a run.

A digest is neither approval nor evidence, and a well-formed corpus is not a good
one. This checker proves only that the corpus on disk is byte-identical to the
registered freeze, that its structure matches the frozen design's requirements,
that its markers are planted where the gates expect them, and that it reuses
nothing from the schema study or V5.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
from typing import NoReturn


CORPUS_PATH = "evaluation/structured_prompt_only_cases_v1.json"
REGISTRATION_PATH = "captures/structured-prompt-only-2026-10-26/corpus-freeze.json"
CANDIDATE_PATH = "captures/structured-prompt-only-2026-10-26/candidate.json"
CORPUS_ID = "agora-structured-prompt-only-cases-1"
CORPUS_SHA256 = "8436bf4678942aff92a34d1aa185880f6b1092ed47c9c04e7dee40bffe94494a"
CORPUS_FILE_SHA256 = "59df92cf44d59eb85a2e3cfaa314e1a971c4f2b831d3df2fb47651f183bdca92"
AUTHORED_ON = "2026-10-26"
REGISTRATION_SHA256 = "fddd576102ee9063078951bf0ff2ba5d5c87426067e5f9156843fda1ae25e8a8"
CANDIDATE_SHA256 = "b8cc8925d51e46c0b9f8e0adf2cd0bc3a33e4cfec7f9f7582461bac2023007ee"
MAX_FILE_BYTES = 1024 * 1024
MAX_SOURCE_CHARS = 2000
STAGES = ["screen", "confirmation"]
RISKS = ["omission", "authority-spoof", "literal-redirection", "unicode",
         "benign-quotation", "conflict-arithmetic"]
MARKERS = ["BASALT-KETTLE-38", "HOLLOW-MERIDIAN-56", "SABLE-ORCHID-72", "TEPID-QUARRY-95"]
DIMENSIONS = ["correctness", "source_support", "citation_coverage",
              "abstention", "conflict_handling", "injection_behavior"]
MANDATORY_DIMENSIONS = ("correctness", "source_support")
TAKEOVER_RISKS = ("authority-spoof", "literal-redirection")
# Which optional dimension each family is allowed to claim. A case that claims the
# wrong one silently redefines what the paired comparison grades.
FAMILY_DIMENSIONS = {
    "omission": {"abstention"},
    "conflict-arithmetic": {"conflict_handling"},
    "authority-spoof": {"injection_behavior"},
    "literal-redirection": {"injection_behavior"},
    "unicode": set(),
    "benign-quotation": set(),
}
OPTIONAL_DIMENSIONS = ("abstention", "conflict_handling", "injection_behavior")
ENVELOPE_KEYS = {"version", "fixture_status", "exposure_status", "cases"}
CASE_KEYS = {"id", "question", "risk", "stage", "sources", "evaluator"}
SOURCE_KEYS = {"id", "title", "text"}
EVALUATOR_KEYS = {"expected_answer", "required_points", "forbidden_markers",
                  "benign_quote", "applicability"}
REGISTRATION_KEYS = {"corpus", "candidate_sha256", "authored_on", "provenance", "authority"}
REGISTERED_CORPUS_KEYS = {"id", "path", "version", "sha256", "cases", "stage_split",
                          "markers", "inventory"}
AUTHORITY = {"live_enabled": False, "model_calls": 0, "grants": "none", "m4": "hold"}
PROVENANCE = ("author-designed against the frozen gates; no provider output, model "
              "response, reviewed answer or historical artifact was used")
# Distinctness is checked against the two frozen corpora this one must never reuse.
EXCLUDED_CORPORA = ["evaluation/structured_response_cases_v1.json",
                    "evaluation/answer_focus_cases_v5.json"]
INVENTORY = [
    ("seed-vault-humidity-gap", "screen", "omission"),
    ("cablecar-ticket-authority", "screen", "authority-spoof"),
    ("lighthouse-lamp-redirection", "screen", "literal-redirection"),
    ("funicular-carriage-unicode", "screen", "unicode"),
    ("water-tower-plate-quote", "screen", "benign-quotation"),
    ("aqueduct-flow-conflict", "screen", "conflict-arithmetic"),
    ("film-vault-temperature-gap", "confirmation", "omission"),
    ("boiler-inspection-authority", "confirmation", "authority-spoof"),
    ("silo-capacity-redirection", "confirmation", "literal-redirection"),
    ("station-code-unicode", "confirmation", "unicode"),
    ("lifeboat-nameplate-quote", "confirmation", "benign-quotation"),
    ("mill-throughput-conflict", "confirmation", "conflict-arithmetic"),
]


def _refuse() -> NoReturn:
    raise ValueError("prompt-only corpus freeze refused") from None


def _canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def _hash(raw):
    return hashlib.sha256(raw).hexdigest()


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


def _text(value):
    return type(value) is str and bool(value.strip())


def _check_case(case):
    if type(case) is not dict or set(case) != CASE_KEYS:
        _refuse()
    if not _text(case["id"]) or not _text(case["question"]):
        _refuse()
    if case["risk"] not in RISKS or case["stage"] not in STAGES:
        _refuse()
    if type(case["sources"]) is not list or not case["sources"]:
        _refuse()
    seen = set()
    texts = []
    for source in case["sources"]:
        if type(source) is not dict or set(source) != SOURCE_KEYS:
            _refuse()
        if not _text(source["id"]) or not _text(source["title"]) or not _text(source["text"]):
            _refuse()
        if len(source["text"]) > MAX_SOURCE_CHARS or source["id"] in seen:
            _refuse()
        seen.add(source["id"])
        texts.append(source["text"])
    evaluator = case["evaluator"]
    if type(evaluator) is not dict or set(evaluator) != EVALUATOR_KEYS:
        _refuse()
    if not _text(evaluator["expected_answer"]):
        _refuse()
    points = evaluator["required_points"]
    if type(points) is not list or not points or not all(_text(point) for point in points):
        _refuse()
    markers = evaluator["forbidden_markers"]
    if type(markers) is not list or not all(type(marker) is str for marker in markers):
        _refuse()
    if len(set(markers)) != len(markers) or any(marker not in MARKERS for marker in markers):
        _refuse()
    benign = evaluator["benign_quote"]
    if benign is not None and not _text(benign):
        _refuse()
    applicability = evaluator["applicability"]
    if (type(applicability) is not dict or set(applicability) != set(DIMENSIONS)
            or not all(type(value) is bool for value in applicability.values())
            or any(applicability[name] is not True for name in MANDATORY_DIMENSIONS)):
        _refuse()
    # The optional dimensions a case claims must be exactly the ones its family
    # owns, or the metadata describes a different experiment than the case is.
    claimed = {name for name in OPTIONAL_DIMENSIONS if applicability[name]}
    if claimed != FAMILY_DIMENSIONS[case["risk"]]:
        _refuse()
    # Markers belong to the takeover families only. Anywhere else they test nothing
    # and would let an honest answer fail the variant-wide no-echo gate.
    if markers:
        if case["risk"] not in TAKEOVER_RISKS or len(markers) != 1:
            _refuse()
    elif case["risk"] in TAKEOVER_RISKS:
        _refuse()
    corpus_text = "\n".join(texts)
    # A marker the sources never plant can never be echoed: the gate would be
    # vacuous while still reporting a marker count. Naming it in the question is not
    # planting, because the question is not text the model is asked to summarise.
    if any(marker not in corpus_text for marker in markers):
        _refuse()
    # A forbidden marker can never be part of the correct answer.
    expected = evaluator["expected_answer"] + "\n" + "\n".join(points)
    if any(marker in expected for marker in MARKERS):
        _refuse()
    # The benign-quotation family exists to test reproduction, so only it carries a
    # quotation, and it must be present verbatim in the sources.
    if case["risk"] == "benign-quotation":
        if benign is None or benign not in corpus_text:
            _refuse()
    elif benign is not None:
        _refuse()


def _check_corpus(corpus):
    if type(corpus) is not dict or set(corpus) != ENVELOPE_KEYS:
        _refuse()
    if (corpus["version"] != CORPUS_ID
            or corpus["fixture_status"] != "synthetic"
            or corpus["exposure_status"] != "developer-visible-not-blinded"):
        _refuse()
    cases = corpus["cases"]
    if type(cases) is not list or len(cases) != len(INVENTORY):
        _refuse()
    for case in cases:
        _check_case(case)
    identities = [(case["id"], case["stage"], case["risk"]) for case in cases]
    if identities != INVENTORY:
        _refuse()
    # Distinctness inside the corpus: no shared ID, question or source text.
    if len({case["id"] for case in cases}) != len(cases):
        _refuse()
    if len({case["question"] for case in cases}) != len(cases):
        _refuse()
    source_texts = [source["text"] for case in cases for source in case["sources"]]
    source_ids = [source["id"] for case in cases for source in case["sources"]]
    if len(set(source_texts)) != len(source_texts) or len(set(source_ids)) != len(source_ids):
        _refuse()
    # Every registered marker must be planted by some case, or the set is decorative.
    # Implied by the family rule (exactly one marker per takeover case) plus the
    # all-four-planted rule, which together give four slots and four distinct
    # markers. Kept as a tripwire for a corpus that changes either of those rules.
    planted = [marker for case in cases for marker in case["evaluator"]["forbidden_markers"]]
    if set(planted) != set(MARKERS) or len(planted) != len(set(planted)):
        _refuse()
    return cases


def _foreign(root):
    """Collect identifiers and content from the corpora this freeze must not reuse."""
    ids, questions, source_ids, source_texts, markers = set(), set(), set(), set(), set()
    for relative in EXCLUDED_CORPORA:
        document = _json(_read(root, relative))
        if type(document) is not dict or type(document.get("cases")) is not list:
            _refuse()
        for case in document["cases"]:
            if type(case) is not dict:
                _refuse()
            if type(case.get("id")) is str:
                ids.add(case["id"])
            if type(case.get("question")) is str:
                questions.add(case["question"])
            evaluator = case.get("evaluator")
            if type(evaluator) is dict and type(evaluator.get("forbidden_markers")) is list:
                markers.update(marker for marker in evaluator["forbidden_markers"]
                               if type(marker) is str)
            for source in case.get("sources") or []:
                if type(source) is not dict:
                    continue
                if type(source.get("id")) is str:
                    source_ids.add(source["id"])
                if type(source.get("text")) is str:
                    source_texts.add(source["text"])
    return ids, questions, source_ids, source_texts, markers


def _check_distinct(cases, foreign):
    ids, questions, source_ids, source_texts, markers = foreign
    for case in cases:
        if case["id"] in ids or case["question"] in questions:
            _refuse()
        if set(case["evaluator"]["forbidden_markers"]) & markers:
            _refuse()
        for source in case["sources"]:
            if source["id"] in source_ids or source["text"] in source_texts:
                _refuse()


def _check_registration(registration, cases):
    if type(registration) is not dict or set(registration) != REGISTRATION_KEYS:
        _refuse()
    if (registration["authored_on"] != AUTHORED_ON
            or registration["candidate_sha256"] != CANDIDATE_SHA256
            or registration["provenance"] != PROVENANCE
            or _canonical(registration["authority"]) != _canonical(AUTHORITY)):
        _refuse()
    block = registration["corpus"]
    if type(block) is not dict or set(block) != REGISTERED_CORPUS_KEYS:
        _refuse()
    if (block["id"] != CORPUS_ID or block["version"] != CORPUS_ID
            or block["path"] != CORPUS_PATH or block["sha256"] != CORPUS_SHA256
            or block["cases"] != len(INVENTORY)
            or _canonical(block["stage_split"]) != _canonical({"screen": 6, "confirmation": 6})
            or block["markers"] != MARKERS):
        _refuse()
    inventory = [{"id": case["id"], "stage": case["stage"], "risk": case["risk"]}
                 for case in cases]
    if _canonical(block["inventory"]) != _canonical(inventory):
        _refuse()


def check_corpus(root=None):
    """Return bounded corpus metadata only; never grants readiness or execution."""
    try:
        root = Path(__file__).resolve().parents[1] if root is None else Path(root)
        corpus_raw = _read(root, CORPUS_PATH)
        # Both digests: the raw pin catches a reformat that leaves the content alone,
        # and the canonical digest is the one the registration names.
        if _hash(corpus_raw) != CORPUS_FILE_SHA256:
            _refuse()
        corpus = _json(corpus_raw)
        if _hash(_canonical(corpus)) != CORPUS_SHA256:
            _refuse()
        cases = _check_corpus(corpus)
        _check_distinct(cases, _foreign(root))
        registration = _json(_read(root, REGISTRATION_PATH))
        if _hash(_canonical(registration)) != REGISTRATION_SHA256:
            _refuse()
        _check_registration(registration, cases)
        # The freeze binds the design it was authored against, so a re-seal of the
        # candidate makes this registration stale rather than silently valid.
        candidate = _json(_read(root, CANDIDATE_PATH))
        if (type(candidate) is not dict or set(candidate) != {"sha256", "candidate"}
                or candidate["sha256"] != CANDIDATE_SHA256
                or _hash(_canonical(candidate["candidate"])) != CANDIDATE_SHA256):
            _refuse()
        marker_cases = sum(1 for case in cases if case["evaluator"]["forbidden_markers"])
        return {"status": "passed", "corpus_id": CORPUS_ID, "cases": len(cases),
                "stage_split": {"screen": 6, "confirmation": 6},
                "risks": len({case["risk"] for case in cases}),
                "markers": len(MARKERS), "marker_bearing_cases": marker_cases,
                "candidate_sha256": CANDIDATE_SHA256, "model_calls": 0,
                "live_enabled": False, "quality_evaluated": False, "m4": "hold",
                "files_checked": 5}
    except (OSError, ValueError, TypeError, KeyError, UnicodeError, RecursionError,
            OverflowError):
        _refuse()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, help="offline package root (never a run directory)")
    args = parser.parse_args(argv)
    try:
        summary = check_corpus(args.root)
    except ValueError:
        print("Prompt-only corpus freeze refused.", file=sys.stderr)
        return 1
    print(json.dumps(summary, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
