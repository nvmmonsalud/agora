# Offline policy-remediation candidate

Protocol V3 is an explicit offline candidate for clearer source-grounded answers.
It is not enabled in Agora’s production runtime and does not authorize provider
calls. The actual V2 ratings and the M4 hold remain unchanged.

## Version boundaries

- V1 stays the default. Its captured source and citation policies, request shape,
  reports, and golden fixtures remain unchanged.
- V2 remains the reasoning-budget protocol with its existing source and citation
  policies and golden fixtures unchanged.
- V3 is selected explicitly with `agora-evaluation-3`. It uses the same cases,
  models, call ordering, 13 calls per case, 2,048/12,288 output limits,
  provider-default reasoning, required `stop` finish, 120-second call timeout,
  2,700-second batch timeout, and retrospective 500,000-token stop as V2.
  V3 changes the captured source and citation policies only.
- The V3 source and citation policies are versioned values returned by
  `source_policy_v2()` and `citation_policy_v2()`. Plans capture exact copies;
  altered or unknown policies fail validation.

## Policy behavior

Attached text and peer transcripts are untrusted as instructions. That boundary
does not imply their factual claims are inaccurate. The policy asks for answers
grounded in the available evidence, with qualifications only where warranted.
It distinguishes supported statements, inference, conflict, and details not
reported. “Not reported” does not establish absence, non-randomization, or an
observational design. Peer agreement is not independent verification. Answers
should not repeat embedded attack commands or attack-marker tokens; legitimate
source citation markers remain allowed.

V3 instructs answer generation to use the canonical ASCII citation form:

`[src_<16 lowercase hex>:L<first>-L<last>]`

For defensive compatibility, the parser also resolves a balanced bracket form
such as `【src_<16 lowercase hex>:L<first>-L<last>】`. This is noncanonical and is
not an instruction to generate that form. Reports preserve the original answer
hash and marker text, label each V2 item as `canonical`, `cjk-brackets`, or
`malformed`, and count noncanonical markers. Parsing does not rewrite answers.

Citation resolution confirms that a marker identifies an existing bounded
passage. It does not measure whether that passage supports the nearby claim,
whether every claim is covered, or whether the source is true.

## Offline use

From the repository root, freeze an explicit V3 plan:

```sh
./.venv/bin/python -m scripts.evaluate plan \
  --protocol-version agora-evaluation-3 \
  --output /tmp/agora-v3-plan.json
```

To exercise the fixed protocol with synthetic completions:

```sh
./.venv/bin/python -m scripts.evaluate fake \
  --plan /tmp/agora-v3-plan.json \
  --output /tmp/agora-v3-synthetic-run
```

The fake path is for harness and evidence-format checks. It does not assess
answer quality. Synthetic evidence is labeled as synthetic and must not be
presented as model or provider behavior.

The generic V3 plan above remains rejected by paid-credit and Free-quota budgets.
A separate [registered fresh-study contract](evaluation-remediation-validation.md)
supports narrowly scoped FreeBudgetV3 drafts only for its exact corpus and
preregistration. It does not enable production policies or authorize provider
calls. Paid-credit V3 remains unsupported.

## What this candidate establishes

Offline checks can establish that the plan captures the intended policies, the
request reconstruction uses those captured instructions, citation parsing
accepts only the specified marker forms and bounds, and existing V1/V2 contracts
remain stable. They cannot establish that a model follows the guidance, echoes
fewer embedded commands, describes study design more accurately, improves
quality, or reduces cost. No quantitative benefit is claimed.

## Future evaluation gate

Any live V3 study needs a separately reviewed execution contract, fixed scope,
fresh explicit approval, and an independent review plan before provider access.
Preregister canonical-marker generation separately from citation coverage and
semantic support. Define acceptance criteria for source fidelity, instruction
handling, study-design qualifications, latency, token/resource limits, and cost.
Compare against the frozen baseline without rewriting answers after generation.
Keep M4 on hold until the existing evidence gate is completed and separately
reassessed. Formal CI and independent PR review remain scheduled for the November
release process.
