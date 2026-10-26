"""Inspection-only CLI guards for the paired execution preparation."""
import json
from pathlib import Path
import stat

from tests.test_evaluation_diagnostics_cli import _run

STUDY = Path(__file__).resolve().parents[1] / 'captures/qualification-candidate-2026-10-25/study.json'


def test_budget_and_preflight_cli_are_offline_exclusive_and_blocked(tmp_path):
    output, run = tmp_path / 'budget.json', tmp_path / 'must-not-be-created'
    args = ['qualification-budget', '--study', str(STUDY), '--stage', 'screen',
            '--run-directory', str(run), '--output', str(output)]
    completed = _run(args, audit=True)
    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout)['ready'] is False
    assert stat.S_IMODE(output.stat().st_mode) == 0o600
    assert not run.exists()
    original = output.read_bytes()
    assert _run(args, audit=True).returncode == 2
    assert output.read_bytes() == original
    completed = _run(['qualification-preflight', '--study', str(STUDY), '--budget', str(output)], audit=True)
    assert completed.returncode == 0, completed.stderr
    check = json.loads(completed.stdout)
    assert check['ready'] is False and check['model_calls'] == 0
    assert check['max_calls'] == 104 and check['max_requested_output_tokens'] == 294912
    assert check['account_accessed'] is False
    assert check['screen_synthetic'] is None
    assert 'verification_missing' in check['blockers']
    assert not run.exists()


def test_confirmation_cli_needs_original_screen_evidence(tmp_path):
    output = tmp_path / 'never-created.json'
    completed = _run(['qualification-budget', '--study', str(STUDY), '--stage', 'confirmation',
                      '--run-directory', str(tmp_path / 'run'), '--output', str(output)], audit=True)
    assert completed.returncode == 2 and not output.exists()
