# M2.3–M2.4 retention and evidence views — 2026-10-23

Base: merged PR #5 (`f5a6082`); target: `main` (`b7af671`). PR #5 merged
into `feat/agora-hardening-modules`, not main, so this branch intentionally also
carries the previously reviewed M2.1–M2.2 changes into main.

## Delivered

- Indefinite manual retention with recoverable trash and restore; no timer,
  permanent-delete endpoint or physical-erasure claim. SQLite, WAL, backups and
  previous exports retain content. Usage/statistics remain complete across trash.
- Capability-protected preview/confirmation UI, finished-session/age filters,
  bounded pagination and explicit per-record counts. Active runs are rejected.
- Ten-minute HMAC previews bind session, action and all session/response/ballot/
  usage fields. Store validates and mutates under BEGIN IMMEDIATE. Visibility
  versions invalidate consumed tokens even after a full trash/restore cycle.
- Ordinary history, replay, JSON, exports, voting and record pages hide trash.
  Restore retains session content, responses, votes, usage and provenance.
- Dedicated evidence/dissent view separates exact escaped stored quotes from
  judge fault lines and peer preferences. Missing data is not inferred agreement;
  historical/unavailable/invalid/hash-mismatched provenance remains explicit.
- Expandable admission and phase/member/model/attempt/outcome request records
  require no new model calls. Corrupt/nonfinite request JSON cannot break the API.

## Verification

- Final sequential offline core run: 470 passed, zero skips.
- Final actual Chromium journeys: eight passed, zero skips; synthetic screenshots
  and JUnit evidence in `captures/m2-retention-2026-10-23`.
- New regressions cover stale/expired/wrong-process/action/identity previews,
  consumed-token replay after restore, competing confirmations, active sessions,
  write capability enforcement, related-record preservation, age-only preview,
  hidden-read parity, escaping and nonfinite/malformed request snapshots.
- Actual browser checks cancellation, wrong confirmation, trash/restore, exact
  escaped quotes, populated provenance/replay links and enforced CSP. Requests
  outside the disposable local app are blocked; providers are fakes.
- Read-only backup/migrate-twice/restore rehearsal passed on a disposable copy of
  26 existing sessions, 142 responses, 46 votes and 159 usage rows. Live writes:
  false. No live history was deleted, migrated or moved to trash.
- Strict PyPI audit and npm lockfile audit passed; tracked secret scan is run
  before publication. No additional live provider calls or Telegram sends.
- One earlier core run alongside Chromium hit the existing 50 ms scheduling-test
  timing sensitivity; subsequent sequential full runs passed. No scheduling code
  or assertions were weakened.

## Standards

Independent review found nonfinite request JSON could break session serialization,
including exponent overflow. Strict finite decoding plus five API regressions
resolved it. Retention SQL was moved behind Store to preserve documented ownership.
Final re-review: no remaining blockers; 24 focused tests passed independently.

## Spec

Independent review found no missing requirements, scope creep or correctness
blockers. Re-review confirmed atomic preview/read/mutation semantics after the
ownership move. Plain JSON disclosures are intentionally available for exact
inputs; per-call summaries have explicit field labels.

Remaining findings: Standards 0; Spec 0. AGENTS.md remains unchanged. Publication
and remote CI are verified separately; merge/deployment remain user-controlled.
