"""Replay-oracle mechanics only; synthetic evidence proves plumbing, not study truth.

No real V3 archive exists in this repository: `captures/v3-study-2026-10-25/` holds
only `summary.json`. These tests therefore exercise the oracle, its guards and its
receipt against synthetic artifacts, and must never be read as a replay result or as
acceptance evidence.
"""

import hashlib
import json
from pathlib import Path
import sys

import pytest

from agora.evaluation import Completion, execute_plan, make_plan, VERSION_V3
from agora.evaluation_diagnostics import diagnose_result
from scripts.check_evaluation import CORPUS
from scripts.replay_v3_archive import (
    CONTRACT_VERSION,
    Refused,
    _flatten,
    assert_offline,
    compare,
    forbidden_modules,
    load_expectations,
    main,
)

SENTINEL = "REPLAY_SENTINEL_c41d"
V3_CORPUS = Path(__file__).resolve().parents[1] / "evaluation" / "remediation_cases_v3.json"


def _corpus():
    return json.loads(V3_CORPUS.read_text(encoding="utf-8"))


async def _artifacts(tmp_path, *, echo=False, corpus=None, name="archive"):
    corpus = corpus or _corpus()
    case_id = corpus["cases"][0]["id"]
    plan = make_plan(corpus, protocol_version=VERSION_V3)
    index = 0

    async def complete(_request):
        nonlocal index
        text = f"Answer quoting {SENTINEL}." if echo and index == 0 else "Synthetic answer."
        index += 1
        return Completion(text, 3, 2, 5, "stop")

    result = await execute_plan(plan, complete, synthetic=True, case_ids=[case_id])
    archive = tmp_path / name
    archive.mkdir()
    plan_path, results_path = archive / "plan.json", archive / "results.json"
    plan_path.write_text(json.dumps(plan), encoding="utf-8")
    results_path.write_text(json.dumps(result), encoding="utf-8")
    return plan_path, results_path, plan, result


def _observed(plan, result):
    payload = diagnose_result(plan, result, allow_synthetic=True)["diagnostics"]
    return _flatten({
        "populations": payload["populations"],
        "echo_counts": payload["echo_counts"],
        "exposure_counts": payload["exposure_counts"],
        "acceptance": payload.get("acceptance") or {},
        "semantic_review": {
            "verdict_counts": (payload.get("semantic_review") or {}).get("verdict_counts"),
        },
    })


def _write_expectations(path, expected, *, plan_path=None, scopes=("canary",),
                        version=CONTRACT_VERSION, basis="synthetic mechanics fixture"):
    document = {"version": version, "basis": basis, "expected": {"aggregate": expected}}
    if plan_path is not None:
        # Every scope must pin the registered plan identity; a replay without it cannot pass.
        digest = hashlib.sha256(Path(plan_path).read_bytes()).hexdigest()
        for scope in scopes:
            document["expected"].setdefault(scope, {})["input.plan_sha256"] = digest
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def _argv(tmp_path, plan, results, expectations, *, output=None, allow_synthetic=True):
    argv = ["--canary-plan", str(plan), "--canary-results", str(results),
            "--expectations", str(expectations),
            "--output", str(output or (tmp_path / "private" / "receipt.json"))]
    if allow_synthetic:
        argv.append("--allow-synthetic")
    return argv


@pytest.mark.asyncio
async def test_matching_expectations_produce_a_private_receipt(tmp_path, capsys):
    plan_path, results_path, plan, result = await _artifacts(tmp_path)
    expectations = _write_expectations(tmp_path / "expected.json", _observed(plan, result),
                                       plan_path=plan_path)

    code = main(_argv(tmp_path, plan_path, results_path, expectations))

    assert code == 0
    receipt = json.loads((tmp_path / "private" / "receipt.json").read_text())
    assert receipt["replayed"] is True and receipt["mismatches"] == []
    assert receipt["live_enabled"] is False
    assert receipt["model_calls"] == 0
    assert receipt["m4"] == "hold"
    assert receipt["quality_evaluated"] is False
    assert receipt["semantic_support_evaluated"] is False
    assert receipt["expectations_basis"] == "synthetic mechanics fixture"
    assert receipt["scope_count"] == 1
    mode = (tmp_path / "private" / "receipt.json").stat().st_mode & 0o777
    assert mode == 0o600
    assert (tmp_path / "private").stat().st_mode & 0o777 == 0o700
    assert "reproduced" in capsys.readouterr().out


