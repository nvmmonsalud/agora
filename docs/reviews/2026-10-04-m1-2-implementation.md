# Agora M1.2 — implementation and verification

**Status: implemented, tested and independent review findings reconciled. Local branch only; not merged, pushed or deployed. This completes M1.2, not the full M1 milestone or public-hosting clearance.**

- Branch: `fix/agora-m1-2-run-outcomes`, stacked on M1.1 `c95c800`.
- Initial backend: `a3c06d0`; inspected UI cherry-pick: `6badcb2` (source `8bea357b3ab706a3c081752ad20a9a6b8ae83b19`).
- Parent UI/history/backup regression follow-up: `147b4233ffbb6340a99f447180101c4ed0e7f5c9`; Backend review follow-up: `f6246ccde8af4992caea8246e5eec48e51dbf509`. Final evidence/documentation follow in the branch history.
- Scope: M1.2 only. M1.3–M1.6 remain unstarted and require approval.

## Implemented

`agora/outcomes.py` defines typed member/run outcomes. Every answer stage uses `saved_member`, checkpoints actual visible text into one response row and updates that row at termination. Failure, truncation and no-visible-answer never emit a successful member `done`. Reasoning is diagnostic, never promoted to a verified final answer. Cancellation/shutdown explicitly close suspended child generators and provider streams.

Background admission is durable before scheduling and occurs once; direct worker/foreground paths admit through the shared stream wrapper. Queued→running and terminal transitions are compare-and-set. An outermost synchronous finalization transaction runs even when cancellation interrupts cleanup awaits. It closes any stranded running child in the same commit, preserves its text, and never certifies an unfinished child as completed. Late updates/inserts cannot resurrect terminal work. Startup repairs historical stranded children without rewriting historical terminal parent fields or certifying legacy results.

Foreground `session_end` is emitted only after terminal persistence. Polling reads SQLite, not task-memory or elapsed-time guesses. Background draining stores no SSE buffer. Fake notifications prove the message follows the persisted terminal outcome. Null usage/duration are unavailable, not observed zero. Exports and history preserve partial/legacy results; history links reopen the existing session without another model job.

The inline UI queues default and curated background runs via `/api/council/async`, handles terminal statuses and bounded poll errors, restores controls, retains links and reopens `?session=<id>` by polling only. EOF alone is not completion. Generation ownership prevents old poll/session/vote/quota callbacks from overwriting a newer observation. Error/metric fallback metadata belongs to its snapshot, not shared poll globals. Live budget skips finish cards honestly, including round-2 metadata, without erasing round-1 text. Live/stored Markdown still uses actual Marked + DOMPurify.

## Explicit outcome contract

| Selected mode/stage | Requirement and failure behavior |
|---|---|
| Auto/default, including force-all | Classifier still supplies intent/routing metadata. Fallback permits answers to continue but classifier failure remains a labeled partial run when visible text exists, even if every member completes. This is deliberate, not silent success. |
| Curated template | Bypasses classification; classifier availability cannot degrade this mode. |
| Round 1 / selected synthesis members | Expected selected answer stages must complete. Failed/partial/no-answer/budget-skipped members make an otherwise usable run partial; no usable visible answer makes it failed. |
| Voting requested | Missing/invalid/failed requested vote output is an issue, not proof of successful deliberation. Ballot correctness and tally parity remain M1.3. |
| `skip_vote=true` | No voter call and no vote failure is manufactured; tested with a voter that would fail if called. |
| `skip_round2=true` | Round 2 and convergence are not requested; metric status is `not_requested`, not failure. |
| Round 2 requested | Missing/skipped/failed stages degrade the run; judge failure is an unavailable metric, never fabricated convergence. |

`answer_kind` means **content availability**, not completion: `visible` or `no_visible_answer` for new outcomes, `unverified` for historical rows. A cancelled/partial prefix can be visible while status/finish_reason explicitly say it is unfinished. The proposed plan's fallback label is not produced because there is no synthetic fallback answer. `RunOutcome.error_code` is a deterministic lexicographic summary, not a causal-priority claim.

## Verification — actual execution

| Gate | Result |
|---|---|
| Full pytest, including Node behavior/syntax | **303 passed**, zero failures/errors/skips |
| Real Uvicorn lifecycle HTTP | **15 checks passed** |
| Actual isolated Chrome + shipped DOM/JS | **16 journey checks passed** |
| M1.1 real HTTP security regression | **22 checks passed** |
| Exact application Python advisories | 32 packages checked; zero OSV/PyPI advisories in recorded audit |
| Exact optional browser-runtime advisories | 10 packages checked; zero OSV/PyPI advisories in recorded audit |
| Compilation / uv compatibility / whitespace | Passed |
| Live provider calls / actual Telegram transport | **0 / 0** |
| Live DB/WAL/SHM | Before/after hashes unchanged |

Chrome `154.0.8037.95` used an isolated temporary context, never the user's signed-in profile. Actual library assets were cached in managed scratch and fulfilled locally, with zero external browser requests. This proves behavior with captured assets, not immutable production asset policy or a Chrome/CDN vulnerability audit.

HTTP checks include classifier fallback with successful members, full budget skips (partial when visible text remains; failed otherwise), foreground HTTP disconnect, cancellation and SIGKILL/restart against the same scratch WAL database. Terminal snapshots have no running members. Browser checks cover dispatch/payloads, no-requeue reopen, partial/all-member/mid-stream failures, cancellation, interrupted/legacy replay, rejection/EOF cleanup, live/replay hostile Markdown, stale observation and live budget skips. Background cancellation uses a **harness-only route**, not a shipped stop button.

