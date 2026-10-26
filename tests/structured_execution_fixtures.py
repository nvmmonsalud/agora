"""Fake-only structured execution inputs; no provider or account operations."""

import base64
import copy
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

from agora.evaluation_structured_profile import strict_loads
from tests.structured_study_fixtures import synthetic_calls, synthetic_plan


VARIANTS = ("text-control", "structured-answer")


class StepClock:
    def __init__(self, step_ns=1_000_000):
        self.value = 0
        self.step_ns = step_ns
        self.frozen = False

    def __call__(self):
        if not self.frozen:
            self.value += self.step_ns
        return self.value


class JumpingUTC:
    def __init__(self):
        self.index = 0
        self.origin = datetime(2026, 10, 26, tzinfo=timezone.utc)

    def __call__(self):
        self.index += 1
        delta = self.index if self.index % 2 else -self.index
        return self.origin + timedelta(seconds=delta)


def synthetic_plans(stage="screen"):
    return {variant: synthetic_plan(variant, stage) for variant in VARIANTS}


@lru_cache(maxsize=4)
def _rows(variant, stage):
    return synthetic_calls(synthetic_plan(variant, stage))


def fake_completions(plans, seen=None):
    """Return fresh async callbacks over explicit prebuilt synthetic responses."""
    if seen is None:
        seen = {variant: [] for variant in VARIANTS}
    callbacks = {}
    for variant in VARIANTS:
        rows = iter(copy.deepcopy(_rows(variant, plans[variant]["plan"]["stage"])))

        async def complete(request, *, selected=variant, iterator=rows):
            row = next(iterator)
            assert request == row["request"]
            seen[selected].append(copy.deepcopy(request))
            response = row["response"]["response"]
            return {
                "raw_payload": base64.b64decode(response["raw_payload_base64"]),
                "text": response["text"],
                "auxiliary_text": copy.deepcopy(response["auxiliary_text"]),
                "finish_reason": response["finish_reason"],
                "usage": copy.deepcopy(row["usage"]),
            }

        callbacks[variant] = complete
    return callbacks


def read_run(directory):
    directory = Path(directory)
    execution = strict_loads((directory / "execution.json").read_text())
    journal = [strict_loads(line) for line in (directory / "calls.jsonl").read_text().splitlines()]
    return execution, journal


async def completed_execution(directory, stage="screen", **kwargs):
    from agora.evaluation_structured_execution import run_structured_study
    plans = synthetic_plans(stage)
    kwargs.setdefault("monotonic_ns", StepClock())
    kwargs.setdefault("utc_now", JumpingUTC())
    execution = await run_structured_study(plans, directory, completions=fake_completions(plans), **kwargs)
    saved, journal = read_run(directory)
    assert saved == execution
    return plans, execution, journal
