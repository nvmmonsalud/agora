"""Verify reviewer regressions against pinned pre-fix and current shipped UI.

Extract HTML statically (never import app or initialize its DB/credentials).
Execute the actual script in the offline Node DOM/API harness. Artifacts contain
only dummy capabilities from the harness, never a running server launch token.
"""
import ast
import json
import re
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CAPTURE = Path(__file__).resolve().parent
SCRATCH = Path.home() / ".hermes/cache/scratch"
BASE = "6badcb2"
REGRESSIONS = {
    "stale_observer_poll", "stale_observer_session", "stale_observer_votes",
    "reopen_blocks_duplicate_dispatch", "metric_fallback_survives_reset",
    "live_budget_skip_r1", "live_budget_skip_r2", "stale_foreground_quota",
}


def script(source):
    tree = ast.parse(source)
    for statement in tree.body:
        if isinstance(statement, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "HTML"
            for target in statement.targets
        ):
            html = ast.literal_eval(statement.value)
            blocks = re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", html, re.S)
            return max(blocks, key=len)
    raise AssertionError("actual HTML not found")


def run(source, name):
    with tempfile.TemporaryDirectory(dir=SCRATCH, prefix="agora-ui-review-") as folder:
        path = Path(folder) / "actual-inline.js"
        path.write_text(script(source))
        result = subprocess.run(
            ["node", str(ROOT / "tests/node/ui_behavior.js"), str(path)],
            cwd=ROOT, capture_output=True, text=True, timeout=120,
        )
    payload = json.loads(result.stdout)
    payload["source"] = name
    payload["node_exit_code"] = result.returncode
    (CAPTURE / (name + "-behavior.json")).write_text(json.dumps(payload, indent=2) + "\n")
    return payload


def main():
    base_source = subprocess.run(
        ["git", "show", BASE + ":app.py"], cwd=ROOT,
        capture_output=True, text=True, check=True,
    ).stdout
    base = run(base_source, "ui-review-base")
    current = run((ROOT / "app.py").read_text(), "ui-review-green")
    failures = {case["name"] for case in base["scenarios"] if not case["passed"]}
    assert base["node_exit_code"] == 1 and failures == REGRESSIONS, failures
    assert current["node_exit_code"] == 0
    assert all(case["passed"] for case in current["scenarios"]), current
    assert {case["name"] for case in base["scenarios"]} == {
        case["name"] for case in current["scenarios"]
    }
    print(json.dumps({"base": BASE, "red_regressions": len(failures),
                      "green_scenarios": len(current["scenarios"]),
                      "live_provider_calls": 0, "telegram_sends": 0}))


if __name__ == "__main__":
    main()
