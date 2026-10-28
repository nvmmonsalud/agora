"""Offline behavior regressions for the Energy M&A fake runner."""

import asyncio
import copy
from datetime import datetime, timedelta, timezone
import json
import multiprocessing
import os
from pathlib import Path

import pytest

from agora.evaluation_energy_ma_execution import run_simulation
from agora.evaluation_energy_ma_plan import call_schedule
from tests.energy_ma_fixtures import plan


class Clock:
    def __init__(self, *, utc_jump=False):
        self.value = 1_000_000_000
        self.calls = 0
        self.utc_jump = utc_jump

    def monotonic_ns(self):
        self.value += 10
        return self.value

    def utc_now(self):
        self.calls += 1
        delta = timedelta(days=1 if self.utc_jump and self.calls % 2 else 0)
        return datetime(2026, 10, 28, tzinfo=timezone.utc) + delta


def completion(*, usage=None, **overrides):
    row = {"raw_payload": b'{"answer":"synthetic"}', "text": "synthetic answer",
           "auxiliary_text": [], "finish_reason": "stop",
           "usage": usage or {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}}
    row.update(overrides)
    return row


def callbacks(*, hook=None, usage=None):
    seen = []

    async def run(request):
        seen.append(copy.deepcopy(request))
        if hook:
            return await hook(len(seen), request)
        return completion(usage=usage)

    return {"single": run, "council": run}, seen


@pytest.mark.parametrize("stage", ["screen", "confirmation"])
@pytest.mark.asyncio
async def test_run_simulation_persists_exact_schedule_and_synthetic_result(tmp_path, stage):
    study = plan(stage)
    done, seen = callbacks()
    clock = Clock(utc_jump=True)
    result = await run_simulation(study, tmp_path / "run", completions=done,
                                  monotonic_ns=clock.monotonic_ns, utc_now=clock.utc_now)
    assert result["execution"]["status"] == "completed"
    assert result["execution"]["submitted_calls"] == 42
    assert len(seen) == 42
    rows = [json.loads(line) for line in (tmp_path / "run" / "calls.jsonl").read_text().splitlines()]
    assert len(rows) == 84
    assert [event["event"] for event in rows] == ["submission", "outcome"] * 42
    assert (tmp_path / "run" / "plan.json").stat().st_mode & 0o777 == 0o600
    assert (tmp_path / "run").stat().st_mode & 0o777 == 0o700
    assert set(result["execution"]["timing"]["timing"]["case_arm_intervals"]) == set(study["plan"]["case_ids"])


@pytest.mark.asyncio
async def test_raw_returned_bytes_survive_malformed_metadata(tmp_path):
    async def malformed(_index, _request):
        return completion(text=object())

    done, seen = callbacks(hook=malformed)
    with pytest.raises(ValueError):
        await run_simulation(plan(), tmp_path / "run", completions=done,
                             monotonic_ns=Clock().monotonic_ns, utc_now=Clock().utc_now)
    journal = [json.loads(line) for line in (tmp_path / "run" / "calls.jsonl").read_text().splitlines()]
    outcome = journal[-1]
    assert len(seen) == 1
    assert outcome["raw_returned"]["raw_payload_base64"] == "eyJhbnN3ZXIiOiJzeW50aGV0aWMifQ=="
    assert outcome["capture"] is None
    terminal = json.loads((tmp_path / "run" / "execution.json").read_text())["execution"]
    assert terminal["requested_output_tokens"] == 12288


@pytest.mark.parametrize("field", ["text", "auxiliary_text", "raw_payload"])
@pytest.mark.asyncio
async def test_capture_bounds_stop_after_raw_receipt_before_second_dispatch(tmp_path, field):
    seen = []
    async def oversized(request):
        seen.append(request)
        value = completion()
        if len(seen) == 1:
            if field == "text":
                value[field] = "a" * 32769
            elif field == "auxiliary_text":
                value[field] = ["a" * 32769]
            else:
                value[field] = b'{"a":"' + b"x" * 2_097_152 + b'"}'
        return value
    with pytest.raises(ValueError):
        await run_simulation(plan(), tmp_path / "run", completions={"single": oversized, "council": oversized},
                             monotonic_ns=Clock().monotonic_ns, utc_now=Clock().utc_now)
    journal = [json.loads(line) for line in (tmp_path / "run" / "calls.jsonl").read_text().splitlines()]
    assert len(seen) == 1 and len(journal) == 2
    assert journal[-1]["raw_returned"] is not None
    assert (tmp_path / "run" / "execution.json").exists()


