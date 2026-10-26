# Synthetic timed executor and evidence integration

Frozen before implementation on 2026-10-26. Base `5c4cf64` plus the snapshotted
local overlay. This integrates the [timing capture](2026-10-26-monotonic-evaluation-timing.md)
into a working offline executor. The failed V5 study, historical gates and consumed
grants remain unchanged. No live execution, new study or production change follows.

## Scope and ownership

Root Sol coordinates, freezes this contract and owns documentation/integration.
Root also owns `tests/test_evaluation_timed_integration.py` for the combined path
and legacy admission boundaries.
One isolated Luna worker owns only new `agora/evaluation_timed_runner.py` and
`tests/test_evaluation_timed_runner.py`. A second owns only new
`agora/evaluation_timed_evidence.py` and `tests/test_evaluation_timed_evidence.py`.
Read root/nested instructions, PRODUCT/STATUS/workflow/reading map, this contract,
the timing contract/review and the failed V5 screen review before work.

Do not edit the existing timing utility, evaluation engine, V1–V5 runners,
budgets, gates, policies, corpora, production modules or historical artifacts.
Use the registered V5 study strictly as offline simulation input. Callbacks are
trusted application code, not a sandbox; tests supply fakes only. No SDK/client,
ambient key, endpoint, funding assertion, provider adapter or live CLI is added.

## Executor interface and persistence

`run_timed_simulation(study, run_directory, *, completions, stage="screen",
monotonic_ns=None, utc_now=None)` is async. `completions` is an exact dictionary
of async callbacks for `control` and `answer-focus`, each accepting the existing
request dictionary and returning `Completion`. Snapshot the strict-JSON study,
callback mapping and canonical absolute run path before the first await.
Reconstruct the registered study and exact six-case stage. Guard invalid input,
missing callbacks, noncanonical/existing paths and unavailable parents before
creating files or dispatching callbacks. Callable objects are trusted; they must
not be described as technically prevented from performing external side effects.

Create an exclusive 0700 run directory with 0600 private files: `study.json`,
`calls.jsonl`, `execution.json`. Fsync study, each appended journal event, final
execution and the enclosing directory. Never overwrite or resume an existing path.
Execute serial control then answer-focus using the unchanged `execute_plan`,
always with `synthetic=True`. Defaults sample real monotonic nanoseconds and UTC
only when called; test clocks are injectable. Generate a unique clock-domain ID
for each invocation. Capture stage anchor/end and policy start/end contemporaneously.

Before every callback await, append/fsync a submission event; after return/error
append an outcome. A clock failure must stop, not dispatch again. Preserve safe
partial evidence if a completed policy's sampled interval is nonpositive or cannot
contain its reported elapsed time; check this before starting the next policy.
Preserve partial evidence on failure and cancellation; re-raise cancellation after final
artifact persistence. No retries, repair, substitute callbacks or automatic
continuation after stopped results. Input mutation during awaits must not redirect
the study, path or second callback. Results remain explicitly synthetic.

## Journal and execution schemas

Submission event keys: `event` (`submission`), `policy`, `sequence` (global 1-based
integer), `request_sha256`, `at` (existing timing boundary schema).
Outcome keys: `event` (`outcome`), `policy`, `sequence`, `request_sha256`,
`response_sha256` (hash of returned text, or null for unavailable/non-string text),
`text` (verbatim returned string, or null if unavailable/non-string),
`error_kind` (null, `adapter_error`, `cancelled`, `timing_error`), `at`.
Outcome `at` may be null only in stopped partial evidence if sampling fails.
Do not serialize exception messages, reprs, arbitrary callback objects or secrets.
Do not rewrite source text, requests or returned text. Persist returned text in
the outcome before handing the completion back to the engine, so cancellation
later in the same policy cannot erase earlier raw outputs. Existing engine result
envelopes independently preserve raw visible text and request/response hashes.

Execution envelope: `{sha256, execution}`. Payload keys exactly:
`version` (`agora-timed-evaluation-execution-1`), `study_sha256`, `stage`,
`synthetic` (true), `simulation_only` (true), `status` (`completed` or `stopped`),
`stop_reason` (null for completed; sanitized code otherwise), `policy_order`,
`results` (exact policy keys, each result or null), `timing` (existing timing
envelope for completed execution, null for stopped), `journal_sha256` (canonical
hash of the full parsed event list), `submitted_calls`, `requested_output_tokens`,
`live_enabled` (false), `quality_evaluated` (false), `m4` (`hold`).
Counts describe durably journaled submission intents, not real provider charges.
Completed scope is exactly 156 callbacks and 442,368 requested output tokens.
Do not use wall-clock comparisons for elapsed containment or synthesize UTC
timestamps from elapsed durations. The original freshness/expiry checks are not
replaced by this simulation, which has no real funding/admission contract.

## Evidence interface

`validate_timed_execution(study, execution, journal, *, allow_synthetic=False)`
returns a bounded, redacted summary or generic `ValueError`. Refuse default
synthetic inspection without literal opt-in, and refuse any real-declared,
partial/stopped, unknown-version, missing, malformed or tampered artifact.
Strict JSON/types/key sets and canonical content hashes apply to every envelope.

Reconstruct the exact study/stage and both completed results with
`validate_completed_result(..., allow_synthetic=True)`, explicitly requiring their
synthetic identity. Validate the embedded timing capture against study, stage,
policy order and exact result hashes. Check journal digest, exact submission/outcome
pairs, global sequences, policy order, every request/response hash and exact raw text against the
corresponding reconstructed result call, and aggregate counts/requested-output sum.
Completed outcomes require null `error_kind`. Journal boundaries must share the
timing domain and lie serially within their policy and stage offsets. Submission
and outcome offsets may be equal, but may not decrease or overlap later calls.
UTC samples are valid diagnostic timestamps only and may jump in either direction.
The engine's call timer encloses more work than the callback journal interval;
do not equate these distinct intervals or add a cross-clock containment test.

Successful inspection establishes synthetic content/measurement coherence only.
It never grants funding, real stage admission, confirmation, semantic correctness,
provider authenticity or M4 advancement. Legacy admission APIs must reject the
new execution envelope; they are not changed to accept this format.

## Verification and handoff

Exercise fake completed two-policy runs, wall-clock jumps, strict timing/journal
tampering, bad versions/scopes/types/synthetic labels, duplicate paths, pre-dispatch
refusal, callback/study mutation, failures/unknown usage/finish limits and cancellation
with durable partial files. Require zero real network/provider/key/DB access.
Run focused tests, full offline core with zero skips, agent/protocol, secret,
whitespace and fixed-diff independent Sol Standards/Spec reviews. Root replays the
actual V5 refusal with unchanged private hashes if available. No browser changes,
formal CI/PR clearance, commits or publication are part of this slice.
