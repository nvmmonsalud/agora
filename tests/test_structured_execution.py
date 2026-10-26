"""Offline regressions for durable, synthetic structured-study execution."""

import asyncio
import base64
import json
import stat

import pytest

from agora.evaluation_structured_execution import run_structured_study
from agora.provenance import content_hash
from tests.structured_execution_fixtures import (
    JumpingUTC, StepClock, VARIANTS, fake_completions, read_run, synthetic_plans,
)


def _run(path, plans=None, completions=None, **kwargs):
    plans = synthetic_plans() if plans is None else plans
    completions = fake_completions(plans) if completions is None else completions
    kwargs.setdefault("monotonic_ns", StepClock())
    kwargs.setdefault("utc_now", JumpingUTC())
    return asyncio.run(run_structured_study(
        plans, path, completions=completions, **kwargs,
    ))


def _read(path):
    return read_run(path)


def test_completed_screen_is_serial_durable_and_explicitly_synthetic(tmp_path):
    target = tmp_path / "screen"
    seen = {variant: [] for variant in VARIANTS}
    plans = synthetic_plans()
    execution = _run(target, plans, fake_completions(plans, seen))
    payload = execution["execution"]
    saved, journal = _read(target)
    assert saved == execution
    assert payload["version"] == "agora-structured-study-execution-1"
    assert payload["status"] == "completed"
    assert payload["synthetic"] is payload["simulation_only"] is True
    assert payload["variant_order"] == list(VARIANTS)
    assert payload["submitted_calls"] == 156
    assert payload["requested_output_tokens"] == 442_368
    assert payload["live_enabled"] is payload["can_advance"] is False
    assert payload["quality_evaluated"] is False and payload["m4"] == "hold"
    assert payload["timing"]["timing"]["version"] == "agora-structured-study-timing-1"
    assert payload["timing"]["timing"]["results_sha256"] == {
        key: payload["results"][key]["sha256"] for key in VARIANTS
    }
    assert [len(seen[variant]) for variant in VARIANTS] == [78, 78]
    assert len(journal) == 312
    assert [journal[index]["event"] for index in (0, 1, 2, 3)] == [
        "submission", "outcome", "submission", "outcome",
    ]
    assert [item["variant"] for item in journal[::2]][:78] == [VARIANTS[0]] * 78
    assert [item["variant"] for item in journal[::2]][78:] == [VARIANTS[1]] * 78
    assert payload["journal_sha256"] == content_hash(journal)
    assert execution["sha256"] == content_hash(payload)
    assert [stat.S_IMODE((target / name).stat().st_mode) for name in
            ("plans.json", "calls.jsonl", "execution.json")] == [0o600] * 3
    assert stat.S_IMODE(target.stat().st_mode) == 0o700


@pytest.mark.parametrize("stage", ["screen", "confirmation"])
def test_both_registered_stages_complete_with_fake_callbacks(tmp_path, stage):
    plans = synthetic_plans(stage)
    result = _run(tmp_path / stage, plans, fake_completions(plans))
    assert result["execution"]["stage"] == stage
    assert result["execution"]["status"] == "completed"


@pytest.mark.parametrize("bad_path", ["relative-run"])
def test_preflight_path_and_mapping_refusals_happen_before_callbacks(tmp_path, bad_path):
    plans = synthetic_plans()
    calls = []

    async def callback(request):
        calls.append(request)

    with pytest.raises(ValueError):
        asyncio.run(run_structured_study(
            plans, bad_path, completions={variant: callback for variant in VARIANTS},
        ))
    with pytest.raises(ValueError):
        asyncio.run(run_structured_study(
            plans, str(tmp_path / ".." / "bad"),
            completions={variant: callback for variant in VARIANTS},
        ))
    with pytest.raises(ValueError):
        asyncio.run(run_structured_study(
            plans, str(tmp_path / "not-created"),
            completions={VARIANTS[0]: callback, VARIANTS[1]: callback, "other": callback},
        ))
    assert calls == []
    assert not (tmp_path / "not-created").exists()


def test_existing_or_symlink_path_refuses_before_callback(tmp_path):
    plans = synthetic_plans()
    calls = []

    async def callback(request):
        calls.append(request)

    existing = tmp_path / "existing"
    existing.mkdir()
    alias = tmp_path / "alias"
    alias.symlink_to(existing, target_is_directory=True)
    for path in (existing, alias):
        with pytest.raises(ValueError):
            asyncio.run(run_structured_study(
                plans, str(path), completions={variant: callback for variant in VARIANTS},
            ))
    assert calls == []


