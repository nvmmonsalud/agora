"""Pure, deterministic tests for the prospective timing capture contract."""

import copy
import os
import subprocess
import sys
from datetime import datetime, timezone
from decimal import Inexact, ROUND_DOWN, ROUND_UP, Rounded, localcontext

import pytest

from agora.provenance import content_hash
from agora.evaluation_timing import (
    capture_clock_anchor,
    capture_clock_boundary,
    make_timing_capture,
    validate_timing_capture,
)


POLICIES = ["control", "answer-focus"]
STUDY_HASH = "a" * 64
DOMAIN = "synthetic-clock-domain-01"


def _boundary(offset, stamp="2026-10-26T00:00:00+00:00", *, domain=DOMAIN):
    return {"clock_domain_id": domain, "offset_ns": offset,
            "observed_at_utc": stamp}


def _results(*, synthetic=True, elapsed=2.0):
    result = {}
    for policy in POLICIES:
        report = {"elapsed_seconds": elapsed, "synthetic": synthetic,
                  "status": "completed"}
        result[policy] = {"sha256": content_hash(report), "report": report}
    return result


def _inputs(*, results=None, synthetic=True, stage_end=5_000_000_000,
            first_end=2_500_000_000, second_start=2_500_000_000,
            first_start=0, second_end=5_000_000_000,
            first_utc_end="2026-10-26T00:00:02+00:00",
            second_utc_start="2026-10-26T00:00:01+00:00",
            policies=None):
    policies = POLICIES if policies is None else policies
    anchor = {"clock_domain_id": DOMAIN, "monotonic_ns": 9_000_000_000,
              "observed_at_utc": "2026-10-26T00:00:00+00:00"}
    end = _boundary(stage_end, "2026-10-26T00:00:03+00:00")
    intervals = {
        policies[0]: {
            "start": _boundary(first_start),
            "end": _boundary(first_end, first_utc_end),
        },
        policies[1]: {
            "start": _boundary(second_start, second_utc_start),
            "end": _boundary(second_end, "2026-10-26T00:00:04+00:00"),
        },
    }
    return {
        "anchor": anchor,
        "stage_end": end,
        "policy_intervals": intervals,
        "results": _results(synthetic=synthetic) if results is None else results,
        "synthetic": synthetic,
        "policy_order": policies,
    }


def _capture(**kwargs):
    supplied = _inputs(**kwargs)
    return make_timing_capture(
        study_sha256=STUDY_HASH, stage="screen", synthetic=supplied["synthetic"],
        policy_order=supplied["policy_order"], anchor=supplied["anchor"],
        stage_end=supplied["stage_end"],
        policy_intervals=supplied["policy_intervals"], results=supplied["results"],
    )


def _validate(capture, results=None, *, allow_synthetic=True, stage="screen",
              policy_order=POLICIES):
    return validate_timing_capture(
        capture, study_sha256=STUDY_HASH, stage=stage, policy_order=policy_order,
        results=_results() if results is None else results,
        allow_synthetic=allow_synthetic,
    )


def test_capture_clock_functions_use_injected_samples_and_utc_jumps_are_diagnostic():
    mono = iter([1_000, 2_000])
    stamps = iter([
        datetime(2026, 10, 26, 0, 0, 5, tzinfo=timezone.utc),
        datetime(2026, 10, 25, 23, 59, 55, tzinfo=timezone.utc),
    ])
    anchor = capture_clock_anchor(
        clock_domain_id="domain-a", monotonic_ns=lambda: next(mono),
        utc_now=lambda: next(stamps),
    )
    boundary = capture_clock_boundary(
        anchor, monotonic_ns=lambda: next(mono), utc_now=lambda: next(stamps),
    )
    assert anchor["monotonic_ns"] == 1_000
    assert boundary["offset_ns"] == 1_000
    assert boundary["observed_at_utc"] < anchor["observed_at_utc"]


