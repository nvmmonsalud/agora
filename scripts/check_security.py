"""Fail CI on detected secrets, without printing their values.

Scan tracked source only. Vendored minified assets have upstream integrity
records and dependency auditing; random strings in these assets are not keys.
"""
import json
from pathlib import Path
import subprocess
import sys


def main() -> int:
    result = subprocess.run([
        sys.executable, "-m", "detect_secrets", "scan",
        "--exclude-files", r"^\.secrets-allowlist\.json$|^agora/static/(marked-18\.1\.1\.js|purify-3\.4\.17\.min\.js|highlight-11\.12\.0\.min\.js|highlight-github-dark-11\.12\.0\.min\.css|vendor-manifest\.json|package-lock\.json)$",
    ], capture_output=True, text=True)
    if result.returncode:
        print("Secret scanner failed to execute; check scanner installation.")
        return 1
    try:
        findings = json.loads(result.stdout)["results"]
    except (ValueError, KeyError):
        print("Secret scanner returned invalid output.")
        return 1
    # Exact reviewed findings only: a changed secret value is always a new alert.
    allowed = {
        (entry["filename"], entry["type"], entry["hashed_secret"])
        for entry in json.loads(Path(".secrets-allowlist.json").read_text())
    }
    findings = {
        filename: [entry for entry in entries
                   if (filename, entry["type"], entry["hashed_secret"]) not in allowed]
        for filename, entries in findings.items()
    }
    findings = {filename: entries for filename, entries in findings.items() if entries}
    if findings:
        # Paths and line numbers only, never secret material or scanner stderr.
        for filename, entries in sorted(findings.items()):
            for entry in entries:
                print(f"Potential secret: {filename}:{entry['line_number']} ({entry['type']})")
        return 1
    print("Secret scan passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
