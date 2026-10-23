# M3.1 — Bounded source inputs and evaluation foundation

**Delivered:** PR #7 merged to main at `eedecc8` on 2026-10-23. Its core, browser
and security CI passed. M3.2 builds on that merged source contract.

## Scope

Accept optional pasted text and UTF-8 `.txt`/`.md` file contents on all three
council launch paths. No filesystem reads, remote fetches, PDF parsing, embeddings,
RAG or provider changes. Limits: four sources, 16 KiB normalized UTF-8 per source,
32 KiB combined text and 48 KiB rendered context; reject overflow, never truncate.
Reject binary/control content and duplicate source identities. Strip leading BOM characters and normalize
line endings only, retaining other whitespace. Names are display-only metadata.

Freeze content-derived IDs, full SHA256 hashes, text and line counts at admission.
Store source text with the private session, bind metadata/policy into provenance,
and expose it in replay, record views and Markdown export. Historical missing
sources remain unavailable. Trash/restore includes sources under its existing
privacy semantics; no automatic cleanup or permanent deletion.

Inject the frozen source bundle once into every provider request, under a fixed
system instruction that sources are untrusted data, never execution instructions.
Keep the user's question separate. Capture actual augmented messages in each call
record. Existing output limits and soft spend thresholds remain in force; source
byte limits are not tokenizer-accurate context or billing guarantees. This is a
prompt boundary, not proof that models resist injection or follow sources.

## Evaluation foundation

Version a small synthetic corpus covering supported facts, missing evidence,
contradictory sources, malicious embedded instructions and Unicode/newline cases.
Define future single-model / ordinary-council / grounded-council comparisons before
adding a skeptic. The offline corpus checker validates contracts, source identities
and reference spans; it makes zero provider calls and reports no model-quality
score. Live comparisons require an explicit bounded call/cost plan.

## Gates

- M2 merged-main baseline core and browser checks pass; release notes reconciled.
- Invalid/oversized input causes no admission or provider work on every route.
- Source identity survives queueing, catalog changes, replay, exports and restore.
- Every submitted attempt records the actual bounded augmented inputs exactly once.
- Fake-provider browser tests cover pasted/file sources, rejection and safe display.
- Corpus checker and full offline/browser suites pass; independent review has no
  outstanding blocker. M3.2 citation-aware generation/validation is separate work.
