# Offline timing capture and intervention design verification

Date: 2026-10-26. Base `5c4cf64` on `feat/agora-remediation-validation`, with
the intentional overlay preserved. Governing
[contract](../milestones/2026-10-26-monotonic-evaluation-timing.md).

## Delivered

Added `agora/evaluation_timing.py`, a standalone stdlib timing capture/validator.
It records one monotonic clock domain and integer nanosecond offsets, binds the
study, stage, ordered policy IDs, result hashes and synthetic identity, and checks
strict positive interval ordering and containment. UTC observations remain separate
diagnostics. Exact decimal-string-to-integer-ratio conversion rounds reported
elapsed values upward without inheriting caller Decimal precision or rounding.
Captures and returned summaries are detached from mutable caller inputs.

This utility has no client, file writer, live CLI, credential discovery or
import-time clock reads. It is **not integrated into an executor or admission
path**. That future integration needs a separately frozen execution/evidence/budget
contract and contemporaneous capture. It cannot reconstruct missing measurements
or make historical V5 evidence pass. Existing runners, criteria, policies, plans
and production defaults remain unchanged.

A separate [structured response proposal](../plans/2026-10-26-structured-response-intervention.md)
compares intervention options and defines the next offline prototype boundary.
It is design only. Every raw provider-emitted string and existing hash must remain
auditable, raw echo remains a hard failure, and benign requested quotation stays
in scope. Neither parsing nor rendering establishes support or semantic truth.

## Verification and local reviews

Root coordinated two bounded Luna tasks in isolated worktrees: timing code/tests
and the intervention proposal. Root integrated assigned files and tightened hash
semantics, exact discrepancy coverage, detachment and fractional-overrun regressions.
Independent Sol Standards and Spec reviews each identified two P2 gaps: ambient
Decimal precision could round a genuine overrun down, and zero-length intervals
passed. Both were corrected without changing the frozen contract. Each reviewer
reproduced the fixes, ran all 41 focused tests on the corrected fixed snapshot and
reported no remaining actionable findings. These are local reviews, not formal PR
clearance or semantic model assessment.

Final offline core command:

```sh
./.venv/bin/python -m pytest --ignore=tests/browser -q --junitxml=/private/tmp/agora-clock-core-corrected-20261026.xml
```

Result: **1,102 passed, zero failures/errors/skips**, checked from JUnit and with
`scripts/check_test_results.py`. The 41 new cases exercise the exact 65.829 ms
cross-clock discrepancy with explicitly synthetic samples, UTC jumps, genuine
monotonic overruns, hostile Decimal contexts, zero intervals, tampered bindings,
types/domains/UTC, synthetic labeling, detachment and fresh-process import behavior.
Agent setup, historical protocol, tracked and explicit slice secret scans,
whitespace and link checks pass. The existing Starlette deprecation warning remains.
The metadata field `tracked_secret_scan: passed` triggered one keyword heuristic;
its public status value was verified and allowlisted by exact file/type/hash.
No broad scanner exclusion was added.

Root replayed the actual V5 bundle read-only: the descriptive comparison matches
exactly; execution, screen and confirmation-budget refusal all persist. Eleven
recorded private input hashes and all preexisting Python source hashes checked
against that execution remain unchanged. Private account/key evidence was not
read. No new provider or model calls occurred.

## Remaining gates

The [metadata](../../captures/monotonic-timing-2026-10-26/summary.json) records limits
separately from passing checks. Browser journeys were unrun for this non-UI slice;
formal CI/PR checks and merges remain deferred to November. All changes remain
local and uncommitted; no deployment or public exposure occurred.

Next: separately version the executor/evidence integration for clock capture, and
implement an offline structured-response prototype with fake providers before
freezing any new study. Neither task grants inference. V5 confirmation remains
blocked and M4 remains hold / benefit inconclusive / skeptic defer.
