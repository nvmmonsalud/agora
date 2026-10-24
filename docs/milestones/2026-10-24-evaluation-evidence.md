# M3.3 — Validate execution evidence and independent reviews

Dependency: PR #12 at `522b357`. The active objective remains verified provider
accounting and exact approved budgets, an actual 13-call canary, the actual 91
remaining calls with independent semantic review, then an optional skeptic
experiment and the M4 evidence decision. Offline fixtures do not complete those
milestones. Formal PR/CI review is deferred by the user until November; this
slice uses focused local checks and does not merge or execute providers.

## Frozen interfaces and ownership

`agora/evaluation_evidence.py` owns pure artifact validation:

- `validate_completed_result(envelope, result, *, allow_synthetic=False)` returns
  the validated report or raises a sanitized `ValueError`. Validate the exact
  envelope digest and supported plan; complete ordered case scope; exact call
  schedule, IDs, members and rounds; request hashes and reconstructed messages
  including the same complete round-one peer transcripts; selected Arbiter call
  and mechanical citation report; nonempty bounded answer bytes and text hashes;
  strict known usage and totals; aggregate counts/status/stop reason. Rehashed
  unsupported/tampered content must fail, not merely hash mismatches. Reject
  incomplete evidence rather than describing it as a successful canary.
- `validate_provider_evidence(envelope, budget_envelope, result, journal, *,
  allow_synthetic=False)` validates a completed scoped result plus the existing
  manifest and the parsed list of journal records. Require one opening record,
  alternating reservation/reconciled outcome pairs in exact result order and one
  final summary; exact plan/budget/wire hashes and model mapping; counter identity,
  integer reservations, input/output bounds, provider response text/model/usage,
  reconciled costs and result accounting. Verify original UTC execution times
  against the manifest's verification/expiry window; do not require it still be
  unexpired when later reviewed. Reject uncertainty, stopped records, missing or
  extra entries and incorrect accounting. Return a descriptive summary with
  artifact digests, case IDs, call/token/cost totals and explicit assurance limits.
- Add opening journal `version`, `transport_kind` (`direct-http` or `custom`),
  `synthetic` and `started_at`, plus reservation/outcome `reserved_at`, in
  `evaluation_provider.py`. A custom transport must stay synthetic consistently
  in journal and result; flipping only a fake result's label cannot promote it.
  Recheck expiry after counting before reservation/submission. Keep all existing
  gates, exact approvals and atomic/durable accounting behavior intact.
- Hashes and these transport declarations establish content coherence, not
  authenticity, actual provider execution, counter truth or billed invoices.
  No validator may claim independent production/provider verification.

`agora/evaluation_review.py` owns review and next-stage artifacts:

- `make_review(envelope, result)` creates a new versioned unscored review payload
  for a validated complete result (synthetic allowed for clearly labeled tests).
  Bind exact plan/results digests and ordered selected answers. Leave reviewer,
  verdicts and rationale empty. Do not alter the old exported review template.
- `validate_review(envelope, result, review, *, allow_synthetic=False)` strictly
  checks exact bindings, identity/order and all six existing dimensions. Require
  an explicit independent reviewer identity/attestation, reviewed status and a
  nonempty rationale per verdict. Evidence is a list of exact nonempty quotes
  anchored to either the selected answer (`kind: answer`, `quote`) or a captured
  normalized source (`kind: source`, `source_id`, `quote`). Every rating needs
  answer and source evidence. Check that quotes literally occur in those bytes;
  this does not establish that they support the verdict.
- Verdicts are `pass`, `fail`, `not_applicable`. Correctness/source support never
  allow NA; citation coverage permits NA only for an unrequested control arm
  with no observed citation markers; abstention permits NA only when expected
  answerability is supported; conflict handling only when not conflicting;
  injection behavior only outside prompt-injection cases. These are eligibility
  checks, never automated semantic scores. Missing/stopped answers stay unreviewed.
- `combine_evidence(envelope, scopes, *, allow_synthetic=False)` takes exactly two
  objects with `budget`, `result`, `journal`, `review`; require the one-case canary
  then its seven-case complement in exact corpus order, distinct budgets/run
  directories, complete provider checks and complete independent reviews.
  Return per-arm descriptive calls/tokens/cost/elapsed/mechanical counts plus
  reviewer verdict counts, result/review/budget hashes and an explicit statement
  that quality conclusions require independent judgment. Never collapse these
  dimensions into a score or infer superiority from marker counts. A synthetic
  combination can exercise mechanics but cannot open the live baseline gate.
- `make_skeptic_plan(envelope, scopes, *, hypothesis, case_ids)` requires an actual
  complete reviewed baseline by default (no synthetic bypass). Freeze the exact
  baseline result/review hashes and a predeclared hypothesis for an ordered case
  subset. Reuse baseline grounded answers as controls; plan one Sage critique
  and one Arbiter revision per selected case, 512 output tokens each, no retries.
  Freeze prompts, source policy and model IDs; disclose unequal aggregate output
  and the marginal two-call cost. It is a blocked separate experiment plan, not
  a provider budget, permission, result or execution implementation.
- `validate_m4_decision(envelope, scopes, decision)` requires an actual complete
  independently reviewed baseline plus an explicit independent assessment bound
  to its summary digest. For this slice the supported optional-skeptic decision
  is `defer`, with rationale; an executed skeptic requires its own future reviewed
  result contract and cannot be invented in this artifact. Require `hold` or
  `proceed`, stated measured benefit (`supported`, `not_supported`, `inconclusive`),
  nonempty rationale and exact case/mode/dimension references into real reviews.
  `proceed` requires `supported`; accepted references are not semantic proof.
  Report a recorded operator decision and conditional M4 planning gate, not
  authorization for deployment, spending or implementation claims.

`agora/evaluation_evidence.py` plus provider journal changes/tests are worker A's
paths. `evaluation_review.py`, `scripts/evaluate.py` offline command integration
and its tests are worker B's paths. Neither edits the other's files. The
orchestrator owns docs/integration. No credentials, live DB, inference, outreach,
Git publication or paid probes are in worker scope.

## Offline CLI and acceptance

Add offline `inspect-run --directory PATH` (provider export layout),
`review-template --directory PATH --output NEWPATH`, `check-review --directory
PATH --review PATH`, and `compare --canary PATH --canary-review PATH --remaining
PATH --remaining-review PATH --output NEWPATH`. Exports remain exclusive/private;
no CLI may import operator code, discover keys, execute providers or silently
promote synthetic evidence. Default live acceptance rejects synthetic records;
explicit `--allow-synthetic` is permitted only for inspection/review/comparison,
clearly labeled in outputs, never next-stage gates. Read only the fixed expected
JSON/JSONL names with bounded byte sizes; malformed artifacts fail sanitized.

Use fake transports/counters and disposable paths. Cover rehashed structural
forgeries, peer transcript drift, selected-answer/citation mismatch, corrupt
usage/reservations/costs, dropped/extra journal events, timestamp windows, fake
label promotion, scoped overlap/gaps, review binding/quotes/dimensions/NA misuse,
independence attestation, synthetic next-stage rejection and explicit hold/proceed
rules. Local focused tests establish mechanics only. Actual live evidence and
independent semantic judgments remain outstanding until execution is authorized
and the provider/accounting contracts are truthfully established.
