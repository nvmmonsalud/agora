# M1.3 voting evidence — 2026-10-04

Reviewed feature code: `c87086787bfd7fd61392f633e65c0748dd3edd00` on
`fix/agora-m1-3-ballot-parity`, based on merged M1.2
`0f92322b619cfb3fe315f4995edda1f811c85ab2`.
**Spec review reconciled; parent quality review completed. The second delegate has unknown outcome and is not counted as passed. Shipping is user-authorized; deployment is not.**

- `red-at-base.txt.gz` and `red-at-base.xml.gz`: lossless raw stdout/JUnit from
  the identical 26 M1.3 acceptance cases run against an isolated pre-change
  worktree. 26 failures, no fixture errors or skips. Besides assertion regressions,
  missing new contract fields/export sections intentionally fail on the old app.
- `review-red.txt.gz` / `review-red.xml.gz`: seven review regressions fail before
  fixes (11 cases, four already passing); lossless raw stdout/JUnit.
- `tests-green.xml`, `pytest-green.txt`: 336 passing offline tests, no skips/errors.
- Full reconciliation report: `docs/reviews/2026-10-04-m1-3-implementation.md`.
- `http-smoke.json`: 12 real-loopback HTTP checks, comparing SSE/replay/session
  JSON/Markdown in six ballot scenarios; equal excerpt coverage including Arbiter;
  repeated human replacement; 404/422/409; preserved legacy duplicates; restart.
- `browser-journey.json`: eight actual Chrome journeys running the shipped inline
  JS with locally cached real rendering libraries. Checks eligible template names,
  human replacement without peer inflation, reopen parity, partial/failed candidate
  exclusion, visible invalid/missing ballot notes, and a synthetic delayed older vote response across a newer observation.
- `browser-template-votes.png`: screenshot from the actual curated run.
- `regression-security/`, `regression-lifecycle/`, `regression-browser/`: fresh
  M1.1–M1.2 regression harness outputs (22 HTTP, 15 HTTP, 16 Chrome checks).
  Harness-only cancellation routes remain test mechanisms, not shipped buttons.
- `*-audit.json`: OSV/PyPI checks for 32 exact runtime/dev pins and 10 exact optional
  browser-runtime packages. No skips/recorded advisories. CDN production assets
  remain unpinned and are not included in the Python-package advisory claim (M1.6).
- `verify_evidence.py`, `summary.json`: static count/deduplication/JUnit/advisory and
  isolation validation. The summary captures the tested candidate revision.

All providers are fake, notification transport is disabled, SQLite is scratch-only,
launch capabilities are memory-only, and live DB/WAL/SHM fingerprints must be
unchanged. Every private process is stopped in `finally`. No live data is upgraded.

## Reproduce

From the repository root (Node required; do not run the live model verifier):

```bash
TMPDIR="$HOME/.hermes/cache/scratch" .venv/bin/python -m pytest -o addopts='' -q \
  --junitxml=captures/m1-3-voting-2026-10-04/tests-green.xml
.venv/bin/python captures/m1-3-voting-2026-10-04/smoke.py
.venv/bin/python captures/m1-3-voting-2026-10-04/run_regression.py security
.venv/bin/python captures/m1-3-voting-2026-10-04/run_regression.py lifecycle
"$HOME/.hermes/cache/scratch/agora-m1-2-browser-venv/bin/python" \
  captures/m1-3-voting-2026-10-04/browser_journey.py
"$HOME/.hermes/cache/scratch/agora-m1-2-browser-venv/bin/python" \
  captures/m1-3-voting-2026-10-04/run_regression.py browser
.venv/bin/python captures/m1-3-voting-2026-10-04/verify_evidence.py
```

The optional browser environment is separate from the application runtime. Its
exact audit inventory is `browser-requirements-audit.txt`; system Chrome was
154.0.8037.95 for this capture. Browser requests outside loopback are intercepted:
expected assets are fulfilled from local cache, everything else is rejected. This
is not production CSP or a live-model quality evaluation.
