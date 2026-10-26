"""Actual fake-runner journal integration; never provider or quality evidence."""

import asyncio
import base64
import copy
import json
import os
import stat

import httpx
import pytest

from agora.evaluation_answer_focus_budget import read_answer_focus_budget
from agora.evaluation_free_budget import read_free_budget
from agora.evaluation_structured_execution import run_structured_study
from agora.evaluation_structured_execution_evidence import validate_structured_execution
from agora.evaluation_structured_profile import strict_loads
from agora.evaluation_structured_review import paired_study_report
from agora.provenance import content_hash
from tests.structured_execution_fixtures import (
    JumpingUTC, StepClock, VARIANTS, completed_execution, fake_completions,
    read_run, synthetic_plans,
)
from tests.structured_study_fixtures import fixture_inputs, synthetic_review_fixture


@pytest.mark.parametrize("stage", ["screen", "confirmation"])
async def test_fake_runner_inspector_and_supplied_review_keep_all_live_gates_closed(tmp_path, monkeypatch, stage):
    def no_client(*args, **kwargs):
        pytest.fail("synthetic runner constructed provider client")
    monkeypatch.setattr(httpx, "AsyncClient", no_client)
    directory = tmp_path / "run"
    plans, execution, journal = await completed_execution(directory, stage)
    assert strict_loads((directory / "plans.json").read_text()) == plans
    assert stat.S_IMODE(directory.stat().st_mode) == 0o700
    assert all(stat.S_IMODE((directory / name).stat().st_mode) == 0o600
               for name in ("plans.json", "calls.jsonl", "execution.json"))
    checked = validate_structured_execution(plans, execution, journal, allow_synthetic=True)
    assert checked["submitted_calls"] == 156 and checked["requested_output_tokens"] == 442368
    assert checked["can_advance"] is checked["live_enabled"] is checked["quality_evaluated"] is False
    assert checked["m4"] == "hold" and len(journal) == 312
    with pytest.raises(ValueError):
        validate_structured_execution(plans, execution, journal)
    artifacts = []
    for variant in VARIANTS:
        result = execution["execution"]["results"][variant]
        artifacts.extend((plans[variant], result, synthetic_review_fixture(plans[variant], result)))
    comparison = paired_study_report(*artifacts, allow_synthetic=True)["comparison"]
    assert comparison["status"] == "synthetic_passed" and comparison["can_advance"] is False
    for operation in (
        lambda: read_answer_focus_budget(fixture_inputs()[2], execution),
        lambda: read_free_budget(fixture_inputs()[2]["study"]["plans"]["answer-focus"], execution),
    ):
        with pytest.raises(ValueError):
            operation()


async def test_each_variant_gets_its_own_retrospective_token_allowance(tmp_path):
    plans = synthetic_plans()
    callbacks = fake_completions(plans)
    wrapped = {}
    for variant in VARIANTS:
        async def fake(request, selected=variant):
            returned = await callbacks[selected](request)
            returned["usage"] = {"prompt_tokens": 4000, "completion_tokens": 1, "total_tokens": 4001}
            return returned
        wrapped[variant] = fake
    directory = tmp_path / "per-variant"
    execution = await run_structured_study(plans, directory, completions=wrapped, monotonic_ns=StepClock())
    saved, journal = read_run(directory)
    assert saved == execution and execution["execution"]["status"] == "completed"
    results = execution["execution"]["results"]
    assert all(results[v]["report"]["recorded_tokens"] == 312078 for v in VARIANTS)
    assert sum(results[v]["report"]["recorded_tokens"] for v in VARIANTS) > 500000
    validate_structured_execution(plans, execution, journal, allow_synthetic=True)


async def test_raw_outcome_is_on_disk_before_body_or_text_parsing(tmp_path, monkeypatch):
    import agora.evaluation_structured_execution as runner
    plans = synthetic_plans()
    directory = tmp_path / "before-parse"
    original = runner._raw_payload
    original_fsync = runner._fsync
    durable_events = set()
    observed = []

    def track_fsync(fd):
        original_fsync(fd)
        path = directory / "calls.jsonl"
        if path.exists() and os.fstat(fd).st_ino == path.stat().st_ino:
            lines = path.read_text().splitlines()
            if lines:
                durable_events.add(content_hash(strict_loads(lines[-1])))

    monkeypatch.setattr(runner, "_fsync", track_fsync)

    def assert_durable(capture, *args, **kwargs):
        events = [strict_loads(line) for line in (directory / "calls.jsonl").read_text().splitlines()]
        assert events[-1]["event"] == "outcome"
        assert events[-1]["response"] == capture
        assert content_hash(events[-1]) in durable_events
        observed.append(events[-1]["variant"])
        return original(capture, *args, **kwargs)

    monkeypatch.setattr(runner, "_raw_payload", assert_durable)
    execution = await run_structured_study(plans, directory, completions=fake_completions(plans), monotonic_ns=StepClock())
    assert execution["execution"]["status"] == "completed"
    assert all(observed.count(variant) >= 78 for variant in VARIANTS)


