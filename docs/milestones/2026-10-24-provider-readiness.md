# M3.3 — Inspectable provider execution readiness

Dependency base: merged evaluation harness/budget API and answer workspace at
`ddd273a`. This slice prepares execution; it performs no paid inference, private
account inspection, credential loading, Telegram sends or live database access.

## Frozen implementation contract

- Add `execution_readiness(envelope, budget_envelope, *, approval_sha256=None,
  counters=None, api_key_provided=False, now=None)` beside the guarded provider
  adapter. Reuse strict existing budget/preflight validation. Invalid/tampered
  artifacts still raise; diagnostic output must not repair or reseal them.
- Return `manifest_ready` separately from `execution_ready`, preserving the
  preflight result and exact plan/budget digests. Manifest confirmations remain
  trusted operator claims, not independent verification. Execution readiness is
  conditional on their truth and applies only to the supplied trusted code.
- Emit structured blockers with stable codes and concrete required actions for
  every existing preflight failure, missing/mismatched approval, absent or
  mismatched `InputCounter` identity, non-callable counter, absent explicit key,
  and missing/non-directory run parent. Never evaluate a counter, access an
  account, load credentials, import operator modules, create directories/files,
  construct HTTP clients or make network calls in this inspection function.
- Filesystem inspection is diagnostic. Preserve atomic exclusive directory
  creation in the constructor and all existing submission/accounting gates;
  inspection cannot guarantee a future path remains available or writable.
- Make `BudgetedOllama` use the same execution check before its existing atomic
  exclusive creation/client construction. A blocked check fails before both.
  Treat callable identity matching as registration validation only; never label
  it as proof of a production tokenizer or provider billing contract.
- Add offline `readiness --plan PATH --budget PATH` CLI. It supplies no counters,
  key or approval and explicitly reports `live_enabled: false`. It cannot run
  providers, discover operator code or grant spending approval.
- Document official publicly supported contracts and unestablished guarantees,
  the explicit trusted-Python inspection seam, and separate 13-call canary and
  91-call remaining-scope preparation. Keep actual production counter, account,
  reasoning-inclusive billing/enforcement and exact-digest approval gates open.

## Acceptance

Regression tests use fake counters/HTTP only. Cover zero side effects for
inspection; manifest-ready versus execution-blocked; exact counter identity and
callability; approval/key/path blockers; constructor rejection before directory
or HTTP creation; and the offline CLI's permanently absent live dependencies.
Retain tamper/type rejection and existing provider/accounting regressions.

Capture the two ordered disjoint scope budgets with their actual SHA-256 digests
using existing offline plan/budget commands. Drafts remain unapproved and blocked.
Each future live scope requires fresh evidence, expiry and its own exact digest
approval. The canary must be reviewed before preparing an approved remaining
budget. Semantic review stays independent and unscored until real answers exist.
