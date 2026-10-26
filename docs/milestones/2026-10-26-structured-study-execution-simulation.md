# Structured study: durable synthetic execution and timing evidence

Frozen 2026-10-26 on `5c4cf64` plus preserved overlay. Follow the
[offline protocol](2026-10-26-structured-study-offline-protocol.md), its
[verification](../reviews/2026-10-26-structured-study-offline-protocol.md), frozen
[study](../plans/2026-10-26-structured-response-study.md) and
[review rules](../structured-response-review.md). Add only a separate synthetic
executor and pure evidence inspector. No provider/key/endpoint/funding API, live
CLI/admission, production, historical runner/timing change or registration edit.
Both stages are simulation scopes; confirmation is not actual stage advancement.

## Ownership and preparation

Root owns this contract, new `tests/structured_execution_fixtures.py`, combined
`tests/test_structured_execution_integration.py`, docs/status and integration.
One isolated Luna execution worker owns only
`agora/evaluation_structured_execution.py` and
`tests/test_structured_execution.py`. Another Luna evidence worker owns only
`agora/evaluation_structured_execution_evidence.py` and
`tests/test_structured_execution_evidence.py`. Read root/CLAUDE/PRODUCT/STATUS,
workflow/reading-map, backend/tests instructions, this contract and above sources,
plus existing `evaluation_timing.py`, timed runner/checker, structured plan/result/
review and capture modules. State receipt before editing. No children, network,
credentials/account/DB, provider/model calls, commits or publication. Callbacks
are trusted application code, not a sandbox; tests supply fakes only.

## Runner and private files

`run_structured_study(plans, run_directory, *, completions, monotonic_ns=None,
utc_now=None)` is async. `plans` and `completions` are exact dictionaries keyed
`text-control`/`structured-answer`. Validate both plans and exact variant order,
same registration/stage/case IDs, callbacks callable, optional clocks callable
(only None defaults), and canonical absolute exclusive path with existing parent,
no symlink/noncanonical component, before filesystem mutation or callback await.
PathLike inputs are snapshotted with os.fspath and must yield an exact str.
Snapshot plans, callback map and path before first await; caller mutation must not
redirect the second variant, request or journal. No implicit file/env discovery.

Create a new0700 directory and exclusive0600 `plans.json`, `calls.jsonl` and final
`execution.json`. Fsync initial files/parent directory, every journal event and
final artifact/directory. Use O_NOFOLLOW for files/directories; never resume,
overwrite or follow substituted symlinks. Fail closed on I/O errors, with no retry
or false completion. Durability claims require successful filesystem operations;
a failed disk cannot guarantee preservation. Callback side effects are not sandboxed.

Execute serial text-control then structured-answer using exact call_schedule and
build_study_request with prior-round raw texts, never rendered/capture peers.
Each fake callback receives a detached request and returns exact dict keys
`raw_payload` bytes, `text` str, `auxiliary_text` list[str], `finish_reason` str,
`usage` exact three-count dict. Capture the four output fields with existing
capture_response BEFORE parsing, usage rejection or clock/error decisions. Retain
available valid capture fields even when malformed usage/extra return fields stop
the run. A malformed typed capture is null with capture_error; do not serialize
arbitrary objects, unknown callback fields, reprs or exception messages.
Invalid/partial JSON, non-stop finishes, unknown usage and other returned raw text/
bytes remain journaled verbatim. No repair, truncation, retry, fallback or resume.

Use a unique clock domain and existing capture_clock_anchor/boundary helpers with
contemporary monotonic_ns and independent UTC samples. Enforce an integer64
nondecreasing high-water mark for every boundary, positive measured call duration,
120s/call,2700s/variant and <500000 recorded tokens per completed variant. Defaults
sample real clocks only on invocation; injected clocks are trusted test inputs.
UTC may jump in either direction and never establishes elapsed containment.

Before each callback, sample submission boundary/check remaining variant time,
append/fsync submission, then sample callback start/check remaining time. Await the
callback under asyncio.timeout with min(120s, remaining variant allowance). Capture
returned fields, sample outcome end, derive elapsed_ns=end-start, then append/fsync
outcome BEFORE parsing or allowing another call. If classification discovers a
format/usage/resource failure, the outcome may record a sanitized code after
capture; no subsequent callback is allowed. Post-journal body/text format refusal
may leave outcome error_kind null; the final stopped artifact's stop_reason records
format_error. No body/text parsing may run before the raw outcome is fsynced. Raw-marker/semantic failures are later
acceptance concerns, not hidden output filters. Cancellation appends a sanitized
outcome and final stopped artifact, then re-raises; earlier captures survive.
In-flight data never returned by the callback cannot be claimed captured.