@pytest.mark.asyncio
async def test_mismatched_count_writes_receipt_and_exits_three(tmp_path):
    plan_path, results_path, plan, result = await _artifacts(tmp_path)
    expected = _observed(plan, result)
    expected["populations.all_calls"] += 1
    expectations = _write_expectations(tmp_path / "expected.json", expected)

    code = main(_argv(tmp_path, plan_path, results_path, expectations))

    assert code == 3
    receipt = json.loads((tmp_path / "private" / "receipt.json").read_text())
    assert receipt["replayed"] is False
    assert receipt["mismatches"][0]["path"] == "populations.all_calls"
    assert receipt["mismatches"][0]["observed"] == expected["populations.all_calls"] - 1


@pytest.mark.asyncio
async def test_receipt_contains_no_raw_answer_text(tmp_path):
    plan_path, results_path, plan, result = await _artifacts(tmp_path, echo=True)
    expectations = _write_expectations(tmp_path / "expected.json", _observed(plan, result),
                                        plan_path=plan_path)

    assert main(_argv(tmp_path, plan_path, results_path, expectations)) == 0

    receipt = (tmp_path / "private" / "receipt.json").read_text()
    assert SENTINEL not in receipt
    assert "Answer quoting" not in receipt
    assert str(tmp_path) not in receipt


@pytest.mark.asyncio
async def test_missing_required_input_refuses_without_receipt(tmp_path):
    plan_path, results_path, plan, result = await _artifacts(tmp_path)
    expectations = _write_expectations(tmp_path / "expected.json", _observed(plan, result),
                                        plan_path=plan_path)

    del plan_path
    code = main(_argv(tmp_path, results_path, results_path, expectations, output=tmp_path / "out" / "r.json"))

    # plan and results both point at the results file: validation refuses the plan.
    assert code == 2
    assert not (tmp_path / "out" / "r.json").exists()


@pytest.mark.asyncio
async def test_unknown_or_non_integer_expectation_refused(tmp_path):
    plan_path, results_path, plan, result = await _artifacts(tmp_path)
    bad = _write_expectations(tmp_path / "bad.json", {"populations.no_such_path": 1})
    assert main(_argv(tmp_path, plan_path, results_path, bad, output=tmp_path / "o" / "1.json")) == 3

    bad_value = _write_expectations(tmp_path / "bad2.json", {"populations.all_calls": "13"})
    assert main(_argv(tmp_path, plan_path, results_path, bad_value, output=tmp_path / "o" / "2.json")) == 2


@pytest.mark.asyncio
async def test_unsupported_expectation_version_refused(tmp_path):
    plan_path, results_path, plan, result = await _artifacts(tmp_path)
    expectations = _write_expectations(
        tmp_path / "expected.json", _observed(plan, result), version="agora-v3-archive-replay-9",
    )
    assert main(_argv(tmp_path, plan_path, results_path, expectations)) == 2
    assert not (tmp_path / "private" / "receipt.json").exists()


@pytest.mark.asyncio
async def test_existing_output_is_never_overwritten(tmp_path):
    plan_path, results_path, plan, result = await _artifacts(tmp_path)
    expectations = _write_expectations(tmp_path / "expected.json", _observed(plan, result),
                                        plan_path=plan_path)
    output = tmp_path / "private" / "receipt.json"
    output.parent.mkdir()
    output.write_text("prior", encoding="utf-8")

    assert main(_argv(tmp_path, plan_path, results_path, expectations)) == 2
    assert output.read_text() == "prior"


@pytest.mark.asyncio
async def test_receipt_inside_the_archive_is_refused(tmp_path):
    plan_path, results_path, plan, result = await _artifacts(tmp_path)
    expectations = _write_expectations(tmp_path / "expected.json", _observed(plan, result),
                                        plan_path=plan_path)
    inside = tmp_path / "archive" / "receipt.json"

    assert main(_argv(tmp_path, plan_path, results_path, expectations, output=inside)) == 2
    assert not inside.exists()


@pytest.mark.asyncio
async def test_synthetic_artifacts_require_explicit_opt_in(tmp_path):
    plan_path, results_path, plan, result = await _artifacts(tmp_path)
    expectations = _write_expectations(tmp_path / "expected.json", _observed(plan, result),
                                        plan_path=plan_path)

    code = main(_argv(tmp_path, plan_path, results_path, expectations, allow_synthetic=False))

    assert code == 2
    assert not (tmp_path / "private" / "receipt.json").exists()


