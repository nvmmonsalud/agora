# M3.3 — Conditional Free-quota execution

Dependency: PR #13 at `e98a4d2`. Preserve the frozen eight-case, three-arm,
104-call experiment as a 13-call canary followed by the other 91 calls. The paid
adapter and its input-accounting/reasoning/dollar gates remain intact. This is a
separate funding contract, not a way to set those verification flags falsely.
No actual account facts, key fingerprints, identity documents, private budgets or
live outputs may be committed. Formal checks/reviews remain deferred to November.

## Funding meaning and approval

Public [pricing](https://ollama.com/pricing) describes included credits followed
by purchased credits; the [pricing announcement](https://ollama.com/blog/transparent-pricing)
and [terms](https://registry.ollama.com/terms) do not explicitly establish a
Free-only overdraft/fallback-charge rule. Under a freshly observed Free account,
zero purchased balance and disabled auto-reload, no additional cash charge is
expected on that ordinary prepaid-funding interpretation. This is a conditional
funding assumption, not an independently verified provider-side cash cap.

No model-specific pre-submit input-token bound or reasoning-inclusive output
bound is claimed. Calls, requested output, JSON bytes and wall time are bounded
locally; actual input/hidden reasoning consumption remains provider-dependent.
Nominal usage valued at published rates is separate from additional cash charges.
Quota exhaustion, missing/invalid usage, timeouts and errors stop without retry.
Never purchase credits, subscribe, change billing or fall back to another model.

The exact manifest binds a fixed funding-assumption statement and
`approval_requires_explicit_funding_assumption_acceptance: true`. It must not
prewrite that the user accepted it. The execution API requires the exact approved
digest plus `funding_assumption_accepted=True`, supplied only after the user's
concrete approval of that scope and residual assumption. Canary and remaining
scope require separate approvals and new directories; no automatic continuation.

## Manifest module (worker A)

Create `agora/evaluation_free_budget.py` with strict `FreeBudget` and
`FreeModelBudget` schemas, `draft_free_budget`, `seal_free_budget`,
`read_free_budget`, `free_preflight`. Use canonical digest/type validation;
explicitly reject boolean/numeric aliases for numeric/boolean literal fields.
No credentials, account/network access or filesystem writes in these functions.

Payload fields are frozen as follows (all fields are required in the normalized
sealed payload; drafts supply blocked defaults):

- `version: "agora-free-quota-budget-1"`, `plan_sha256`, fixed `endpoint`,
  `stage: "canary" | "remaining"`, ordered `case_ids`, canonical absolute
  `run_directory`, `max_calls`, `max_requested_output_tokens`, `expires_at`.
  Canary is exactly the first corpus case, 13 calls/9216 requested output;
  remaining is exactly the other seven cases, 91 calls/64512 output. Bind the
  existing plan's byte, retrospective token and timeout limits by its digest.
- `account_mode: "free-starter-quota"`, `free_plan_verified: false`,
  `zero_purchased_balance_verified: false`, `auto_reload_off_verified: false`,
  `account_evidence_reference: ""`, `account_evidence_sha256: null`,
  `verified_at: null`. Ready execution requires current truthful confirmations
  and nonempty private evidence references/hashes. Require UTC timestamps with
  verification <= now < expiry <= verification + one hour.
- `key_account_binding_verified: false`, `key_sha256: null`,
  `key_binding_evidence_reference: ""`, `key_binding_evidence_sha256: null`.
  Require evidence binding the explicitly supplied key to the same observed
  account; the adapter compares the supplied key's SHA-256 without logging it.
  Identity evidence is an explicit operator input, not discovered by this code.
- `additional_purchase_nusd: 0`, `expected_additional_cash_nusd: 0`,
  `provider_cash_hard_cap_verified: false`, `input_token_bound_verified: false`,
  `reasoning_output_bound_verified: false`, and
  `approval_requires_explicit_funding_assumption_acceptance: true` are immutable
  literals with strict JSON types. `funding_assumption` is a module-defined fixed
  string stating the prepaid interpretation and unverified fallback/overdraft
  behavior. None is a claim that cash charges or hidden token consumption were
  independently bounded.
- `models` uses the same planned-model keys and supported wire mapping as the
  existing plan. Each model has `wire_model`, `starter_access_verified: false`,
  `availability_reference: ""`, `nominal_input_nusd_per_token`,
  `nominal_output_nusd_per_token`, `nominal_rates_verified: false`,
  `nominal_rate_reference: ""`. Draft nominal rates reuse the public snapshot;
  ready execution requires fresh availability/rate references. They value
  reported usage, not a cash bill or an exact pre-submit reserve.
- `canary_review_verified: false`, `canary_budget_sha256: null`, `canary_results_sha256: null`,
  `canary_review_sha256: null`, `canary_review_reference: ""`. Canary budgets
  retain those defaults. Remaining budgets require actual validated canary and
  independent review hashes/reference, recorded truthfully before a separate
  exact-budget approval. These declarations are trusted operator evidence, not
  cryptographic proof of review.

`free_preflight` returns actionable blockers, exact digests/scope/limits and
explicit unknown accounting/funding limits. Existing run paths block; parent
existence is diagnostic and exclusive creation remains authoritative. It may not
turn the immutable unknown flags into blockers inherited from the paid contract.
Add only offline `free-budget --plan --stage --run-directory --output` and
`free-preflight --plan --budget` commands to `scripts/evaluate.py`. Drafts never
approve spending. No live CLI or operator module imports.

## Explicit provider module (worker B)

Create `agora/evaluation_free_provider.py` with `FreeQuotaOllama` and
`run_free_quota(envelope, budget_envelope, *, approval_sha256,
funding_assumption_accepted=False, api_key, transport=None, canary_evidence=None)`.
The constructor accepts the same optional `canary_evidence`. For remaining scope,
require the actual `{budget, result, journal, review}` canary object; validate its
Free journal and quote-anchored independent review, exact first-case scope, and
all three hashes against the manifest before path/client creation. A completed
flag or bare attestation is insufficient. Use the orchestrator's
`validate_free_canary(envelope, remaining_budget_envelope, canary_evidence)` helper
from `evaluation_free_evidence.py` for this shared check. Canary scope requires
no preceding evidence. No counter registry,
key discovery, billing API, model fallback or purchases. Before any directory or
HTTP-client creation require strict ready free preflight, exact digest approval,
explicit acceptance exactly `True`, a nonempty key matching the private bound
fingerprint, and a usable parent. Preserve exclusive mode-0700 directory creation,
private budget file and fsynced journal. `httpx` disables redirects/environment
proxies, serializes one non-streaming attempt per request, and uses frozen limits.

Validate exact request fields/model/output limits, scope maximum calls and output
requests, actual wire JSON byte size and expiry immediately before submission.
Use the same endpoint/model mapping and reported-usage/answer checks as the paid
adapter, including exact response model, one choice, no tools, strict integer
usage and reported output overrun detection. Bound raw response bytes to 256 KiB;
the harness still bounds selected answer text to its existing 32 KiB contract.
Errors/cancellation/unknown billing stop and preserve submitted-attempt evidence;
never call an uncertain nominal cost zero or report cash charges verified.

Journal schema is a separate version, not a paid accounting journal:

- Opening `event: budget`, `version: "agora-free-quota-provider-1"`,
  `budget_kind: "free-starter-quota"`, `transport_kind` (`direct-http`/`custom`),
  strict `synthetic`, `started_at`, `plan_sha256`, `budget_sha256`, `key_sha256`,
  `funding_assumption_accepted: true`.
- Before HTTP, fsync `event: submission` with `number`,
  `planned_request_sha256`, `wire_request`, `wire_request_sha256`, `submitted_at`,
  `status: submitted`, `response: null`, `nominal_usage_nusd: null`.
- A valid usage/answer response yields `event: outcome` with the same entry,
  `status: completed`, full response and integer `nominal_usage_nusd` calculated
  from reported usage and nominal manifest rates. Failures yield a sanitized
  stopped record, preserve the attempt and explicit nominal uncertainty.
- Final `event: summary` matches `summary()` exactly except the event key.
  Summary includes `version: "agora-free-quota-accounting-1"`,
  `budget_kind: "free-starter-quota"`, `submitted_calls`, `requested_output_tokens`,
  `known_nominal_usage_nusd`, `uncertain_calls`, `stopped`, `stop_reason`,
  `expected_additional_cash_nusd: 0`, `cash_charges_verified: false`, and clear
  funding/usage assurance strings. No fake input-token reserve or paid-cap fields.

`run_free_quota` uses the unchanged harness, labels custom transport synthetic,
adds the budget digest and summary under the existing result accounting field,
exports standard evidence and closes resources. Expiry and all submission limits
must fail before HTTP; on external cancellation retain the durable journal.

## Integration and acceptance (orchestrator)

Create a separate free-journal validator in `evaluation_free_evidence.py` with
`validate_free_provider_evidence` matching the paid validator's public signature.
Reconstruct completed protocol/wire events, strict key/cost/usage/time bindings,
original ready free preflight, call/output limits and exact summary. Its summary
must label nominal usage separately from cash charges. Add explicit version-based
dispatch for inspection/comparison; do not pass a Free manifest through paid
validation or describe nominal usage as verified cash cost. Skeptic cost planning
must disclose unknown free-token bounds instead of inventing a paid upper bound.

Focused local tests use fake transports/keys/claims and disposable paths only.
Cover each blocked gate before client/path creation, wrong bound key, missing
explicit assumption acceptance, expiry/time windows, exact scope/digest/type
rejection, durable before-HTTP submissions, quotas/redirects/errors/unknown usage/
cancellation/oversized replies/overruns, actual synthetic 13+91 exports and strict
free evidence/independent review integration. Synthetic evidence stays blocked
from real baseline gates. No actual inference or private facts enter test captures.
No full CI/formal review/merge occurs until the user's November release gate.
