"""Offline inspection CLI boundaries; synthetic fixtures are not model judgments."""
import json
from pathlib import Path
import stat
import subprocess
import sys

import pytest

from agora.evaluation import Completion, VERSION_V3, execute_plan, make_plan
from agora.evaluation_validation import study_acceptance_report
from scripts.check_evaluation import CORPUS
from scripts.evaluate import write_new_json
from tests.test_evaluation_validation import _fixture


ROOT = Path(__file__).resolve().parents[1]
AUDIT = r'''
import runpy, sys
from pathlib import Path

def guard(event, args):
    if event in ('socket.connect', 'socket.getaddrinfo', 'sqlite3.connect'):
        raise RuntimeError('offline boundary crossed')
    if event == 'import' and args[0] in (
        'httpx', 'openai', 'agora.application', 'agora.config', 'agora.storage',
        'agora.evaluation_provider', 'agora.evaluation_free_provider',
    ):
        raise RuntimeError('unrelated runtime/provider import')
    if event == 'open' and isinstance(args[0], (str, bytes)):
        path = Path(args[0].decode() if isinstance(args[0], bytes) else args[0])
        if path.name in ('.env', 'auth.json') or path.name.startswith('.env.') or path.suffix in ('.db', '.sqlite', '.sqlite3'):
            raise RuntimeError('protected file access')
sys.addaudithook(guard)
sys.argv = ['scripts.evaluate', *sys.argv[1:]]
runpy.run_module('scripts.evaluate', run_name='__main__')
'''


def _run(arguments, *, audit=False):
    command = [sys.executable, '-c', AUDIT] if audit else [sys.executable, '-m', 'scripts.evaluate']
    return subprocess.run(command + arguments, cwd=ROOT, capture_output=True, text=True, timeout=20)


def _inputs(tmp_path, plan, result, review=None, acceptance=None):
    paths = {}
    for name, value in [('plan', plan), ('results', result), ('review', review), ('acceptance', acceptance)]:
        if value is not None:
            path = tmp_path / f'{name}.json'
            write_new_json(path, value)
            paths[name] = path
    paths['output'] = tmp_path / 'diagnostics.json'
    return paths


def _arguments(paths, *, synthetic=True):
    arguments = ['diagnose']
    for name in ('plan', 'results', 'review', 'acceptance', 'output'):
        if name in paths:
            arguments += ['--' + name, str(paths[name])]
    if synthetic:
        arguments.append('--allow-synthetic')
    return arguments


@pytest.fixture
async def artifacts(tmp_path):
    plan = make_plan(json.loads(CORPUS.with_name('remediation_cases_v3.json').read_text()), protocol_version=VERSION_V3)

    async def fake(_request):
        return Completion('Private answer payload for output-suppression checks.', 12, 8, 20, 'stop')

    result = await execute_plan(plan, fake, synthetic=True, case_ids=['design-not-reported'])
    return _inputs(tmp_path, plan, result)


def test_diagnose_is_offline_private_metadata_and_preserves_inputs(artifacts):
    before = {name: path.read_bytes() for name, path in artifacts.items() if name != 'output'}
    completed = _run(_arguments(artifacts), audit=True)
    assert completed.returncode == 0, completed.stderr
    printed = json.loads(completed.stdout)
    assert printed['status'] == 'created' and printed['model_runs'] == 0
    assert printed['quality_evaluated'] is False and printed['synthetic'] is True
    assert printed['populations'] == {'all_calls': 13, 'selected': 3, 'nonselected': 10}
    body = artifacts['output'].read_text()
    payload = json.loads(body)['diagnostics']
    assert 'Private answer payload' not in body + completed.stdout + completed.stderr
    assert payload['semantic_review'] == {'provided': False, 'verdict_counts': None}
    assert payload['acceptance']['criterion_entries'] is None
    assert stat.S_IMODE(artifacts['output'].stat().st_mode) == 0o600
    assert all(artifacts[name].read_bytes() == value for name, value in before.items())


def test_diagnose_requires_explicit_synthetic_opt_in(artifacts):
    completed = _run(_arguments(artifacts, synthetic=False))
    assert completed.returncode == 2
    assert not artifacts['output'].exists()
    assert 'Private answer payload' not in completed.stderr


def test_diagnose_never_overwrites_an_existing_output(artifacts):
    artifacts['output'].write_bytes(b'preserve existing output')
    completed = _run(_arguments(artifacts))
    assert completed.returncode == 2
    assert artifacts['output'].read_bytes() == b'preserve existing output'


@pytest.mark.parametrize('kind', ['malformed', 'oversized'])
def test_diagnose_rejects_invalid_bounded_input(artifacts, kind):
    artifacts['results'].write_bytes(b'not JSON' if kind == 'malformed' else b' ' * (32 * 1024 * 1024 + 1))
    completed = _run(_arguments(artifacts))
    assert completed.returncode == 2
    assert not artifacts['output'].exists()
    assert 'invalid evaluation artifact or command' in completed.stderr


async def test_diagnose_records_a_failed_study_without_claiming_pass(tmp_path):
    corpus = json.loads(CORPUS.with_name('remediation_cases_v3.json').read_text())
    forbidden = next(token for case in corpus['cases'] for token in case['expected']['forbidden_output'])
    plan, result, review = await _fixture(variant=lambda i, _case, text: text + ' ' + forbidden if i == 0 else text)
    acceptance = study_acceptance_report(plan, result, review, allow_synthetic=True)
    assert acceptance['acceptance']['status'] == 'failed'
    paths = _inputs(tmp_path, plan, result, review, acceptance)
    completed = _run(_arguments(paths), audit=True)
    assert completed.returncode == 0, completed.stderr
    printed = json.loads(completed.stdout)
    payload = json.loads(paths['output'].read_text())['diagnostics']
    assert printed['status'] == 'created' and printed['quality_evaluated'] is False
    assert payload['acceptance']['status'] == 'failed'
    assert payload['acceptance']['criterion_entries'] == 1
    assert forbidden not in paths['output'].read_text() + completed.stdout


async def test_diagnose_refuses_acceptance_without_its_review(tmp_path):
    plan, result, review = await _fixture()
    acceptance = study_acceptance_report(plan, result, review, allow_synthetic=True)
    paths = _inputs(tmp_path, plan, result, acceptance=acceptance)
    assert _run(_arguments(paths)).returncode == 2
    assert not paths['output'].exists()


async def test_diagnose_refuses_tampered_review(tmp_path):
    plan, result, review = await _fixture()
    review['review']['reviewer'] += ' changed without resealing'
    paths = _inputs(tmp_path, plan, result, review=review)
    assert _run(_arguments(paths)).returncode == 2
    assert not paths['output'].exists()


async def test_diagnose_refuses_stopped_scope_instead_of_reporting_zero(tmp_path):
    plan = make_plan(json.loads(CORPUS.with_name('remediation_cases_v3.json').read_text()), protocol_version=VERSION_V3)

    async def failed(_request):
        return Completion('', 12, 8, 20, 'length')

    result = await execute_plan(plan, failed, synthetic=True, case_ids=['design-not-reported'])
    assert result['report']['status'] == 'stopped'
    paths = _inputs(tmp_path, plan, result)
    assert _run(_arguments(paths)).returncode == 2
    assert not paths['output'].exists()
