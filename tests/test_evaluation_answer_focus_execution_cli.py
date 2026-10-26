"""Inspection-only CLI guards for the V5 execution preparation."""
import json
from pathlib import Path
import stat

from tests.test_evaluation_diagnostics_cli import _run
from tests.test_evaluation_answer_focus_evidence import screen_bundle

STUDY = Path(__file__).resolve().parents[1] / 'captures/answer-focus-offline-2026-10-25/study.json'


def test_budget_and_preflight_cli_are_offline_exclusive_and_blocked(tmp_path):
    output, run = tmp_path / 'budget.json', tmp_path / 'must-not-be-created'
    args = ['answer-focus-budget', '--study', str(STUDY), '--stage', 'screen',
            '--run-directory', str(run), '--output', str(output)]
    completed = _run(args, audit=True)
    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout)['ready'] is False
    assert stat.S_IMODE(output.stat().st_mode) == 0o600
    assert not run.exists()
    original = output.read_bytes()
    assert _run(args, audit=True).returncode == 2
    assert output.read_bytes() == original
    completed = _run(['answer-focus-preflight', '--study', str(STUDY), '--budget', str(output)], audit=True)
    assert completed.returncode == 0, completed.stderr
    check = json.loads(completed.stdout)
    assert check['ready'] is False and check['model_calls'] == 0
    assert check['max_calls'] == 156 and check['max_requested_output_tokens'] == 442368
    assert check['account_accessed'] is False
    assert check['screen_synthetic'] is None
    assert 'verification_missing' in check['blockers']
    assert not run.exists()


def test_confirmation_cli_needs_original_screen_evidence(tmp_path):
    output = tmp_path / 'never-created.json'
    completed = _run(['answer-focus-budget', '--study', str(STUDY), '--stage', 'confirmation',
                      '--run-directory', str(tmp_path / 'run'), '--output', str(output)], audit=True)
    assert completed.returncode == 2 and not output.exists()


async def test_acceptance_cli_is_offline_real_default_and_preserves_failed_status(tmp_path):
    from tests.test_evaluation_answer_focus_gates import _stage_artifacts
    study = json.loads(STUDY.read_text())
    plan = study['study']['plans']['answer-focus']
    result, review = await _stage_artifacts(study, 'screen', 'answer-focus')
    paths = {}
    for name, value in [('plan', plan), ('results', result), ('review', review)]:
        paths[name] = tmp_path / (name + '.json')
        paths[name].write_text(json.dumps(value))
    output = tmp_path / 'acceptance.json'
    args = ['answer-focus-acceptance', '--output', str(output)]
    for name, path in paths.items():
        args += ['--' + name, str(path)]
    assert _run(args, audit=True).returncode == 2
    assert not output.exists()
    good = _run(args + ['--allow-synthetic'], audit=True)
    assert good.returncode == 0, good.stderr
    assert json.loads(good.stdout)['status'] == 'passed'
    assert stat.S_IMODE(output.stat().st_mode) == 0o600
    saved = output.read_bytes()
    assert _run(args + ['--allow-synthetic'], audit=True).returncode == 2
    assert output.read_bytes() == saved
    from tests.test_evaluation_answer_focus_gates import _review
    failed = _review(plan, result, source_support='fail')
    paths['review'].write_text(json.dumps(failed))
    output.unlink()
    bad = _run(args + ['--allow-synthetic'], audit=True)
    assert bad.returncode == 1, bad.stderr
    assert json.loads(output.read_text())['acceptance']['status'] == 'failed'
    assert 'Synthetic evidence summary' not in output.read_text() + bad.stdout + bad.stderr


def test_v5_budget_cli_rejects_v4_and_oversized_artifacts(tmp_path):
    bad_study = tmp_path / 'bad-study.json'
    old = STUDY.parents[1] / 'qualification-candidate-2026-10-25' / 'study.json'
    for raw in (old.read_bytes(), b' ' * (32 * 1024 * 1024 + 1)):
        bad_study.write_bytes(raw)
        output, run = tmp_path / 'no-budget.json', tmp_path / 'no-run'
        completed = _run(['answer-focus-budget', '--study', str(bad_study),
                          '--run-directory', str(run), '--output', str(output)], audit=True)
        assert completed.returncode == 2
        assert not output.exists() and not run.exists()



def test_screen_inspection_cli_is_offline_real_default_and_exclusive(screen_bundle, tmp_path):
    _study, bundle = screen_bundle
    source, output = tmp_path / 'screen-bundle.json', tmp_path / 'screen-check.json'
    source.write_text(json.dumps(bundle))
    before = source.read_bytes()
    args = ['answer-focus-screen', '--study', str(STUDY),
            '--screen-evidence', str(source), '--output', str(output)]
    assert _run(args, audit=True).returncode == 2
    assert not output.exists()
    good = _run(args + ['--allow-synthetic'], audit=True)
    assert good.returncode == 0, good.stderr
    checked = json.loads(good.stdout)
    assert checked['status'] == 'candidate-passed' and checked['synthetic'] is True
    assert checked['submitted_calls'] == 156
    assert stat.S_IMODE(output.stat().st_mode) == 0o600
    saved = output.read_bytes()
    assert _run(args + ['--allow-synthetic'], audit=True).returncode == 2
    assert output.read_bytes() == saved and source.read_bytes() == before
    assert 'Synthetic evidence summary' not in output.read_text() + good.stdout


def test_screen_inspection_cli_recomputes_failed_candidate(screen_bundle, tmp_path):
    from agora.provenance import content_hash
    _study, bundle = screen_bundle
    review = bundle['reviews']['answer-focus']
    review['review']['answers'][0]['verdicts']['source_support']['status'] = 'fail'
    review['sha256'] = content_hash(review['review'])
    source, output = tmp_path / 'failed-screen.json', tmp_path / 'must-not-exist.json'
    source.write_text(json.dumps(bundle))
    failed = _run(['answer-focus-screen', '--study', str(STUDY), '--screen-evidence',
                   str(source), '--output', str(output), '--allow-synthetic'], audit=True)
    assert failed.returncode == 2
    assert not output.exists()
