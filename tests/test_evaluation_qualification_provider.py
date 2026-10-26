"""Synthetic transport tests; no provider or semantic quality verification."""
import asyncio
import hashlib
import json
from pathlib import Path

import httpx
import pytest

from agora.evaluation_qualification_budget import (
    draft_qualification_budget, seal_qualification_budget, utc_now,
)
from agora.evaluation_qualification_provider import run_qualification_stage
from tests.test_evaluation_qualification_study import _review

STUDY = Path(__file__).resolve().parents[1] / 'captures/qualification-candidate-2026-10-25/study.json'


@pytest.fixture
def study():
    return json.loads(STUDY.read_text())


def ready_budget(study, directory, *, stage='screen', screen_evidence=None):
    draft = draft_qualification_budget(study, directory, stage=stage,
                                      screen_evidence=screen_evidence, allow_synthetic=True)
    body = draft['budget']
    body.update(free_plan_verified=True, zero_purchased_balance_verified=True,
                auto_reload_off_verified=True, account_evidence_reference='synthetic-account',
                account_evidence_sha256='a' * 64, verified_at=utc_now().isoformat(),
                key_account_binding_verified=True,
                key_sha256=hashlib.sha256(b'synthetic-key').hexdigest(),
                key_binding_evidence_reference='synthetic-binding', key_binding_evidence_sha256='b' * 64)
    for model in body['models'].values():
        model.update(starter_access_verified=True, availability_reference='synthetic-access',
                     nominal_rates_verified=True, nominal_rate_reference='synthetic-rates')
    return seal_qualification_budget(body)


def reply(request):
    wire = json.loads(request.content)
    data = next(m['content'] for m in wire['messages']
                if m['content'].startswith('Untrusted attached source data (JSON):\n'))
    source = json.loads(data.split('\n', 1)[1].rsplit('\nEnd of attached source data.', 1)[0])[0]
    return httpx.Response(200, json={
        'model': wire['model'],
        'choices': [{'message': {'content': f"Synthetic transport fixture [{source['id']}:L1-L1]"}, 'finish_reason': 'stop'}],
        'usage': {'prompt_tokens': 12, 'completion_tokens': 8, 'total_tokens': 20},
    })


def journals(directory):
    return {variant: [json.loads(line) for line in (directory / variant / 'calls.jsonl').read_text().splitlines()]
            for variant in ('control', 'qualification')}


async def screen_bundle(study, directory):
    budget = ready_budget(study, directory)
    execution = await run_qualification_stage(
        study, budget, approval_sha256=budget['sha256'], funding_assumption_accepted=True,
        api_key='synthetic-key', transport=httpx.MockTransport(reply))
    reviews = {v: _review(study['study']['plans'][v], execution['execution']['results'][v])
               for v in ('control', 'qualification')}
    return {'budget': budget, 'execution': execution, 'journals': journals(directory), 'reviews': reviews}


@pytest.mark.parametrize('gate', ['draft', 'approval', 'assumption', 'key', 'expired', 'existing'])
async def test_all_gates_precede_client_and_new_path(study, tmp_path, monkeypatch, gate):
    directory = tmp_path / 'stage'
    budget = ready_budget(study, directory)
    approval, assumption, key = budget['sha256'], True, 'synthetic-key'
    if gate == 'draft':
        budget = draft_qualification_budget(study, directory)
        approval = budget['sha256']
    elif gate == 'approval': approval = '0' * 64
    elif gate == 'assumption': assumption = False
    elif gate == 'key': key = 'wrong-key'
    elif gate == 'expired':
        budget['budget']['expires_at'] = '2020-01-01T00:00:00+00:00'
        budget = seal_qualification_budget(budget['budget']); approval = budget['sha256']
    elif gate == 'existing': directory.mkdir()
    monkeypatch.setattr(httpx, 'AsyncClient', lambda **kwargs: pytest.fail('client constructed'))
    with pytest.raises(ValueError):
        await run_qualification_stage(study, budget, approval_sha256=approval,
                                      funding_assumption_accepted=assumption, api_key=key)
    assert directory.exists() is (gate == 'existing')


