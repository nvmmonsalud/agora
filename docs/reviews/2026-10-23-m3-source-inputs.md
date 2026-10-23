# M2 closeout and M3.1 source inputs — 2026-10-23

Base: merged main `2660cf1`; branch `feat/agora-source-inputs`.

## M2 closeout

PR #6 merged to main. Fresh checks on that merged base passed: 470 offline core
tests and eight actual Chromium journeys, zero skips. M2 milestone status is
reconciled. No live database migration or deletion occurred.

## Delivered

- Optional pasted text and UTF-8 `.txt`/`.md` document contents on default,
  curated and background launch routes. Source names are display metadata;
  filenames never cause filesystem access. No remote fetching or PDF parsing.
- Four-source, 16 KiB each, 32 KiB combined normalized UTF-8 limits; rendered
  source context capped at 48 KiB. Overflows, duplicate content, binary/control
  characters, invalid encoding and unsupported file types fail before admission.
- Idempotent leading-BOM/newline normalization preserves other whitespace.
  Content-derived IDs, full SHA256, byte/line counts and exact normalized text
  are stored once at admission. Metadata/policy is bound into run provenance.
- All submitted provider phases receive sources once, in a separate data message
  under an explicit untrusted-source instruction. Retry records capture actual
  augmented messages. Caller mutation after queueing cannot replace frozen inputs.
  Missing, altered or erased source records fail integrity checks before calls.
- Source text/identity is available in session JSON, replay, record views and
  Markdown export. Trash/restore preserves it; historical unavailable data remains
  explicit. Existing history search scope is unchanged.
- Eight synthetic evaluation cases and an offline corpus validator. Future model
  comparisons, criteria and budget/privacy boundaries are documented. The checker
  reports model_runs=0 and quality_evaluated=false; no quality score is claimed.

## Verification

- 527 offline core tests and 11 actual Chromium journeys passed without skips.
- New tests cover normalized identity/limits on all routes, queue mutation,
  retries and every phase's actual request, storage corruption/erasure, exact
  exports/restore, safe display, UTF-8 file rejection and background persistence.
- Chromium exercises both pasted/file repeated-BOM input, C1 rejection and source
  replay under CSP with external requests blocked and fake providers.
- Read-only backup/migrate-twice/restore rehearsal passed on a disposable copy of
  all 26 existing sessions. Original columns/content remain intact; live_writes
  is false. Existing database schema/history was not modified.
- Installed dependency compatibility, strict PyPI audit and npm lockfile audit
  passed. Tracked-source secret scanning runs before publication.
- Evidence: `captures/m3-sources-2026-10-23` (JUnit, synthetic screenshot, migration
  report and evaluation checker output). No live provider or Telegram calls.

## Standards

Independent review found repeated BOM normalization broke stored identity, and
empty/missing bundles could bypass admission metadata checks. Both were fixed
and regression-tested. Binding checks also label read views consistently as
provenance_mismatch when sources are erased. Final re-review independently passed
64 focused tests and reported no remaining blocker.

## Spec

Independent review found the BOM issue and missing C1 control-character rejection.
Both were fixed across browser/server and covered by regressions. Re-review passed
57 focused tests and reported no remaining blocker. No scope creep was identified.

Remaining findings: Standards 0; Spec 0. AGENTS.md remains unchanged. The suite's
isolated JavaScript rejection harness was updated for the new source helpers;
its original rejection/control-restoration assertions remain intact.

## Next gate

M3.2 adds citation-aware generation and source-span validation. M3.3 compares
quality/cost/latency; this slice establishes input handling and fixture integrity
only. A source hash is not an authenticity signature. Prompt boundaries are not
proof of model injection resistance, grounding or accurate citations. Byte limits
are not tokenizer/billing guarantees. All sources may recur in billable cloud
requests and private exports. Merge and deployment remain user-controlled.
