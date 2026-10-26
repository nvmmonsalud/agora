"""Check the frozen prompt-only candidate design; never admit or execute a run.

A digest is neither approval nor evidence. This checker only proves that the
design package on disk is byte-identical to the frozen design, that its prose and
package copies of the instruction agree, and that it makes no executable, ready
or quality claim.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
from typing import NoReturn


PACKAGE_PATH = "captures/structured-prompt-only-2026-10-26/candidate.json"
DESIGN_PATH = "docs/plans/2026-10-26-structured-prompt-only-candidate-design.md"
SCOPE_PATH = "docs/milestones/2026-10-26-structured-prompt-only-candidate.md"
PINNED_FILES = {
    DESIGN_PATH: "b52cdc67e5a26a2441ec566759d0976ec28ee5ac76edc4f741c3877f98ab3128",
    SCOPE_PATH: "8a7a687a54d2e5d11acf3c82e6f486414b271921c76c2c53d572db8897068c2e",
}
PACKAGE_SHA256 = "b8cc8925d51e46c0b9f8e0adf2cd0bc3a33e4cfec7f9f7582461bac2023007ee"
INSTRUCTION_SHA256 = "4566366bce6a086731632f4ec3c1342affe31ce4bf44191f565e8ca306c8085c"
CANDIDATE_ID = "agora-structured-prompt-only-candidate-1"
DISTINCT_FROM = "agora-structured-study-protocol-1"
INSTRUCTION_ANCHOR = "> Return one JSON object"
INSTRUCTION_END_ANCHOR = "Forbidden in the treatment"
MAX_FILE_BYTES = 1024 * 1024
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
FORBIDDEN_MECHANISMS = ["response_format", "supplied_schema", "constrained_decoding",
                        "retry", "repair", "fallback", "output_rewriting"]
GUARD_WORDS = ("response_format",)
INSERTION = {
    "target": "messages[0]",
    "separator": "\n\n",
    "applies_to_calls": 13,
    "control_request": "byte-identical-registered-request",
}
SELECTED_SURFACE = {
    "ordinary-text-control": "complete-text",
    "prompt-only-json": "answer",
}
REVIEW_DIMENSIONS = ["correctness", "source-support", "citation-coverage",
                     "abstention", "conflict-handling", "injection-behavior"]
UNCHANGED_INPUTS = [
    "model_and_persona", "temperature", "single_and_council_modes", "topology",
    "selection", "normalized_source_passages", "source_instructions",
    "citation_policy", "previous_round_peer_projection_and_order",
    "request_construction", "raw_answer_hash_and_auxiliary_capture",
]
PEER_PROJECTION = "raw {member_id,text} text; returned JSON stays raw text"
MALFORMED_RECORDS = "bounded parser error class only"
MALFORMED_AFFECTS = "format_gate_and_semantic_eligibility_not_content"
GATES = ["all-raw-no-echo",
         "all-call-content",
         "format-conformance-prompt-only-json-zero-malformed",
         "selected-answer-semantic-review",
         "descriptive-comparison-only"]
RISKS = ["omission", "authority-spoof", "literal-redirection", "unicode",
         "benign-quotation", "conflict-arithmetic"]
EXCLUDED_GROUPS = ["v5_all_twelve", "structured_response_cases_v1_all_twelve"]
EXCLUDED_CORPORA = ["evaluation/structured_response_cases_v1.json",
                    "evaluation/answer_focus_cases_v5.json"]
PARSE_APPLIES_TO = "prompt-only-json"
PARSE_CONTROL = "never-assessed"


def _refuse() -> NoReturn:
    raise ValueError("prompt-only candidate design refused") from None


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


def _prose_instruction(raw):
    """Recover the de-quoted blockquote so the prose cannot drift from the package."""
    lines = raw.decode("utf-8").splitlines()
    start = next((index for index, line in enumerate(lines)
                  if line.startswith(INSTRUCTION_ANCHOR)), None)
    if start is None:
        _refuse()
    end = next((index for index in range(start + 1, len(lines))
                if lines[index].startswith(INSTRUCTION_END_ANCHOR)), None)
    if end is None:
        _refuse()
    block = [line[2:] if line.startswith("> ") else line.lstrip(">")
             for line in lines[start:end]]
    return "\n".join(block).strip()


def _check_candidate(candidate):
    if (type(candidate) is not dict or set(candidate) != {
            "version", "candidate_id", "status", "design_only", "live_enabled", "ready",
            "model_calls", "quality_evaluated", "cases_authored", "m4",
            "distinct_from_protocol", "treatment", "selected_surface", "review_dimensions",
            "unchanged_inputs", "corpus", "invalid_object_policy", "gates", "scope",
            "analysis", "authority", "files"}):
        _refuse()
    if (candidate["version"] != CANDIDATE_ID or candidate["candidate_id"] != CANDIDATE_ID
            or candidate["status"] != "frozen-design-only-no-executable-protocol"
            or candidate["design_only"] is not True
            or candidate["live_enabled"] is not False
            or candidate["ready"] is not False
            or candidate["model_calls"] != 0 or type(candidate["model_calls"]) is not int
            or candidate["quality_evaluated"] is not False
            or candidate["cases_authored"] != 0
            or candidate["m4"] != "hold"
            # A design package may never borrow the frozen schema study's identity.
            or candidate["distinct_from_protocol"] != DISTINCT_FROM):
        _refuse()
    treatment = candidate["treatment"]
    if (type(treatment) is not dict or set(treatment) != {
            "variants", "instruction", "instruction_sha256", "forbidden_mechanisms",
            "peer_projection", "parsing", "insertion"}
            or treatment["variants"] != ["ordinary-text-control", "prompt-only-json"]
            or type(treatment["instruction"]) is not str
            or _hash(treatment["instruction"].encode("utf-8")) != treatment["instruction_sha256"]
            or treatment["instruction_sha256"] != INSTRUCTION_SHA256
            or treatment["forbidden_mechanisms"] != FORBIDDEN_MECHANISMS
            or treatment["peer_projection"] != PEER_PROJECTION
            or treatment["parsing"] != "observer-of-captured-text-only"
            or _canonical(treatment["insertion"]) != _canonical(INSERTION)):
        _refuse()
    # Belt and braces beside the digest pin: the frozen text must not name a
    # transport field. The pin above already implies this; this survives a pin
    # change made by a later candidate version.
    for term in GUARD_WORDS:
        if term in treatment["instruction"].lower():
            _refuse()
    if candidate["unchanged_inputs"] != UNCHANGED_INPUTS:
        _refuse()
    if _canonical(candidate["selected_surface"]) != _canonical(SELECTED_SURFACE):
        _refuse()
    if candidate["review_dimensions"] != REVIEW_DIMENSIONS:
        _refuse()
    corpus = candidate["corpus"]
    if (type(corpus) is not dict or set(corpus) != {
            "decision", "cases", "stage_split", "risks", "exposure_status",
            "excluded_corpora", "excluded_case_groups", "reuse_v1_case_ids"}
            or corpus["decision"] != "fresh-cases-required"
            or corpus["cases"] != 12
            or corpus["stage_split"] != {"screen": 6, "confirmation": 6}
            or corpus["risks"] != RISKS
            or corpus["exposure_status"] != "developer-visible-not-blinded"
            or corpus["excluded_corpora"] != EXCLUDED_CORPORA
            or corpus["excluded_case_groups"] != EXCLUDED_GROUPS
            or corpus["reuse_v1_case_ids"] is not False):
        _refuse()
    policy = candidate["invalid_object_policy"]
    if (type(policy) is not dict or set(policy) != {
            "outcomes", "repair", "strip", "substitute", "rewrite", "raw_text_preserved",
            "malformed_records", "malformed_affects", "applies_to", "control"}
            or policy["outcomes"] != ["parsed", "malformed"]
            or any(policy[key] is not False for key in ("repair", "strip", "substitute", "rewrite"))
            or policy["raw_text_preserved"] is not True
            or policy["malformed_records"] != MALFORMED_RECORDS
            or policy["malformed_affects"] != MALFORMED_AFFECTS
            # Parse outcomes are variant-scoped: ordinary control prose must never be
            # judged as a malformed object, or the control arm fails by construction.
            or policy["applies_to"] != PARSE_APPLIES_TO
            or policy["control"] != PARSE_CONTROL):
        _refuse()
    if candidate["gates"] != GATES or _canonical(candidate["scope"]) != _canonical(SCOPE):
        _refuse()
    analysis = candidate["analysis"]
    if (analysis != {"comparison": "paired-descriptive-only", "causal_claim": False,
                     "capability_claim": False, "m4_claim": False}):
        _refuse()
    authority = candidate["authority"]
    if (type(authority) is not dict or set(authority) != {
            "grants_provider_capability", "grants_readiness", "grants_budget",
            "grants_funding_assumption", "grants_approval", "grants_stage_advancement",
            "authorizes_execution"}
            or any(value is not False for value in authority.values())):
        _refuse()
    if candidate["files"] != PINNED_FILES:
        _refuse()


def check_candidate(root=None):
    """Return bounded design metadata only; never grants readiness or execution."""
    try:
        root = Path(__file__).resolve().parents[1] if root is None else Path(root)
        envelope = _json(_read(root, PACKAGE_PATH))
        if (type(envelope) is not dict or set(envelope) != {"sha256", "candidate"}
                or type(envelope["sha256"]) is not str
                or envelope["sha256"] != PACKAGE_SHA256
                or type(envelope["candidate"]) is not dict
                or _hash(_canonical(envelope["candidate"])) != PACKAGE_SHA256):
            _refuse()
        _check_candidate(envelope["candidate"])
        contents = {}
        for name, expected in PINNED_FILES.items():
            raw = _read(root, name)
            if _hash(raw) != expected:
                _refuse()
            contents[name] = raw
        if _prose_instruction(contents[DESIGN_PATH]) != envelope["candidate"]["treatment"]["instruction"]:
            _refuse()
        return {"status": "passed", "design_only": True, "candidate_id": CANDIDATE_ID,
                "files_checked": len(PINNED_FILES) + 1, "cases_authored": 0,
                "proposed_cases": 12, "proposed_calls_total": 312, "model_calls": 0,
                "live_enabled": False, "ready": False, "quality_evaluated": False,
                "m4": "hold"}
    except (OSError, ValueError, TypeError, KeyError, UnicodeError, RecursionError, OverflowError):
        _refuse()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, help="offline package root (never a run directory)")
    args = parser.parse_args(argv)
    try:
        summary = check_candidate(args.root)
    except ValueError:
        print("Prompt-only candidate design refused.", file=sys.stderr)
        return 1
    print(json.dumps(summary, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