@pytest.mark.parametrize("failure", ["body", "text", "usage", "clock"])
async def test_second_variant_failure_keeps_completed_first_and_exact_failed_capture(tmp_path, failure):
    plans = synthetic_plans()
    seen = {variant: [] for variant in VARIANTS}
    callbacks = fake_completions(plans, seen)
    clock = StepClock()
    failed = {}

    async def bad(request):
        returned = await callbacks["structured-answer"](request)
        if failure == "body":
            returned["raw_payload"] = b'\xffpartial body bytes'
        elif failure == "text":
            returned["text"] = '{"answer":"partial'
            returned["finish_reason"] = "length"
        elif failure == "usage":
            returned["usage"]["completion_tokens"] = None
            returned["usage"]["total_tokens"] = None
        else:
            clock.frozen = True
        failed.update(copy.deepcopy(returned))
        return returned

    directory = tmp_path / failure
    execution = await run_structured_study(
        plans, directory, completions={"text-control": callbacks["text-control"], "structured-answer": bad},
        monotonic_ns=clock,
    )
    saved, journal = read_run(directory)
    assert saved == execution
    body = execution["execution"]
    assert body["status"] == "stopped" and body["results"]["text-control"] is not None
    assert body["results"]["structured-answer"] is None and body["timing"] is None
    assert body["submitted_calls"] == 79 and len(journal) == 158
    assert len(seen["structured-answer"]) == 1
    captured = journal[-1]["response"]["response"]
    assert base64.b64decode(captured["raw_payload_base64"]) == failed["raw_payload"]
    assert captured["text"] == failed["text"]
    assert captured["response_sha256"] == content_hash(failed["text"])
    if failure == "usage":
        assert journal[-1]["usage"] == failed["usage"]
    with pytest.raises(ValueError):
        validate_structured_execution(plans, execution, journal, allow_synthetic=True)


async def test_external_cancellation_retains_prior_raw_capture_and_rethrows(tmp_path):
    plans = synthetic_plans()
    callbacks = fake_completions(plans)
    began_second = asyncio.Event()
    never = asyncio.Event()
    count = 0

    async def fake(request):
        nonlocal count
        count += 1
        if count == 2:
            began_second.set()
            await never.wait()
        return await callbacks["text-control"](request)

    directory = tmp_path / "cancel"
    task = asyncio.create_task(run_structured_study(
        plans, directory, completions={"text-control": fake, "structured-answer": callbacks["structured-answer"]},
        monotonic_ns=StepClock(),
    ))
    await asyncio.wait_for(began_second.wait(), timeout=10)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    execution, journal = read_run(directory)
    assert execution["execution"]["status"] == "stopped"
    assert execution["execution"]["stop_reason"] == "cancelled"
    assert len(journal) == 4 and journal[1]["response"] is not None
    assert journal[-1]["error_kind"] == "cancelled" and journal[-1]["response"] is None
    assert all(execution["execution"]["results"][v] is None for v in VARIANTS)


async def test_caller_and_callback_mutation_cannot_redirect_second_variant_or_durable_requests(tmp_path):
    plans = synthetic_plans()
    pristine = copy.deepcopy(plans)
    original = fake_completions(plans)
    callbacks = dict(original)
    changed = False

    async def forbidden(_):
        pytest.fail("callback map mutation redirected second variant")

    async def first(request):
        nonlocal changed
        returned = await original["text-control"](request)
        if not changed:
            plans["structured-answer"]["plan"]["ready"] = True
            callbacks["structured-answer"] = forbidden
            changed = True
        request["messages"].clear()
        return returned

    callbacks["text-control"] = first
    directory = tmp_path / "mutation"
    execution = await run_structured_study(plans, directory, completions=callbacks, monotonic_ns=StepClock())
    _, journal = read_run(directory)
    assert execution["execution"]["status"] == "completed"
    assert strict_loads((directory / "plans.json").read_text()) == pristine
    validate_structured_execution(pristine, execution, journal, allow_synthetic=True)