@pytest.mark.asyncio
async def test_callback_returned_bytes_survive_end_clock_failure(tmp_path):
    done, seen = callbacks()
    ticks = iter([100, 110, 120, 110])

    def mono():
        return next(ticks)

    def utc():
        return datetime(2026, 10, 28, tzinfo=timezone.utc)

    with pytest.raises(ValueError):
        await run_simulation(plan(), tmp_path / "run", completions=done,
                             monotonic_ns=mono, utc_now=utc)
    events = [json.loads(line) for line in (tmp_path / "run" / "calls.jsonl").read_text().splitlines()]
    assert len(seen) == 1
    assert events[-1]["raw_returned"]["raw_payload_base64"] == "eyJhbnN3ZXIiOiJzeW50aGV0aWMifQ=="
    assert events[-1]["elapsed_ns"] is None


@pytest.mark.asyncio
async def test_intent_and_raw_outcome_are_fsynced_before_callback_or_next_dispatch(tmp_path, monkeypatch):
    import agora.evaluation_energy_ma_execution as module

    fsynced = []
    original = module._fsync
    def record(fd):
        original(fd)
        fsynced.append(os.fstat(fd).st_size)
    monkeypatch.setattr(module, "_fsync", record)
    done, seen = callbacks()
    await run_simulation(plan(), tmp_path / "run", completions=done,
                         monotonic_ns=Clock().monotonic_ns, utc_now=Clock().utc_now)
    assert len(seen) == 42
    assert fsynced
    raw = (tmp_path / "run" / "calls.jsonl").read_text().splitlines()
    assert len(raw) == 84


@pytest.mark.asyncio
async def test_each_callback_sees_fsynced_intent_and_prior_outcome(tmp_path):
    study = plan()
    journal_path = tmp_path / "run" / "calls.jsonl"
    count = 0
    async def check(request):
        nonlocal count
        events = journal_path.read_text().splitlines()
        count += 1
        assert len(events) == count * 2 - 1
        assert json.loads(events[-1])["event"] == "submission"
        if count > 1:
            assert json.loads(events[-2])["event"] == "outcome"
        return completion()
    done = {"single": check, "council": check}
    await run_simulation(study, journal_path.parent, completions=done,
                         monotonic_ns=Clock().monotonic_ns, utc_now=Clock().utc_now)
    assert count == 42


@pytest.mark.asyncio
async def test_partial_usage_is_preserved_and_stops_without_retry(tmp_path):
    async def partial(_request):
        return completion(usage={"prompt_tokens": 9, "completion_tokens": None, "total_tokens": None})
    done = {"single": partial, "council": partial}
    with pytest.raises(ValueError):
        await run_simulation(plan(), tmp_path / "run", completions=done,
                             monotonic_ns=Clock().monotonic_ns, utc_now=Clock().utc_now)
    events = [json.loads(line) for line in (tmp_path / "run" / "calls.jsonl").read_text().splitlines()]
    assert len(events) == 2
    assert events[-1]["raw_returned"]["usage"] == {
        "prompt_tokens": 9, "completion_tokens": None, "total_tokens": None}
    assert events[-1]["error_kind"] == "invalid_usage"


@pytest.mark.asyncio
async def test_malformed_raw_json_is_journaled_before_parse_and_stops_next_dispatch(tmp_path):
    count = 0
    async def malformed(_request):
        nonlocal count
        count += 1
        return completion(raw_payload=b"not-json")
    done = {"single": malformed, "council": malformed}
    with pytest.raises(ValueError):
        await run_simulation(plan(), tmp_path / "run", completions=done,
                             monotonic_ns=Clock().monotonic_ns, utc_now=Clock().utc_now)
    events = [json.loads(line) for line in (tmp_path / "run" / "calls.jsonl").read_text().splitlines()]
    assert count == 1 and len(events) == 2
    assert events[-1]["capture"]["response"]["raw_payload_base64"] == "bm90LWpzb24="
    assert events[-1]["error_kind"] is None


@pytest.mark.asyncio
async def test_timeout_and_disk_fsync_failure_never_retry_or_dispatch(tmp_path, monkeypatch):
    async def timeout(_request):
        raise asyncio.TimeoutError
    done = {"single": timeout, "council": timeout}
    with pytest.raises(ValueError):
        await run_simulation(plan(), tmp_path / "timeout", completions=done,
                             monotonic_ns=Clock().monotonic_ns, utc_now=Clock().utc_now)
    timeout_events = [json.loads(line) for line in (tmp_path / "timeout" / "calls.jsonl").read_text().splitlines()]
    assert len(timeout_events) == 2 and timeout_events[-1]["error_kind"] == "timeout"

    import agora.evaluation_energy_ma_execution as module
    invoked = []
    async def should_not_run(_request):
        invoked.append(True)
        return completion()
    monkeypatch.setattr(module, "_fsync", lambda _fd: (_ for _ in ()).throw(OSError("disk")))
    with pytest.raises(OSError):
        await run_simulation(plan(), tmp_path / "disk-error",
                             completions={"single": should_not_run, "council": should_not_run},
                             monotonic_ns=Clock().monotonic_ns, utc_now=Clock().utc_now)
    assert invoked == []


