# Conditional execution using included Free quota

This is a separate execution contract for the frozen evaluation. It preserves
its eight cases, three experimental arms and 104 calls, divided into a 13-call
canary and a separately approved 91-call remaining scope. The paid-credit adapter
retains its existing counter, reasoning and allowance requirements.
The [explicit V2 protocol](evaluation-protocol-v2.md) uses a matching Free budget
version with larger requested output and resource limits. V1 remains the default;
every version and scope needs its own exact approval.

Official [pricing](https://ollama.com/pricing) describes included credits being
consumed before purchased credits. For a freshly verified Free account with zero
purchased balance and auto-reload disabled, the ordinary prepaid interpretation
supports an expectation of no additional cash charge. The checked
[announcement](https://ollama.com/blog/transparent-pricing) and
[terms](https://registry.ollama.com/terms) do not explicitly establish the
Free-only fallback/overdraft rule. The user must accept that residual assumption
when approving the exact concrete budget digest. No hard cash cap is claimed.

The contract does not claim a verified pre-submit input-token counter or a
reasoning-inclusive output bound. The application bounds attempts, requested
output, JSON bytes and wall time. It records provider-reported usage, values that
usage at nominal published rates, and stops on missing/invalid usage or uncertain
submission. Those nominal values are not an invoice or verified cash charges.
Quota exhaustion and errors stop the scope without retries, model fallback,
credit purchases, subscription changes or automatic continuation.

## Prepare and inspect without inference

```sh
./.venv/bin/python -m scripts.evaluate free-budget \
  --plan /private/tmp/agora-plan.json --stage canary \
  --run-directory /private/tmp/agora-free-canary-run \
  --output /private/tmp/agora-free-canary-budget.json
./.venv/bin/python -m scripts.evaluate free-preflight \
  --plan /private/tmp/agora-plan.json --budget /private/tmp/agora-free-canary-budget.json
```

Drafts are blocked and unapproved. An operator must supply truthful, fresh
private evidence for account funding state, starter-model access, nominal rates
and binding of the explicitly supplied key to that same account. The manifest
binds private evidence hashes/references and a key fingerprint. Do not commit
those completed manifests or evidence. This code does not discover credentials,
inspect an account or change billing. Evidence expires within one hour; refresh
it and obtain approval of the resulting exact digest before execution.

The immutable manifest fields disclose unknown cash, input-token and reasoning
limits. They are intentional disclosures in this contract. Setting them to true
or supplying paid-accounting attestations is not supported by this adapter.

## Explicit execution after exact approval

The trusted Python API is intentionally absent from the CLI. Only after the user
approves the exact manifest, its scope and its funding assumption:

```python
from agora.evaluation_free_provider import run_free_quota

result = await run_free_quota(
    plan_envelope,
    free_budget_envelope,
    approval_sha256=explicit_approved_digest,
    funding_assumption_accepted=explicit_user_acceptance,
    api_key=explicit_key,
)
```

The default acceptance value is false. The key must match the private bound
fingerprint. A new private directory is created exclusively; submitted attempts
are fsynced before HTTP. Calls are serialized, environment proxies and redirects
are disabled, and response collection is bounded. Errors, quota rejection,
timeouts, cancellation and reported overruns stop the scope. A durable submission
with no known outcome stays uncertain; it is never silently retried or counted
as zero usage. Retain its artifacts for inspection.

A custom HTTP transport is always synthetic. Its declaration is cross-checked
with the results during inspection, but hashes and declarations are not proof of
provider execution or genuine account evidence.

## Canary review and remaining scope

Inspect the completed canary and create the new quote-anchored independent review
using the [artifact workflow](evaluation-evidence.md). A successful call count
alone is insufficient. Complete the independent review, validate it, and record
the canary budget, result and review digests in a fresh remaining-stage manifest.
Obtain separate approval of that digest and its residual funding assumption.

For the remaining API invocation supply `canary_evidence` as the actual parsed
`{budget, result, journal, review}` canary artifacts. The constructor validates the
Free journal, exact first-case scope and independently attested quote-anchored
review against all three manifest digests before creating a path or HTTP client.
Synthetic prior evidence cannot authorize a direct-provider remaining run.

The inspection/review/comparison commands dispatch by the explicit manifest
version. Free comparisons expose `known_nominal_usage_nusd` and
`cash_charges_verified: false`; they do not label these amounts as paid-budget
cost or verified cash charges. Both scopes must use the same funding contract.
The three-arm comparison keeps usage, latency, mechanical markers and semantic
verdicts separate. No composite quality score is generated.

Only the actual complete, independently reviewed baseline can reach the optional
skeptic/M4 decision gates. Free-baseline skeptic planning leaves a token-derived
cost upper bound unknown. A new experiment still needs its own reviewed funding
contract and exact approval. The later M4 implementation remains downstream of
actual measured evidence; this adapter does not complete it.