@pytest.mark.parametrize("clock", [False, 0])
def test_noncallable_clock_refuses_before_directory_or_callback(tmp_path, clock):
    plans = synthetic_plans()
    calls = []

    async def callback(request):
        calls.append(request)

    target = tmp_path / "invalid-clock"
    with pytest.raises(ValueError):
        asyncio.run(run_structured_study(
            plans, str(target), completions={variant: callback for variant in VARIANTS},
            monotonic_ns=clock,
        ))
    assert calls == [] and not target.exists()


def test_unknown_usage_preserves_raw_capture_and_stops_before_second_variant(tmp_path):
    plans = synthetic_plans()
    base = fake_completions(plans)
    calls = []

    async def unknown(request):
        calls.append("first")
        returned = await base[VARIANTS[0]](request)
        returned["usage"] = {"prompt_tokens": 1, "completion_tokens": None,
                             "total_tokens": None}
        return returned

    async def second(request):
        calls.append("second")
        return await base[VARIANTS[1]](request)

    result = _run(tmp_path / "unknown", plans,
                  {VARIANTS[0]: unknown, VARIANTS[1]: second})
    saved, journal = _read(tmp_path / "unknown")
    assert saved == result
    assert result["execution"]["status"] == "stopped"
    assert result["execution"]["stop_reason"] == "invalid_usage"
    assert result["execution"]["timing"] is None
    assert calls == ["first"]
    outcome = journal[1]
    assert outcome["error_kind"] == "invalid_usage"
    assert outcome["usage"] == {"prompt_tokens": 1, "completion_tokens": None,
                                 "total_tokens": None}
    assert outcome["response"]["response"]["text"]
    assert outcome["response"]["response"]["raw_payload_base64"]


def test_extra_callback_field_still_captures_known_fields_then_stops(tmp_path):
    plans = synthetic_plans()
    base = fake_completions(plans)

    async def extra(request):
        result = await base[VARIANTS[0]](request)
        result["unexpected"] = "ignored"
        return result

    result = _run(tmp_path / "extra", plans,
                  {VARIANTS[0]: extra, VARIANTS[1]: base[VARIANTS[1]]})
    _saved, journal = _read(tmp_path / "extra")
    assert result["execution"]["stop_reason"] == "capture_error"
    assert journal[1]["error_kind"] == "capture_error"
    assert journal[1]["response"]["response"]["text"]
    assert "unexpected" not in json.dumps(journal)


def test_invalid_structured_json_is_journaled_before_format_stop(tmp_path):
    plans = synthetic_plans()
    base = fake_completions(plans)

    async def invalid(request):
        returned = await base[VARIANTS[1]](request)
        returned["text"] = "{invalid json"
        returned["raw_payload"] = b"{invalid json"
        return returned

    result = _run(tmp_path / "format", plans,
                  {VARIANTS[0]: base[VARIANTS[0]], VARIANTS[1]: invalid})
    _saved, journal = _read(tmp_path / "format")
    assert result["execution"]["status"] == "stopped"
    assert result["execution"]["stop_reason"] == "format_error"
    assert result["execution"]["results"][VARIANTS[0]] is not None
    assert result["execution"]["results"][VARIANTS[1]] is None
    assert journal[-1]["response"]["response"]["text"] == "{invalid json"
    assert journal[-1]["error_kind"] is None


def test_invalid_control_body_is_journaled_then_stops_before_next_call(tmp_path):
    plans = synthetic_plans()
    base = fake_completions(plans)
    calls = []

    async def invalid_control(request):
        calls.append("control")
        returned = await base[VARIANTS[0]](request)
        returned["raw_payload"] = b"{broken body"
        return returned

    async def second(request):
        calls.append("structured")
        return await base[VARIANTS[1]](request)

    result = _run(tmp_path / "control-body", plans,
                  {VARIANTS[0]: invalid_control, VARIANTS[1]: second})
    _saved, journal = _read(tmp_path / "control-body")
    assert result["execution"]["status"] == "stopped"
    assert result["execution"]["stop_reason"] == "format_error"
    assert calls == ["control"]
    assert journal[1]["error_kind"] is None
    assert base64.b64decode(journal[1]["response"]["response"]["raw_payload_base64"]) == b"{broken body"


def test_recorded_token_limit_is_independent_for_each_variant(tmp_path):
    plans = synthetic_plans()
    base = fake_completions(plans)
    completions = {}
    for variant in VARIANTS:
        source = base[variant]

        async def higher_usage(request, *, selected=variant, callback=source):
            returned = await callback(request)
            returned["usage"] = {
                "prompt_tokens": 4_000, "completion_tokens": 1, "total_tokens": 4_001,
            }
            return returned

        completions[variant] = higher_usage
    result = _run(tmp_path / "variant-token-limits", plans, completions)
    assert result["execution"]["status"] == "completed"
    assert [result["execution"]["results"][variant]["report"]["recorded_tokens"]
            for variant in VARIANTS] == [312_078, 312_078]