def test_recorded_65_829458ms_utc_discrepancy_is_diagnostic_only():
    results = _results(elapsed=392.898874458)
    supplied = _inputs(
        results=results, stage_end=886_089_679_000,
        first_start=0, first_end=493_165_992_000,
        second_start=493_165_992_000, second_end=886_064_866_458,
        # The UTC observation interval is 65.829458 ms shorter than elapsed.
        first_utc_end="2026-10-26T00:00:00+00:00",
        second_utc_start="2026-10-26T00:00:00+00:00",
    )
    supplied["policy_intervals"]["answer-focus"]["end"]["observed_at_utc"] = (
        "2026-10-26T00:06:32.833045+00:00"
    )
    capture = make_timing_capture(
        study_sha256=STUDY_HASH, stage="screen", synthetic=True,
        policy_order=POLICIES, anchor=supplied["anchor"],
        stage_end=supplied["stage_end"], policy_intervals=supplied["policy_intervals"],
        results=results,
    )
    summary = _validate(capture, results)
    assert summary["policy_elapsed_ns"]["answer-focus"] == 392_898_874_458
    utc_start = datetime.fromisoformat(
        supplied["policy_intervals"]["answer-focus"]["start"]["observed_at_utc"]
    )
    utc_end = datetime.fromisoformat(
        supplied["policy_intervals"]["answer-focus"]["end"]["observed_at_utc"]
    )
    assert (utc_end - utc_start).total_seconds() == 392.833045
    assert (summary["policy_elapsed_ns"]["answer-focus"]
            - 392_833_045_000) == 65_829_458


def test_monotonic_overrun_is_rejected_even_when_utc_samples_jump_forward_and_backward():
    results = _results(elapsed=392.898874458)
    supplied = _inputs(
        results=results, stage_end=500_000_000_000,
        first_end=100_000_000_000, second_start=100_000_000_000,
        second_end=492_833_045_000,
        first_utc_end="2026-10-26T00:00:05+00:00",
        second_utc_start="2026-10-25T23:59:55+00:00",
    )
    with pytest.raises(ValueError, match="invalid evaluation timing capture"):
        make_timing_capture(
            study_sha256=STUDY_HASH, stage="screen", synthetic=True,
            policy_order=POLICIES, anchor=supplied["anchor"],
            stage_end=supplied["stage_end"], policy_intervals=supplied["policy_intervals"],
            results=results,
        )


@pytest.mark.parametrize("elapsed", [2.5000000001, 2.500000000000001])
def test_subnanosecond_reported_overrun_is_not_rounded_down_to_fit(elapsed):
    with pytest.raises(ValueError, match="invalid evaluation timing capture"):
        _capture(results=_results(elapsed=elapsed))
    exact = _results(elapsed=2.5)
    assert _validate(_capture(results=exact), exact)["policy_elapsed_ns"]["control"] == 2_500_000_000


@pytest.mark.parametrize("precision", [2, 5, 9])
@pytest.mark.parametrize("rounding", [ROUND_DOWN, ROUND_UP])
def test_fractional_elapsed_ceiling_is_independent_of_decimal_context(precision, rounding):
    fractional = _results(elapsed=2.5000000001)
    exact = _results(elapsed=2.5)
    with localcontext() as context:
        context.prec = precision
        context.rounding = rounding
        context.Emax = 2
        context.Emin = -2
        context.traps[Inexact] = True
        context.traps[Rounded] = True
        before = (context.prec, context.rounding, context.Emax, context.Emin,
                  dict(context.traps))
        with pytest.raises(ValueError, match="invalid evaluation timing capture"):
            _capture(results=fractional)
        capture = _capture(results=exact)
        assert _validate(capture, exact)["policy_elapsed_ns"]["control"] == 2_500_000_000
        after = (context.prec, context.rounding, context.Emax, context.Emin,
                 dict(context.traps))
        assert after == before


def test_real_declared_capture_is_explicit_and_default_validation_refuses_synthetic():
    # This is a schema fixture only; it is not provider evidence or a quality claim.
    real_declared_results = _results(synthetic=False)
    capture = _capture(results=real_declared_results, synthetic=False)
    assert _validate(capture, real_declared_results, allow_synthetic=False)["synthetic"] is False

    synthetic_results = _results(synthetic=True)
    synthetic_capture = _capture(results=synthetic_results, synthetic=True)
    with pytest.raises(ValueError, match="invalid evaluation timing capture"):
        _validate(synthetic_capture, synthetic_results, allow_synthetic=False)
    assert _validate(synthetic_capture, synthetic_results, allow_synthetic=True)["synthetic"] is True


