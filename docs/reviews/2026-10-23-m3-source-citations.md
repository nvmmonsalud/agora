# M3.2 source citations — 2026-10-23

Base: merged M3.1 main `eedecc8`; branch `feat/agora-source-citations`.

## Delivered

- New sourced answer phases request `[src_<16 hex>:Lfirst-Llast]` references next
  to source-based statements, separating interpretation and uncertainty. The
  versioned instruction/limits are frozen into admission provenance. Routing,
  ballot and judge output contracts remain unchanged; there are no extra model
  calls, output-limit increases or automatic citation-repair retries.
- One deterministic mechanical validator resolves exact inclusive lines from
  normalized frozen sources, including Unicode/empty/trailing lines. Maximum
  64 markers per answer, 20 lines and 4096 UTF-8 bytes per span. Malformed, unknown,
  reversed, out-of-range, oversized and overflow markers remain explicit.
- Reports are projections of stored answers and frozen source/policy records;
  no response text is rewritten or historical evidence manufactured. M3.1 sourced
  answers without the policy remain not_requested; running answers remain pending.
  Partial/cancelled answer status, source/policy corruption and no-citation states
  remain explicit and separate from run completion and peer consensus.
- Terminal member events, final session events, JSON, replay, record views and
  Markdown exports use the same checks. Shared final-event reconciliation handles
  deadline cancellation, retained partial text and skipped round2 answers.
- Validated controls open private same-origin exact-passage pages with source hash
  and line numbers. Model-authored source-like Markdown links cannot replace them.
  Source text/excerpts remain escaped or literal; trash/restore preserves identity
  while denying reads of trashed sessions.
- The offline evaluation corpus checker now uses the same span resolver. It still
  makes zero model calls and reports quality_evaluated=false.

## Verification

- 550 offline core tests and 16 actual Chromium journeys passed, zero skips.
- New regressions exercise bounded marker parsing, hostile syntax, Unicode and
  source ranges, unknown/corrupt policies, exact prompt/ledger phase selection,
  partial/deadline final-event parity, historical non-certification, private
  passages, export escaping and trash/restore.
- Actual browser checks cover live and background citations, replay/passage links,
  invalid references, escaped malicious source text, literal Markdown excerpts,
  model-link isolation, deadline badges and skipped-round answer retention.
- Disposable SQLite backup/migrate-twice/restore rehearsal passed for all 26 live
  sessions (142 responses, 46 votes, 159 usage rows) with live_writes=false.
  No migration or history change was performed on the live database.
- Dependency compatibility, strict PyPI and npm lockfile audits passed. Tracked
  source scanning is run before publication. Evidence is under
  `captures/m3-citations-2026-10-23` (JUnit, screenshots, migration/evaluation).
- All providers/notifications were fake or disabled. No live model/Telegram calls.

## Standards

Independent review found no documented standards/security blocker. Re-review
covered final-event reconciliation, policy rejection, skipped-round retention and
literal export excerpts, and independently passed 23 focused citation tests.

## Spec

Independent review found deadline partials could leave live citation state pending.
Both final-event paths now share the saved response/report projection and the UI
reconciles it. A sourced deadline regression and actual browser journey cover it.
Re-review independently passed 23 citation tests and reported no remaining finding.

Remaining findings: Standards 0; Spec 0. AGENTS.md remains unchanged. Remote CI is
verified separately before handoff; merging/deployment remain user-controlled.

## Limits and next milestone

Resolved means the cited passage exists. Entailment, citation coverage and factual
truth are unchecked; no marker may be appropriate for abstention. Literal markers
inside code/quoted text are also parsed. Byte limits do not guarantee tokenizer
fit or a maximum bill. M3.3 evaluates model correctness, grounding, abstention,
injection behavior, latency and recorded usage under a separately bounded plan.
