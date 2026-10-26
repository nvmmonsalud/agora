# Synthetic timed executor integration verification

Date: 2026-10-26. Base `5c4cf64` plus the preserved local overlay. Governing
[contract](../milestones/2026-10-26-timed-evaluation-integration.md) and
[offline guide](../evaluation-timed-simulation.md).

## Delivered behavior

Added a separately versioned synthetic executor and evidence checker. The executor
runs the exact registered paired plans through injected fake callbacks, samples
monotonic boundaries during execution, and fsyncs submission/outcome records and
final artifacts in an exclusive private directory. Outcomes preserve returned text
before engine processing, so later cancellation does not erase earlier outputs.
Cancellation persists partial artifacts before propagating; failures stop without
retry, fallback or second-policy dispatch. Nonpositive or undersized first-policy
timing stops before continuation.

The checker reconstructs requests, peers, results and selected answers, binds the
timing capture and journal, checks every request/response hash and raw string,
global sequence and serial monotonic containment. UTC observations remain valid
diagnostic samples and may jump. Synthetic inspection requires explicit opt-in.
Existing live admission APIs reject the new envelope before client construction.

This is **synthetic-only integration**, not a real provider executor. Callbacks
are trusted code, not a sandbox; callers must supply fakes. No provider client,
key discovery, funding interface or live CLI was added. The `Completion` interface
does not supply provider wire payloads; this slice makes no raw HTTP capture claim.
Timing/result coherence does not establish authenticity, semantic quality or M4
clearance. Existing engine, timing utility, V1–V5 plans/runners/gates and production
behavior remain unchanged.

## Verification and review

Two bounded Luna workers used isolated worktrees with disjoint runner/evidence
ownership. Root integrated their files, added combined-path and legacy-refusal
tests, tightened callback/clock pre-dispatch guards, and required policy timing
validation before continuation. Separate Sol Standards and Spec contexts reviewed
the fixed ten-file slice and each ran all 35 focused tests. Both report no
actionable findings. They did not independently inspect private historical data
or perform semantic model review; formal PR clearance remains deferred.

Final offline core:

```sh
./.venv/bin/python -m pytest --ignore=tests/browser -q --junitxml=/private/tmp/agora-timed-integration-final-20261026.xml
```

**1,137 passed, zero failures/errors/skips**, verified from JUnit. The 35 new cases
cover completed screen/confirmation simulations, mutation isolation, malformed
input/path refusal, clock failures, UTC jumps, unknown usage, finish limits,
callback failures, cancellation durability, artifact tampering and legacy rejection.
An audit-guarded standalone demo produced 156 fake callbacks and 312 journal events,
passed opt-in evidence checking, and attempted no network, database or credential
file operations. Its 319 UTC observations deliberately alternate directions.
Files were 0600 inside a 0700 directory. This is not model quality evidence.

Agent setup, historical protocol, tracked and explicit slice secret scans,
whitespace and link checks pass. One keyword finding was verified as the
`synthetic-unused-key` legacy-refusal fixture and allowlisted by exact file/type/hash;
no broad exclusion was added. The existing Starlette deprecation warning remains.

Root's read-only actual V5 replay reproduces the saved comparison exactly;
execution, screen and confirmation drafting still refuse. All eleven recorded
private input hashes match. No new real model calls or account access occurred.
See the [redacted metadata](../../captures/timed-integration-2026-10-26/summary.json).

## Remaining work

Next is the separately scoped offline structured-response prototype with raw-output
preservation and fake-provider tests. Real executor/admission integration needs a
new frozen execution/evidence/budget contract and exact approval. V5 confirmation
stays blocked; M4 remains hold / benefit inconclusive / skeptic defer.

Browser tests were unrun for this non-UI slice. Formal CI/PR checks and merges remain
deferred to November. Nothing was committed, published or deployed.
