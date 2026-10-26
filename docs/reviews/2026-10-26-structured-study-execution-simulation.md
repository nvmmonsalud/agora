# Structured-study durable simulation verification

Date: 2026-10-26. Base `5c4cf64` plus preserved local overlay. Governing
[contract](../milestones/2026-10-26-structured-study-execution-simulation.md),
[usage guide](../evaluation-structured-study-simulation.md) and
[preceding protocol verification](2026-10-26-structured-study-offline-protocol.md).

## Delivered behavior

Added a separate fake-callback executor and pure completed-evidence inspector.
Both registered variants run serially through exact request/raw-peer reconstruction.
The exclusive private directory has0700 permissions and0600 plans, journal and
final metadata. Submission intents and returned captures are fsynced; raw outcome
persistence precedes body/text parsing. Original body bytes, text hashes, auxiliary
strings and known partial usage remain available on format, usage and clock failure.

The runner stops without retry/fallback on callback error, timeout, malformed
format, unknown usage, resource or clock failure. Cancellation persists a stopped
artifact and earlier captures before propagating. A failed disk raises instead of
reporting completion; successful writes/fsync are prerequisites for durability.
Final files are created exclusively and never overwrite existing content.
Callbacks remain trusted application code, not a sandbox.

The prospective timing version uses one monotonic domain and integer nanoseconds
for call, variant and result containment, retaining UTC as independent diagnostics.
Each variant receives its own120s/call,2700s and500000-recorded-token stop limits.
The checker binds every request, capture, count, result and journal interval and
refuses default inspection, real declarations, partial/stopped and resealed
inconsistent artifacts. Coherent synthetic evidence cannot advance any stage.

No provider client, key/endpoint discovery, live command, funding/readiness or real
admission path was added. Existing timing, prototype, V1–V5 and registered artifacts
remain unchanged. Capture hashes do not authenticate transport completeness,
provider execution, usage, billing, semantic correctness or reviewer independence.

## Integration and independent review

Sol coordinated two isolated Luna workers for runner and evidence, then integrated
combined-path/failure tests. Before fixed review, integration corrected cross-variant
token accumulation, parsing before raw persistence, delayed control-body validation,
noncanonical paths, overwrite behavior and partial usage retention. Inspector guards
also reject non-JSON outer mapping keys and impossible absolute clock overflow.

Initial independent Standards and Spec reviews both identified one P2 test defect:
the negative-test helper resealed payloads instead of envelopes, so purported
mutations failed for an unrelated hash/schema reason. Root fixed both envelope
hashes, internally resealed the capture tamper, added intact-reseal acceptance and
replaced harmless stage padding with an actual containment violation.

Both reviewers independently reproduced closure and passed all45 focused tests
on the corrected fixed eleven-file snapshot; no actionable findings remain.
Production implementation bytes did not change during the review correction.
These are local code/contract reviews; neither reviewer repeated the full core or
inspected private historical evidence. They establish no formal PR or semantic
answer-quality clearance.

## Verification

```sh
./.venv/bin/python -m pytest --ignore=tests/browser -q --junitxml=/private/tmp/agora-structured-execution-core-final2-20261026.xml
```

**1,348 passed, zero failures/errors/skips**, verified from JUnit and the repository
JUnit checker. The earlier pre-review run passed1,347; the new intact-reseal control
accounts for the final increase. The45 new cases cover actual fake
screen/confirmation execution, evidence reconstruction, fsync-before-parse ordering,
private modes, no overwrite, per-variant accounting, malformed/unknown/clock/timeout
stops, mutation isolation, externally requested cancellation, I/O failure, strict
opt-in and genuinely resealed tampering with a passing reseal control.

An audit-guarded full fake run completed156 callbacks and312 journal events with
474 UTC samples deliberately jumping forward/backward. It used default actual
monotonic nanoseconds and passed evidence inspection plus explicitly synthetic
supplied-review checks. Zero network, credential-file, database or subprocess
operations were attempted. Local fake duration is not provider latency/quality.

Agent setup, historical protocol, frozen registration, tracked/explicit new-file
secret, whitespace and local-link checks pass. No allowlist addition was needed.
The existing Starlette/AnyIO warning remains. Root's read-only actual V5 replay
reproduces the saved comparison; execution, screen and confirmation drafting still
refuse. All eleven private input hashes match, and no account access occurred.
See [redacted metadata](../../captures/structured-execution-2026-10-26/summary.json).

## Remaining gates

Next: assess provider-format compatibility from primary documentation and freeze a
prospective real transport/capture, provenance and funding/admission contract before
implementing guarded live controls. This simulation grants no provider submissions.
Fresh readiness, exact scope/digest approval and funding acceptance remain required.
V5 confirmation stays blocked; M4 stays hold / benefit inconclusive / skeptic defer.

Browser journeys are unrun for this non-UI change. Formal CI/PR checks and merges
remain deferred to November, not passed. No study model calls, commits, publication
or deployment occurred. Successful confirmation simulation is not real advancement.
