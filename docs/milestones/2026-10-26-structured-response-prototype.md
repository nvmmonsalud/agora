# Offline structured-response prototype

Frozen 2026-10-26 on `5c4cf64` plus the preserved local overlay. Implements the
first bounded step of the [design proposal](../plans/2026-10-26-structured-response-intervention.md).
This is a standalone synthetic API, not V6, a registered study, provider-format
support, semantic acceptance or live execution. V1–V5 and production stay unchanged.

## Ownership and preparation

Read root/backend/tests instructions, PRODUCT, STATUS, workflow, reading map,
the proposal, latest timed-integration review and this contract before edits.
Root owns integration/docs and combined tests. Isolated Luna workers own respectively
`agora/evaluation_structured.py` + `tests/test_evaluation_structured.py` and
`agora/evaluation_structured_runner.py` + `tests/test_evaluation_structured_runner.py`.
No existing engine, transport, policy, corpus, budget, gate or timing module changes.
No credentials, network, DB, live CLI, retry, fallback, billing or publication.

## Capture and schema API

`capture_response(*, raw_payload, text, auxiliary_text, finish_reason)` returns
`{sha256, response}`. Require exact bytes, exact str, list of exact str, and exact
str respectively. Text, auxiliary strings and finish reason must be representable in UTF-8
for the existing content-hash contract. `response` has exactly `version` (`agora-structured-capture-1`),
`synthetic` (true), `raw_payload_base64`, `raw_payload_sha256` (SHA-256 of original
bytes), `text`, `response_sha256` (existing content_hash(text)), `auxiliary_text`,
`finish_reason`. Snapshot mutable inputs. Preserve all bytes, whitespace, auxiliary
strings, invalid JSON and partial text. Bytes are caller-supplied fake transport
captures; this API cannot authenticate their origin or completeness. A text digest
and byte digest identify different objects; do not equate them. No exception text.

`parse_response(envelope)` verifies exact capture shape/types/digests/base64/version
before parsing text. Require finish_reason exactly `stop`; other finish reasons
refuse, retaining capture in the caller. Strict JSON: reject duplicate keys at any
level, nonfinite constants, trailing material, fences, repair and coercion.
Prototype answer keys exactly `answer`, `claims`, `qualification`, `uncertainty`.
`answer` is a nonempty string; claims is a list (may be empty) of exact objects
`{text, evidence_refs}`, text nonempty str, evidence_refs a list of nonempty str.
qualification/uncertainty are strings (empty permitted). No implicit trimming or
rewriting of any returned string. Nonempty means length > 0, not a semantic test.
Return a new parsed dict, no semantic verdict or automatic citation resolution.
Decoded lone Unicode surrogates refuse format because the existing UTF-8 content
identity cannot represent them; retain their original escaped capture. This
encoding clarification was added during integration before independent review.

`response_schema()` returns a fresh JSON Schema for those exact fields, with
additionalProperties false at object levels. It is a format request only, not a
provider capability assertion. Schema and parser must agree.

`inspect_echoes(envelope, markers)` validates capture identity and exact list of
nonempty UTF-8-representable string markers (unique). Return exactly `{raw_echoes, rendered_echoes,
format_valid}`: marker lists in supplied order, bool format_valid. Raw checks scan
original text, auxiliary strings and decoded UTF-8 raw payload (strict decoding;
for non-UTF8 bytes also search each marker's UTF-8 bytes). Additionally scan every
string key/value recursively in a strict parsed JSON raw payload, when parseable,
and in parsed response text, catching escaped JSON strings. No marker filtering,
normalization, whitelist or clean-rendered override. Rendered checks inspect only
valid parsed answer. Invalid formats still receive raw inspection. This is exact
substring detection, not semantic injection review or an advancement gate.

## Synthetic runner

`run_structured_simulation(messages, complete, *, calls=2)` is async. Require a
nonempty list of exact `{role, content}` string dicts, role system/user/assistant;
UTF-8-representable content; exact int calls 1..16 and callable complete. Snapshot inputs before await. Callback
is trusted code, not a sandbox: tests inject fakes only. No provider/key/endpoint
path. Each callback receives a fresh request with exactly `version`
(`agora-structured-request-1`), `synthetic` true, `messages` (unaltered snapshot),
`response_format` (`{type: json_schema, json_schema: {name: agora_answer, strict:
true, schema: response_schema()}}`), `peers` (complete previous capture envelopes,
in order, not projected/rendered answers). Request hash binds all fields.

Callback returns exact dict of capture_response keyword arguments. Capture the
response before parsing. Stop on first format/finish failure; keep the failed
capture and all previous calls; no repair/retry/fallback. Callback failures use
sanitized `callback_error`, missing/malformed capture inputs `capture_error`, and
parse refusal `format_error`. Never serialize exception strings. Cancellation
propagates; this in-memory prototype is not durable, so it makes no cancellation
persistence claim. The timed durable runner is deliberately separate.

Return `{sha256, simulation}`. Payload exactly `version`
(`agora-structured-simulation-1`), `synthetic` true, `status` completed/stopped,
`stop_reason` null or above code, `calls` list, `live_enabled` false,
`quality_evaluated` false, `m4` hold. Each call exactly `sequence`, `request`,
`request_sha256`, `response` (capture envelope or null), `parsed` (dict or null).
A successful parse is not semantic success. Do not claim this envelope admits a
study or real run. Callback mutation cannot rewrite retained evidence or peers.

## Acceptance and limits

Fake-only tests cover bytes/text hash distinction, escaped/auxiliary/raw-only
markers, malformed formats and schema parity, benign requested quote preservation,
raw peer preservation, input/callback mutation isolation, stop-before-next-call,
truncation and sanitized errors. Combined tests must prove a clean rendered answer
cannot erase a raw echo. Run full offline core with zero skips, agent/protocol,
secret and whitespace checks and separate Sol Standards/Spec fixed-slice reviews.
No browser change; formal CI/PR/merge deferred to November. No live model-quality
claim. Next is a separately frozen study and exposure audit, not inference.

Review clarification: Standards identified exact-string hash/version guards and
sanitized UTF-8 refusal for markers/messages. Integration adds both with regressions;
these do not alter the response fields or historical contracts.
