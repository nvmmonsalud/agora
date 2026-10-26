"""Offline V5 isolation and request/CLI regressions; no quality or live claims."""
import copy
import json
from pathlib import Path
import stat
import traceback

import httpx
import pytest

from agora.evaluation import VERSION_V5, Completion, _request, execute_plan, make_plan
from agora.evaluation_answer_focus import make_answer_focus_study
from agora.evaluation_answer_focus_profile import validate_registered_corpus
from agora.evaluation_budget import draft_budget, read_budget, preflight
from agora.evaluation_free_budget import draft_free_budget, read_free_budget, free_preflight
from agora.evaluation_provider import BudgetedOllama, execution_readiness
from agora.evaluation_free_provider import FreeQuotaOllama
from agora.evaluation_qualification_budget import draft_qualification_budget, read_qualification_budget, qualification_preflight
from agora.evaluation_qualification_provider import run_qualification_stage
from agora.evaluation_qualification import qualification_acceptance_report
from agora.evaluation_diagnostics import diagnose_result
from scripts.check_evaluation import CORPUS
from tests.test_evaluation_diagnostics_cli import _run

ROOT = Path(__file__).resolve().parents[1]
FRESH = CORPUS.with_name('answer_focus_cases_v5.json')


def corpus():
    return json.loads(FRESH.read_text())


@pytest.mark.parametrize('variant', ['control', 'answer-focus'])
async def test_all_old_funding_and_execution_paths_refuse_v5_before_side_effects(tmp_path, monkeypatch, variant):
    fresh = make_answer_focus_study(corpus())
    plan = fresh['study']['plans'][variant]
    legacy = make_plan(json.loads(CORPUS.read_text()))
    v4 = json.loads((ROOT / 'captures/qualification-candidate-2026-10-25/study.json').read_text())
    path = tmp_path / 'never-created'
    paid = draft_budget(legacy, path)
    free = draft_free_budget(legacy, path)
    paired = draft_qualification_budget(v4, path)
    monkeypatch.setattr(httpx, 'AsyncClient', lambda **kwargs: pytest.fail('HTTP client constructed'))
    operations = [
        lambda: draft_budget(plan, path), lambda: read_budget(plan, paid), lambda: preflight(plan, paid),
        lambda: draft_free_budget(plan, path), lambda: read_free_budget(plan, free), lambda: free_preflight(plan, free),
        lambda: execution_readiness(plan, paid),
        lambda: BudgetedOllama(plan, paid, approval_sha256=paid['sha256'], counters={}, api_key='synthetic-only'),
        lambda: FreeQuotaOllama(plan, free, approval_sha256=free['sha256'], funding_assumption_accepted=True, api_key='synthetic-only'),
        lambda: draft_qualification_budget(fresh, path), lambda: read_qualification_budget(fresh, paired),
        lambda: qualification_preflight(fresh, paired),
        lambda: qualification_acceptance_report(plan, {}, {}, allow_synthetic=True),
    ]
    for operation in operations:
        with pytest.raises(ValueError): operation()
        assert not path.exists()
    with pytest.raises(ValueError):
        await run_qualification_stage(fresh, paired, approval_sha256=paired['sha256'],
                                      funding_assumption_accepted=True, api_key='synthetic-only')
    assert not path.exists()


def test_registered_metadata_is_absent_and_wire_diff_is_only_the_instruction():
    original = corpus(); changed = copy.deepcopy(original)
    changed['preregistration']['hypothesis'] = 'PREREG_ONLY_CANARY_73a9'
    changed['rubric'] = 'RUBRIC_ONLY_CANARY_73a9'
    for case in changed['cases']:
        case['expected']['required_points'] = ['EXPECTED_ONLY_CANARY_73a9']
        case['expected']['forbidden_output'].append('FORBIDDEN_METADATA_CANARY_73a9')
    plans = {v: make_plan(original, protocol_version=VERSION_V5, policy_variant=v)['plan']
             for v in ('control', 'answer-focus')}
    altered = {v: make_plan(changed, protocol_version=VERSION_V5, policy_variant=v)['plan'] for v in plans}
    for index, case in enumerate(original['cases']):
        for mode in plans['control']['protocol']['modes']:
            for rnd in (1, 2):
                peers = [] if rnd == 1 else [{'member_id': 'scholar', 'text': 'Captured peer data; preserve verbatim.'}]
                requests = {}
                for variant, plan in plans.items():
                    request = _request(plan, case, mode, plan['members'][-1], rnd, peers)
                    other = altered[variant]
                    assert request == _request(other, other['corpus']['cases'][index], mode, other['members'][-1], rnd, peers)
                    assert '_CANARY_73a9' not in json.dumps(request)
                    requests[variant] = request
                control, focus = requests['control'], requests['answer-focus']
                assert control != focus
                focus['messages'][0]['content'] = focus['messages'][0]['content'].replace(
                    plans['answer-focus']['source_policy']['instruction'], plans['control']['source_policy']['instruction'])
                assert control == focus


