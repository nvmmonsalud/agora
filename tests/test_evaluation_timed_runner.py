"""Offline tests for the synthetic, journaled timed executor."""

import asyncio
import json
import os
from pathlib import Path
import stat

import pytest

from agora.evaluation import Completion
from agora.evaluation_answer_focus import make_answer_focus_study
from agora.evaluation_timed_runner import run_timed_simulation
from agora.provenance import content_hash


ROOT = Path(__file__).resolve().parents[1]
POLICIES = ("control", "answer-focus")


def _study():
    return make_answer_focus_study(json.loads(
        (ROOT / "evaluation" / "answer_focus_cases_v5.json").read_text(encoding="utf-8")
    ))


class _Clock:
    # One second per sample. The runner compares the executor's elapsed time, which is real,
    # against the interval this clock reports, and refuses a result that took longer than its
    # interval. At a millisecond per sample a policy's interval was about 158 ms, so a run with
    # slow disk syncs exceeded it and the test saw "stopped" with a timing error.
    def __init__(self, *, step=1_000_000_000):
        self.value = 10_000_000_000
        self.step = step
        self.utc = 0

    def monotonic_ns(self):
        self.value += self.step
        return self.value

    def utc_now(self):
        self.utc += 1
        from datetime import datetime, timedelta, timezone
        # Diagnostic UTC samples jump in both directions independently.
        offsets = (10, -10, 20, -20)
        return datetime(2026, 10, 26, tzinfo=timezone.utc) + timedelta(
            seconds=offsets[(self.utc - 1) % len(offsets)]
        )


def _callback(*, text="synthetic response", calls=None, after=None):
    async def complete(request):
        if calls is not None:
            calls.append(request)
        if after is not None:
            after()
        return Completion(text=text, prompt_tokens=1, completion_tokens=1,
                          total_tokens=2, finish_reason="stop")
    return complete


def _run(path, *, completions=None, study=None, clock=None, **kwargs):
    if completions is None:
        completions = {policy: _callback() for policy in POLICIES}
    clock = clock or _Clock()
    return asyncio.run(run_timed_simulation(
        _study() if study is None else study, str(path), completions=completions,
        monotonic_ns=clock.monotonic_ns, utc_now=clock.utc_now, **kwargs,
    ))


def _read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_full_registered_pair_is_synthetic_timed_and_private(tmp_path):
    target = tmp_path / "run"
    observed = {policy: [] for policy in POLICIES}
    result = _run(target, completions={
        policy: _callback(calls=observed[policy]) for policy in POLICIES
    })
    payload = result["execution"]
    assert payload["version"] == "agora-timed-evaluation-execution-1"
    assert payload["status"] == "completed"
    assert payload["synthetic"] is payload["simulation_only"] is True
    assert payload["policy_order"] == list(POLICIES)
    assert payload["submitted_calls"] == 156
    assert payload["requested_output_tokens"] == 442_368
    assert [len(observed[p]) for p in POLICIES] == [78, 78]
    assert payload["timing"]["timing"]["policy_order"] == list(POLICIES)
    events = [json.loads(line) for line in (target / "calls.jsonl").read_text().splitlines()]
    assert len(events) == 312
    assert [events[i]["event"] for i in range(2)] == ["submission", "outcome"]
    assert all(events[i]["text"] == "synthetic response" for i in range(1, len(events), 2))
    assert payload["journal_sha256"] == content_hash(events)
    assert result["sha256"] == content_hash(payload)
    for filename in ("study.json", "calls.jsonl", "execution.json"):
        assert stat.S_IMODE((target / filename).stat().st_mode) == 0o600
    assert stat.S_IMODE(target.stat().st_mode) == 0o700


def test_invalid_scope_refuses_before_dispatch(tmp_path):
    calls = []
    target = tmp_path / "run"
    with pytest.raises(ValueError):
        _run(target, stage="invalid", completions={p: _callback(calls=calls) for p in POLICIES})
    assert calls == []
    assert not target.exists()


def test_duplicate_and_noncanonical_paths_refuse_without_dispatch(tmp_path):
    calls = []
    target = tmp_path / "run"
    target.mkdir()
    with pytest.raises(ValueError):
        _run(target, completions={p: _callback(calls=calls) for p in POLICIES})
    with pytest.raises(ValueError):
        _run(tmp_path / "missing" / ".." / "other", completions={p: _callback(calls=calls) for p in POLICIES})
    assert calls == []


@pytest.mark.parametrize("callbacks", [
    [("control", _callback()), ("answer-focus", _callback())],
    {"control": _callback(), 1: _callback()},
])
def test_non_dict_or_non_string_callback_mapping_refuses_before_directory(tmp_path, callbacks):
    target = tmp_path / "run"
    with pytest.raises(ValueError):
        asyncio.run(run_timed_simulation(
            _study(), str(target), completions=callbacks,
            monotonic_ns=_Clock().monotonic_ns, utc_now=_Clock().utc_now,
        ))
    assert not target.exists()


@pytest.mark.parametrize("clock_value", [False, 0, "not callable"])
def test_invalid_clock_callbacks_refuse_before_directory(tmp_path, clock_value):
    target = tmp_path / "run"
    calls = []
    with pytest.raises(ValueError):
        asyncio.run(run_timed_simulation(
            _study(), str(target),
            completions={policy: _callback(calls=calls) for policy in POLICIES},
            monotonic_ns=clock_value, utc_now=_Clock().utc_now,
        ))
    assert not target.exists()
    assert calls == []


