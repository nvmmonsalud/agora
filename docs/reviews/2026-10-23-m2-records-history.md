# M2.1–M2.2 decision records and history — 2026-10-23

Base: M1 closeout `c9bd593`; branch `feat/agora-decision-records`.
M1 is published for review in PR #4 and is not merged. This is the first M2 slice,
not the retention/deletion or dedicated evidence/dissent work.

## Delivered

- Admission-time immutable snapshots bind question/image identity, model tags and
  system prompts, template overrides, orchestration prompts, options, SDK version
  and policy. Credentials/base-URL secrets/image pixels are excluded. Images are
  digest-only and cannot be reconstructed from the record.
- Each submitted provider attempt captures its actual messages/settings and hash
  immediately before submission, including input changes between retries.
- Additive migration keeps historical provenance unavailable. Invalid, unsupported
  and digest-mismatched records are explicitly labelled; a later catalog edit does
  not rewrite existing snapshots. Hashes identify content, not authenticity or
  immutable remote model weights.
- Authorized session JSON and Markdown exports include run/call provenance.
  Prompt/message text is private local data and may be included in exports.
- Capability-protected collection search matches literal question/intent/answer
  substrings; state/council filters and deterministic created-time/ID pagination
  work in JSON and the browser archive. Query/limit/offset bounds are enforced;
  reaching the offset cap prompts query refinement instead of an invalid Next link.
- Same-origin GET search forms are allowed by CSP; script/connect/image policy
  remains restricted. The repository launcher disables access logs. External
  Uvicorn CLI users must pass --no-access-log; browser history can retain queries.

## Verification

- 446 core tests and seven actual Chromium journeys pass without skips.
- New fake-provider/temporary-DB regressions cover immutable snapshots, old history,
  auth/image omission, queued image identity, retry request fidelity, malformed
  metadata, literal SQL metacharacters, ties/pagination, bounds, escaping and auth.
- Actual Chromium verifies completed/replayed provenance and archive form/filter/
  pagination under enforced CSP, with all external context requests blocked.
- Two independent read-only reviews found retry/input-identity gaps; they were
  fixed and regression-tested. Both reviewers then reported no confirmed blocker.
- Read-only backup/migration/restore rehearsal on a copy of the existing database
  passed again after M2 schema additions. No live schema write occurred.

Evidence: captures/m2-records-2026-10-23 (JUnit and archive screenshot).
Remote CI and source scan results are checked separately before publication.
There were no additional live provider requests after the two-request M1 smoke.

## Remaining M2 milestones

M2.3 retention/manual deletion with preview and explicit destructive semantics;
M2.4 readable evidence/dissent and per-phase provenance views. No deletion, public
hosting, provider expansion, document ingestion or reconnect execution resume was
introduced here. AGENTS.md remains unchanged.