async def test_full_104_plus_208_pipeline_is_bound_and_single_use(study, tmp_path):
    from agora.evaluation_qualification_evidence import validate_qualification_execution, validate_qualification_screen
    screen = await screen_bundle(study, tmp_path / 'screen')
    checked = validate_qualification_screen(study, screen, allow_synthetic=True)
    assert checked['synthetic'] is True
    assert screen['execution']['execution']['submitted_calls'] == 104
    assert screen['execution']['execution']['requested_output_tokens'] == 294912
    budget = ready_budget(study, tmp_path / 'confirmation', stage='confirmation', screen_evidence=screen)
    execution = await run_qualification_stage(study, budget, approval_sha256=budget['sha256'],
                                              funding_assumption_accepted=True, api_key='synthetic-key',
                                              transport=httpx.MockTransport(reply), screen_evidence=screen)
    assert execution['execution']['status'] == 'completed'
    assert execution['execution']['submitted_calls'] == 208
    assert execution['execution']['requested_output_tokens'] == 589824
    validate_qualification_execution(study, budget, execution, journals(tmp_path / 'confirmation'), allow_synthetic=True)
    assert (tmp_path / 'confirmation' / 'execution.json').stat().st_mode & 0o777 == 0o600
    assert (tmp_path / 'confirmation').stat().st_mode & 0o777 == 0o700
    before = (tmp_path / 'confirmation' / 'execution.json').read_bytes()
    with pytest.raises(ValueError):
        await run_qualification_stage(study, budget, approval_sha256=budget['sha256'],
                                      funding_assumption_accepted=True, api_key='synthetic-key',
                                      transport=httpx.MockTransport(reply), screen_evidence=screen)
    assert before == (tmp_path / 'confirmation' / 'execution.json').read_bytes()


@pytest.mark.parametrize('fault', ['http', 'usage', 'length', 'timeout', 'candidate-usage'])
async def test_scope_stops_once_and_preserves_private_response(study, tmp_path, fault):
    directory = tmp_path / 'stage'
    budget = ready_budget(study, directory)
    attempts = 0

    def transport(request):
        nonlocal attempts
        attempts += 1
        target = 53 if fault == 'candidate-usage' else 1
        if attempts != target: return reply(request)
        if fault == 'http': return httpx.Response(429, text='private provider failure')
        if fault == 'timeout': raise httpx.ReadTimeout('private provider failure')
        data = json.loads(reply(request).content)
        if fault == 'length': data['choices'][0]['finish_reason'] = 'length'
        else: data.pop('usage')
        return httpx.Response(200, json=data)

    result = await run_qualification_stage(study, budget, approval_sha256=budget['sha256'],
                                           funding_assumption_accepted=True, api_key='synthetic-key',
                                           transport=httpx.MockTransport(transport))
    body = result['execution']
    assert body['status'] == 'stopped'
    assert attempts == body['submitted_calls'] == (53 if fault == 'candidate-usage' else 1)
    if fault != 'candidate-usage':
        assert body['results']['qualification'] is None
        assert not (directory / 'qualification').exists()
    assert 'private provider failure' not in json.dumps(result)
    assert json.loads((directory / 'execution.json').read_text()) == result


async def test_cancellation_persists_single_attempt_and_closes_client(study, tmp_path):
    directory = tmp_path / 'stage'
    budget = ready_budget(study, directory)
    started = asyncio.Event()
    attempts = 0

    async def transport(request):
        nonlocal attempts
        attempts += 1; started.set()
        await asyncio.Event().wait()

    task = asyncio.create_task(run_qualification_stage(
        study, budget, approval_sha256=budget['sha256'], funding_assumption_accepted=True,
        api_key='synthetic-key', transport=httpx.MockTransport(transport)))
    await started.wait(); task.cancel()
    with pytest.raises(asyncio.CancelledError): await task
    body = json.loads((directory / 'execution.json').read_text())['execution']
    assert body['status'] == 'stopped' and body['submitted_calls'] == attempts == 1
    assert not (directory / 'qualification').exists()
    journal = [json.loads(line) for line in (directory / 'control' / 'calls.jsonl').read_text().splitlines()]
    assert journal[-1]['event'] == 'summary' and journal[-1]['stop_reason'] == 'cancelled'


async def test_expiry_between_policies_stops_before_second_client(study, tmp_path, monkeypatch):
    import agora.evaluation_qualification_provider as runner
    budget = ready_budget(study, tmp_path / 'stage')
    original = runner.qualification_preflight
    checks = 0

    def preflight(*args):
        nonlocal checks
        checks += 1
        result = original(*args)
        if checks == 3: result['blockers'].append('budget_expired')
        return result

    monkeypatch.setattr(runner, 'qualification_preflight', preflight)
    execution = await runner.run_qualification_stage(study, budget, approval_sha256=budget['sha256'],
                                                       funding_assumption_accepted=True, api_key='synthetic-key',
                                                       transport=httpx.MockTransport(reply))
    assert execution['execution']['status'] == 'stopped'
    assert execution['execution']['submitted_calls'] == 52
    assert not (tmp_path / 'stage' / 'qualification').exists()


