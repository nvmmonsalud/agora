# Agora M1.2 — implementation and verification

Status: implementation and integration verification complete; independent backend Standards/Spec reviews pending; integrated UI review reconciled. This is not a merge or deployment approval.

- Branch: `fix/agora-m1-2-run-outcomes`, stacked on M1.1 `c95c800`.
- Backend commit: `a3c06d0`; independently verified UI cherry-pick: `6badcb2` (source `8bea357b3ab706a3c081752ad20a9a6b8ae83b19`). Parent review follow-up commit: `147b4233ffbb6340a99f447180101c4ed0e7f5c9` (observation ownership, snapshot metadata, live budget skips, null-safe history/reopen, SQLite backup and regression coverage). Documentation/evidence follow separately.
- Scope: M1.2 only; M1.3–M1.6 remain unstarted.

## Implemented

`agora/outcomes.py` defines typed member/run outcomes. Each answer stage uses the same persistence wrapper. It checkpoints actual visible text into one response row and updates that row at termination. Failure/truncation/no-visible-answer is never a green member `done`; reasoning is diagnostic only. Shutdown/cancellation explicitly closes suspended child async generators and provider streams.

Sessions are admitted durably before background scheduling, transitioned by queued/running compare-and-set, and finalized in an outer `try/finally`. Terminal rows cannot be recertified accidentally. Required modes preserve requested skip flags and template provenance. Requested unavailable metrics yield a labeled partial outcome if usable text remains. Foreground `session_end` is persisted before emission; poll reads SQLite, not task-memory or elapsed-time heuristics. Background draining retains no SSE buffer; fake notification tests prove notification text follows persisted outcome.

Startup alone marks stale queued/running rows interrupted, preserving visible checkpoints. Legacy rows retain old totals/durations but acquire unverified status, not an invented success. Markdown export and history label nulls unavailable and preserve genuine zero. History links reopen the run without a new provider job. Existing read/write authorization and image/schema guards remain intact.

Inline UI queues both default and curated background councils through `/api/council/async`, performs status-aware bounded-error polling, restores controls, retains links on failure, and reopens `?session=<id>` by polling. EOF is not successful completion. Stored/live actual visible Markdown still passes Marked + DOMPurify.

## Verification (actual execution)

| Gate | Result |
|---|---|
| Full pytest, including Node behavior/syntax | 283 passed; zero failures/errors/skips |
| Real Uvicorn M1.2 HTTP lifecycle | 12 checks passed |
| Actual isolated Chrome + real DOM/JS | 16 journey checks passed |
| M1.1 real HTTP security regression | 22 checks passed |
| Exact application Python package advisories | 32 checked; zero OSV/PyPI advisories |
| Exact optional browser-runtime advisories | 10 checked; zero OSV/PyPI advisories |
| Compilation, uv compatibility, whitespace checks | Passed |
| Live providers / actual Telegram transport | 0 / 0 |
| Live DB/WAL/SHM | Before/after hashes unchanged |

Chrome `154.0.8037.95` ran in an isolated temporary context, never the user's signed-in browser. JavaScript/CSS libraries were cached in managed scratch and served to the browser locally, with zero external browser requests. This establishes current behavior with those captured assets, not immutable production asset policy or browser dependency release compliance.

Browser cases: default/template background payloads, terminal reopen without requeue, partial/all-member/mid-stream faults, live reopen/cancel, hard process restart/interrupted reopen, legacy unverified replay, rejected request control cleanup, no-terminal foreground EOF, and live/replay hostile Markdown sanitization. `browser-partial.png` visibly shows partial run, failed Sage, no visible answer, unknown tokens and retained export/session links.

HTTP cases independently include actual foreground HTTP disconnect and SIGKILL/restart against the same scratch SQLite/WAL. The backup test uses SQLite `Connection.backup` from a WAL-enabled old-schema scratch DB and restores/migrates a copy; the original schema/data remain unchanged. No live migration was performed.

## Independent review dispositions

Backend Standards/Spec review results remain pending. The read-only integrated UI review (`deleg_67268b78`, pinned `6badcb2`) is reconciled below; its older 11-check browser count describes the snapshot it read, not the expanded parent run.

### Standards

- Low duplicated terminal vocabulary: retained inline JS per repository convention, now guarded by an executable Python/JS set-parity regression. Unknown status still stops polling without false success.
- Low window-global ordering trap: removed global poll-error bookkeeping from rendering; fallback error/metric values travel with the poll snapshot. Foreground metric/session-end globals remain reset-scoped.

### Spec

- Medium stale observer contamination: generation ownership guards deferred poll, stored-session, vote snapshot, and error/control callbacks. Older observers cannot overwrite the current phase, footprint or URL. The review's ordinary-button overlap is blocked by existing disabled controls; an explicit dispatch guard additionally blocks repeated handler calls. Parent also reproduced the reachable foreground-quota race after controls re-enable and prevents that old result from overwriting a newer run.
- Low metric fallback: snapshot-local fallback survives `reset()`; missing metric data is explicitly unavailable, never silently unlabeled. Error codes from an older session cannot contaminate the newer snapshot.
- Low live budget skip: cards now show skipped/finished with unknown usage, preserving a prior round's visible answer.
- Low UI cancel affordance: intentionally not added; not required by M1.2. Cancelled is an outcome, not a claim that a stop button exists. Background task cancellation in the browser journey uses a harness-only route; foreground disconnect and shutdown cancellation are separately tested.

Eight behavioral regressions fail at pinned pre-fix `6badcb2` and pass against the current actual inline script; all 21 Node scenarios pass. `ui_review_probe.py` records both runs without importing the application. Actual Chrome additionally checks the disabled shortcut, a delayed older observer versus a durable cancelled run, and real server budget-skip events. Backend review remains the final independent gate; no later milestone is started.

## Residuals / deliberately not claimed

- M1.3: failed/blank answer eligibility, duplicate ranking validation, full voter context and SSE/replay/export tally parity still require fixes. A displayed vote/convergence result is not proof of those invariants. The offline partial screenshot intentionally demonstrates this current limitation rather than hiding it.
- M1.4: total usage and call counts are incomplete recorded subtotals, not a reconciled bill; invalid voter/judge outputs may omit spend, and budget limits remain soft/incomplete. Null usage is unknown, not observed zero.
- M1.5: no bounded admission scheduler, phase-wide deadlines, timed heartbeat or execution resume; local parallel jobs can still contend. Process restart interrupts, never retries automatically.
- M1.6: production CDN URLs remain unpinned; CSP/privacy/opt-in generic notifications and import-time DB initialization remain deferred. Tests do not clear Agora for public hosting.
- A pre-existing Starlette/anyio deprecation warning remains. No dependency manifests, protected AGENTS instructions, live model tags, credential files, or notification transport configuration were modified by M1.2.

## Artifacts

`captures/m1-2-outcomes-2026-10-04/` holds portable HTTP/browser/advisory scripts, machine-readable actual results, JUnit and screenshot. `captures/m1-2-ui-2026-10-04/` holds the child's failing-at-base and passing Node behavior evidence; parent independently re-ran the combined suite and actual browser journey. Intermediate child test totals describe its old backend snapshot, not final integrated totals.
