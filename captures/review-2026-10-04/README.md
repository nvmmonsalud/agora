# Review evidence and offline recheck

Recorded 2026-10-04 JST against Agora `599c4e6`.

## Files

- `probe-results.json`: 18 Python/TestClient observations using fake models, scratch DB, dotenv disabled and notifications disabled.
- `ui-probe-results.json`: four Node VM cases executing the source's `convene` function with controlled DOM/network adapters. Not a real browser exploit/E2E test.
- `parity-probe-results.json`: live vs persisted Borda mismatch from one scratch session.
- `python-audit-osv.json`, `python-audit-pypi.json`: 31 exact pinned runtime/dev packages, zero reported advisories, no skips. No new dependency resolution and no browser/CDN advisory scan.
- `secret-scan.json`: baseline 28 tracked files, three dummy test-key matches, no credential verification requests. Not git-history coverage.
- `bandit.json`: raw static findings; review report contains source triage.
- `probe.py`, `ui-probe.py`, `parity-probe.py`: portable offline diagnostic harnesses. They demonstrate CURRENT defects; these are not pass/fail release-gate tests or fixes.

## Quick local recheck

From repository root:

```bash
./.venv/bin/python -m pytest -o addopts='' -q
./.venv/bin/python captures/review-2026-10-04/probe.py
./.venv/bin/python captures/review-2026-10-04/ui-probe.py
./.venv/bin/python captures/review-2026-10-04/parity-probe.py
```

Node and uv are required for the client/secret-scan harness. Scripts use cwd as repository root; results and all temporary databases go to `~/.hermes/cache/scratch/agora-review-recheck`, or `AGORA_REVIEW_OUTPUT` if explicitly set. Do not point that override at the live database directory. Existing archived results here are not overwritten by recheck.

The provider and Telegram sender are replaced, and dotenv loading is disabled for Python probes. They do not start the app listener, call cloud models, send notifications, or open the live `agora.db`. The client probe invokes the local secret scanner with `--no-verify`; uv may retrieve scanner tooling if it is not cached. Advisory scanning queried public services, separate from model calls.

## Interpretation

- `cross_origin_council_post`: accepted foreign-Origin text/plain JSON with four fake provider calls. This confirms missing server-side checks, not universal browser attack reachability.
- `invalid_vote_usage_omitted`: observed usage sum 60 vs reported/ledger 22.
- `judge_after_exhausted_budget`: threshold 32, judge still started, final reported 39.
- `all_provider_failures_mark_completed`: completed with zero responses.
- `background_default` / `background_template`: wrong streaming URL selected.
- Borda parity: live Arbiter score 4 vs stored score 2.

All numerical examples are fake-provider regression evidence, not measured production spend/quality. The original scratch test DB paths in JSON document probe isolation; those ephemeral DBs are not deliverables.