@pytest.mark.asyncio
async def test_recorded_token_stop_precedes_later_dispatch_and_zero_usage_is_not_retried(tmp_path):
    async def reached(index, _request):
        usage = ({"prompt_tokens": 500_000, "completion_tokens": 0, "total_tokens": 500_000}
                 if index == 1 else {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0})
        return completion(usage=usage)
    done, seen = callbacks(hook=reached)
    with pytest.raises(ValueError):
        await run_simulation(plan(), tmp_path / "run", completions=done,
                             monotonic_ns=Clock().monotonic_ns, utc_now=Clock().utc_now)
    assert len(seen) == 1
    terminal = json.loads((tmp_path / "run" / "execution.json").read_text())["execution"]
    assert terminal["status"] == "stopped" and terminal["stop_reason"] == "recorded_token_stop"
    assert terminal["requested_output_tokens"] == 12288


@pytest.mark.asyncio
async def test_callback_error_stops_without_retry_and_cancellation_is_persisted(tmp_path):
    async def fail_first(index, _request):
        if index == 1:
            raise RuntimeError("private callback error")
        return completion()
    done, seen = callbacks(hook=fail_first)
    with pytest.raises(ValueError):
        await run_simulation(plan(), tmp_path / "failed", completions=done,
                             monotonic_ns=Clock().monotonic_ns, utc_now=Clock().utc_now)
    assert len(seen) == 1

    entered = asyncio.Event()
    async def cancel(_request):
        entered.set()
        await asyncio.Future()
    done = {"single": cancel, "council": cancel}
    task = asyncio.create_task(run_simulation(plan(), tmp_path / "cancelled", completions=done,
                                              monotonic_ns=Clock().monotonic_ns,
                                              utc_now=Clock().utc_now))
    await entered.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    events = [json.loads(line) for line in (tmp_path / "cancelled" / "calls.jsonl").read_text().splitlines()]
    assert events[-1]["error_kind"] == "cancelled"


@pytest.mark.asyncio
async def test_cancellation_propagates_even_when_end_clock_fails(tmp_path):
    entered = asyncio.Event()
    async def blocked(_request):
        entered.set()
        await asyncio.Future()
    ticks = iter([100, 110, 120, 110])
    task = asyncio.create_task(run_simulation(plan(), tmp_path / "run",
        completions={"single": blocked, "council": blocked}, monotonic_ns=lambda: next(ticks),
        utc_now=lambda: datetime(2026, 10, 28, tzinfo=timezone.utc)))
    await entered.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    events = [json.loads(line) for line in (tmp_path / "run" / "calls.jsonl").read_text().splitlines()]
    terminal = json.loads((tmp_path / "run" / "execution.json").read_text())["execution"]
    assert events[-1]["error_kind"] == "timing_error"
    assert terminal["stop_reason"] == "cancelled"


@pytest.mark.asyncio
async def test_existing_symlink_and_nonregular_run_paths_refuse_before_callback(tmp_path):
    done, seen = callbacks()
    existing = tmp_path / "existing"
    existing.mkdir()
    for path in (existing, tmp_path / "link", tmp_path / "file"):
        if path.name == "link":
            path.symlink_to(existing, target_is_directory=True)
        elif path.name == "file":
            path.write_text("not a directory")
        with pytest.raises(ValueError):
            await run_simulation(plan(), path, completions=done,
                                 monotonic_ns=Clock().monotonic_ns, utc_now=Clock().utc_now)
    assert seen == []


@pytest.mark.parametrize("field", ["text", "finish_reason", "auxiliary_text"])
@pytest.mark.asyncio
async def test_surrogate_metadata_does_not_erase_raw_bytes_or_partial_usage(tmp_path, field):
    invoked = 0
    async def surrogate(_request):
        nonlocal invoked
        invoked += 1
        value = completion()
        value[field] = "bad\ud800" if field != "auxiliary_text" else ["ok", "bad\ud800"]
        return value
    with pytest.raises(ValueError):
        await run_simulation(plan(), tmp_path / "run", completions={"single": surrogate, "council": surrogate},
                             monotonic_ns=Clock().monotonic_ns, utc_now=Clock().utc_now)
    outcomes = [json.loads(line) for line in (tmp_path / "run" / "calls.jsonl").read_text().splitlines()]
    assert invoked == 1
    assert outcomes[-1]["raw_returned"]["raw_payload_base64"] == "eyJhbnN3ZXIiOiJzeW50aGV0aWMifQ=="
    assert outcomes[-1]["raw_returned"]["usage"]["total_tokens"] == 15
    assert (tmp_path / "run" / "execution.json").exists()


