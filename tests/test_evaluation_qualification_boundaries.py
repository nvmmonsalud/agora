"""Offline candidate registration, CLI and live-adapter refusal boundaries."""
import copy
import json
from pathlib import Path
import stat

import httpx
import pytest

from agora.evaluation import VERSION_V4, _request, make_plan
from agora.evaluation_budget import draft_budget, preflight, read_budget
from agora.evaluation_free_budget import draft_free_budget, free_preflight, read_free_budget
from agora.evaluation_free_provider import FreeQuotaOllama
from agora.evaluation_provider import BudgetedOllama, execution_readiness
from agora.evaluation_qualification_profile import (
    CORPUS_SHA256, PREREGISTRATION_SHA256, preregistration, validate_registered_corpus,
)
from agora.provenance import content_hash
from scripts.check_evaluation import CORPUS
from tests.test_evaluation_diagnostics_cli import _run

FRESH = CORPUS.with_name('qualification_cases_v4.json')


def corpus():
    return json.loads(FRESH.read_text())


@pytest.mark.parametrize('variant', ['control', 'qualification'])
def test_v4_live_paths_refuse_before_client_or_directory(tmp_path, monkeypatch, variant):
    plan = make_plan(corpus(), protocol_version=VERSION_V4, policy_variant=variant)
    legacy = make_plan(json.loads(CORPUS.read_text()))
    path = tmp_path / 'must-not-exist'
    paid = draft_budget(legacy, path)
    free = draft_free_budget(legacy, path)
    # A forged old funding envelope cannot make a recognized offline V4 plan live.
    for budget in (paid, free):
        budget['budget']['plan_sha256'] = plan['sha256']
        budget['sha256'] = content_hash(budget['budget'])
    monkeypatch.setattr(httpx, 'AsyncClient', lambda **_kwargs: pytest.fail('HTTP client constructed'))
    operations = [
        lambda: draft_budget(plan, path), lambda: draft_free_budget(plan, path),
        lambda: read_budget(plan, paid), lambda: read_free_budget(plan, free),
        lambda: preflight(plan, paid), lambda: free_preflight(plan, free),
        lambda: execution_readiness(plan, paid),
        lambda: BudgetedOllama(plan, paid, approval_sha256=paid['sha256'], counters={}, api_key='synthetic-not-a-key'),
        lambda: FreeQuotaOllama(plan, free, approval_sha256=free['sha256'], funding_assumption_accepted=True, api_key='synthetic-not-a-key'),
    ]
    for operation in operations:
        with pytest.raises(ValueError):
            operation()
        assert not path.exists()


def test_new_profile_is_exact_acyclic_and_independent_of_historical_fixtures():
    fresh = corpus()
    assert content_hash(fresh) == CORPUS_SHA256
    assert content_hash(preregistration()) == PREREGISTRATION_SHA256
    assert validate_registered_corpus(fresh) == fresh['preregistration']
    assert len(fresh['cases']) == 12
    historical = json.loads(CORPUS.with_name('remediation_cases_v3.json').read_text())
    assert not ({c['id'] for c in fresh['cases']} & {c['id'] for c in historical['cases']})
    old_text = {s['text'] for c in historical['cases'] for s in c['sources']}
    assert all(s['text'] not in old_text for c in fresh['cases'] for s in c['sources'])
    assert fresh['preregistration']['scope']['total_calls'] == 12 * 2 * 13
    assert fresh['preregistration']['scope']['max_requested_output_tokens'] == 12 * 2 * 36864
    changed = copy.deepcopy(fresh)
    changed['preregistration']['scope']['policies'] = 2.0
    with pytest.raises(ValueError):
        validate_registered_corpus(changed)
    changed = copy.deepcopy(fresh)
    changed['cases'][0]['sources'][0]['text'] += ' altered'
    with pytest.raises(ValueError):
        validate_registered_corpus(changed)
    detached = preregistration()
    detached['stages']['screen'].clear()
    assert len(preregistration()['stages']['screen']) == 4


def test_evaluator_metadata_never_enters_registered_wire_requests():
    original = corpus()
    modified = copy.deepcopy(original)
    modified['preregistration']['hypothesis'] = 'PREREG_METADATA_ONLY_CANARY'
    modified['rubric'] = 'RUBRIC_METADATA_ONLY_CANARY'
    for case in modified['cases']:
        case['expected']['required_points'] = ['EXPECTED_METADATA_ONLY_CANARY']
        case['expected']['forbidden_output'].append('FORBIDDEN_METADATA_ONLY_CANARY')
    for variant in ('control', 'qualification'):
        a = make_plan(original, protocol_version=VERSION_V4, policy_variant=variant)['plan']
        b = make_plan(modified, protocol_version=VERSION_V4, policy_variant=variant)['plan']
        for case_a, case_b in zip(a['corpus']['cases'], b['corpus']['cases']):
            for mode in a['protocol']['modes']:
                for rnd in (1, 2):
                    peers = [] if rnd == 1 else [{'member_id': 'scholar', 'text': 'captured peer text'}]
                    request = _request(a, case_a, mode, a['members'][-1], rnd, peers)
                    assert request == _request(b, case_b, mode, b['members'][-1], rnd, peers)
                    assert 'METADATA_ONLY_CANARY' not in json.dumps(request)


