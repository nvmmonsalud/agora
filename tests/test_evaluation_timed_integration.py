"""Synthetic executor-to-evidence integration and legacy admission boundaries."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest

from agora.evaluation import Completion
from agora.evaluation_answer_focus_budget import read_answer_focus_budget
from agora.evaluation_answer_focus_provider import run_answer_focus_stage
from agora.evaluation_free_budget import read_free_budget
from agora.evaluation_timed_evidence import validate_timed_execution
from agora.evaluation_timed_runner import run_timed_simulation


STUDY = Path(__file__).resolve().parents[1] / "captures/answer-focus-offline-2026-10-25/study.json"


@pytest.mark.parametrize("stage", ["screen", "confirmation"])
async def test_actual_synthetic_runner_bundle_validates_and_old_admission_refuses(tmp_path, monkeypatch, stage):
    study = json.loads(STUDY.read_text())
    seen = []

    async def fake(request):
        seen.append(request)
        return Completion("Synthetic integration text; no model was called.", 1, 1, 2, "stop")

    def no_client(**_kwargs):
        pytest.fail("provider client constructed")

    monkeypatch.setattr(httpx, "AsyncClient", no_client)
    ticks = iter(range(2000))
    anchor = datetime(2026, 10, 26, tzinfo=timezone.utc)

    def jumping_utc():
        n = next(ticks)
        return anchor + timedelta(seconds=n if n % 2 else -n)

    directory = tmp_path / "timed"
    execution = await run_timed_simulation(
        study, directory, completions={"control": fake, "answer-focus": fake},
        stage=stage, utc_now=jumping_utc,
    )
    journal = [json.loads(line) for line in (directory / "calls.jsonl").read_text().splitlines()]
    assert len(seen) == 156 and len(journal) == 312
    assert json.loads((directory / "execution.json").read_text()) == execution
    with pytest.raises(ValueError):
        validate_timed_execution(study, execution, journal)
    checked = validate_timed_execution(study, execution, journal, allow_synthetic=True)
    assert checked["synthetic"] is True and checked["live_enabled"] is False
    assert checked["submitted_calls"] == 156 and checked["requested_output_tokens"] == 442368
    for operation in (
        lambda: read_answer_focus_budget(study, execution),
        lambda: read_free_budget(study["study"]["plans"]["control"], execution),
    ):
        with pytest.raises(ValueError):
            operation()
    with pytest.raises(ValueError):
        await run_answer_focus_stage(
            study, execution, approval_sha256=execution["sha256"],
            funding_assumption_accepted=True, api_key="synthetic-unused-key",
        )
    assert len(seen) == 156