Use the unchanged completed result assembler after each full78-call variant.
Check positive interval, result elapsed_ns containment and full variant elapsed
allowance before dispatching the second variant. Regressing/constant clocks,
missing UTC samples or timing failure stop with returned raw capture retained.

## Journal and final schemas

Submission event exact keys: `event` submission, `variant`, global1-based integer
`sequence`, `call_id`, `request`, `request_sha256`, `at` (boundary).
Outcome exact keys: `event` outcome, `variant`, `sequence`, `call_id`,
`request_sha256`, `response` (capture envelope or null), `usage` (three nonnegative
int-or-null counts or null if malformed), `started_at`, `at`, `elapsed_ns`,
`error_kind`. Success requires complete capture, known valid usage and positive
elapsed_ns. Boundaries/elapsed may be null only in stopped partial evidence.
Valid error codes: callback_error, cancelled, timeout, capture_error, invalid_usage,
format_error, timing_error, recorded_token_stop, variant_timeout, result_error.
No raw error details. Journal describes durable submission intents, not provider
charges; a timing failure after intent persistence can prevent callback invocation.

Final envelope `{sha256,execution}` payload keys exactly: `version`
(`agora-structured-study-execution-1`), `registration_sha256`, `stage`,
`synthetic` true, `simulation_only` true, `variant_order`
[`text-control`,`structured-answer`], `plan_sha256` exact variant map,
`status` completed/stopped, `stop_reason` null or sanitized code, `results` exact
variant map (completed result or null), `timing` (completed timing envelope or null
for stopped), `journal_sha256` canonical hash of full parsed events,
`submitted_calls`, `requested_output_tokens`, `live_enabled` false,
`can_advance` false, `quality_evaluated` false, `m4` hold.
Completed counts156/442368 requested output tokens; stopped totals include every
persisted intent and never allocate later calls. Keep completed first result on a
later stop. No semantic review is manufactured by the runner.

Timing envelope `{sha256,timing}` payload exactly: `version`
(`agora-structured-study-timing-1`), `registration_sha256`, `stage`, `synthetic`
true, `variant_order`, `plan_sha256`, `results_sha256`, `anchor`, `stage_end`,
`variant_intervals` (exact variant -> `{start,end}` boundaries). Anchor/boundaries
use existing strict schemas. Require one domain, valid UTC diagnostic samples,
integer64 offsets (anchor plus stage_end must also fit integer64), positive
stage/variant intervals, serial nonoverlap, containment
in stage; results elapsed_ns <= corresponding interval <=2700s. This prospective
integer-nanosecond binding deliberately avoids float conversion; existing timing
versions and historical V5 UTC criteria stay unchanged.

## Pure evidence API

`validate_structured_execution(plans, execution, journal, *, allow_synthetic=False)`
requires literal True. Refuse real-declared, stopped, unknown version/type/field,
malformed, partial or tampered inputs with sanitized ValueError from None. No I/O.
Validate both exact plans, same stage/registration/cases and all result envelopes
with existing synthetic result validation. Require all false authority flags,
exact global counts/hash/plan/result maps and timing binding.

Require exactly312 ordered submission/outcome events, global sequential pairs,
variant order78 each and scheduled call IDs. Every request/capture/usage must
strictly equal the reconstructed result call, every digest match, and outcome
elapsed_ns equal BOTH result elapsed_ns and at.offset-started_at.offset. Completed
error_kind null; no null timestamps. All boundaries share domain and lie serially
inside the variant interval: start<=submission<=callback_start<outcome<=end, and
previous outcome<=next submission. Validate UTC independently, never compare wall
clock order. Recompute requested-output sum and all result/call binding identities.
Hash consistency is not authenticity, semantic quality, funding, admission or M4.
Return bounded summary exact fields: `synthetic` true, `stage`, `submitted_calls`,
`requested_output_tokens`, `stage_elapsed_ns`, `variant_elapsed_ns`,
`live_enabled` false, `can_advance` false, `quality_evaluated` false, `m4` hold.

## Verification and handoff

Fake completed screen/confirmation and combined runner->evidence->synthetic-review
paths; exact raw peer/body/text retention; UTC jumps; input/callback mutation;
existing/relative/symlink paths refused before callback; invalid clocks; unknown
usage/finish/format/callback failure; positive/time limits; cancellation after an
earlier returned capture; no second-variant dispatch after first timing failure;
fsync/private modes and I/O failure without false success. Evidence tests reseal
mutated timing/journal/capture/usage/request/plan/domain/sequence/order/types and
still refuse; default and real declarations refuse. Preserve old API refusal.
Root audit-guards the full fake path, replays actual V5 refusal with unchanged
private hashes, runs full core zero skips, agent/registration/historical protocol,
explicit secret/links/whitespace checks and separate fixed-slice Sol Standards/Spec
reviews. No browser change or formal CI/PR clearance. No model-quality claim.