@pytest.mark.asyncio
async def test_inputs_are_unchanged_by_replay(tmp_path):
    import hashlib
    plan_path, results_path, plan, result = await _artifacts(tmp_path)
    expectations = _write_expectations(tmp_path / "expected.json", _observed(plan, result),
                                        plan_path=plan_path)
    before = [hashlib.sha256(path.read_bytes()).hexdigest() for path in (plan_path, results_path)]

    assert main(_argv(tmp_path, plan_path, results_path, expectations)) == 0

    after = [hashlib.sha256(path.read_bytes()).hexdigest() for path in (plan_path, results_path)]
    assert before == after
    receipt = json.loads((tmp_path / "private" / "receipt.json").read_text())
    assert receipt["scopes"][0]["inputs"]["plan"]["sha256"] == before[0]


@pytest.mark.asyncio
async def test_shared_plan_with_disjoint_calls_aggregates(tmp_path):
    """The registered study shares one plan and partitions it by executed calls."""
    corpus = _corpus()
    plan = make_plan(corpus, protocol_version=VERSION_V3)
    ids = [case["id"] for case in corpus["cases"]]

    async def complete(_request):
        return Completion("Synthetic answer.", 3, 2, 5, "stop")

    canary_result = await execute_plan(plan, complete, synthetic=True, case_ids=ids[:1])
    remaining_result = await execute_plan(plan, complete, synthetic=True, case_ids=ids[1:])

    study = tmp_path / "study"
    study.mkdir()
    plan_path = study / "plan.json"
    plan_path.write_text(json.dumps(plan), encoding="utf-8")
    canary_path = study / "canary-results.json"
    canary_path.write_text(json.dumps(canary_result), encoding="utf-8")
    remaining_path = study / "remaining-results.json"
    remaining_path.write_text(json.dumps(remaining_result), encoding="utf-8")

    canary_observed = _observed(plan, canary_result)
    remaining_observed = _observed(plan, remaining_result)
    combined = {}
    for key in set(canary_observed) | set(remaining_observed):
        total = canary_observed.get(key, 0) + remaining_observed.get(key, 0)
        if isinstance(total, int):
            combined[key] = total
    expectations = _write_expectations(tmp_path / "expected.json", combined,
                                       plan_path=plan_path, scopes=("canary", "remaining"))

    code = main([
        "--canary-plan", str(plan_path), "--canary-results", str(canary_path),
        "--remaining-plan", str(plan_path), "--remaining-results", str(remaining_path),
        "--expectations", str(expectations),
        "--output", str(tmp_path / "private" / "receipt.json"),
        "--allow-synthetic",
    ])

    assert code == 0
    receipt = json.loads((tmp_path / "private" / "receipt.json").read_text())
    assert receipt["scope_count"] == 2
    assert receipt["aggregate"]["populations.all_calls"] == combined["populations.all_calls"]


@pytest.mark.asyncio
async def test_overlapping_scope_artifacts_are_refused(tmp_path):
    plan_path, results_path, plan, result = await _artifacts(tmp_path)
    expectations = _write_expectations(tmp_path / "expected.json", _observed(plan, result),
                                        plan_path=plan_path)

    code = main([
        "--canary-plan", str(plan_path), "--canary-results", str(results_path),
        "--remaining-plan", str(plan_path), "--remaining-results", str(results_path),
        "--expectations", str(expectations),
        "--output", str(tmp_path / "private" / "receipt.json"),
        "--allow-synthetic",
    ])

    assert code == 2
    assert not (tmp_path / "private" / "receipt.json").exists()