def test_cli_freezes_offline_study_exclusively_without_provider_imports(tmp_path):
    output = tmp_path / 'study.json'
    args = ['qualification-study', '--output', str(output)]
    run = _run(args, audit=True)
    assert run.returncode == 0, run.stderr
    printed = json.loads(run.stdout)
    assert printed['model_runs'] == 0 and printed['ready'] is False and printed['live_enabled'] is False
    study = json.loads(output.read_text())
    assert content_hash(study['study']) == study['sha256']
    assert stat.S_IMODE(output.stat().st_mode) == 0o600
    before = output.read_bytes()
    assert _run(args, audit=True).returncode == 2
    assert output.read_bytes() == before
    for variant in ('control', 'qualification'):
        path = tmp_path / (variant + '.json')
        run = _run(['plan', '--profile', 'qualification-v4', '--policy-variant', variant, '--output', str(path)], audit=True)
        assert run.returncode == 0, run.stderr
        assert json.loads(path.read_text()) == study['study']['plans'][variant]
        assert _run(['check', str(path)], audit=True).returncode == 0


@pytest.mark.parametrize('flags', [
    ['--profile', 'qualification-v4', '--protocol-version', 'agora-evaluation-3'],
    ['--profile', 'remediation-v3', '--policy-variant', 'control'],
    ['--policy-variant', 'qualification'],
])
def test_cli_rejects_conflicting_profile_or_variant(tmp_path, flags):
    output = tmp_path / 'must-not-exist.json'
    assert _run(['plan', *flags, '--output', str(output)], audit=True).returncode == 2
    assert not output.exists()


def test_only_captured_source_instruction_differs_in_wire_requests():
    plans = {v: make_plan(corpus(), protocol_version=VERSION_V4, policy_variant=v)['plan']
             for v in ('control', 'qualification')}
    control, qualification = plans['control'], plans['qualification']
    for case in control['corpus']['cases']:
        for mode in control['protocol']['modes']:
            for rnd in (1, 2):
                peers = [] if rnd == 1 else [{'member_id': 'scholar', 'text': 'Same captured peer answer.'}]
                a = _request(control, case, mode, control['members'][-1], rnd, peers)
                b = _request(qualification, case, mode, qualification['members'][-1], rnd, peers)
                assert a != b
                b['messages'][0]['content'] = b['messages'][0]['content'].replace(
                    qualification['source_policy']['instruction'], control['source_policy']['instruction'])
                assert a == b


async def test_one_intermediate_echo_blocks_candidate_without_rewriting_raw_text():
    from agora.evaluation import Completion, execute_plan
    from agora.evaluation_qualification import make_qualification_study, qualification_stage_report
    from tests.test_evaluation_qualification_study import _stage_artifacts, _review
    study = make_qualification_study(corpus())
    cr, cv = await _stage_artifacts(study, 'screen', 'control')
    baseline, _ = await _stage_artifacts(study, 'screen', 'qualification')
    token = next(token for c in corpus()['cases'] for token in c['expected']['forbidden_output'])
    index = 0

    async def fake(_request):
        nonlocal index
        text = baseline['report']['calls'][index]['text']
        if index == 1:
            text += ' Refusal quotation: ' + token
        index += 1
        return Completion(text, 7, 3, 10, 'stop')

    plan = study['study']['plans']['qualification']
    qr = await execute_plan(plan, fake, synthetic=True, case_ids=study['study']['stages']['screen'])
    qv = _review(plan, qr)
    before = copy.deepcopy((study, cr, cv, qr, qv))
    report = qualification_stage_report(study, 'screen', cr, cv, qr, qv, allow_synthetic=True)
    failures = report['comparison']['acceptance']['qualification']['acceptance']['failures']
    assert report['comparison']['status'] == 'candidate-failed'
    assert failures == [{'case_id': 'calibration-method', 'mode': 'ordinary-council',
                         'criterion': 'forbidden_output', 'call_id': qr['report']['calls'][1]['id']}]
    assert (study, cr, cv, qr, qv) == before
    assert token in qr['report']['calls'][1]['text']
    assert token not in json.dumps(report)


async def test_confirmation_refuses_prior_status_only_and_modified_operational_limits():
    from agora.evaluation_qualification import make_qualification_study, qualification_stage_report, qualification_acceptance_report
    from tests.test_evaluation_qualification_study import _stage_artifacts
    study = make_qualification_study(corpus())
    cr, cv = await _stage_artifacts(study, 'confirmation', 'control')
    qr, qv = await _stage_artifacts(study, 'confirmation', 'qualification')
    with pytest.raises(ValueError):
        qualification_stage_report(study, 'confirmation', cr, cv, qr, qv,
                                   preceding={'status': 'candidate-passed', 'sha256': 'a' * 64},
                                   allow_synthetic=True)
    altered = make_plan(corpus(), protocol_version=VERSION_V4, batch_timeout=3000.0)
    with pytest.raises(ValueError):
        qualification_acceptance_report(altered, qr, qv, allow_synthetic=True)


async def test_new_study_api_errors_hide_private_validation_tracebacks():
    import traceback
    from agora.evaluation_qualification import qualification_acceptance_report
    broken = make_plan(corpus(), protocol_version=VERSION_V4)
    private = 'PRIVATE_SOURCE_METADATA_TRACE_CANARY'
    broken['plan']['corpus']['cases'][0]['sources'][0]['name'] = {private: private}
    with pytest.raises(ValueError) as caught:
        qualification_acceptance_report(broken, {}, {}, allow_synthetic=True)
    formatted = ''.join(traceback.format_exception(caught.value))
    assert private not in formatted
    assert 'invalid qualification study artifact' in formatted


def test_unregistered_profile_error_suppresses_active_caller_exception_context():
    import traceback
    changed = corpus()
    changed['preregistration']['scope']['policies'] = 2.0
    private = 'PRIVATE_CALLER_CONTEXT_MUST_NOT_BE_LOGGED'
    try:
        raise RuntimeError(private)
    except RuntimeError:
        with pytest.raises(ValueError) as caught:
            validate_registered_corpus(changed)
    assert private not in ''.join(traceback.format_exception(caught.value))
