"""Evidence reconstruction and tamper refusals for the Energy M&A runner."""

import copy
import base64
import json

import pytest

from agora.evaluation_energy_ma_evidence import validate_execution
from agora.evaluation_energy_ma_execution import run_simulation
from agora.provenance import content_hash
from tests.energy_ma_fixtures import plan
from tests.test_energy_ma_execution import Clock, callbacks


def reseal(execution, journal):
    body = execution["execution"]
    body["journal_sha256"] = content_hash(journal)
    body["timing"]["sha256"] = content_hash(body["timing"]["timing"])
    execution["sha256"] = content_hash(body)


async def completed(tmp_path):
    study = plan()
    done, _seen = callbacks()
    envelope = await run_simulation(study, tmp_path / "run", completions=done,
                                    monotonic_ns=Clock().monotonic_ns, utc_now=Clock().utc_now)
    journal = [json.loads(line) for line in (tmp_path / "run" / "calls.jsonl").read_text().splitlines()]
    return study, envelope, journal


@pytest.mark.asyncio
async def test_evidence_reconstructs_result_and_all_case_arm_timing(tmp_path):
    study, envelope, journal = await completed(tmp_path)
    report = validate_execution(study, envelope, journal, allow_synthetic=True)
    assert report["submitted_calls"] == 42
    assert len(report["case_arm_elapsed_ns"]) == 6
    assert report["live_enabled"] is False and report["can_advance"] is False


@pytest.mark.asyncio
async def test_evidence_refuses_resealed_request_capture_journal_and_timing_mutations(tmp_path):
    study, original, original_journal = await completed(tmp_path)
    mutations = []
    changed = copy.deepcopy(original)
    changed["execution"]["result"]["result"]["calls"][0]["request"]["model"] = "altered"
    mutations.append((changed, original_journal))
    changed = copy.deepcopy(original)
    changed["execution"]["timing"]["timing"]["domain_id"] = "other-domain"
    changed["execution"]["timing"]["sha256"] = content_hash(changed["execution"]["timing"]["timing"])
    changed["execution"]["sha256"] = content_hash(changed["execution"])
    mutations.append((changed, original_journal))
    changed_journal = copy.deepcopy(original_journal)
    changed_journal[1]["raw_returned"]["text"] = "tampered"
    mutations.append((original, changed_journal))
    for execution, journal in mutations:
        with pytest.raises(ValueError):
            validate_execution(study, execution, journal, allow_synthetic=True)


@pytest.mark.asyncio
async def test_evidence_refuses_fully_resealed_raw_usage_contradiction(tmp_path):
    study, execution, journal = await completed(tmp_path)
    journal[1]["raw_returned"]["usage"] = {
        "prompt_tokens": 999, "completion_tokens": 0, "total_tokens": 999}
    reseal(execution, journal)
    with pytest.raises(ValueError):
        validate_execution(study, execution, journal, allow_synthetic=True)


@pytest.mark.asyncio
async def test_oversized_resealed_receipt_is_refused_before_base64_decode(tmp_path, monkeypatch):
    study, execution, journal = await completed(tmp_path)
    journal[1]["raw_returned"]["raw_payload_base64"] = base64.b64encode(b"x" * (2_097_152 + 1)).decode("ascii")
    reseal(execution, journal)
    original_decode = base64.b64decode
    decoded_inputs = []

    def tracked_decode(value, *args, **kwargs):
        decoded_inputs.append(value)
        return original_decode(value, *args, **kwargs)

    monkeypatch.setattr("agora.evaluation_energy_ma_evidence.base64.b64decode", tracked_decode)
    with pytest.raises(ValueError):
        validate_execution(study, execution, journal, allow_synthetic=True)
    assert decoded_inputs == []


@pytest.mark.asyncio
@pytest.mark.parametrize("bad_sequence", [True, 1.0])
@pytest.mark.parametrize("event_index", [0, 1])
async def test_evidence_refuses_resealed_non_native_integer_sequences(tmp_path, bad_sequence, event_index):
    study, execution, journal = await completed(tmp_path)
    journal[event_index]["sequence"] = bad_sequence
    reseal(execution, journal)
    with pytest.raises(ValueError):
        validate_execution(study, execution, journal, allow_synthetic=True)


@pytest.mark.asyncio
async def test_evidence_refuses_fully_resealed_backward_global_clock(tmp_path):
    study, execution, journal = await completed(tmp_path)
    domain = execution["execution"]["timing"]["timing"]["domain_id"]
    first_submission, first_outcome = journal[0], journal[1]
    for boundary in (first_submission["at"], first_outcome["started_at"], first_outcome["at"]):
        boundary["offset_ns"] += 300
    interval = execution["execution"]["timing"]["timing"]["case_arm_intervals"][first_submission["case_id"]]["single"]
    interval["start"]["offset_ns"] += 300
    interval["end"]["offset_ns"] += 300
    reseal(execution, journal)
    assert journal[1]["at"]["clock_domain_id"] == domain
    with pytest.raises(ValueError):
        validate_execution(study, execution, journal, allow_synthetic=True)


@pytest.mark.asyncio
async def test_evidence_refuses_resealed_changed_interval_copy_and_bad_anchor_utc(tmp_path):
    study, original, original_journal = await completed(tmp_path)
    changed = copy.deepcopy(original)
    journal = copy.deepcopy(original_journal)
    timing = changed["execution"]["timing"]["timing"]
    timing["case_arm_intervals"][study["plan"]["case_ids"][0]]["single"]["start"]["observed_at_utc"] = "2040-01-01T00:00:00+00:00"
    reseal(changed, journal)
    with pytest.raises(ValueError):
        validate_execution(study, changed, journal, allow_synthetic=True)

    changed = copy.deepcopy(original)
    timing = changed["execution"]["timing"]["timing"]
    timing["anchor"]["observed_at_utc"] = {"invalid": "timestamp"}
    reseal(changed, copy.deepcopy(original_journal))
    with pytest.raises(ValueError):
        validate_execution(study, changed, original_journal, allow_synthetic=True)


@pytest.mark.asyncio
async def test_evidence_refuses_real_declaration_even_with_synthetic_opt_in(tmp_path):
    study, original, journal = await completed(tmp_path)
    forged = copy.deepcopy(original)
    forged["execution"]["synthetic"] = False
    forged["sha256"] = content_hash(forged["execution"])
    with pytest.raises(ValueError):
        validate_execution(study, forged, journal, allow_synthetic=True)


@pytest.mark.asyncio
async def test_evidence_refuses_stopped_or_partial_execution(tmp_path):
    study, original, journal = await completed(tmp_path)
    partial = copy.deepcopy(original)
    partial["execution"]["status"] = "stopped"
    partial["execution"]["sha256"] = content_hash(partial["execution"])
    with pytest.raises(ValueError):
        validate_execution(study, partial, journal[:-2], allow_synthetic=True)


@pytest.mark.asyncio
async def test_evidence_requires_literal_synthetic_opt_in(tmp_path):
    study, envelope, journal = await completed(tmp_path)
    with pytest.raises(ValueError):
        validate_execution(study, envelope, journal)