SQLite `Connection.backup` tests back up a WAL-enabled old schema and restore/migrate a scratch copy; the original schema/data remain unchanged. No live database migration was performed. One existing Starlette/anyio deprecation warning remains.

## Independent review dispositions

Reviewers were read-only against pinned snapshots; parent reproduced findings and verified amendments. This is reconciliation, not a claim that reviewers re-reviewed the amended head. Integrated UI batch: `deleg_67268b78` against `6badcb2`; backend Standards/Spec batch: `deleg_f6e8deb2` against `c95c800..a3c06d0`. Their older test/browser totals describe those snapshots, not this final integration.

### Standards

- **Backend Medium — running child under terminal parent:** fixed with atomic child terminalization, late-insert/update guards, recovery sweep across all terminal states and outermost finalization despite cleanup cancellation. Regressions explicitly suspend cleanup, cancel it and check persisted text/status.
- **Backend Medium — per-event synchronous SQLite:** mitigated by suppressing unchanged run checkpoints and unchanged member-event writes. A 200-word-per-member test checks unique run metadata checkpoints. Visible-text changes still persist before emission to retain crash-recovery prefixes. Full async storage policy/connection reuse remains a performance follow-up with M1.5; terminal-only checkpoints were rejected because they lose crash-visible prefixes.
- **Backend Low — legacy helpers / unused timing / repeated loops / admission:** marked untyped helpers legacy fixture/import-only; removed unused `t_start`; eliminated repeated background admission and incomplete direct-worker options. Five stage-specific consumption blocks remain a documented refactoring smell, not a hard violation; broad orchestration restructuring is not needed for M1.2.
- **Backend Low — alphabetical issue summary:** explicitly documented as deterministic, not causal priority.
- **UI Low — duplicated vocabulary:** retained inline JS under repository convention and guarded with Python/JS terminal-set parity; unknown status fails closed.
- **UI Low — global reset ordering:** poll error/metric fallback now travels with the snapshot, eliminating the renderer's reset-order dependency.
- Repository conventions and private-provider-error redaction passed the reviewers' checks. M1.2 changes no dependency manifests, AGENTS instructions, model tags, credential files or notification transport configuration.

### Spec

- **Backend Medium — required-stage semantics:** decided explicitly in the table above. Classification fallback is partial; requested skip flags are not failures. Added default/force-all fallback and no-voter-call coverage; the claimed skip-vote error path is unreachable under the existing guard.
- **Backend Medium — untested budget skips:** added full-run default/template budget cases, round-2 skip metadata and actual HTTP/browser checks. Correct outcome labeling is verified, not a hard billing cap.
- **Backend Low — answer-kind vocabulary / visible cancelled prefix:** documented actual availability-vs-status contract; no raw reasoning or synthetic fallback is promoted to an answer.
- **Backend Low — vote usage after parsing:** deferred to M1.4's every-call ledger, already outside M1.2. Invalid/empty/failed-parse votes can omit recorded spend; no complete billing claim is made.
- **Backend Low — import-only recovery:** recovery intentionally runs at single-process FastAPI lifespan startup, never `db_init` or polling, which could mark genuinely active jobs interrupted. Embedders must run the lifespan; bare import is not a server-start contract.
- **Backend Low — raw vote diagnostics:** provider exception paths remain generic/redacted. Model-output diagnostics/privacy changes remain M1.6; ballot validation remains M1.3.
- **UI Medium — stale poll contamination:** deferred poll/session/votes/quota callbacks now require current observation ownership; old error codes cannot contaminate a new snapshot. Normal disabled-button overlap is already blocked; an explicit dispatch guard also blocks duplicate handler calls. The parent reproduced and fixed the reachable old foreground-quota race after controls re-enable.
- **UI Low — metric fallback / live skips:** fixed and tested, including retaining prior visible text on a skipped second round.
- **UI Low — no cancel affordance:** not added; not required by M1.2. Cancelled is a durable outcome, not a claim that a stop button exists.

Eight UI regressions fail at pre-fix `6badcb2`; all 21 current Node scenarios pass. Backend red logs record 11 failing invariant/checkpoint cases plus two failing admission/round cases before their fixes. All 20 new backend review cases now pass in the integrated suite. Raw red stdout is gzip-archived to preserve it without altering trailing whitespace.

## Residuals — deliberately not claimed

- **M1.3:** failed/blank answer eligibility, duplicate rankings, complete voter context and SSE/replay/export tally parity remain unresolved. A displayed vote/convergence result does not certify those invariants.
- **M1.4:** usage/call counts are recorded subtotals, not a reconciled bill. Failed semantic parsing may omit spend; budget enforcement is soft and phase-incomplete, including judge calls. Unknown usage is not zero.
- **M1.5:** no bounded scheduler, phase-wide deadline, timed heartbeat or execution resume; synchronous SQLite and parallel jobs can contend. Restart interrupts; it never automatically retries paid work.
- **M1.6:** production CDN URLs remain unpinned; CSP, diagnostics/privacy, opt-in generic notifications and import-time initialization hardening remain deferred. No public/LAN/proxy hosting approval.

## Artifacts

`captures/m1-2-outcomes-2026-10-04/` contains portable offline HTTP/browser/advisory/UI probes, machine-readable results, JUnit, screenshot and red/green evidence. `captures/m1-2-ui-2026-10-04/` retains child evidence against its old backend snapshot. The final patch is generated from `c95c800` to the completed M1.2 branch; reverse-apply verification is performed before handoff.
