# M2 — Explainable Decision Records

**Closeout:** PR #6 merged to main at `2660cf1` on 2026-10-23. Fresh checks on
that merged base passed: 470 core tests and eight Chromium journeys, no skips.
The dated implementation/review sections below describe the delivered slices.

## First slice: implemented for review

- M2.1: immutable admission snapshot (input identities, model tags/system prompts,
  template overrides, orchestration prompts, SDK/policy/options) and per-attempt
  actual request parameters/content hashes. Unknown historical, malformed,
  unsupported and hash-mismatched records have explicit states. Images are
  digest-only; credentials/headers/base-URL secrets are excluded.
- M2.2: authenticated local history search over questions/intents/answers, state
  and council filters, bounded deterministic pagination, HTML archive controls,
  JSON collection endpoint and provenance-bearing Markdown export.

Acceptance regressions cover unchanged snapshots after catalog changes, literal
SQL metacharacters, stable timestamp ties, schema migration/history labels,
retry inputs, queued image fingerprints, malformed metadata, escaped controls and
capability checks. Actual Chromium exercises the search form/pagination under CSP
and validates provenance through a completed curated council and replay.

## Second slice requirements (implemented below)

- M2.3: explicit retention policy and manual delete/preview/confirmation controls.
  No automatic removal of live history. Use recoverable trash with explicit backup semantics, as detailed below.
- M2.4: dedicated evidence/dissent views and readable per-phase provenance UI.
  Distinguish quoted evidence, model interpretation, uncertainty and disagreement.

## Scope boundaries

A recorded model tag cannot freeze remote provider weights. Hashes identify
content but are not authenticity signatures. Stored prompts/messages and exports
contain user information; image bytes are omitted and cannot be reconstructed.
No RAG, new provider, reconnect execution resume, shared hosting or authentication
redesign is part of this slice. Existing local trust boundaries remain mandatory.

## Second slice: M2.3 / M2.4 implemented for review

Retention is indefinite, manual and recoverable: a `trashed_at` marker hides
finished sessions from ordinary reads; explicit restore recovers their data.
No physical deletion or purge is implemented. SQLite, WAL, backups and exports
retain content; accounting totals include trash. Age is a preview-only filter.
Ten-minute HMAC previews bind the session/action and all related records; the
confirmation is rechecked atomically against current state. Active runs are denied.

The evidence/dissent page renders exact stored quotes separately from model
interpretations, judge fault lines and peer preferences. Missing data is not
inferred agreement. Expandable run and per-phase/per-attempt request records
label capture/hash states; historical and malformed metadata remain explicit.
No external evidence verification, new generation or inferred dissent is claimed.
