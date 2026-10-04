"""Verify declared M1.2 evidence counts without importing the application."""
import json
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
CAPTURE = Path(__file__).resolve().parent


def main():
    summary = json.loads((CAPTURE / "verification-summary.json").read_text())
    tree = ET.parse(CAPTURE / "test-results.xml")
    suites = list(tree.getroot().iter("testsuite"))
    totals = {key: sum(int(s.attrib.get(key, 0)) for s in suites)
              for key in ("tests", "failures", "errors", "skipped")}
    assert totals == summary["pytest"] == {
        "tests": 303, "failures": 0, "errors": 0, "skipped": 0,
    }, totals
    cases = list(tree.getroot().iter("testcase"))
    assert len(cases) == totals["tests"]
    assert len({(c.attrib["classname"], c.attrib["name"]) for c in cases}) == len(cases)
    reviewed = [c for c in cases if c.attrib["classname"].endswith("test_m1_2_backend_review")]
    assert len(reviewed) == summary["backend_review_cases"] == 20
    for path, key in [
        (CAPTURE / "http-smoke.json", "m1_2_http_checks"),
        (CAPTURE / "browser-journey.json", "actual_browser_checks"),
        (ROOT / "captures/m1-1-security-2026-10-04/http-smoke.json", "m1_1_http_checks"),
    ]:
        report = json.loads(path.read_text())
        assert len(report["checks"]) == summary[key], (path, len(report["checks"]))
        assert len({json.dumps(c, sort_keys=True) for c in report["checks"]}) == len(report["checks"])
        assert report["live_database_hashes_unchanged"] and report["scratch_server_stopped"]
        assert report["live_provider_calls"] == report["telegram_sends"] == 0
    for filename, key in [("app-runtime-audit.json", "app_audit_packages"),
                          ("browser-runtime-audit.json", "optional_browser_audit_packages")]:
        audit = json.loads((CAPTURE / filename).read_text())
        assert audit["checked_packages"] == len(audit["packages"]) == summary[key]
        assert audit["skipped"] == 0
        assert all(not p["osv_ids"] and not p["pypi_ids"] and not p["yanked"] for p in audit["packages"])
    ui = json.loads((CAPTURE / "ui-review-green-behavior.json").read_text())
    assert len(ui["scenarios"]) == summary["ui_review_green_node_scenarios"] == 21
    assert all(case["passed"] for case in ui["scenarios"])
    assert summary["backend_independent_review"] == summary["integrated_ui_review"] == "reconciled"
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
