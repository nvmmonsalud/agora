# Prompt-only JSON candidate: frozen offline design

Base: merged main `de73cc6` (PR18) plus the locally verified expiry-boundary
correction; work branch `feat/agora-structured-prompt-candidate`. Freeze the
offline design of a separately versioned prompt-only JSON candidate, as directed
by [status item 19](../STATUS.md) and the
[route/treatment feasibility proposal](../plans/2026-10-26-structured-route-treatment-feasibility.md).

No live inference, credential use, account or billing change, database
operation, provider probe, publication, merge or deployment is part of this
slice. Nothing here advances `M4`, which stays hold.

## Preparation and ownership

Read root AGENTS/CLAUDE/PRODUCT/STATUS/workflow/reading-map; backend, scripts and
tests instructions; the feasibility proposal, the compatibility assessment, the
blocked real-execution contract, the structured-study registration and review
guide, and the frozen candidate package. One session owns the whole slice: the
scope, the [design](../plans/2026-10-26-structured-prompt-only-candidate-design.md),
the frozen package, the checker, its tests and the verification report. No
children; the slice is small and tightly coupled.

## Frozen design contract

The package is design-only and must remain so. It declares
`status: frozen-design-only-no-executable-protocol`, `live_enabled: false`,
`ready: false`, `model_calls: 0`, `quality_evaluated: false`, `m4: hold`.
Implementation, transport, budget, readiness, funding and admission are out of
scope; a design package is not an executable protocol.

Exactly one treatment variable is defined: the added instruction. The package
pins the instruction text, the two variant IDs, the forbidden mechanisms
(`response_format`, supplied schema, constrained decoding, retry, repair,
fallback, rewriting), the unchanged-input list, the invalid-object policy, the
five hard gates, the scope arithmetic and the authority limits.

Corpus decision: **fresh cases are required.** The twelve
`structured_response_cases_v1` cases stay bound to
`agora-structured-study-protocol-1`, which remains frozen and blocked; all twelve
V5 cases (six screen and six confirmation) stay excluded. Corpus identity (ID, path, version, digest) is
deliberately unfrozen because no cases exist; the successor must register a
separate versioned corpus freeze before observation. This slice authors no cases
and edits no corpus.

Three further surfaces are frozen here so they cannot be settled after output
exists: the insertion rule (`"\n\n"` plus the instruction, appended to the first
system message of every one of the 13 submissions, with control byte-identical
to the registered request), the selected surface (`answer` for the prompt variant,
complete text for control, with malformed calls selected and reviewed as raw
only), and the format gate's scope (assessed on `prompt-only-json` calls only,
with a failure reported as a format-only finding and no semantic or paired
comparison following).

The candidate must not pass, or be described as, the frozen schema study's
validators. It declares that distinction explicitly and the checker refuses a
package that claims the schema protocol's identity or readiness.

## Acceptance and limits

`scripts/check_structured_candidate.py` recomputes the canonical digest, pins the
expected identity, instruction digest, scope arithmetic and referenced-file
digests, and returns bounded design metadata only. It refuses: a digest or field
mismatch, an edited instruction or design document, `live_enabled`/`ready` true,
a nonzero model-call count, a claimed quality evaluation, a non-hold `M4`, a
missing/oversized/symlinked/duplicate-key/non-finite input, and any attempt to
read outside its fixed file list.

Run the focused checker and its tests, the full offline core with Node present
and JUnit skip rejection, plus the agent, corpus, security and whitespace checks.
Record actual results; a local pass is not hosted CI, semantic quality, provider
compatibility or M4 clearance. Review the fixed diff in separate Standards and
Spec sessions before handoff.