@pytest.mark.parametrize(
    "kwargs",
    [
        {"first_end": 2_600_000_000, "second_start": 2_500_000_000},
        {"first_start": -1},
        {"first_start": 1.5},
        {"first_start": True},
        {"stage_end": (1 << 63)},
        {"stage_end": 4_999_999_999},
    ],
)
def test_capture_rejects_invalid_order_offsets_and_containment(kwargs):
    with pytest.raises(ValueError, match="invalid evaluation timing capture"):
        _capture(**kwargs)


def test_policy_intervals_must_be_positive_but_may_touch():
    # The default fixture has two positive intervals that meet at one boundary.
    capture = _capture()
    assert _validate(capture)["policy_elapsed_ns"] == {
        "control": 2_500_000_000, "answer-focus": 2_500_000_000,
    }
    with pytest.raises(ValueError, match="invalid evaluation timing capture"):
        _capture(results=_results(elapsed=0), first_start=0, first_end=0)

    empty = _capture(results=_results(elapsed=0))
    empty["timing"]["policy_intervals"]["control"]["end"]["offset_ns"] = 0
    empty["sha256"] = content_hash(empty["timing"])
    with pytest.raises(ValueError, match="invalid evaluation timing capture"):
        _validate(empty, _results(elapsed=0))


def test_stage_interval_must_be_positive_in_builder_and_validator():
    with pytest.raises(ValueError, match="invalid evaluation timing capture"):
        _capture(results=_results(elapsed=0), stage_end=0)

    capture = _capture(results=_results(elapsed=0))
    capture["timing"]["stage_end"]["offset_ns"] = 0
    capture["sha256"] = content_hash(capture["timing"])
    with pytest.raises(ValueError, match="invalid evaluation timing capture"):
        _validate(capture, _results(elapsed=0))


@pytest.mark.parametrize("offset", [-1, 1.5, True, 1 << 63])
def test_validator_rejects_negative_float_boolean_or_overflow_offsets(offset):
    capture = _capture()
    capture = copy.deepcopy(capture)
    capture["timing"]["stage_end"]["offset_ns"] = offset
    capture["sha256"] = content_hash(capture["timing"])
    with pytest.raises(ValueError, match="invalid evaluation timing capture"):
        _validate(capture)


def test_validator_rejects_clock_domain_and_bad_utc_offset():
    for field, value in (
        ("clock_domain_id", "other-domain"),
        ("observed_at_utc", "2026-10-26T09:00:00+09:00"),
    ):
        capture = copy.deepcopy(_capture())
        capture["timing"]["stage_end"][field] = value
        capture["sha256"] = content_hash(capture["timing"])
        with pytest.raises(ValueError, match="invalid evaluation timing capture"):
            _validate(capture)


def test_capture_rejects_bad_hash_unknown_fields_and_external_bindings():
    capture = _capture()
    with pytest.raises(ValueError, match="invalid evaluation timing capture"):
        validate_timing_capture(
            capture, study_sha256="b" * 64, stage="screen", policy_order=POLICIES,
            results=_results(), allow_synthetic=True,
        )
    with pytest.raises(ValueError, match="invalid evaluation timing capture"):
        _validate(capture, stage="confirmation")

    class ScreenStage(str):
        pass

    with pytest.raises(ValueError, match="invalid evaluation timing capture"):
        _validate(capture, stage=ScreenStage("screen"))

    for change in (
        lambda payload: payload.update(extra="field"),
        lambda payload: payload["anchor"].update(observed_at_utc="not-a-time"),
    ):
        tampered = copy.deepcopy(capture)
        change(tampered["timing"])
        tampered["sha256"] = content_hash(tampered["timing"])
        with pytest.raises(ValueError, match="invalid evaluation timing capture"):
            _validate(tampered)

    bad_hash = copy.deepcopy(capture)
    bad_hash["sha256"] = "z" * 64
    with pytest.raises(ValueError, match="invalid evaluation timing capture"):
        _validate(bad_hash)


