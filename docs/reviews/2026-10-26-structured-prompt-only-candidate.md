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
added instruction and its digest), the insertion rule (`"\n\n"` plus the
instruction appended to the first system message of all 13 submissions), the
forbidden mechanisms (`response_format`, supplied schema, constrained decoding,
retry, repair, fallback, output rewriting), the eleven unchanged inputs, the
selected surface per variant, the six review dimensions, the invalid-object
policy, the five hard gates (with the format gate scoped to `prompt-only-json`
calls only), the proposed scope arithmetic, the analysis limits and the authority
flags.

Three claims are structurally refused rather than merely documented:
`live_enabled`, `ready` and `quality_evaluated` must be false; `model_calls` and
`cases_authored` must be zero; `m4` must be `hold`; every `authority` flag must
be false; and a package that adopts the frozen schema study's identity
(`agora-structured-study-protocol-1`) or any non-descriptive analysis claim is
refused.

Corpus decision: **fresh cases are required.** The twelve
`structured_response_cases_v1` cases stay bound to the blocked schema protocol,
and all twelve V5 cases (six screen and six confirmation) stay excluded. This slice authors no case
content and edits no corpus, registration, protocol or historical artifact.

The instruction text is not hand-maintained in the package: it is extracted from
the [design document](../plans/2026-10-26-structured-prompt-only-candidate-design.md)
when the package is sealed, so the design prose and the frozen bytes cannot drift
apart silently.

## Verification

`./.venv/bin/python -m scripts.check_structured_candidate` passes and returns
bounded design metadata only (`design_only: true`, `model_calls: 0`,
`ready: false`, `m4: hold`). The focused suite is 62 cases: identity, the
distinctness-from-schema-study assertions, a copied-package baseline that must
pass, 35 executable-capability, leaf-field and analysis-claim mutations plus a
test proving none of them is a silent no-op, an edited instruction, an instruction
naming a transport field with both pins and the prose moved, prose drift with every
digest moved and the package repinned, an edited design or scope document, a resealed package against a
stale pin, eight malformed-text shapes (duplicate keys, `NaN`, `Infinity`, `1e400`,
trailing data, wrong root types, empty), a leaf symlink, a symlinked parent
directory, a non-regular leaf, an oversized package, a missing referenced
document, the root-default argument, frozen-scope arithmetic invariants, and
nonzero CLI refusal with empty stderr-matching stdout.

The full offline core passes 1434 cases with zero skips, JUnit-checked by
`scripts/check_test_results.py`; the pre-test-count baseline was 1372, and this
slice adds 62. `check_agents`, `check_evaluation`, `check_security` (after the
reviewed digest findings were allowlisted, with stale entries pruned), `pip-audit`
and `npm audit` (both run earlier in this session), `git diff --check` and the
pre-existing `check_structured_study` all pass, and Node 24 is present for the JS
checks.

Two of the first 35 test runs failed and both were test defects, not code
defects: one mutation wrote a field's own correct value, and one `.replace()`
matched nothing because the instruction wraps across lines, so neither mutated
anything. The mutations were corrected to actually change the package; no
assertion was relaxed, and the checked module was not altered to make them pass.
That failure mode is now itself a test (`test_no_mutation_is_a_silent_no_op`).

## Independent review and re-freeze

The first sealed version was reviewed by separate Standards and Spec sessions
against its fixed diff. Standards found a genuinely failing gate: eight
high-entropy findings from the pinned digests, with this report wrongly asserting
the scan passed. It also found a copied-fixture baseline that never had to pass,
unpinned `pytest.raises` calls, three leaf fields left unpinned while the scope
claimed them pinned, a prose-equality test that could not fail for its stated
reason, and one unreachable guard. Spec found four design defects that matter
more: the format gate did not say which variant it applied to, so a literal
reading made the control arm fail by construction; the insertion rule was not
frozen at all; the selected surface and review schema were asserted but never
defined; and two gates were silently narrower than the frozen gates they claimed
to preserve.

Design defects were fixed in the design and the package was re-sealed as a new
digest; the checker and test findings were fixed in the checker and the tests. A
second verification round then found the residuals that fixing half of a defect
leaves behind: the malformed-to-NA rule was still unscoped, so control answers
would have been all-NA for the same reason the format gate was once broken; gate
three and gate four did not define their precedence; gate one had lost the frozen
marker-union and echo-separation reporting rules; gate four lacked the frozen
per-verdict anchors and independence attestation; and the V5 exclusion had moved
to all twelve cases in the package while four documents still said six. Those were
batched into a third seal rather than patched individually.

Format conformance is now scoped to `prompt-only-json` and decided before semantic
review; the insertion rule, selected surface and six review dimensions are frozen
fields; gate one carries the union of all four markers and requires separated raw
and rendered reporting; gate four requires anchors and an independence attestation
for every verdict including NA; the malformed policy is normative and
variant-scoped; and the corpus block records that identity is deliberately
unfrozen and must be registered separately. The digest findings are allowlisted as
exact reviewed triples, and the guard is reachable and tested with both pins and
the design prose moved.

This is why the slice carries a third seal: fixing these after case authoring
would have required a new candidate version and a re-derivation of the corpus
slice.

Both re-seals were checked the same way the checker checks the package: by
deleting the defence and watching its test fail. Removing the transport-field
guard fails only the guard test; removing the prose-equality comparison fails only
the prose-drift test. A defence whose test survives its own deletion is not a
defence, which is exactly what the second review round found in the first
re-freeze.

A fourth micro-seal closed two referent defects that are only visible when the design
was read against the corpora it will be executed on. Gate one required the union of
"the four frozen markers", but the only four that exist belong to the schema study
and this design forbids reusing them; it now requires the union of the four markers
the successor corpus itself registers, before any observation, and the corpus block
states that as a registration requirement. Gate four required a literal anchor from
the selected surface for every verdict, which the frozen instruction makes
impossible whenever the model correctly returns an empty answer; it now names the
surrounding structure and explains the empty field, exactly as the frozen review
guide requires. Neither changed the package's shape, its scope arithmetic or any
checker constant other than the pins.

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
