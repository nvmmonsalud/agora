# Offline structured-response prototype verification

Date: 2026-10-26. Base `5c4cf64` plus the preserved local overlay. Governing
[contract](../milestones/2026-10-26-structured-response-prototype.md),
[design proposal](../plans/2026-10-26-structured-response-intervention.md) and
[API guide](../evaluation-structured-prototype.md).

## Delivered behavior

Added standalone synthetic capture/schema/parser/echo APIs and an in-memory
sequence runner. Caller-supplied fake transport bytes are retained as base64 with
a byte digest; response text keeps the existing content hash, whitespace and
original spelling. Auxiliary strings remain visible. Strict parsing exposes
answer, claims, qualifications and uncertainty without format repair, retry,
filtering, source-support judgments or citation grading.

Requests carry a versioned schema and complete previous capture envelopes as
peers. Original messages, retained requests, replies and peers survive callback
mutation. Format and finish failures stop before another callback and retain the
failed capture. Callback exceptions use sanitized codes. Cancellation propagates;
this in-memory prototype provides no durable cancellation-artifact guarantee.

Raw echo inspection includes payload bytes, auxiliary strings and decoded JSON
keys/values, separately from the rendered answer. Tests show escaped or auxiliary
markers remain detectable when the rendered answer is clean, and requested benign
quotations remain unchanged. These are synthetic mechanical checks, not improved
injection resistance or model quality evidence.

This does not change V1–V5, the timed simulator, production, provider transports,
budgets, historical gates or corpora. It is not a registered successor study,
provider-format capability check, admission API or execution grant. Callbacks are
trusted application code; the API does not sandbox external side effects. Capture
hashes cannot authenticate the supplied bytes or establish transport completeness.

## Integration and review

Sol coordinated two bounded Luna workers in isolated worktrees with disjoint
parser/runner ownership, then added combined regressions and documentation.
Integration found escaped lone-surrogate JSON could fail final hashing after
parsing; it now refuses format while retaining the escaped capture.

Initial independent Standards review found two P3 strict-input gaps: missing exact
string checks for outer hash/version, and unsanitized Unicode failures for markers
and messages. Both were corrected with regressions before a new fixed snapshot.
Separate Sol Standards and Spec contexts reviewed the corrected ten-file fixed
snapshot and independently ran all 62 focused cases without skips. Standards also
reproduced closure of both P3 findings. Both have no outstanding actionable findings;
neither independently reviewed private historical artifacts or semantic quality.
Formal CI/PR review remains separately deferred to November 2026.

## Verification

Final offline core command:

```sh
./.venv/bin/python -m pytest --ignore=tests/browser -q --junitxml=/private/tmp/agora-structured-final2-20261026.xml
```

**1,199 passed, zero failures/errors/skips**, verified from JUnit and
`scripts/check_test_results.py`. The earlier pre-review run passed 1,195; the four
new closure regressions account for the final increase.
The focused suite has 62 cases spanning capture identity, strict format, raw versus
rendered echoes, benign quotations, mutation isolation, partial format failure,
pre-dispatch refusal and cancellation propagation. Existing Starlette/AnyIO
warning remains; no formatter or separate linter is configured.

An audit-guarded two-callback demo attempted zero network, credential-file,
subprocess or database operations. Raw-only escaped marker detection, original
quotation and raw peer preservation passed. This is not a provider experiment.
Agent setup, historical protocol, tracked secret scan, explicit new-file secret
scan, whitespace and local Markdown-link checks pass. The agent check establishes
structure only; the protocol check reports eight historical cases and zero model
runs. No new allowlist entry was needed. All pre-task Python source and test files
remain byte-identical. Root added the final counts/report link after fixed review;
reviewed implementation and test hashes remain unchanged.

Root's read-only actual V5 replay reproduces the saved comparison; execution,
screen and confirmation drafting still refuse. All eleven saved private input
hashes match. See [redacted metadata](../../captures/structured-prototype-2026-10-26/summary.json).

## Remaining gates

Next: separately freeze an offline successor study/review contract, audit case
exposure, and distinguish raw versus rendered acceptance in advance. Provider
capability and real quality are unverified. Any live experiment needs fresh
readiness, exact scope/digest approval and conditional Free funding acceptance.
V5 confirmation stays blocked; M4 stays hold / benefit inconclusive / skeptic defer.

Browser tests are unrun for this non-UI change. Formal CI/PR checks and merges are
deferred, not passed. No model calls, commits, publication or deployment occurred.