@pytest.mark.asyncio
async def test_between_call_clock_failure_writes_stopped_execution(tmp_path):
    ticks = iter([100, 110, 120, 130, 120])
    done, seen = callbacks()
    with pytest.raises(ValueError):
        await run_simulation(plan(), tmp_path / "run", completions=done, monotonic_ns=lambda: next(ticks),
                             utc_now=lambda: datetime(2026, 10, 28, tzinfo=timezone.utc))
    assert len(seen) == 1
    terminal = json.loads((tmp_path / "run" / "execution.json").read_text())["execution"]
    assert terminal["status"] == "stopped" and terminal["stop_reason"] == "timing_error"


@pytest.mark.asyncio
async def test_timeout_counts_requested_output_at_durable_intent_boundary(tmp_path):
    async def timeout(_request):
        raise asyncio.TimeoutError
    with pytest.raises(ValueError):
        await run_simulation(plan(), tmp_path / "run", completions={"single": timeout, "council": timeout},
                             monotonic_ns=Clock().monotonic_ns, utc_now=Clock().utc_now)
    terminal = json.loads((tmp_path / "run" / "execution.json").read_text())["execution"]
    assert terminal["submitted_calls"] == 1
    assert terminal["requested_output_tokens"] == 12288


@pytest.mark.asyncio
async def test_later_call_failure_counts_every_durable_intent_cap(tmp_path):
    calls = 0
    async def fail_second(_request):
        nonlocal calls
        calls += 1
        if calls == 2:
            return completion(text=object())
        return completion()
    with pytest.raises(ValueError):
        await run_simulation(plan(), tmp_path / "run",
                             completions={"single": fail_second, "council": fail_second},
                             monotonic_ns=Clock().monotonic_ns, utc_now=Clock().utc_now)
    terminal = json.loads((tmp_path / "run" / "execution.json").read_text())["execution"]
    assert terminal["submitted_calls"] == 2
    assert terminal["requested_output_tokens"] == 14336


@pytest.mark.asyncio
async def test_terminal_artifacts_are_private_and_never_overwritten(tmp_path):
    from agora.evaluation_energy_ma_execution import _write
    done, _seen = callbacks()
    await run_simulation(plan(), tmp_path / "run", completions=done,
                         monotonic_ns=Clock().monotonic_ns, utc_now=Clock().utc_now)
    for name in ("plan.json", "calls.jsonl", "execution.json"):
        assert (tmp_path / "run" / name).stat().st_mode & 0o777 == 0o600
    directory_fd = os.open(tmp_path / "run", os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        with pytest.raises(OSError):
            _write(directory_fd, "execution.json", {"replacement": True})
    finally:
        os.close(directory_fd)


def _fifo_writer(directory):
    from agora.evaluation_energy_ma_execution import _write
    fd = os.open(directory, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        _write(fd, "calls.jsonl", {"unsafe": True}, append=True)
    finally:
        os.close(fd)


@pytest.mark.asyncio
async def test_replaced_symlink_and_fifo_files_refuse_without_blocking(tmp_path):
    done, _seen = callbacks()
    run_dir = tmp_path / "run"
    await run_simulation(plan(), run_dir, completions=done,
                         monotonic_ns=Clock().monotonic_ns, utc_now=Clock().utc_now)
    execution = run_dir / "execution.json"
    backup = run_dir / "execution.saved"
    execution.rename(backup)
    execution.symlink_to(backup.name)
    fd = os.open(run_dir, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        from agora.evaluation_energy_ma_execution import _write
        with pytest.raises(OSError):
            _write(fd, "execution.json", {"replace": True})
    finally:
        os.close(fd)
    execution.unlink()
    (run_dir / "calls.jsonl").unlink()
    os.mkfifo(run_dir / "calls.jsonl")
    context = multiprocessing.get_context("fork")
    process = context.Process(target=_fifo_writer, args=(str(run_dir),))
    process.start()
    process.join(1.0)
    blocked = process.is_alive()
    if blocked:
        process.terminate()
        process.join()
    assert not blocked and not process.is_alive()
    assert process.exitcode != 0


@pytest.mark.asyncio
async def test_creation_fsync_failure_closes_current_file_descriptor(tmp_path, monkeypatch):
    import stat
    import agora.evaluation_energy_ma_execution as module
    opened = []
    original = module._fsync
    def fail_regular(fd):
        if stat.S_ISREG(os.fstat(fd).st_mode):
            opened.append(fd)
            raise OSError("synthetic fsync fault")
        return original(fd)
    monkeypatch.setattr(module, "_fsync", fail_regular)
    done, seen = callbacks()
    with pytest.raises(OSError):
        await run_simulation(plan(), tmp_path / "run", completions=done,
                             monotonic_ns=Clock().monotonic_ns, utc_now=Clock().utc_now)
    assert seen == [] and opened
    with pytest.raises(OSError):
        os.fstat(opened[-1])