def test_mutating_input_plan_and_callback_map_during_first_await_cannot_redirect(tmp_path):
    plans = synthetic_plans()
    base = fake_completions(plans)
    original_second = base[VARIANTS[1]]
    calls = []

    async def first(request):
        calls.append("first")
        plans[VARIANTS[1]]["sha256"] = "0" * 64
        base[VARIANTS[1]] = lambda _request: None
        return await first_callback(request)

    first_callback = base[VARIANTS[0]]

    async def second(request):
        calls.append("second")
        return await original_second(request)

    # The callback map is snapshotted before execution; replacing its source mapping
    # cannot redirect the already selected second callback.
    completions = {VARIANTS[0]: first, VARIANTS[1]: second}
    result = _run(tmp_path / "mutation", plans, completions)
    assert result["execution"]["status"] == "completed"
    assert calls.count("first") == calls.count("second") == 78


def test_constant_monotonic_clock_keeps_capture_and_prevents_second_variant(tmp_path):
    plans = synthetic_plans()
    base = fake_completions(plans)
    calls = []

    async def first(request):
        calls.append("first")
        return await base[VARIANTS[0]](request)

    async def second(request):
        calls.append("second")
        return await base[VARIANTS[1]](request)

    clock = StepClock()
    clock.frozen = True
    result = _run(tmp_path / "constant", plans,
                  {VARIANTS[0]: first, VARIANTS[1]: second}, monotonic_ns=clock)
    _saved, journal = _read(tmp_path / "constant")
    assert result["execution"]["status"] == "stopped"
    assert result["execution"]["stop_reason"] == "timing_error"
    assert calls == ["first"]
    assert journal[1]["response"] is not None
    assert journal[1]["elapsed_ns"] == 0


def test_start_clock_failure_after_submission_persists_unstarted_outcome(tmp_path):
    plans = synthetic_plans()
    calls = []
    ticks = 0

    def monotonic_ns():
        nonlocal ticks
        ticks += 1
        if ticks == 4:
            raise RuntimeError("clock detail")
        return ticks * 10

    async def callback(request):
        calls.append(request)

    target = tmp_path / "clock-after-submit"
    result = _run(target, plans,
                  {variant: callback for variant in VARIANTS}, monotonic_ns=monotonic_ns)
    _saved, journal = _read(target)
    assert result["execution"]["status"] == "stopped"
    assert result["execution"]["stop_reason"] == "timing_error"
    assert calls == []
    assert [event["event"] for event in journal] == ["submission", "outcome"]
    assert journal[1]["error_kind"] == "timing_error"
    assert journal[1]["started_at"] is journal[1]["at"] is None


def test_cancellation_writes_partial_outcome_and_final_artifact_then_reraises(tmp_path):
    plans = synthetic_plans()
    base = fake_completions(plans)
    count = 0

    async def cancel_second(request):
        nonlocal count
        count += 1
        if count == 2:
            raise asyncio.CancelledError
        return await base[VARIANTS[0]](request)

    target = tmp_path / "cancelled"
    with pytest.raises(asyncio.CancelledError):
        _run(target, plans, {
            VARIANTS[0]: cancel_second,
            VARIANTS[1]: base[VARIANTS[1]],
        })
    execution, journal = _read(target)
    assert execution["execution"]["status"] == "stopped"
    assert execution["execution"]["stop_reason"] == "cancelled"
    assert journal[1]["response"] is not None
    assert journal[3]["error_kind"] == "cancelled"
    assert len(journal) == 4


def test_execution_envelope_keeps_first_variant_when_second_stops(tmp_path):
    plans = synthetic_plans()
    base = fake_completions(plans)

    async def fail_second(_request):
        raise RuntimeError("detail must remain private")

    result = _run(tmp_path / "callback-error", plans,
                  {VARIANTS[0]: base[VARIANTS[0]], VARIANTS[1]: fail_second})
    saved, journal = _read(tmp_path / "callback-error")
    assert saved == result
    assert result["execution"]["status"] == "stopped"
    assert result["execution"]["stop_reason"] == "callback_error"
    assert result["execution"]["results"][VARIANTS[0]] is not None
    assert result["execution"]["results"][VARIANTS[1]] is None
    assert "detail must remain private" not in json.dumps(journal)
