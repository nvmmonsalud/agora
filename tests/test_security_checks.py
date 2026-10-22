"""CI wrappers must fail closed and avoid rendering scanner secret values."""
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest


ROOT = Path(__file__).resolve().parents[1]


def load_script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_secret_scan_allows_only_reviewed_exact_finding(monkeypatch, tmp_path, capsys):
    scanner = load_script("check_security")
    monkeypatch.chdir(tmp_path)
    entry = {"type": "Secret Keyword", "hashed_secret": "reviewed", "line_number": 1}  # pragma: allowlist secret (synthetic scanner fixture)
    allow = [{"filename": "fake.py", **entry, "reason": "Synthetic key"}]
    Path(".secrets-allowlist.json").write_text(json.dumps(allow))
    result = SimpleNamespace(returncode=0, stdout=json.dumps({"results": {"fake.py": [entry]}}))
    monkeypatch.setattr(scanner.subprocess, "run", lambda *args, **kwargs: result)
    assert scanner.main() == 0
    entry["hashed_secret"] = "new-finding"  # pragma: allowlist secret (synthetic scanner fixture)
    result.stdout = json.dumps({"results": {"fake.py": [entry]}})
    assert scanner.main() == 1
    output = capsys.readouterr().out
    assert "Potential secret: fake.py:1" in output
    assert "new-finding" not in output


@pytest.mark.parametrize("result", [
    SimpleNamespace(returncode=1, stdout="private-value", stderr="private-value"),
    SimpleNamespace(returncode=0, stdout="invalid-private-value"),
])
def test_secret_scanner_errors_fail_closed_without_raw_output(monkeypatch, result, capsys):
    scanner = load_script("check_security")
    monkeypatch.setattr(scanner.subprocess, "run", lambda *args, **kwargs: result)
    assert scanner.main() == 1
    assert "private-value" not in capsys.readouterr().out


@pytest.mark.parametrize("xml, expected", [
    ('<testsuites><testsuite><testcase name="executed"/></testsuite></testsuites>', 0),
    ('<testsuites><testsuite><testcase name="missing"><skipped/></testcase></testsuite></testsuites>', 1),
    ('<testsuites><testsuite/></testsuites>', 1),
])
def test_junit_guard_rejects_skips_and_empty_suites(monkeypatch, tmp_path, xml, expected):
    checker = load_script("check_test_results")
    report = tmp_path / "results.xml"
    report.write_text(xml)
    monkeypatch.setattr(checker.sys, "argv", ["check_test_results.py", str(report)])
    assert checker.main() == expected
