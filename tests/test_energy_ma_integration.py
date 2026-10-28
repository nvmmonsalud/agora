"""End-to-end fake-only run, evidence and descriptive report plumbing."""

import json
import base64

import pytest

from agora.evaluation_energy_ma_evidence import validate_execution
from agora.evaluation_energy_ma_execution import run_simulation
from agora.evaluation_energy_ma_review import benefit_report
from tests.energy_ma_fixtures import filled_review, plan, supported_calls
from tests.test_energy_ma_execution import Clock, callbacks


@pytest.mark.parametrize("stage", ["screen", "confirmation"])
@pytest.mark.asyncio
async def test_fake_run_reconstructs_synthetic_report_without_advancement(tmp_path, stage):
    study = plan(stage)
    supplied = supported_calls(study)
    index = 0
    async def answer(_request):
        nonlocal index
        original = supplied[index]["response"]["response"]
        index += 1
        return {"raw_payload": base64.b64decode(original["raw_payload_base64"]),
                "text": original["text"], "auxiliary_text": original["auxiliary_text"],
                "finish_reason": original["finish_reason"], "usage": supplied[index - 1]["usage"]}
    done = {"single": answer, "council": answer}
    execution = await run_simulation(study, tmp_path / "run", completions=done,
                                     monotonic_ns=Clock().monotonic_ns, utc_now=Clock().utc_now)
    journal = [json.loads(line) for line in (tmp_path / "run" / "calls.jsonl").read_text().splitlines()]
    inspection = validate_execution(study, execution, journal, allow_synthetic=True)
    result = execution["execution"]["result"]
    review = filled_review(study, result)
    report = benefit_report(study, result, review, allow_synthetic=True)
    assert inspection["submitted_calls"] == 42
    assert report["synthetic"] is True
    assert report["can_advance"] is False and report["m4"] == "hold"