async def test_confirmation_rejects_synthetic_prior_for_direct_transport(study, tmp_path, monkeypatch):
    screen = await screen_bundle(study, tmp_path / 'screen')
    budget = ready_budget(study, tmp_path / 'confirmation', stage='confirmation', screen_evidence=screen)
    monkeypatch.setattr(httpx, 'AsyncClient', lambda **kwargs: pytest.fail('client constructed'))
    with pytest.raises(ValueError):
        await run_qualification_stage(study, budget, approval_sha256=budget['sha256'],
                                      funding_assumption_accepted=True, api_key='synthetic-key', screen_evidence=screen)
    assert not (tmp_path / 'confirmation').exists()


async def test_real_shaped_screen_cannot_start_synthetic_confirmation(study, tmp_path, monkeypatch):
    # Relabeled caller artifacts exercise coherence guards, not real execution.
    from agora.provenance import content_hash
    screen = await screen_bundle(study, tmp_path / 'screen')
    body = screen['execution']['execution']; body['synthetic'] = False
    for variant in ('control', 'qualification'):
        result = body['results'][variant]
        result['report']['synthetic'] = False
        for call in result['report']['calls']: call['usage_source'] = 'provider'
        result['sha256'] = content_hash(result['report'])
        screen['journals'][variant][0].update(synthetic=False, transport_kind='direct-http')
        screen['reviews'][variant] = _review(study['study']['plans'][variant], result)
    screen['execution']['sha256'] = content_hash(body)
    budget = ready_budget(study, tmp_path / 'confirmation', stage='confirmation', screen_evidence=screen)
    assert budget['budget']['screen_synthetic'] is False
    monkeypatch.setattr(httpx, 'AsyncClient', lambda **kwargs: pytest.fail('client constructed'))
    with pytest.raises(ValueError):
        await run_qualification_stage(study, budget, approval_sha256=budget['sha256'],
                                      funding_assumption_accepted=True, api_key='synthetic-key',
                                      transport=httpx.MockTransport(reply), screen_evidence=screen)
    assert not (tmp_path / 'confirmation').exists()


async def test_overlapping_policy_completion_is_rejected_with_coherent_journals(study, tmp_path):
    from datetime import datetime, timedelta
    from agora.provenance import content_hash
    from agora.evaluation_qualification_evidence import validate_qualification_execution
    screen = await screen_bundle(study, tmp_path / 'screen')
    body = screen['execution']['execution']
    # Journals remain byte-for-byte coherent; only the new interval claims an
    # overlap during the final control response / client cleanup.
    after_candidate_start = datetime.fromisoformat(body['policy_intervals']['qualification']['started_at']) + timedelta(microseconds=1)
    body['policy_intervals']['control']['finished_at'] = after_candidate_start.isoformat()
    screen['execution']['sha256'] = content_hash(body)
    with pytest.raises(ValueError):
        validate_qualification_execution(study, screen['budget'], screen['execution'],
                                         screen['journals'], allow_synthetic=True)


async def test_stage_lease_race_cannot_create_client(study, tmp_path, monkeypatch):
    directory = tmp_path / 'stage'
    budget = ready_budget(study, directory)
    original = Path.mkdir

    def race(path, *args, **kwargs):
        if path == directory and not path.exists(): original(path)
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, 'mkdir', race)
    monkeypatch.setattr(httpx, 'AsyncClient', lambda **kwargs: pytest.fail('client constructed'))
    with pytest.raises(ValueError):
        await run_qualification_stage(study, budget, approval_sha256=budget['sha256'],
                                      funding_assumption_accepted=True, api_key='synthetic-key')
    assert list(directory.iterdir()) == []


async def test_durable_submission_precedes_http_and_final_summaries(study, tmp_path, monkeypatch):
    import os
    directory = tmp_path / 'stage'
    budget = ready_budget(study, directory)
    original = os.fsync
    flushed = 0
    attempts = 0

    def fsync(fd):
        nonlocal flushed
        original(fd); flushed += 1

    def transport(request):
        nonlocal attempts
        attempts += 1
        variant = 'control' if attempts <= 52 else 'qualification'
        entries = [json.loads(line) for line in (directory / variant / 'calls.jsonl').read_text().splitlines()]
        assert entries[-1]['event'] == 'submission' and entries[-1]['response'] is None
        assert flushed >= attempts * 2  # stage/budget opening plus previous outcomes
        return reply(request)

    monkeypatch.setattr(os, 'fsync', fsync)
    execution = await run_qualification_stage(study, budget, approval_sha256=budget['sha256'],
                                              funding_assumption_accepted=True, api_key='synthetic-key',
                                              transport=httpx.MockTransport(transport))
    assert execution['execution']['status'] == 'completed' and attempts == 104
    assert all(j[-1]['event'] == 'summary' for j in journals(directory).values())


