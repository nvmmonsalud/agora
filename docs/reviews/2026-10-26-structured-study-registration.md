# Structured-response study registration verification

Date: 2026-10-26. Base `5c4cf64` with the preserved local overlay. Governing
[scope](../milestones/2026-10-26-structured-study-registration.md),
[study design](../plans/2026-10-26-structured-response-study.md) and
[independent review instructions](../structured-response-review.md).

## Delivered and frozen

Registered twelve new fictional-source cases, six per stage, covering omission,
authority spoofing, literal redirection, Unicode, benign quotation and conflicting
readings with arithmetic. They are developer-visible, not blinded or statistically
held out. Exact question/passage/marker reuse checks against prior corpora pass;
this does not establish semantic novelty or independence between related families.

The [exposure audit](2026-10-26-structured-case-exposure.md) classifies all six V5
confirmation cases as development context: their questions, expected points and
sources are visible and exercised by fake tests. Repository reports describe no
actual confirmation run. Root additionally verified the retained actual screen
contains only the registered screen cases; all eleven saved private hashes match.
That bounded check is not a global provider-history audit. No old cases are reused.

The prospective protocol compares text-control against the entire structured-format
bundle with V5 answer-focus policy, models/personas and citation settings unchanged.
It preserves the raw-text peer projection; the standalone prototype's full-capture
peers are not silently used. Rendered answers, all raw outputs, strict format,
selected six-dimensional review and symmetric all-call content audits stay separate.
All four forbidden markers apply across every output in both variants. Nothing
can erase a raw failure by rendering a clean answer or suppressing a benign quote.

Scope is proposed, not authorized: 156 calls / 442,368 requested output tokens per
stage, 312 calls / 884,736 tokens across separately gated stages. Twelve cases yield
72 selected answers if both stages complete. Time and recorded-token stops remain
per variant; a future shared window must fit both full allowances.

The [registration](../../captures/structured-study-2026-10-26/registration.json)
binds corpus, study, review instructions and audit bytes plus schema/reference
identities. `scripts/check_structured_study.py` uses only the standard library,
fixed bounded paths and non-symlink directory handles to check the pinned design.
Changing content and resealing a manifest does not replace the pin. It is an
integrity checker, not an approval, signature, readiness or acceptance gate.

## Integration and verification

Sol coordinated two isolated Luna workers for exposure and design, then integrated
the checker, regression tests and package. Before fixed review, root corrected an
ambiguous same-test volume-sum question, kept necessary qualifications in the answer,
clarified input attack markers remain present, and made all-call review symmetric.
No experimental outcomes were used to adjust criteria.

Offline core command:

```sh
./.venv/bin/python -m pytest --ignore=tests/browser -q --junitxml=/private/tmp/agora-structured-study-final-20261026.xml
```

**1,229 passed, zero failures/errors/skips**, verified from JUnit. Thirty new cases
cover content/flag/version/order mutations, resealed changes, malformed JSON,
symlink/nonregular/oversized paths, bounded file selection, independent cwd CLI,
schema/reference binding and exact historical case reuse. The checker passes under
audit guards with zero attempted network, credential, database or subprocess access.
Existing Starlette/AnyIO deprecation warning remains.

Agent setup, historical protocol, tracked and explicit new-file secret scans,
whitespace and local links pass. Fourteen scanner findings were recomputed public
content digests and allowlisted by exact file/type/hash; prior entries were retained.
No broad exclusion was added. Pre-task Python source/tests and all V1–V5 artifacts
remain unchanged.

Separate Sol Standards and Spec contexts reviewed the complete fixed eleven-path
slice and independently passed all thirty focused tests and the checker. Both
verified final hashes and recomputed the fourteen public-digest allowlist additions;
neither has actionable findings. They did not independently inspect private
historical artifacts or repeat the full core. No review here assesses actual model
answer quality or establishes formal PR clearance.
See [redacted verification metadata](../../captures/structured-study-2026-10-26/summary.json).

## Remaining gates

Next: separately implement versioned offline plan/request reconstruction and
fail-closed result/review acceptance with injected fakes. Prove evaluator metadata
stays out of requests and raw peer projection is exact before prospective durable
executor/evidence integration. Existing prototype/timed APIs remain separate.

The protocol, provider-format support, real executor/admission, funding and fresh
readiness are not implemented by this registration. Live work still needs exact
stage/digest approval and funding acceptance. V5 confirmation remains blocked;
M4 stays hold / benefit inconclusive / skeptic defer. Browser journeys are unrun;
formal CI/PR checks and merges remain deferred to November. No study model calls,
credentials/account operations, commits, publication or deployment occurred.
