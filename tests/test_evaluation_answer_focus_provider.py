"""Guard and fail-stop tests for the isolated V5 stage runner."""

import asyncio
import json

import httpx
import pytest

from agora.evaluation_answer_focus_provider import run_answer_focus_stage
from agora.evaluation_answer_focus_budget import draft_answer_focus_budget, seal_answer_focus_budget
from tests.test_evaluation_answer_focus_evidence import (
    _ready_screen_budget, _study, _synthetic_reply,
)


@pytest.mark.parametrize("failure", ["draft", "approval", "funding", "key", "expired", "existing"])
async def test_authority_and_lease_guards_precede_client_creation(
    tmp_path, monkeypatch, failure,
):
    study = _study()
    directory = tmp_path / "stage"
    budget, key = _ready_screen_budget(study, directory)
    approval, accepted = budget["sha256"], True
    if failure == "draft":
        budget = draft_answer_focus_budget(study, directory)
        approval = budget["sha256"]
    elif failure == "approval":
        approval = "0" * 64
    elif failure == "funding":
        accepted = False
    elif failure == "key":
        key = "wrong key"
    elif failure == "expired":
        body = dict(budget["budget"])
        body["expires_at"] = "2020-01-01T00:00:00+00:00"
        budget = seal_answer_focus_budget(body)
        approval = budget["sha256"]
    elif failure == "existing":
        directory.mkdir()

    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **kwargs: pytest.fail("client created before refusal"),
    )
    with pytest.raises(ValueError) as exc:
        await run_answer_focus_stage(
            study, budget, approval_sha256=approval,
            funding_assumption_accepted=accepted, api_key=key,
            transport=httpx.MockTransport(_synthetic_reply),
        )
    assert exc.value.__cause__ is None
    assert directory.exists() is (failure == "existing")


@pytest.mark.parametrize("fault", ["http", "usage", "length", "timeout", "candidate-usage"])
async def test_transport_failure_stops_once_and_stage_replay_is_refused(tmp_path, fault):
    study = _study()
    directory = tmp_path / "stage"
    budget, key = _ready_screen_budget(study, directory)
    attempts = 0

    def fail_at_target(request):
        nonlocal attempts
        attempts += 1
        target = 79 if fault == "candidate-usage" else 1
        if attempts != target:
            return _synthetic_reply(request)
        if fault == "http":
            return httpx.Response(429, text="private provider detail")
        if fault == "timeout":
            raise httpx.ReadTimeout("private provider detail")
        data = json.loads(_synthetic_reply(request).content)
        if fault == "length":
            data["choices"][0]["finish_reason"] = "length"
        else:
            data.pop("usage")
        return httpx.Response(200, json=data)

    execution = await run_answer_focus_stage(
        study, budget, approval_sha256=budget["sha256"],
        funding_assumption_accepted=True, api_key=key,
        transport=httpx.MockTransport(fail_at_target),
    )
    payload = execution["execution"]
    expected_attempts = 79 if fault == "candidate-usage" else 1
    assert payload["status"] == "stopped"
    assert attempts == payload["submitted_calls"] == expected_attempts
    if fault == "candidate-usage":
        assert payload["results"]["control"]["report"]["status"] == "completed"
        assert payload["results"]["answer-focus"]["report"]["status"] == "stopped"
    else:
        assert payload["results"]["answer-focus"] is None
    assert "private provider detail" not in json.dumps(execution)
    saved = (directory / "execution.json").read_bytes()

    with pytest.raises(ValueError):
        await run_answer_focus_stage(
            study, budget, approval_sha256=budget["sha256"],
            funding_assumption_accepted=True, api_key=key,
            transport=httpx.MockTransport(_synthetic_reply),
        )
    assert attempts == expected_attempts
    assert (directory / "execution.json").read_bytes() == saved

@pytest.mark.asyncio
async def test_cancel_persists_stopped_single_attempt_and_summary(tmp_path):
    study = _study()
    directory = tmp_path / "cancelled-stage"
    budget, key = _ready_screen_budget(study, directory)
    started = asyncio.Event()
    attempts = 0

    async def wait_for_cancel(_request):
        nonlocal attempts
        attempts += 1
        started.set()
        await asyncio.Event().wait()

    task = asyncio.create_task(run_answer_focus_stage(
        study, budget, approval_sha256=budget["sha256"],
        funding_assumption_accepted=True, api_key=key,
        transport=httpx.MockTransport(wait_for_cancel),
    ))
    await started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    payload = json.loads((directory / "execution.json").read_text())["execution"]
    assert payload["status"] == "stopped"
    assert attempts == payload["submitted_calls"] == 1
    control_journal = [
        json.loads(line) for line in
        (directory / "control" / "calls.jsonl").read_text().splitlines()
    ]
    assert control_journal[-1]["event"] == "summary"
    assert control_journal[-1]["stop_reason"] == "cancelled"
    assert not (directory / "answer-focus").exists()


