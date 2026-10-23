# M2 — Explainable Decision Records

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

## Remaining M2 work

- M2.3: explicit retention policy and manual delete/preview/confirmation controls.
  No automatic removal of live history. Decide soft-delete versus permanent
  deletion and backup semantics before implementing destructive paths.
- M2.4: dedicated evidence/dissent views and readable per-phase provenance UI.
  Distinguish quoted evidence, model interpretation, uncertainty and disagreement.

## Scope boundaries

A recorded model tag cannot freeze remote provider weights. Hashes identify
content but are not authenticity signatures. Stored prompts/messages and exports
contain user information; image bytes are omitted and cannot be reconstructed.
No RAG, new provider, reconnect execution resume, shared hosting or authentication
redesign is part of this slice. Existing local trust boundaries remain mandatory.
