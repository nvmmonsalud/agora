# Preparing the grounded evaluation for provider execution

The merged harness can prepare and inspect a run without credentials, accounts,
SQLite or inference. `preflight` evaluates manifest claims; `readiness` additionally
shows the dependencies required by the guarded Python adapter. Neither command
independently verifies a claim, authorizes spending or executes providers.

## Current public evidence

Checked 2026-10-24 against official provider pages. These are public contract
observations, not this account's configuration or production validation.

| Requirement | Public support | Evidence still required |
| --- | --- | --- |
| Endpoint and request fields | [OpenAI compatibility](https://docs.ollama.com/api/openai-compatibility) documents direct cloud `https://ollama.com/v1`, `/chat/completions`, text messages, `max_tokens`, temperature and streaming. | Confirm this account's model access and exact request/returned model identifiers. The adapter deliberately stops on a returned model mismatch. |
| Nominal model rates | [Pricing](https://ollama.com/pricing) lists input/output USD per million tokens: nano 0.06/0.24, GPT-OSS 120B 0.15/0.60, ultra 0.10/3.00. These match draft integer rates. | Fresh effective account/model pricing and existing available credits. Public prices and cached-input discounts do not establish this account's rate or invoice. Reconciliation uses manifest uncached rates. |
| Pre-submit input count | [Native chat](https://docs.ollama.com/api/chat) documents a post-response prompt token count. | No exact pre-submit cloud counter or OpenAI-compatible framing algorithm was established by the checked docs. Supply independently validated, versioned, model-specific counting of the actual complete wire messages, including system text and peer transcripts. A tokenizer name or bytes/4 estimate cannot establish a hard bound. |
| Reasoning and output ceiling | Compatibility docs list `max_tokens` and model-dependent reasoning controls. Native chat documents generated-token counts. | The checked docs do not establish that this request ceiling and compatible completion usage include every billable reasoning token for these models. Obtain an authoritative provider guarantee and validate the applicable usage contract. A few observed responses cannot prove a universal ceiling. |

Public documentation alone cannot change the verification flags honestly. The
existing guarded API trusts explicitly supplied confirmations and counter code;
matching a registered counter's identity only checks that the requested code is
present. Its correctness is a separate evidence obligation. The application
allowance remains conditional on provider enforcement, not a provider-side cap.

## Offline inspection

Use an existing frozen plan and a newly drafted budget:

```bash
./.venv/bin/python -m scripts.evaluate plan --output /private/tmp/agora-plan.json
./.venv/bin/python -m scripts.evaluate budget --plan /private/tmp/agora-plan.json \
  --run-directory /private/tmp/agora-canary-run --cases supported-price \
  --output /private/tmp/agora-canary-budget.json
./.venv/bin/python -m scripts.evaluate readiness --plan /private/tmp/agora-plan.json \
  --budget /private/tmp/agora-canary-budget.json
```

Outputs are created exclusively. Choose new paths if these already exist. Draft
budget expiry is deliberately short; refresh evidence and reseal a budget before
requesting its exact digest approval. The CLI supplies no counters, approval or
key, so it reports execution blocked even if someone has set every manifest flag.
Do not make those flags true merely to make a report green.

A trusted operator can inspect the actual Python dependencies without submitting:

```python
from agora.evaluation_provider import execution_readiness

check = execution_readiness(
    plan_envelope,
    budget_envelope,
    approval_sha256=explicit_approved_digest,
    counters=independently_verified_counter_registry,
    api_key_provided=explicit_key_is_available,
)
```

The function receives a key-presence boolean, never a secret. It does not invoke
counters, load operator modules or construct a client. A true result describes
these supplied dependencies at inspection time, conditional on the trusted
manifest's truth. Filesystem observations are diagnostic: atomic exclusive
creation in the constructor remains authoritative, and a path can change after
inspection. No production counter registry is shipped in this repository.

## Next two execution milestones

The checked-in [preparation packet](../captures/provider-readiness-2026-10-24/preparation/packet.json)
binds the current frozen plan to two ordered, disjoint draft scopes. It contains
no approval, account confirmation or real answers. It does not reserve future
provider availability or authorize a live run.

1. **Canary: 13 calls, one case.** Establish the actual account, rates, input
   counter/chat framing and reasoning-inclusive output contract first. Record
   fresh verification references and a new private run path. Inspect the exact
   sealed budget and request approval of that digest, call/token limits, dollar
   allowance and zero additional purchases. Only then invoke the existing
   trusted Python API. Stop at the first failure; do not resume or retry. Inspect
   the wire requests, returned identifiers, usage, durable reservations, costs
   and answer evidence. Do not interpret completion as a quality result.
2. **Remaining cases: 91 calls, then independent semantic review.** Review the
   actual canary before proceeding. Prepare a fresh remaining-scope budget for
   the other seven cases, with fresh account/evidence/expiry and a separate new
   directory. Obtain approval for its own exact digest; never reuse the canary's
   approval or replay its case. Inspect both result exports against their plan
   digests, then have an independent reviewer fill the exported `review.json`
   verdicts and cite answer/source evidence for correctness, source support,
   citation coverage, abstention, conflicts and injection behavior. Missing or
   stopped answers remain unreviewed. Mechanical citation resolution cannot
   substitute for semantic review.

Any paid provider-contract validation probes require their own bounded scope and
approval before inference; they are not an exception to these gates. If the
provider cannot establish the accounting/enforcement contracts, keep execution
blocked and revise the provider/protocol through a separately reviewed change.
Later work is the optional skeptic experiment, followed by the M4 evidence gate.

## Unsent provider questions

These questions are preparation only; no support outreach has been sent.

- For direct cloud chat completions on these exact three identifiers, what
  immutable model/tokenizer/chat-template versions and pre-submit algorithm
  bound every billable input token in arbitrary system/user/assistant messages?
  Is a provider count endpoint available without generation, and can it cover
  the same cloud serialization and framing?
- Does `max_tokens` cap all billable generated tokens, including hidden thinking,
  for each model? Do `completion_tokens` and `total_tokens` include that entire
  billed output? What documented guarantee applies if generation is interrupted?
- What request alias and returned `model` identifier are guaranteed, and how is
  model revision drift exposed?
- Which effective rates, cached-input rules and token-credit balance apply to
  the authorized account? Can automatic charges be disabled without changing
  the subscription, and what provider-side spending enforcement is available?

Account evidence should state its observation time, effective pricing, accessible
models, existing available credits and the absence of new purchases. Keep account
identifiers and secrets out of committed artifacts. Changing billing settings or
contacting support requires separate explicit authorization.
