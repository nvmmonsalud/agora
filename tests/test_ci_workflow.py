"""The CI workflow's own promises: an ignored advisory expires, and scanners do not hide each other."""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
WORKFLOW = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")

# Each advisory the audit may skip, with the pin it applies to and the condition that makes
# skipping it safe. An entry is removed together with its flag when the pin moves.
IGNORED_ADVISORIES = {
    "CVE-2026-137940": {
        "pin": "Pillow==13.0.0",
        "unused": "ImageMath",
    },
}


def _python_sources():
    for folder in ("agora", "scripts"):
        yield from (ROOT / folder).rglob("*.py")
    yield from (ROOT / name for name in ("app.py", "notify.py", "templates.py", "verify_models.py"))


def test_every_ignored_advisory_is_listed_here_with_its_reason():
    assert set(re.findall(r"--ignore-vuln[ =](\S+)", WORKFLOW)) == set(IGNORED_ADVISORIES)


def test_an_ignored_advisory_does_not_outlive_the_pin_it_was_written_for():
    """Bumping the dependency must force the ignore to be removed, not silently kept."""
    pins = (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
    for advisory, reason in IGNORED_ADVISORIES.items():
        assert reason["pin"] in pins, (
            f"{reason['pin']} is no longer pinned: remove --ignore-vuln {advisory} from "
            "ci.yml and its entry here, then let the audit judge the new version")


def test_the_reason_an_advisory_is_ignored_is_still_true():
    """The flaw is in a module this repository does not use. Using it ends the exemption."""
    for advisory, reason in IGNORED_ADVISORIES.items():
        users = [str(path.relative_to(ROOT)) for path in _python_sources()
                 if reason["unused"] in path.read_text(encoding="utf-8")]
        assert users == [], f"{reason['unused']} is now used, so {advisory} applies: {users}"


def test_one_failing_scanner_does_not_skip_the_others():
    """pip-audit ran first, so its failure skipped the npm audit and the secret scan."""
    security = WORKFLOW[WORKFLOW.index("\n  security:"):]
    for step in ("Scan vendored npm dependencies", "Scan tracked source for secrets"):
        block = security[security.index(f"- name: {step}"):]
        block = block[:block.index("\n      - ", 1)] if "\n      - " in block[1:] else block
        # Either spelling runs the step after an earlier failure; the second also honours a cancel.
        assert re.search(r"^\s+if: (always\(\)|\$\{\{ !cancelled\(\) \}\})$", block, re.MULTILINE), step


def test_the_workflow_runs_on_a_schedule():
    """Advisories are published between pushes; main stayed green for weeks on a stale run."""
    triggers = WORKFLOW[WORKFLOW.index("\non:"):WORKFLOW.index("\npermissions:")]
    assert re.search(r"^\s+schedule:\n\s+- cron: '[^']+'$", triggers, re.MULTILINE)