async def test_final_artifact_never_overwrites_existing_file(tmp_path):
    plans = synthetic_plans()
    original = fake_completions(plans)
    directory = tmp_path / "exclusive"
    foreign = '{"caller_file":"must survive"}\n'
    placed = False

    async def control(request):
        nonlocal placed
        returned = await original["text-control"](request)
        if not placed:
            (directory / "execution.json").write_text(foreign)
            placed = True
        return returned

    with pytest.raises((ValueError, RuntimeError)):
        await run_structured_study(
            plans, directory, completions={"text-control": control, "structured-answer": original["structured-answer"]},
            monotonic_ns=StepClock(),
        )
    assert (directory / "execution.json").read_text() == foreign
    assert len((directory / "calls.jsonl").read_text().splitlines()) == 312


async def test_outcome_fsync_failure_stops_without_false_completion(tmp_path, monkeypatch):
    import agora.evaluation_structured_execution as runner
    plans = synthetic_plans()
    seen = {variant: [] for variant in VARIANTS}
    directory = tmp_path / "fsync-failure"
    original = runner._fsync

    def fail_outcome_fsync(fd):
        path = directory / "calls.jsonl"
        if path.exists() and os.fstat(fd).st_ino == path.stat().st_ino:
            lines = path.read_text().splitlines()
            if lines and strict_loads(lines[-1])["event"] == "outcome":
                raise OSError("private disk details")
        return original(fd)

    monkeypatch.setattr(runner, "_fsync", fail_outcome_fsync)
    with pytest.raises(RuntimeError, match="^structured simulation persistence failed$"):
        await run_structured_study(plans, directory, completions=fake_completions(plans, seen),
                                   monotonic_ns=StepClock())
    assert len(seen["text-control"]) == 1 and seen["structured-answer"] == []
    assert not (directory / "execution.json").exists()
    assert "private disk details" not in (directory / "calls.jsonl").read_text()


async def test_callback_timeout_stops_without_retry(tmp_path, monkeypatch):
    import agora.evaluation_structured_execution as runner
    # A stricter test-only timeout exercises cancellation without waiting120s.
    monkeypatch.setattr(runner, "_MAX_CALL_NS", 1_000_000)
    plans = synthetic_plans()
    attempts = []

    async def never(_):
        attempts.append(True)
        await asyncio.Event().wait()

    directory = tmp_path / "timeout"
    execution = await run_structured_study(plans, directory, completions={v: never for v in VARIANTS},
                                         monotonic_ns=StepClock())
    _, journal = read_run(directory)
    assert execution["execution"]["status"] == "stopped"
    assert execution["execution"]["stop_reason"] == "timeout"
    assert len(attempts) == 1 and len(journal) == 2
    assert journal[-1]["error_kind"] == "timeout"


async def test_regressing_clock_retains_returned_raw_capture_and_stops(tmp_path):
    plans = synthetic_plans()
    base = fake_completions(plans)
    clock = StepClock()

    async def regress(request):
        returned = await base["text-control"](request)
        clock.value = 0
        return returned

    directory = tmp_path / "regress"
    execution = await run_structured_study(
        plans, directory, completions={"text-control": regress, "structured-answer": base["structured-answer"]},
        monotonic_ns=clock,
    )
    _, journal = read_run(directory)
    assert execution["execution"]["stop_reason"] == "timing_error"
    assert len(journal) == 2 and journal[-1]["response"] is not None
    assert journal[-1]["at"] is journal[-1]["elapsed_ns"] is None


async def test_resealed_impossible_absolute_clock_and_non_json_map_keys_refuse(tmp_path):
    plans, execution, journal = await completed_execution(tmp_path / "complete")
    forged = copy.deepcopy(execution)
    timing = forged["execution"]["timing"]
    timing["timing"]["anchor"]["monotonic_ns"] = (1 << 63) - 1
    timing["sha256"] = content_hash(timing["timing"])
    forged["sha256"] = content_hash(forged["execution"])
    with pytest.raises(ValueError):
        validate_structured_execution(plans, forged, journal, allow_synthetic=True)

    class StringAlias(str):
        pass

    aliased = {StringAlias(key): value for key, value in plans.items()}
    with pytest.raises(ValueError):
        validate_structured_execution(aliased, execution, journal, allow_synthetic=True)


async def test_pathlike_exception_is_sanitized_before_any_callback(tmp_path):
    plans = synthetic_plans()
    calls = []

    class BadPath:
        def __fspath__(self):
            raise RuntimeError("private path details")

    async def forbidden(_):
        calls.append(True)

    with pytest.raises(ValueError, match="^structured study simulation refused$"):
        await run_structured_study(plans, BadPath(), completions={v: forbidden for v in VARIANTS})
    assert calls == [] and list(tmp_path.iterdir()) == []
