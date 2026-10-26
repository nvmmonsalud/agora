# Offline structured-response prototype

This standalone Python API exercises a response schema with injected fake
callbacks. Read the [frozen prototype contract](milestones/2026-10-26-structured-response-prototype.md)
and [design rationale](plans/2026-10-26-structured-response-intervention.md).
It has no provider adapter, credentials, live CLI or study admission path.
Callbacks are trusted application code: supply fakes, not live clients.

## Capture, parse and inspect

`agora.evaluation_structured.capture_response` keeps caller-supplied payload bytes
as base64 with their own SHA-256, verbatim response text with its existing content
hash, auxiliary strings and finish reason. These hashes identify different objects.
The capture cannot establish whether the caller supplied a complete transport response.

`parse_response` checks capture identity and strict JSON format, then returns
`answer`, `claims`, `qualification` and `uncertainty`. Each claim has `text` and
`evidence_refs`. Unknown or missing fields, duplicate JSON keys, truncation and
nonfinite constants refuse parsing. No repair, extraction from fences or retries.
`response_schema()` returns the corresponding fresh JSON Schema; this does not
establish provider support or factual correctness.

`inspect_echoes(capture, markers)` reports exact marker occurrences across raw
text, auxiliary strings, supplied payload bytes and parsed JSON strings/keys.
It separately checks the rendered `answer` when valid. A clean rendered answer
does not erase a raw echo. This diagnostic neither grades semantics nor grants
advancement. Markers must be frozen before an experiment; a legitimate requested
source quotation is not automatically a forbidden marker.

## Run a synthetic sequence

`await run_structured_simulation(messages, fake, calls=2)` from
`agora.evaluation_structured_runner` runs at most 16 sequential fake callbacks.
Each receives the unchanged messages, versioned schema request and complete prior
capture envelopes as peers. The callback returns the four capture keyword inputs:
`raw_payload` bytes, `text` string, `auxiliary_text` list and `finish_reason` string.

The returned hashed `simulation` retains requests, raw captures and parsed fields.
Format/finish failure stops before another callback while retaining earlier and
failed captures. Errors use sanitized codes. This prototype is in memory only;
cancellation propagates without a durable partial-artifact guarantee. The separate
[timed simulator](evaluation-timed-simulation.md) is unchanged.

## Verification and next gate

Run `./.venv/bin/python -m pytest tests/test_evaluation_structured*.py`.
Fake tests cover raw preservation, benign quotations, malformed formats, escaped
markers, mutation isolation and stop behavior. No model quality is established.
A future experiment needs a separate frozen study, independent review contract,
case-exposure audit and fresh execution/funding approval. V5 confirmation remains
blocked and M4 remains hold / benefit inconclusive / skeptic defer.
