# M3.3 — Budgeted provider adapter and preflight

Implement provider-budget preparation and a guarded Python execution API on the
merged offline harness. Do not execute real inference, inspect private account
settings, change subscriptions, buy credits, modify the live DB or merge PRs.

## Contract

- Offline CLI commands create a draft budget and preflight it. No live CLI command
  or automatic credential loading. Drafts are blocked, not spending approvals.
- Bind the plan digest, exact ordered case scope, endpoint, explicit planned-to-
  wire model mapping, rates, verification references, expiry, call/output/input
  limits, dollar allowance, zero additional purchases and absolute run directory.
  Defaults propose $1 existing usage credits and 8192 input tokens/call.
- Restrict this adapter to `https://ollama.com/v1`, credit-priced accounts and
  explicit model mappings. Current public prices/tags are draft evidence only;
  private account access, tokenizer and reasoning billing remain unverified.
- Preflight must reject changed JSON types/digests, legacy/unconfirmed pricing,
  expired evidence, missing confirmations, unknown mappings, insufficient credits
  and invalid limits before any network or credential access.
- Require an explicit approval matching the exact ready budget digest plus an
  injected trusted model-specific input counter whose identity matches the
  verified manifest. Never use bytes/4 as hard token accounting. Count the actual
  wire messages, including peer transcripts. Counter must include chat framing.
- Reserve input count times input price plus requested maximum output times output
  price before each submission, using integer nano-USD accounting. Serialize calls.
  Reconcile valid usage; retain the reservation and stop on missing usage, errors,
  cancellation or timeout. Stop on accounting overruns/model mismatch; disclose
  that provider contract violations can exceed the allowance. No retries/redirects.
- Create the approved run directory exclusively before networking. Journal and
  fsync reservations before submission and outcomes afterward, without auth or SDK
  error strings. Never reuse a run directory. Keep uncertain costs explicit.
- Distinguish pre-submission refusals from actual provider calls in harness results.
  Preserve exact wire requests, selected answers, usage and budget evidence. Export
  review templates with semantic verdicts empty. No product/UI changes.

## Canary and remaining gates

Allow ordered case subsets bound into the budget/result. A one-case canary is
13 calls; the remaining seven cases are 91 calls, so disjoint budgets can complete
the 104-call experiment without replaying the canary. No automatic continuation
or resume. User reviews the canary before separately approving the remaining scope.

Acceptance uses fake HTTP transport/counters only: blocked gates make zero calls,
reservations precede requests, precise cost reconciliation, unknown usage/errors/
timeouts/cancellation retain reservations, real call counts, scope integrity,
exclusive private files, redaction, regression suite and independent reviews.
No production cap or model-quality claim until account and accounting contracts
are independently verified and a bounded live run is explicitly approved.