@pytest.mark.parametrize('changed', ['budget', 'study'])
async def test_caller_mutation_during_transport_cannot_change_approved_artifacts(tmp_path, changed):
    from copy import deepcopy
    from agora.provenance import content_hash
    from agora.evaluation_answer_focus_evidence import validate_answer_focus_execution
    study = _study()
    directory, redirected = tmp_path / 'approved', tmp_path / 'unapproved'
    redirected.mkdir()
    budget, key = _ready_screen_budget(study, directory)
    original_study, original_budget = deepcopy(study), deepcopy(budget)
    attempts = 0

    def mutate_caller_artifact(request):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            if changed == 'budget':
                budget['budget']['run_directory'] = str(redirected)
                budget['sha256'] = content_hash(budget['budget'])
            else:
                study['study']['plans'].clear()
                study['sha256'] = content_hash(study['study'])
        return _synthetic_reply(request)

    execution = await run_answer_focus_stage(
        study, budget, approval_sha256=original_budget['sha256'],
        funding_assumption_accepted=True, api_key=key,
        transport=httpx.MockTransport(mutate_caller_artifact),
    )
    assert execution['execution']['status'] == 'completed'
    assert execution['execution']['budget_sha256'] == original_budget['sha256']
    assert execution['execution']['study_sha256'] == original_study['sha256']
    assert attempts == 156
    assert not list(redirected.iterdir())
    assert json.loads((directory / 'budget.json').read_text()) == original_budget
    assert json.loads((directory / 'study.json').read_text()) == original_study
    journals = {
        v: [json.loads(line) for line in (directory / v / 'calls.jsonl').read_text().splitlines()]
        for v in ('control', 'answer-focus')
    }
    validate_answer_focus_execution(original_study, original_budget, execution,
                                    journals, allow_synthetic=True)


@pytest.mark.parametrize('earlier_calls', [0, 1])
async def test_control_expiry_after_journal_blocks_candidate_and_stage_reuse(
    tmp_path, monkeypatch, earlier_calls,
):
    from datetime import datetime
    from agora import evaluation_free_provider as provider
    from agora.evaluation_evidence import validate_completed_result
    from agora.evaluation_answer_focus_evidence import validate_answer_focus_execution

    study = _study()
    directory = tmp_path / 'expiry-stage'
    budget, key = _ready_screen_budget(study, directory)
    clock = [provider.utc_now()]
    original_journal = provider.FreeQuotaOllama._journal
    attempts = 0

    def journal_then_expire(adapter, event):
        original_journal(adapter, event)
        if event['event'] == 'submission' and event['number'] == earlier_calls + 1:
            clock[0] = datetime.fromisoformat(budget['budget']['expires_at'])

    def transport(request):
        nonlocal attempts
        attempts += 1
        return _synthetic_reply(request)

    monkeypatch.setattr(provider, 'utc_now', lambda: clock[0])
    monkeypatch.setattr(provider.FreeQuotaOllama, '_journal', journal_then_expire)
    execution = await run_answer_focus_stage(
        study, budget, approval_sha256=budget['sha256'],
        funding_assumption_accepted=True, api_key=key,
        transport=httpx.MockTransport(transport))
    body = execution['execution']
    report = body['results']['control']['report']
    events = [json.loads(line) for line in
              (directory / 'control' / 'calls.jsonl').read_text().splitlines()]
    assert attempts == body['submitted_calls'] == report['submitted_calls'] == earlier_calls
    assert body['requested_output_tokens'] == sum(
        call['request']['max_tokens'] for call in report['calls']
        if call['status'] == 'completed')
    assert body['status'] == report['status'] == 'stopped'
    assert report['stop_reason'] == 'expired_before_send'
    assert report['calls'][earlier_calls]['status'] == 'not_run'
    assert events[-2]['event'] == 'aborted'
    assert events[-2]['status'] == 'not_submitted'
    assert events[-2]['reason'] == events[-1]['stop_reason'] == 'expired_before_send'
    assert body['results']['answer-focus'] is None
    assert not (directory / 'answer-focus').exists()
    with pytest.raises(ValueError, match="invalid evaluation evidence"):
        validate_completed_result(study['study']['plans']['control'],
                                  body['results']['control'], allow_synthetic=True)
    with pytest.raises(ValueError, match="invalid answer-focus evidence"):
        validate_answer_focus_execution(
            study, budget, execution, {'control': events, 'answer-focus': []},
            allow_synthetic=True)
    with pytest.raises(ValueError):
        await run_answer_focus_stage(
            study, budget, approval_sha256=budget['sha256'],
            funding_assumption_accepted=True, api_key=key,
            transport=httpx.MockTransport(transport))
    assert attempts == earlier_calls