def test_callback_and_study_mutation_during_await_do_not_redirect_second_policy(tmp_path):
    study = _study()
    completions = {}
    seen = []
    redirected = []
    second_count = []

    async def first(request):
        seen.append("control")
        completions["answer-focus"] = _callback(calls=redirected)
        study["sha256"] = "0" * 64
        await asyncio.sleep(0)
        return Completion("first output", 1, 1, 2, "stop")

    async def second(request):
        seen.append("answer-focus")
        second_count.append(request)
        return Completion("second output", 1, 1, 2, "stop")

    completions.update({"control": first, "answer-focus": second})
    result = asyncio.run(run_timed_simulation(
        study, str(tmp_path / "run"), completions=completions,
        monotonic_ns=_Clock().monotonic_ns, utc_now=_Clock().utc_now,
    ))
    assert result["execution"]["status"] == "completed"
    assert seen.count("control") == 78
    assert seen.count("answer-focus") == 78
    assert len(second_count) == 78
    assert redirected == []


def test_unknown_usage_stops_without_running_second_policy(tmp_path):
    calls = []

    async def unknown(request):
        calls.append("control")
        return Completion("raw output preserved", None, None, None, "stop")

    result = _run(tmp_path / "run", completions={
        "control": unknown, "answer-focus": _callback(calls=calls),
    })
    payload = result["execution"]
    events = [json.loads(line) for line in (tmp_path / "run" / "calls.jsonl").read_text().splitlines()]
    assert payload["status"] == "stopped"
    assert payload["stop_reason"] == "unknown_usage"
    assert payload["results"]["answer-focus"] is None
    assert calls == ["control"]
    assert events[1]["text"] == "raw output preserved"
    assert events[1]["response_sha256"] == content_hash("raw output preserved")
    assert payload["timing"] is None


def test_length_finish_stops_and_preserves_unaccepted_answer(tmp_path):
    calls = []

    async def truncated(request):
        calls.append(request)
        return Completion("visible truncated answer", 1, 1, 2, "length")

    result = _run(tmp_path / "run", completions={
        "control": truncated, "answer-focus": _callback(calls=calls),
    })
    payload = result["execution"]
    events = [json.loads(line) for line in (tmp_path / "run" / "calls.jsonl").read_text().splitlines()]
    assert payload["status"] == "stopped"
    assert payload["stop_reason"] == "length_truncated_answer"
    assert len(calls) == 1
    assert events[1]["text"] == "visible truncated answer"


def test_callback_failure_is_recorded_and_never_retried(tmp_path):
    attempts = []

    async def fail(request):
        attempts.append(request)
        raise RuntimeError("private error text must not be serialized")

    result = _run(tmp_path / "run", completions={
        "control": fail, "answer-focus": _callback(),
    })
    event = json.loads((tmp_path / "run" / "calls.jsonl").read_text().splitlines()[1])
    assert result["execution"]["status"] == "stopped"
    assert event["error_kind"] == "adapter_error"
    assert "private error" not in json.dumps(event)
    assert len(attempts) == 1


def test_clock_regression_stops_dispatch_and_preserves_returned_text(tmp_path):
    samples = iter([1_000, 1_001, 1_002, 1_003, 1_002])
    calls = []

    def monotonic_ns():
        return next(samples)

    result = asyncio.run(run_timed_simulation(
        _study(), str(tmp_path / "run"),
        completions={"control": _callback(calls=calls, text="raw before clock error"),
                     "answer-focus": _callback(calls=calls)},
        monotonic_ns=monotonic_ns, utc_now=_Clock().utc_now,
    ))
    payload = result["execution"]
    events = [json.loads(line) for line in (tmp_path / "run" / "calls.jsonl").read_text().splitlines()]
    assert payload["status"] == "stopped"
    assert payload["stop_reason"] == "timing_error"
    assert len(calls) == 1
    assert events[-1]["text"] == "raw before clock error"
    assert events[-1]["error_kind"] == "timing_error"
    assert events[-1]["at"] is None


@pytest.mark.parametrize("step", [0, 1])
def test_invalid_or_undersized_first_policy_timing_stops_before_second_policy(tmp_path, step):
    class TinyClock:
        value = 1_000_000

        def monotonic_ns(self):
            self.value += step
            return self.value

        @staticmethod
        def utc_now():
            return _Clock().utc_now()

    calls = {policy: [] for policy in POLICIES}
    clock = TinyClock()
    result = asyncio.run(run_timed_simulation(
        _study(), str(tmp_path / f"run-{step}"),
        completions={policy: _callback(calls=calls[policy]) for policy in POLICIES},
        monotonic_ns=clock.monotonic_ns, utc_now=clock.utc_now,
    ))
    payload = result["execution"]
    assert payload["status"] == "stopped"
    assert payload["stop_reason"] == "timing_error"
    assert len(calls["control"]) == 78
    assert calls["answer-focus"] == []
    assert payload["results"]["answer-focus"] is None
    assert payload["timing"] is None


def test_cancellation_keeps_previous_raw_outcome_and_writes_stopped_artifact(tmp_path):
    calls = 0

    async def cancel_second(request):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise asyncio.CancelledError()
        return Completion("durable earlier raw text", 1, 1, 2, "stop")

    async def run():
        return await run_timed_simulation(
            _study(), str(tmp_path / "run"),
            completions={p: cancel_second for p in POLICIES},
            monotonic_ns=_Clock().monotonic_ns, utc_now=_Clock().utc_now,
        )

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(run())
    directory = tmp_path / "run"
    payload = _read_json(directory / "execution.json")["execution"]
    events = [json.loads(line) for line in (directory / "calls.jsonl").read_text().splitlines()]
    assert payload["status"] == "stopped"
    assert payload["stop_reason"] == "cancelled"
    assert events[1]["text"] == "durable earlier raw text"
    assert events[-1]["error_kind"] == "cancelled"
    assert payload["timing"] is None