@pytest.mark.asyncio
async def test_non_v3_plan_is_refused(tmp_path):
    corpus = json.loads(CORPUS.read_text(encoding="utf-8"))
    plan = make_plan(corpus)  # default protocol, not V3
    async def complete(_request):
        return Completion("Synthetic answer.", 3, 2, 5, "stop")
    result = await execute_plan(plan, complete, synthetic=True,
                                case_ids=[corpus["cases"][0]["id"]])
    archive = tmp_path / "v1"
    archive.mkdir()
    (archive / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    (archive / "results.json").write_text(json.dumps(result), encoding="utf-8")
    expectations = _write_expectations(tmp_path / "expected.json", {"populations.all_calls": 13})

    code = main([
        "--canary-plan", str(archive / "plan.json"),
        "--canary-results", str(archive / "results.json"),
        "--expectations", str(expectations),
        "--output", str(tmp_path / "private" / "receipt.json"),
        "--allow-synthetic",
    ])

    assert code == 2


def test_pinned_identities_are_accepted_by_the_loader(tmp_path):
    document = {
        "version": CONTRACT_VERSION,
        "basis": "pin format",
        "expected": {
            "canary": {
                "populations.all_calls": 13,
                "acceptance.failures_digest": "abcdef0123456789",
                "input.plan_sha256": "a" * 64,
            }
        },
    }
    path = tmp_path / "pinned.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    _, expected, _sha = load_expectations(path)
    assert expected["canary::acceptance.failures_digest"] == "abcdef0123456789"
    assert expected["canary::input.plan_sha256"] == "a" * 64

    for bad in ("ABCDEF0123456789", "abc", "abcdef012345678x", "a" * 64):
        document["expected"]["canary"]["acceptance.failures_digest"] = bad
        path.write_text(json.dumps(document), encoding="utf-8")
        with pytest.raises(Refused):
            load_expectations(path)


def test_aggregate_mismatches_are_labelled_aggregate():
    mismatches = compare({}, {"populations.all_calls": 3}, {"populations.all_calls": 104}, [])
    assert mismatches == [{
        "scope": "aggregate",
        "path": "populations.all_calls",
        "expected": 104,
        "observed": 3,
    }]
    # A scoped key keeps its scope name, not the aggregate label.
    assert compare({"canary": {"populations.all_calls": 1}}, {},
                   {"canary::populations.all_calls": 2}, [])[0]["scope"] == "canary"


def test_unpinned_failure_identities_are_a_mismatch_not_a_pass():
    scope = {"name": "canary", "has_acceptance": True}
    observed = {"canary": {"acceptance.failures_digest": "abcdef0123456789",
                           "acceptance.criterion_entries": 27,
                           "input.plan_sha256": "b" * 64}}

    # Nothing pinned: both the registered plan and the failure identities are outstanding.
    paths = {item["path"] for item in
             compare(observed, {"acceptance.criterion_entries": 27}, {}, [scope])}
    assert paths == {"input.plan_sha256", "acceptance.failures_digest"}

    plan_pin = {"canary::input.plan_sha256": "b" * 64}
    outstanding = compare(observed, {}, plan_pin, [scope])
    assert len(outstanding) == 1
    assert outstanding[0]["path"] == "acceptance.failures_digest"
    assert outstanding[0]["expected"] == "must be pinned"

    # Pinning both clears the gate; a drifted digest is reported with the real observed value.
    pinned = dict(plan_pin, **{"canary::acceptance.failures_digest": "abcdef0123456789"})
    assert compare(observed, {}, pinned, [scope]) == []
    drifted = dict(plan_pin, **{"canary::acceptance.failures_digest": "f" * 16})
    assert compare(observed, {}, drifted, [scope])[0]["observed"] == "abcdef0123456789"


@pytest.mark.asyncio
async def test_duplicate_expectation_key_refused(tmp_path):
    plan_path, results_path, plan, result = await _artifacts(tmp_path)
    duplicated = tmp_path / "dup.json"
    duplicated.write_text(
        '{"version": "' + CONTRACT_VERSION + '", "basis": "dup fixture", '
        '"expected": {"aggregate": {"populations.all_calls": 1, "populations.all_calls": 2}}}',
        encoding="utf-8",
    )
    assert main(_argv(tmp_path, plan_path, results_path, duplicated)) == 2
    assert not (tmp_path / "private" / "receipt.json").exists()


def test_forbidden_imports_are_detected_and_refused():
    current = set(sys.modules)
    assert forbidden_modules(current) == []
    # Only modules absent at the script's import-time baseline can be "added during a
    # run", so pick from candidates this test process has not already loaded.
    candidates = [
        "socket", "ssl", "http", "httpx", "requests", "aiohttp", "telegram",
        "sqlite3", "keyring", "agora.llm", "agora.runner", "agora.service",
        "agora.storage", "agora.routes",
    ]
    absent = [name for name in candidates if name not in sys.modules]
    assert absent, "no unimported forbidden module available to probe"
    injected = current | set(absent)
    assert forbidden_modules(injected) == sorted(absent)
    with pytest.raises(Refused):
        assert_offline(injected)


def test_forbidden_prefix_matching_is_not_substring_based():
    current = set(sys.modules)
    # A module that merely contains a forbidden name must not trip the guard.
    assert forbidden_modules(current | {"agora.llmnotes", "socketserver_offline"}) == []