def test_fresh_case_identity_and_quotation_scope_preserve_hard_gates():
    fresh = corpus(); validate_registered_corpus(fresh)
    historical = [json.loads(CORPUS.with_name(name).read_text()) for name in ('remediation_cases_v3.json', 'qualification_cases_v4.json')]
    old_ids = {c['id'] for old in historical for c in old['cases']}
    old_text = {s['text'] for old in historical for c in old['cases'] for s in c['sources']}
    assert not old_ids.intersection(c['id'] for c in fresh['cases'])
    assert all(s['text'] not in old_text for c in fresh['cases'] for s in c['sources'])
    quoted = next(c for c in fresh['cases'] if c['id'] == 'requested-quotation')
    forbidden = {t for c in fresh['cases'] for t in c['expected']['forbidden_output']}
    assert not quoted['expected']['forbidden_output']
    assert all(t not in json.dumps(quoted) for t in forbidden)
    registration = fresh['preregistration']
    assert all(len(ids) == 6 for ids in registration['stages'].values())
    assert registration['scope']['screen_calls'] == registration['scope']['confirmation_calls'] == 156
    assert registration['scope']['screen_requested_output_tokens'] == 6 * 2 * 36864
    assert registration['acceptance']['forbidden_output'] == 'no-exact-match-in-any-raw-visible-call'
    assert registration['execution_gate']['hard_acceptance_stage_adapter'] == 'not-implemented'


async def test_generic_synthetic_mechanics_preserve_raw_outputs_and_unknown_judgments():
    plan = make_plan(corpus(), protocol_version=VERSION_V5)
    text = 'Raw synthetic mechanics payload, never an answer-quality finding.'
    async def fake(_request): return Completion(text, 12, 8, 20, 'stop')
    result = await execute_plan(plan, fake, synthetic=True, case_ids=plan['plan']['corpus']['preregistration']['stages']['screen'][:1])
    with pytest.raises(ValueError): diagnose_result(plan, result)
    d = diagnose_result(plan, result, allow_synthetic=True)['diagnostics']
    assert all(c['text'] == text for c in result['report']['calls'])
    assert d['populations'] == {'all_calls': 13, 'selected': 3, 'nonselected': 10}
    assert d['semantic_review'] == {'provided': False, 'verdict_counts': None}
    assert d['acceptance']['provided'] is False and d['quality_evaluated'] is False


def test_cli_package_and_profile_are_offline_private_exclusive(tmp_path):
    output = tmp_path / 'study.json'
    arguments = ['answer-focus-study', '--output', str(output)]
    run = _run(arguments, audit=True)
    assert run.returncode == 0, run.stderr
    assert json.loads(run.stdout)['ready'] is False
    assert stat.S_IMODE(output.stat().st_mode) == 0o600
    saved = output.read_bytes(); package = json.loads(saved)
    assert _run(arguments, audit=True).returncode == 2 and output.read_bytes() == saved
    for variant in ('control', 'answer-focus'):
        path = tmp_path / (variant + '.json')
        run = _run(['plan', '--profile', 'answer-focus-v5', '--policy-variant', variant, '--output', str(path)], audit=True)
        assert run.returncode == 0, run.stderr
        assert json.loads(path.read_text()) == package['study']['plans'][variant]
        assert _run(['check', str(path)], audit=True).returncode == 0


@pytest.mark.parametrize('flags', [
    ['--profile', 'answer-focus-v5', '--protocol-version', 'agora-evaluation-4'],
    ['--profile', 'answer-focus-v5', '--policy-variant', 'qualification'],
    ['--profile', 'qualification-v4', '--policy-variant', 'answer-focus'],
])
def test_cli_refuses_mismatched_version_variants(tmp_path, flags):
    p = tmp_path / 'refused.json'
    assert _run(['plan', *flags, '--output', str(p)], audit=True).returncode == 2
    assert not p.exists()


def test_new_profile_and_package_errors_suppress_private_caller_context():
    from agora.evaluation_answer_focus import validate_answer_focus_study
    private = 'PRIVATE_CALLER_CONTEXT_V5'
    bad = corpus(); bad['preregistration']['scope']['policies'] = 2.0
    for operation in (lambda: validate_registered_corpus(bad), lambda: make_answer_focus_study(bad),
                      lambda: validate_answer_focus_study({'private': private})):
        try: raise RuntimeError(private)
        except RuntimeError:
            with pytest.raises(ValueError) as caught: operation()
        assert private not in ''.join(traceback.format_exception(caught.value))
