# M3.2 — Citation-aware answers and source-span validation

## Contract

New runs with attached sources request inline `[src_<16 lowercase hex>:L1-L3]`
markers beside source-based statements. Lines are one-based and inclusive in the
stored normalized text, including blank/trailing lines. Single lines use `L1-L1`.
Ask models to separate source-based statements, interpretation and uncertainty,
explicitly acknowledge conflicts/missing evidence, and never invent a reference.
Routing, peer-ballot JSON and judge JSON retain their existing output contracts.
No extra model calls or automatic citation-repair retries are introduced.

Freeze the versioned citation instruction/validator limits in admission provenance.
Resolve at most 64 markers per answer; each span is at most 20 lines and 4096 UTF-8
bytes. Overflow, malformed markers, unknown source IDs, reversed/out-of-range
spans and missing/corrupt sources remain explicit. Never silently turn a bad
marker into a valid link. A marker in quoted/code text is still treated as a
literal reference for this mechanical check; no claim extraction is implied.

Use one deterministic validator for terminal SSE, stored JSON, replay, record
views and Markdown exports. Results are projections of stored answers/frozen
sources, not rewritten model text or new historical evidence. Existing runs
without the policy are `not_requested`; unknown policies are unavailable. Running
responses remain pending. Partial/cancelled text is labeled with its outcome.
Citation state stays separate from provider execution status and peer consensus.

## Presentation and boundaries

Show resolved spans with source name, line range, exact quote and content hash.
Open only server-generated same-origin passage links; preserve escaping, CSP and
capability guards. Passage/record/export reads hide trashed sessions. Missing
markers are `no_citations`, not an automatic inference of unsupported claims or
failed abstention. Resolving every marker does not imply every claim is cited.

No external fetching, RAG, PDF parsing, semantic entailment grader, model-quality
claim or live provider batch. Extend the offline corpus checker to exercise the
same span resolver; empirical council-vs-single-model work remains M3.3.

## Gates

- Regression fixtures cover exact spans, Unicode/newlines, hostile/malformed
  markers, bounds, report limits, unknown policy/history and source corruption.
- New prompts reach answer phases only; augmented attempt provenance matches
  requests, existing output budgets/retry counts stay unchanged.
- Live terminal events and replay/JSON/export reports agree, including partial
  output; passage navigation is escaped, private and reversible through trash.
- Offline tests, actual Chromium, audits and independent Standards/Spec reviews
  pass. No live database writes, provider calls or Telegram sends during checks.
