# Prompt-only JSON candidate design verification

Date: 2026-10-26. Base: merged main `de73cc6` plus the locally verified
expiry-boundary correction; branch `feat/agora-structured-prompt-candidate`.
Governing [scope](../milestones/2026-10-26-structured-prompt-only-candidate.md).
This is a frozen offline design, not an executable protocol, a provider
observation, a grant or a quality result.

## What was frozen

`captures/structured-prompt-only-2026-10-26/candidate.json` binds, under one
canonical SHA256, the candidate identity
`agora-structured-prompt-only-candidate-1`, the single treatment variable (the
added instruction and its digest), the forbidden mechanisms
(`response_format`, supplied schema, constrained decoding, retry, repair,
fallback, output rewriting), the eleven unchanged inputs, the invalid-object
policy, the five hard gates, the proposed scope arithmetic, the analysis limits
and the authority flags.

Three claims are structurally refused rather than merely documented:
`live_enabled`, `ready` and `quality_evaluated` must be false; `model_calls` and
`cases_authored` must be zero; `m4` must be `hold`; every `authority` flag must
be false; and a package that adopts the frozen schema study's identity
(`agora-structured-study-protocol-1`) or any non-descriptive analysis claim is
refused.

Corpus decision: **fresh cases are required.** The twelve
`structured_response_cases_v1` cases stay bound to the blocked schema protocol,
and the six V5 confirmation cases stay excluded. This slice authors no case
content and edits no corpus, registration, protocol or historical artifact.

The instruction text is not hand-maintained in the package: it is extracted from
the [design document](../plans/2026-10-26-structured-prompt-only-candidate-design.md)
when the package is sealed, so the design prose and the frozen bytes cannot drift
apart silently.

## Verification

`./.venv/bin/python -m scripts.check_structured_candidate` passes and returns
bounded design metadata only (`design_only: true`, `model_calls: 0`,
`ready: false`, `m4: hold`). The focused suite is 35 cases: identity, the
distinctness-from-schema-study assertions, 21 executable-capability and
analysis-claim mutations, an edited instruction, an edited design or scope
document, a resealed package against a stale pin, five malformed-text shapes
(duplicate keys, non-finite numbers, trailing data, wrong root types), a
symlinked package, an oversized package, a missing referenced document, and
nonzero CLI refusal with empty stdout.

The full offline core passes 1407 cases with zero skips, JUnit-checked by
`scripts/check_test_results.py`; the pre-existing suite was 1372, and this slice
adds 35. `check_agents`, `check_evaluation`, `check_security` and
`git diff --check` pass, and Node 24 is present for the JS checks.

Two of the first 35 test runs failed and both were test defects, not code
defects: one mutation wrote a field's own correct value, and one `.replace()`
matched nothing because the instruction wraps across lines, so neither mutated
anything. The mutations were corrected to actually change the package; no
assertion was relaxed, and the checked module was not altered to make them pass.

## Limits

Nothing here was executed against a provider. The instruction's real behavior,
the model's willingness to emit JSON, actual malformed rates and any quality
difference are all unknown, and local parsing cannot establish provider schema
enforcement. The scope arithmetic is a design figure that authorizes no spend.
Any real run needs implemented and independently reviewed route-specific
transport, provenance and evidence controls, fresh readiness, explicit funding
acceptance and a new exact digest-bound single-use stage grant; confirmation
needs its own later grant. Hosted CI remains blocked by GitHub billing startup
failures, so no hosted check covers this branch. `M4` stays hold, and this slice
does not inform that decision.
