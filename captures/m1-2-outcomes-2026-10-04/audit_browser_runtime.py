"""Audit exact installed browser-test packages, not guessed latest versions."""
import concurrent.futures
import importlib.metadata
import json
import sys
from pathlib import Path
import urllib.request


def fetch(url):
    with urllib.request.urlopen(url, timeout=30) as response:
        return json.load(response)


packages = sorted([{"name":distribution.metadata["Name"], "version":distribution.version}
                   for distribution in importlib.metadata.distributions()], key=lambda item:item["name"].lower())
request = urllib.request.Request("https://api.osv.dev/v1/querybatch",
    data=json.dumps({"queries":[{"package":{"name":p["name"], "ecosystem":"PyPI"}, "version":p["version"]} for p in packages]}).encode(),
    headers={"Content-Type":"application/json"})
with urllib.request.urlopen(request, timeout=45) as response:
    osv = json.load(response)["results"]
assert len(osv) == len(packages)
assert all(isinstance(result, dict) and "error" not in result for result in osv), osv
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
    pypi = list(pool.map(lambda p:fetch(f"https://pypi.org/pypi/{p['name']}/{p['version']}/json"), packages))
for package, osvf, pypif in zip(packages, osv, pypi):
    package["osv_ids"] = [item["id"] for item in osvf.get("vulns", [])]
    package["pypi_ids"] = [item.get("id") for item in pypif.get("vulnerabilities", [])]
    package["yanked"] = any(item.get("yanked") for item in pypif.get("urls", []))
report = {"scope":"exact installed packages in the Python environment executing this audit; excludes CDN assets",
          "checked_packages":len(packages), "skipped":0, "packages":packages,
          "known_advisories":sum(len(p["osv_ids"])+len(p["pypi_ids"]) for p in packages)}
Path(__file__).with_name(sys.argv[1] if len(sys.argv) > 1 else "browser-runtime-audit.json").write_text(json.dumps(report, indent=2)+"\n")
print(json.dumps(report, indent=2))
assert report["known_advisories"] == 0
assert not any(p["yanked"] for p in packages)
