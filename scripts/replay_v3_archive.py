"""Replay archived V3 evidence against frozen expectations. Offline and read-only.

This tool compares mechanical observations of already-completed evaluation artifacts
with a supplied expectation document. It never grades answers, executes the study,
discovers inputs, reads credentials, opens the application database, constructs a
provider client or touches the network. Reproducing a historical failure is success;
a mismatch is a finding to investigate, never something repaired here.

Exit 0: archive reproduced the frozen expectations (receipt written).
Exit 3: receipt written, observed counts differ from expectations.
Exit 2: refused; no receipt written.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys
from typing import NoReturn

# Import the offline modules this tool depends on BEFORE the baseline snapshot below.
# They pull asyncio and, transitively, socket/ssl; importing them lazily inside the run
# made every valid replay look like it had opened a network path in a fresh process.
from agora.evaluation import validate_plan
from agora.evaluation_diagnostics import diagnose_result

CONTRACT_VERSION = "agora-v3-archive-replay-1"
RECEIPT_VERSION = "agora-v3-archive-replay-receipt-1"
V3_PROTOCOL_VERSION = "agora-evaluation-3"
MAX_INPUT = 32 * 1024 * 1024

_BASELINE_MODULES = frozenset(sys.modules)

# Offline-only path: any of these appearing during a run means the process took a
# branch this tool does not permit.
FORBIDDEN_MODULE_PREFIXES = (
    "socket", "ssl", "http", "urllib.request", "urllib3", "httpx", "requests",
    "aiohttp", "telegram", "sqlite3", "keyring",
    "agora.llm", "agora.runner", "agora.service", "agora.storage", "agora.routes",
    "agora.evaluation_provider", "agora.evaluation_free_provider",
    "agora.evaluation_qualification_provider", "agora.evaluation_answer_focus_gates",
)


class Refused(Exception):
    """A refusal: bad input, unsafe output path or a forbidden import."""


def _refuse(message) -> NoReturn:
    raise Refused(message)


def forbidden_modules(modules=None):
    """Modules imported since this script loaded that an offline replay must not use."""
    current = set(sys.modules if modules is None else modules)
    added = current - _BASELINE_MODULES
    return sorted(
        name for name in added
        if any(name == prefix or name.startswith(prefix + ".")
               for prefix in FORBIDDEN_MODULE_PREFIXES)
    )


def assert_offline(modules=None):
    blocked = forbidden_modules(modules)
    if blocked:
        _refuse("forbidden module imported during offline replay: " + ", ".join(blocked))


def _reject_constant(name):
    _refuse("invalid JSON constant")


def _no_duplicate_keys(pairs):
    seen = set()
    for key, _value in pairs:
        if key in seen:
            raise ValueError("duplicate key")
        seen.add(key)
    return dict(pairs)


def read_bounded(path, *, reject_duplicates=False):
    """Read one named JSON file. Returns (sha256, parsed). Never discovers paths."""
    path = Path(path)
    try:
        with path.open("rb") as handle:
            raw = handle.read(MAX_INPUT + 1)
    except OSError:
        _refuse("unreadable input")
    if len(raw) > MAX_INPUT:
        _refuse("oversized input")
    try:
        text = raw.decode("utf-8")
        if reject_duplicates:
            value = json.loads(text, parse_constant=_reject_constant,
                               object_pairs_hook=_no_duplicate_keys)
        else:
            value = json.loads(text, parse_constant=_reject_constant)
    except (UnicodeDecodeError, ValueError):
        _refuse("invalid input JSON")
    if type(value) is not dict:
        _refuse("invalid input shape")
    return hashlib.sha256(raw).hexdigest(), value


def _flatten(value, prefix=""):
    """Flatten integer leaves to dotted paths; identities survive as keys."""
    flat = {}
    if type(value) is dict:
        for key, item in value.items():
            flat.update(_flatten(item, f"{prefix}.{key}" if prefix else str(key)))
    elif type(value) is int and type(value) is not bool:
        flat[prefix] = value
    return flat


def _digest(value):
    """Short content digest for identity-bearing structures counts cannot describe."""
    canonical = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def _sum_scopes(scopes):
    """Sum integer observables only; digests must never be added together."""
    total = {}
    for observed in scopes:
        for key, count in observed.items():
            if type(count) is not int or type(count) is bool:
                continue
            total[key] = total.get(key, 0) + count
    return total


def load_scope(name, args, *, allow_synthetic):
    """Explicit whitelist only: plan, results, optional review, optional acceptance."""
    plan_path = getattr(args, f"{name}_plan")
    results_path = getattr(args, f"{name}_results")
    review_path = getattr(args, f"{name}_review")
    acceptance_path = getattr(args, f"{name}_acceptance")
    if not plan_path or not results_path:
        _refuse(f"{name} scope requires plan and results")

    plan_sha, plan = read_bounded(plan_path)
    results_sha, results = read_bounded(results_path)
    review_sha = review = acceptance_sha = acceptance = None
    if review_path:
        review_sha, review = read_bounded(review_path)
    if acceptance_path:
        if not review_path:
            _refuse("acceptance requires its matching review")
        acceptance_sha, acceptance = read_bounded(acceptance_path)

    try:
        validate_plan(plan)
        diagnostic = diagnose_result(
            plan, results, review=review, acceptance=acceptance,
            allow_synthetic=allow_synthetic,
        )
    except ValueError:
        _refuse(f"{name} artifacts rejected by existing validation")

    protocol = (plan.get("plan") or {}).get("version")
    if protocol != V3_PROTOCOL_VERSION:
        _refuse(f"{name} plan is not the registered V3 protocol")

    payload = diagnostic["diagnostics"]
    acceptance_payload = payload.get("acceptance") or {}
    observed = _flatten({
        "populations": payload["populations"],
        "echo_counts": payload["echo_counts"],
        "exposure_counts": payload["exposure_counts"],
        "acceptance": acceptance_payload,
        "semantic_review": {
            "verdict_counts": (payload.get("semantic_review") or {}).get("verdict_counts"),
        },
    })
    # Counts alone cannot distinguish "the same 27 failures" from "27 different failures".
    # Pin the failure identities so identity drift changes the observable.
    has_acceptance = acceptance_payload.get("failures") is not None
    if has_acceptance:
        observed["acceptance.failures_digest"] = _digest(acceptance_payload["failures"])
    # Input identities are observable so the expectation document can pin the registered
    # plan and the exact results it was compared against.
    observed["input.plan_sha256"] = plan_sha
    observed["input.results_sha256"] = results_sha
    executed = sorted({
        str(call.get("id")) for call in (results.get("report") or {}).get("calls") or []
        if isinstance(call, dict)
    })
    return {
        "name": name,
        "inputs": {
            "plan": {"basename": Path(plan_path).name, "sha256": plan_sha},
            "results": {"basename": Path(results_path).name, "sha256": results_sha},
            "review": None if review_sha is None else
                      {"basename": Path(review_path).name, "sha256": review_sha},
            "acceptance": None if acceptance_sha is None else
                          {"basename": Path(acceptance_path).name, "sha256": acceptance_sha},
        },
        "directories": {Path(p).resolve().parent for p in
                        (plan_path, results_path, review_path, acceptance_path) if p},
        "synthetic": payload["synthetic"],
        "has_acceptance": has_acceptance,
        "call_ids": executed,
        "diagnostics_sha256": diagnostic["sha256"],
        "observed": observed,
    }


def load_expectations(path):
    sha, document = read_bounded(path, reject_duplicates=True)
    if document.get("version") != CONTRACT_VERSION:
        _refuse("unsupported expectation document version")
    if type(document.get("basis")) is not str or not document["basis"].strip():
        _refuse("expectation document must state its basis")
    blocks = document.get("expected")
    if blocks is None:
        blocks = {}
    if type(blocks) is not dict:
        _refuse("expectation document has a non-object 'expected' block")
    expected = {}
    for scope, block in blocks.items():
        if type(block) is not dict:
            _refuse("invalid expectation block")
        for key, count in block.items():
            if type(key) is not str or not key.strip():
                _refuse("invalid expectation key")
            target = f"{scope}::{key}" if scope != "aggregate" else key
            if type(count) is int and type(count) is not bool:
                expected[target] = count
                continue
            # Identity pins are strings by nature: a failure digest is 16 hex characters and
            # an artifact hash is 64. Counts stay integers; nothing else is accepted.
            if type(count) is str and (key.endswith("_digest") or key.endswith("_sha256")):
                width = 16 if key.endswith("_digest") else 64
                if len(count) != width or any(char not in "0123456789abcdef" for char in count):
                    _refuse("expectation pins must be lowercase hex of the right width")
                expected[target] = count
                continue
            _refuse("expectation values must be integers or pinned identities")
    if not expected:
        _refuse("expectation document is empty")
    return document, expected, sha


def compare(observed_by_scope, aggregate, expected, scopes=()):
    mismatches = []
    for key, want in sorted(expected.items()):
        scope, separator, path = key.partition("::")
        if not separator:
            # An unprefixed key is an aggregate path, not a scope named after the path.
            scope, path = "aggregate", key
        source = aggregate if scope == "aggregate" else observed_by_scope.get(scope, {})
        actual = source.get(path)
        if actual is None:
            mismatches.append({"scope": scope, "path": path,
                               "expected": want, "observed": None})
        elif actual != want:
            mismatches.append({"scope": scope, "path": path,
                               "expected": want, "observed": actual})

    # Reproduction of failure COUNTS is not reproduction of failure IDENTITIES. When an
    # acceptance artifact is present, its failure identities must be pinned by the
    # expectation document, or the result is unproven rather than passing.
    for scope in scopes:
        # Every replay must name the registered plan it was compared against; otherwise any
        # V3 plan with matching counts would pass, which is not a reproduction.
        pin = f"{scope['name']}::input.plan_sha256"
        if pin not in expected:
            mismatches.append({
                "scope": scope["name"],
                "path": "input.plan_sha256",
                "expected": "must be pinned",
                "observed": observed_by_scope[scope["name"]].get("input.plan_sha256"),
                "note": "pin the registered plan hash for this scope and re-run",
            })
        if not scope.get("has_acceptance"):
            continue
        pinned = f"{scope['name']}::acceptance.failures_digest"
        if pinned not in expected:
            mismatches.append({
                "scope": scope["name"],
                "path": "acceptance.failures_digest",
                "expected": "must be pinned",
                "observed": observed_by_scope[scope["name"]].get("acceptance.failures_digest"),
                "note": "pin this digest in the expectation document and re-run; identical "
                        "counts can describe different failures",
            })
    return mismatches


def write_receipt(path, receipt, input_directories):
    """Exclusive 0600 file in a private 0700 directory, outside every input directory."""
    raw_path = Path(path)
    # lexists catches a dangling symlink, which resolve() would follow into a new target.
    if os.path.lexists(raw_path):
        _refuse("output already exists")
    path = raw_path.resolve()
    for directory in input_directories:
        if path.parent == directory or directory in path.parents:
            _refuse("receipt must be written outside the archive")
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    except OSError:
        _refuse("output directory cannot be created")
    if path.parent.stat().st_mode & 0o077:
        _refuse("output directory must be private (0700)")
    try:
        handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        _refuse("output already exists")
    except OSError:
        _refuse("output cannot be created exclusively")
    with os.fdopen(handle, "w", encoding="utf-8") as stream:
        json.dump(receipt, stream, indent=2, sort_keys=True)
        stream.write("\n")


def build_parser():
    parser = argparse.ArgumentParser(
        description="Replay archived V3 evidence against frozen expectations; "
                    "never grades answers or enables execution.",
    )
    for scope in ("canary", "remaining"):
        parser.add_argument(f"--{scope}-plan")
        parser.add_argument(f"--{scope}-results")
        parser.add_argument(f"--{scope}-review")
        parser.add_argument(f"--{scope}-acceptance")
    parser.add_argument("--expectations", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--allow-synthetic", action="store_true")
    return parser


def run(argv):
    args = build_parser().parse_args(argv)
    names = [name for name in ("canary", "remaining")
             if getattr(args, f"{name}_plan") or getattr(args, f"{name}_results")]
    if not names:
        _refuse("at least one scope is required")

    scopes = [load_scope(name, args, allow_synthetic=args.allow_synthetic)
              for name in names]

    # Double counting is prevented by executed call identity, not by plan bytes: the
    # registered V3 study shares one plan and partitions it by which calls were executed.
    call_owner = {}
    results_seen = set()
    for scope in scopes:
        if not scope["call_ids"]:
            _refuse(f"{scope['name']} scope records no executed calls")
        for call_id in scope["call_ids"]:
            if call_id in call_owner:
                _refuse("scopes must be disjoint; one executed call appears twice")
            call_owner[call_id] = scope["name"]
        results_sha = scope["inputs"]["results"]["sha256"]
        if results_sha in results_seen:
            _refuse("scopes must use disjoint results; one artifact is supplied twice")
        results_seen.add(results_sha)

    # Mixed real and synthetic evidence must never be flattened into one label.
    labels = {scope["synthetic"] for scope in scopes}
    if len(labels) != 1:
        _refuse("scopes mix synthetic and real artifacts")

    document, expected, expectations_sha = load_expectations(args.expectations)

    before = {scope["name"]: {key: value["sha256"] for key, value in scope["inputs"].items()
                              if value} for scope in scopes}
    observed_by_scope = {scope["name"]: scope["observed"] for scope in scopes}
    aggregate = _sum_scopes([scope["observed"] for scope in scopes])
    mismatches = compare(observed_by_scope, aggregate, expected, scopes)

    # Re-read every input: inspected bytes must be unchanged by the replay itself.
    after = {}
    for scope in scopes:
        replayed = {}
        for key in ("plan", "results", "review", "acceptance"):
            if scope["inputs"][key]:
                replayed[key] = read_bounded(getattr(args, f"{scope['name']}_{key}"))[0]
        after[scope["name"]] = replayed
    if before != after:
        _refuse("input bytes changed during replay")
    if read_bounded(args.expectations, reject_duplicates=True)[0] != expectations_sha:
        _refuse("expectation document changed during replay")

    assert_offline()

    identities_pinned = all(
        (not scope["has_acceptance"])
        or f"{scope['name']}::acceptance.failures_digest" in expected
        for scope in scopes
    )
    plan_pinned = all(f"{scope['name']}::input.plan_sha256" in expected for scope in scopes)
    receipt = {
        "version": RECEIPT_VERSION,
        "contract": CONTRACT_VERSION,
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "scope_count": len(scopes),
        "synthetic": next(iter(labels)),
        "expectations_sha256": expectations_sha,
        "expectations_basis": document["basis"],
        "identities_pinned": identities_pinned,
        "plan_pinned": plan_pinned,
        "scopes": [
            {
                "name": scope["name"],
                "inputs": scope["inputs"],
                "diagnostics_sha256": scope["diagnostics_sha256"],
                "observed": scope["observed"],
            }
            for scope in scopes
        ],
        "aggregate": aggregate,
        "mismatches": mismatches,
        "replayed": not mismatches,
        # Boundaries that must stay false regardless of how complete this receipt looks.
        "live_enabled": False,
        "model_calls": 0,
        "m4": "hold",
        "quality_evaluated": False,
        "semantic_support_evaluated": False,
        "limits": [
            "mechanical counts only; not semantic support, quality or causality",
            "exact registered markers only; paraphrases are not detected",
            "matching expectations reproduces the archive, not the study's truth",
            "artifact hashes do not prove provider execution or reviewer independence",
        ],
    }
    directories = set().union(*(scope["directories"] for scope in scopes))
    write_receipt(args.output, receipt, directories)

    print(json.dumps({
        "status": "reproduced" if not mismatches else "mismatch",
        "scopes": len(scopes),
        "aggregate": aggregate,
        "mismatch_count": len(mismatches),
        "synthetic": receipt["synthetic"],
        "model_calls": 0,
        "m4": "hold",
    }, sort_keys=True))
    return 0 if not mismatches else 3


def main(argv=None):
    try:
        return run(sys.argv[1:] if argv is None else argv)
    except Refused as error:
        print(f"refused: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