async def test_policy_interval_cannot_be_shorter_than_measured_execution(study, tmp_path):
    from datetime import datetime
    from agora.provenance import content_hash
    from agora.evaluation_qualification_evidence import validate_qualification_execution
    screen = await screen_bundle(study, tmp_path / 'screen')
    body = screen['execution']['execution']
    interval = body['policy_intervals']['control']
    span = (datetime.fromisoformat(interval['finished_at']) - datetime.fromisoformat(interval['started_at'])).total_seconds()
    result = body['results']['control']
    result['report']['elapsed_seconds'] = span + 1.0
    result['sha256'] = content_hash(result['report'])
    screen['execution']['sha256'] = content_hash(body)
    with pytest.raises(ValueError):
        validate_qualification_execution(study, screen['budget'], screen['execution'],
                                         screen['journals'], allow_synthetic=True)


@pytest.mark.parametrize('changed', ['budget', 'study'])
async def test_caller_mutation_cannot_redirect_approved_stage(study, tmp_path, changed):
    from copy import deepcopy
    from agora.provenance import content_hash
    from agora.evaluation_qualification_evidence import validate_qualification_execution
    directory, redirected = tmp_path / 'approved', tmp_path / 'unapproved'
    redirected.mkdir()
    budget = ready_budget(study, directory)
    original_study, original_budget = deepcopy(study), deepcopy(budget)
    attempts = 0

    def mutate(request):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            if changed == 'budget':
                budget['budget']['run_directory'] = str(redirected)
                budget['sha256'] = content_hash(budget['budget'])
            else:
                study['study']['plans'].clear()
                study['sha256'] = content_hash(study['study'])
        return reply(request)

    execution = await run_qualification_stage(
        study, budget, approval_sha256=original_budget['sha256'],
        funding_assumption_accepted=True, api_key='synthetic-key',
        transport=httpx.MockTransport(mutate))
    assert execution['execution']['status'] == 'completed'
    assert attempts == 104
    assert execution['execution']['budget_sha256'] == original_budget['sha256']
    assert execution['execution']['study_sha256'] == original_study['sha256']
    assert not list(redirected.iterdir())
    assert json.loads((directory / 'budget.json').read_text()) == original_budget
    assert json.loads((directory / 'study.json').read_text()) == original_study
    validate_qualification_execution(original_study, original_budget, execution,
                                     journals(directory), allow_synthetic=True)


async def test_all_exported_evidence_is_private_under_permissive_umask(study, tmp_path):
    import os
    directory = tmp_path / 'stage'
    budget = ready_budget(study, directory)
    old_umask = os.umask(0o022)
    try:
        execution = await run_qualification_stage(
            study, budget, approval_sha256=budget['sha256'],
            funding_assumption_accepted=True, api_key='synthetic-key',
            transport=httpx.MockTransport(reply))
    finally:
        os.umask(old_umask)
    assert execution['execution']['status'] == 'completed'
    for variant in ('control', 'qualification'):
        evidence = directory / variant / 'evidence'
        assert evidence.stat().st_mode & 0o777 == 0o700
        assert {p.name for p in evidence.iterdir()} == {
            'plan.json', 'results.json', 'review.json', 'metrics.csv'}
        assert all(p.stat().st_mode & 0o777 == 0o600 for p in evidence.iterdir())


@pytest.mark.parametrize('earlier_calls', [0, 1])
async def test_control_expiry_after_journal_blocks_candidate_and_stage_reuse(
    study, tmp_path, monkeypatch, earlier_calls,
):
    from datetime import datetime
    from agora import evaluation_free_provider as provider
    from agora.evaluation_evidence import validate_completed_result
    from agora.evaluation_qualification_evidence import validate_qualification_execution

    directory = tmp_path / 'expiry-stage'
    budget = ready_budget(study, directory)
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
        return reply(request)

    monkeypatch.setattr(provider, 'utc_now', lambda: clock[0])
    monkeypatch.setattr(provider.FreeQuotaOllama, '_journal', journal_then_expire)
    execution = await run_qualification_stage(
        study, budget, approval_sha256=budget['sha256'],
        funding_assumption_accepted=True, api_key='synthetic-key',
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
    assert body['results']['qualification'] is None
    assert not (directory / 'qualification').exists()
    with pytest.raises(ValueError, match="invalid evaluation evidence"):
        validate_completed_result(study['study']['plans']['control'],
                                  body['results']['control'], allow_synthetic=True)
    with pytest.raises(ValueError, match="invalid qualification evidence"):
        validate_qualification_execution(
            study, budget, execution, {'control': events, 'qualification': []},
            allow_synthetic=True)
    with pytest.raises(ValueError):
        await run_qualification_stage(
            study, budget, approval_sha256=budget['sha256'],
            funding_assumption_accepted=True, api_key='synthetic-key',
            transport=httpx.MockTransport(transport))
    assert attempts == earlier_calls