@pytest.mark.parametrize("policies", [["control", "control"], ["CONTROL", "answer-focus"]])
def test_builder_rejects_duplicate_or_malformed_policy_ids(policies):
    with pytest.raises(ValueError, match="invalid evaluation timing capture"):
        _capture(policies=policies)


def test_capture_binds_each_result_digest_and_rejects_tampered_result_hashes():
    capture = _capture()
    assert capture["timing"]["results_sha256"] == {
        name: result["sha256"] for name, result in _results().items()
    }
    changed = _results(elapsed=2.1)
    with pytest.raises(ValueError, match="invalid evaluation timing capture"):
        _validate(capture, changed)

    tampered = copy.deepcopy(capture)
    tampered["timing"]["results_sha256"]["control"] = "0" * 64
    tampered["sha256"] = content_hash(tampered["timing"])
    with pytest.raises(ValueError, match="invalid evaluation timing capture"):
        _validate(tampered)

    tampered = copy.deepcopy(capture)
    tampered["timing"]["results_sha256"]["unexpected"] = "0" * 64
    tampered["sha256"] = content_hash(tampered["timing"])
    with pytest.raises(ValueError, match="invalid evaluation timing capture"):
        _validate(tampered)


@pytest.mark.parametrize("elapsed", [True, float("nan"), float("inf"), -0.1])
def test_builder_rejects_boolean_nonfinite_or_negative_elapsed(elapsed):
    with pytest.raises(ValueError, match="invalid evaluation timing capture"):
        _capture(results=_results(elapsed=elapsed))


@pytest.mark.parametrize("synthetic", [1, "true", None])
def test_builder_rejects_non_boolean_synthetic_identity(synthetic):
    with pytest.raises(ValueError, match="invalid evaluation timing capture"):
        _capture(synthetic=synthetic)


@pytest.mark.parametrize("allow_synthetic", [1, "true", None])
def test_validator_rejects_non_boolean_synthetic_opt_in(allow_synthetic):
    capture = _capture()
    with pytest.raises(ValueError, match="invalid evaluation timing capture"):
        _validate(capture, allow_synthetic=allow_synthetic)


def test_builder_and_validator_detach_inputs_and_outputs():
    supplied = _inputs()
    original_results = copy.deepcopy(supplied["results"])
    capture = make_timing_capture(
        study_sha256=STUDY_HASH, stage="screen", synthetic=supplied["synthetic"],
        policy_order=supplied["policy_order"], anchor=supplied["anchor"],
        stage_end=supplied["stage_end"],
        policy_intervals=supplied["policy_intervals"], results=supplied["results"],
    )
    sealed = copy.deepcopy(capture)
    supplied["anchor"]["clock_domain_id"] = "mutated"
    supplied["policy_intervals"]["control"]["end"]["offset_ns"] = 4_000_000_000
    supplied["results"]["control"]["report"]["status"] = "mutated"
    assert capture == sealed

    summary = _validate(capture, original_results)
    summary["policy_order"].append("mutated")
    summary["results_sha256"]["control"] = "0" * 64
    assert capture == sealed
    assert _validate(capture, original_results)["policy_order"] == POLICIES


def test_import_does_not_read_clock():
    repository_root = os.path.dirname(os.path.dirname(__file__))
    script = r'''
import datetime
import time

clock_calls = []
real_datetime = datetime.datetime

class GuardedDateTime(real_datetime):
    @classmethod
    def now(cls, *args, **kwargs):
        clock_calls.append("utc")
        return real_datetime.now(*args, **kwargs)

datetime.datetime = GuardedDateTime
time.monotonic_ns = lambda: clock_calls.append("monotonic")
import agora.evaluation_timing
assert clock_calls == []
'''
    environment = {"PYTHONPATH": repository_root, "PATH": os.defpath}
    completed = subprocess.run(
        [sys.executable, "-c", script], cwd=repository_root, env=environment,
        check=False, capture_output=True, text=True,
    )
    assert completed.returncode == 0, completed.stderr
