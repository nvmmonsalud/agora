"""Fresh-process CLI regression guards for the V3 archive replay oracle.

Why this file exists: the oracle's fatal defect in its first review round was invisible
in-process. `agora.evaluation` pulls in `asyncio` and, transitively, `socket`/`ssl`; the
forbidden-module baseline was taken before those imports, so a genuinely fresh process
refused every valid replay while the pytest suite stayed green, because the test module
had already imported half the application before importing the script.

No in-process test can catch that class of defect. These tests therefore invoke the CLI
as a real subprocess, from the repository root, exactly as an operator would.

Synthetic fixtures only: a passing run here proves plumbing, never the 2026-10-25 study.
"""

import asyncio
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest

from agora.evaluation import Completion, VERSION_V3, execute_plan, make_plan

ROOT = Path(__file__).resolve().parents[1]
V3_CORPUS = ROOT / "evaluation" / "remediation_cases_v3.json"
CONTRACT_VERSION = "agora-v3-archive-replay-1"

# An audit hook that aborts on the boundaries the tool claims never to cross. Running the
# CLI under this proves the offline claim in a real process instead of asserting it.
AUDIT = r"""
import runpy, sys
from pathlib import Path

def guard(event, args):
    if event in ('socket.connect', 'socket.getaddrinfo', 'socket.gethostbyname',
                 'socket.__new__', 'socket.bind', 'socket.sendto', 'socket.sendmsg',
                 'sqlite3.connect'):
        raise RuntimeError('offline boundary crossed: ' + event)
    if event == 'open' and isinstance(args[0], (str, bytes)):
        path = Path(args[0].decode() if isinstance(args[0], bytes) else args[0])
        if path.name in ('.env', 'auth.json') or path.name.startswith('.env.') \
                or path.suffix in ('.db', '.sqlite', '.sqlite3'):
            raise RuntimeError('protected file access: ' + path.name)

sys.addaudithook(guard)

# Prove the hook is live before trusting a pass: creating a UDP socket must be blocked.
# Without this, a silently inactive guard would make the test vacuous.
import socket as _socket
try:
    _socket.socket(_socket.AF_INET, _socket.SOCK_DGRAM)
except RuntimeError:
    pass
else:
    raise SystemExit('guard inactive: socket creation was not blocked')

sys.argv = ['scripts.replay_v3_archive', *sys.argv[1:]]
runpy.run_module('scripts.replay_v3_archive', run_name='__main__')
"""


def _run(arguments, *, audit=False):
    command = ([sys.executable, "-c", AUDIT] if audit
               else [sys.executable, "-m", "scripts.replay_v3_archive"])
    return subprocess.run(command + [str(a) for a in arguments], cwd=str(ROOT),
                          capture_output=True, text=True, timeout=120)


@pytest.fixture
def artifacts(tmp_path):
    corpus = json.loads(V3_CORPUS.read_text(encoding="utf-8"))
    case_id = corpus["cases"][0]["id"]
    plan = make_plan(corpus, protocol_version=VERSION_V3)

    async def complete(_request):
        return Completion("Synthetic answer.", 3, 2, 5, "stop")

    result = asyncio.run(
        execute_plan(plan, complete, synthetic=True, case_ids=[case_id])
    )

    archive = tmp_path / "archive"
    archive.mkdir()
    plan_path, results_path = archive / "plan.json", archive / "results.json"
    plan_path.write_text(json.dumps(plan), encoding="utf-8")
    results_path.write_text(json.dumps(result), encoding="utf-8")
    return plan_path, results_path


def _expectations(tmp_path, *, plan_path=None, calls=13):
    document = {"version": CONTRACT_VERSION, "basis": "fresh-process fixture",
                "expected": {"aggregate": {"populations.all_calls": calls}}}
    if plan_path is not None:
        digest = hashlib.sha256(Path(plan_path).read_bytes()).hexdigest()
        document["expected"]["canary"] = {
            "populations.all_calls": calls,
            "input.plan_sha256": digest,
        }
    path = tmp_path / "expected.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def _arguments(plan_path, results_path, expectations_path, output_path, *, synthetic=True):
    arguments = ["--canary-plan", plan_path, "--canary-results", results_path,
                 "--expectations", expectations_path, "--output", output_path]
    if synthetic:
        arguments.append("--allow-synthetic")
    return arguments


def test_fresh_process_reproduces_a_valid_replay(artifacts, tmp_path):
    """The regression guard: a valid replay must not refuse in a clean interpreter."""
    plan_path, results_path = artifacts
    expectations = _expectations(tmp_path, plan_path=plan_path)
    output = tmp_path / "private" / "receipt.json"

    completed = _run(_arguments(plan_path, results_path, expectations, output))

    assert completed.returncode == 0, completed.stderr
    assert "forbidden module" not in completed.stderr
    receipt = json.loads(output.read_text(encoding="utf-8"))
    assert receipt["replayed"] is True
    assert receipt["synthetic"] is True
    assert receipt["plan_pinned"] is True
    assert receipt["model_calls"] == 0
    assert receipt["m4"] == "hold"


def test_fresh_process_reports_an_unpinned_plan_as_a_mismatch(artifacts, tmp_path):
    plan_path, results_path = artifacts
    expectations = _expectations(tmp_path, plan_path=None)
    output = tmp_path / "private" / "receipt.json"

    completed = _run(_arguments(plan_path, results_path, expectations, output))

    assert completed.returncode == 3, completed.stderr
    receipt = json.loads(output.read_text(encoding="utf-8"))
    assert receipt["replayed"] is False
    assert receipt["plan_pinned"] is False
    assert any(m["path"] == "input.plan_sha256" for m in receipt["mismatches"])


def test_fresh_process_requires_explicit_synthetic_opt_in(artifacts, tmp_path):
    plan_path, results_path = artifacts
    expectations = _expectations(tmp_path, plan_path=plan_path)
    output = tmp_path / "private" / "receipt.json"

    completed = _run(_arguments(plan_path, results_path, expectations, output,
                                synthetic=False))

    assert completed.returncode == 2
    # The refusal surfaces through the shared artifact validation, so the message is the
    # generic "rejected by existing validation"; what matters is that it refuses and
    # writes nothing.
    assert completed.stderr.startswith("refused:")
    assert not output.exists()


def test_fresh_process_never_crosses_the_offline_boundary(artifacts, tmp_path):
    """Proves the offline claim under an audit hook, in a real process."""
    plan_path, results_path = artifacts
    expectations = _expectations(tmp_path, plan_path=plan_path)
    output = tmp_path / "private" / "receipt.json"

    completed = _run(_arguments(plan_path, results_path, expectations, output), audit=True)

    assert "offline boundary crossed" not in completed.stderr
    assert "protected file access" not in completed.stderr
    assert completed.returncode == 0, completed.stderr
    assert output.exists()
