# M1.3 — Canonical ballot eligibility and replay parity

## Result and scope

Reviewed feature code: `c87086787bfd7fd61392f633e65c0748dd3edd00`.
Initial candidate: `1135ccb9f8b2aed56e9227d558f09bdcdb224b13`.
Base: merged M1.2 `0f92322b619cfb3fe315f4995edda1f811c85ab2`.
Branch: `fix/agora-m1-3-ballot-parity`.

M1.3 is implemented, review findings reconciled, and offline verification passed.
This report covers feature verification; shipping/post-merge results are recorded
separately on its GitHub PR. User approved push/merge and fresh merged-main smoke.
No deployment, live migration, live provider evaluation or Telegram delivery was
requested or performed. M1.4–M1.6 remain separate unstarted packages.

## Behavior delivered

- Freeze one persisted candidate set from completed, visible, nonblank round-1
  answers. Partial prefixes remain readable/exportable, but are deliberately not
  votable. Failed, skipped, reasoning-only, unrouted and legacy answers cannot
  become certified candidates. Arbiter is a candidate, not a peer voter.
- Every voter receives every eligible answer, including Arbiter, with an equal
  300-character visible excerpt. The prompt explicitly discloses truncation.
- Strict ballot objects, bounded IDs/rank length/reason, stable de-duplication and
  self/unknown/ineligible filtering. Old single-choice model JSON is accepted
  explicitly; arbitrary scalars, conflicting shapes and extra fields are not.
- Frozen eligibility plus normalized ballots feed one scoring owner. SSE, `/votes`,
  session `vote_summary`/`vote_tally`/ballot metadata, Markdown canonical JSON and
  UI agree, including sparse/erroring outputs. N-candidate scale does not shrink
  to nominated IDs. Empty/tied first choices do not produce a winner.
- One atomic version-1 ballot per session/voter. Human replacement is separate
  feedback, excluded from peer consensus and counts. Twelve concurrent authorized
  replacements leave one human ballot. Template names and eligibility drive UI
  controls. Request/display ownership protects late human-vote callbacks.
- Missing/invalid peer ballots are visible without reflecting raw diagnostics;
  the canonical `unavailable_voter_ids` caveat survives replay/export. An absent
  ballot is not necessarily a failure while work remains active. Requested
  `skip_vote` produces no peer requests and no missing-ballot accusation.
- Version-0 historical duplicate rows remain untouched/unverified; the partial
  unique index applies only to new canonical ballots. Unknown sessions return
  404, uncertifiable history 409, ineligible or invalid human ballots 422.

## Review outcome

An independent **static spec review** of `1135ccb` found no High/Critical package
violations. The second quality/security delegate has **unknown** outcome after
its owner exited; no terminal report was delivered, and it is **not counted as a
passing review**. The parent took over quality/security review, read the complete
feature diff and traced migrations, SQL parameters/transactions, rollback on
exceptions, terminal peer-write guards, normalization/read filtering, human
replacement, legacy preservation, export safety and UI async ownership, then
executed the acceptance and integration gates below.

### Top fixes reconciled

| Severity | Finding | Fix and evidence |
|---|---|---|
| MEDIUM | New strict invalid-ballot paths were silent in the shipped UI | `app.py:1633` handles invalid/error events with safe fixed text; `db_vote_summary` at `app.py:480` provides unavailable voters; UI/export render the same caveat. Two Node regressions and real Chrome invalid-ballot journey pass. |
| LOW | Candidate predicate was duplicated for voter selection | Voters now filter directly against the frozen candidate snapshot, eliminating the second eligibility recomputation. Existing failed/no-answer/partial tests pass. |
| LOW | Independent request/normalizer reason limits could drift into a 500 | `agora/security.py` imports the pure voting constants; `db_save_ballot` at `app.py:445` maps normalizer ValueError to a deterministic 422 before writes. Injected-drift regression passes. |
| INFO | Equal excerpt truncation was not disclosed to voters | `VOTING_PROMPT` at `app.py:2633` explicitly names the constant-backed bound. Prompt-content regression passes. |
| LOW (parent) | Root session ballot metadata could precede its later summary read | `get_session` at `app.py:2053` takes ballot version/eligible IDs from the summary owner; simulated older metadata read passes without changing canonical tally. |

No unresolved new High/Critical finding was identified in this package. This is
not a full re-audit or permission for public hosting.

## Measured verification

| Gate | Observed result |
|---|---|
| Initial M1.3 acceptance against isolated pre-change base | 26 failures / 26 cases; no fixture errors or skips |
| Review regressions before fixes | 7 failures / 11 cases; four already-passing cases, no fixture errors or skips |
| Complete offline suite after fixes | **336 passed**, zero failures/errors/skips |
| Real HTTP voting/parity/restart checks | **12 passed** |
| Fresh prior security + lifecycle HTTP gates | **22 + 15 passed** |
| Actual Chrome voting/UI journeys | **8 passed**, zero page errors/unexpected external requests |
| Fresh prior actual Chrome lifecycle journeys | **16 passed** |
| Combined integration counts | **49 HTTP / 24 Chrome** (case identities and totals statically verified) |
| Runtime package compatibility | 32 installed packages compatible |
| OSV/PyPI advisory checks | 32 runtime/dev pins and 10 exact optional browser packages, no known advisories/skips |
| Git whitespace checks | Worktree and full feature range pass |

Dependency manifests are unchanged. Python advisory results do not include the
production CDN libraries; their immutable asset/CSP gate remains M1.6. Browser
journeys use cached real libraries, block external browser requests and run in a
separate Chrome context. The delayed older vote response is intentionally
synthetic; other voting/reopen requests exercise the private HTTP server.

The sparse regression reproduces old live **4** versus replay **2** points, now
**4** in both. The duplicate regression reproduces old **10** versus normalized
**6** Arbiter points, now **6** without repeated/self/unknown nominations.

Raw red stdout/JUnit are preserved losslessly as gzip, not edited for whitespace.
See [`captures/m1-3-voting-2026-10-04`](../../captures/m1-3-voting-2026-10-04)
for harnesses, JUnit, JSON summaries, audits and the actual curated screenshot.
`verify_evidence.py` checks counts, unique cases, no skips, advisory coverage and
all recorded isolation assertions.

## Isolation, migration and limits

Fake providers only; notification transport disabled; scratch SQLite/WAL; launch
capability stays in memory; live database/WAL/SHM fingerprints unchanged; private
servers stopped in finally. Old-schema scratch migration is additive and
idempotent, retaining duplicate v0 rows. No live DB upgrade occurred. Before a
future intentional upgrade, stop the old server and use SQLite backup/VACUUM INTO,
not a raw WAL-active file copy, preserving any newer data before rollback.

Human feedback is allowed after eligibility freezes, including on terminal or
peer-voting-skipped verified runs; it cannot rescue or rewrite peer consensus.
Legacy history is diagnostic, not retrospectively certified. UI failure reasons
are safe labels; backend raw diagnostic/privacy cleanup remains M1.6.

Next package: **M1.4 every-call usage ledger and phase-wide soft budget**, with
usage captured before parsing and honest unknown/estimated spend. No claim is
made that M1.3 fixes billing completeness, provider concurrency, deadlines,
heartbeat/reconnect, CDN/CSP, notification privacy, or live-model quality.
