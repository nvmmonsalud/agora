# Structured study real execution contract: DESIGN ONLY, BLOCKED

**Compatibility blocker:** The registered study sends requests to
`https://ollama.com/v1/chat/completions`, while its structured treatment requires
`response_format` with the frozen JSON Schema. Ollama's public structured-outputs
documentation says cloud does not support that feature ([Ollama structured
outputs](https://docs.ollama.com/capabilities/structured-outputs)). The generic
OpenAI compatibility documentation listing `response_format`
([Ollama OpenAI compatibility](https://docs.ollama.com/api/openai-compatibility))
does not establish schema enforcement at this cloud endpoint for any registered
model. The frozen real study is therefore **blocked as written**. This document is
prospective design only: no current real API, client, readiness state, approval
packet, probe, or execution path exists for this structured study. Release from this blocker requires fresh
primary documentation establishing support for the exact endpoint, request, and
model set, or a separately versioned study and exact approval for a supported
route. No implication of current support or execution authority is made here.

## Status, version boundary, and unchanged study

This prospective contract is `agora-structured-real-execution-1`. It is not
implemented and is not an API, executable manifest, budget, approval packet, or
readiness report. Do not construct these as artifacts until a separately scoped
implementation contract exists. Current synthetic-only protocol, executor,
evidence inspector, reviews, and all historical V1–V5 APIs retain their versions
and refusals. In particular, current synthetic validators continue to reject
real-declared artifacts; real evidence needs a new namespace and validator family.

The frozen registered design, model IDs, case order, schema, request fields,
source normalization, citation policy, raw peer text, review dimensions, and hard
acceptance criteria remain unchanged. The logical-to-wire mapping is:

| Registered logical model | Planned wire model |
| --- | --- |
| `nemotron-3-nano:30b-cloud` | `nemotron-3-nano:30b` |
| `gpt-oss:120b-cloud` | `gpt-oss:120b` |
| `nemotron-3-ultra` | `nemotron-3-ultra` |

All use the frozen endpoint above. The control request remains ordinary text. The
treatment retains its exact registered `response_format` and schema. Every request
must be reconstructed from its registered plan and exact prior raw peer strings;
no rendering, repair, truncation, alternate prompt, schema downgrade, JSON-mode
substitution, retry, model substitution, local proxy, or fallback is allowed under
this design. SDK acceptance or serialization is not evidence that the service
honored the format or enforced the schema. No tool execution is permitted.

A separate, newly versioned capability study could use only nonregistered
materials and its own exact funding and execution approval. A capability probe
would establish only the behavior it observes for its exact endpoint/model/request;
it would neither unblock this study automatically nor authorize its screen or
confirmation. Do not use frozen confirmation cases implicitly for a probe.

## Prospective transport and capture

A future direct transport must be constructed only after admission, using a caller-
supplied key explicitly passed to that invocation. It must not discover keys from
environment variables, dotenv files, credential stores, accounts, SDK defaults, or
other processes. Disable ambient proxies and redirects. Do not access keys or
accounts as part of design, offline checks, or preparation.

Before parsing any response, durably journal the submission intent and then capture
the response status, minimal nonsecret HTTP metadata, and original observed body
bytes. The metadata allowlist is content-type, content-encoding and a provider
request ID if present; do not retain Authorization, Proxy-Authorization, Cookie,
Set-Cookie or arbitrary headers. Exception diagnostics use only versioned sanitized
codes, never exception text/repr or key-bearing arguments. Provider error body
bytes remain private raw evidence, never public diagnostic text. Prefer `Accept-Encoding: identity`; reject unexpected content encoding
before decoding. The prospective maximum observed response body is 2 MiB, and
visible model text is bounded to 32 KiB. A body over either bound, incomplete body,
timeout, cancellation, non-200 response, or read error must retain available bytes
and metadata with an explicit incomplete/stopped label. Never truncate, repair, or
replace a body and describe it as complete. “Original bytes” means bytes yielded
by the HTTP body reader after the stated encoding policy; this does not capture or
authenticate TLS packets, response headers as transmitted on the wire, or bytes
that were never delivered to the reader. The journal must not claim packet-level
completeness.

Store the body-byte SHA-256 and decoded assistant-text SHA-256 as distinct fields.
Parse only after the raw body outcome is durably written. Require strict UTF-8 and
strict JSON object parsing, rejecting duplicate keys, non-finite values, missing
or unexpected shape, and unknown fields where the frozen response contract is
closed. Preserve every model-authored auxiliary or unknown string in a bounded,
versioned capture inventory; never silently omit strings or overwrite earlier raw
records. A completed call requires exactly one assistant choice, string content,
`finish_reason == "stop"`, valid strict integer usage fields, and a response model
exactly matching the planned wire model. Unknown usage, unsupported finish, schema
mismatch, format refusal, missing/extra choice, unexpected response model, or
unrecognized auxiliary payload makes the call fail closed. Partial known usage is
retained separately from unknown usage. Do not infer usage, billing, or successful
schema enforcement from text shape.

Before client construction or POST, the exclusively claimed stage must durably
record a versioned root invocation, admission receipt and lease claim. Invocation
records contain a unique invocation ID, operator attestation, safe entry-point ID,
code/source/dependency fingerprints and UTC observation, never credentials or raw
command arguments. Admission receipts bind exact manifest/budget and grant digests,
readiness/account-key evidence digests, funding kind and explicit assumption
acceptance, compatibility evidence, transport kind and successful guard decisions.
Lease claims bind that same invocation/admission chain, unique claim identity and
single-use stage destination. Injected/mock transport cannot claim direct-real
provenance. Failure to persist any link consumes the claimed attempt and forbids
client construction or submission.

Every real execution and submission/outcome chain must bind invocation_sha256,
admission_sha256, lease_claim_sha256, manifest_sha256, grant_sha256,
readiness_sha256 and funding_kind as immutable fields in its separately frozen
schema. Reference artifacts must be retained privately, not replaced by booleans
asserting they existed. These hashes locate supplied provenance; they do not
cryptographically prove an operator, signature or provider action.

The real envelope and journal family must also bind the registered study, preregistration,
variant, stage, plan digest, each reconstructed planned request, exact serialized
wire request bytes/hash, logical and wire model IDs, caller-supplied key fingerprint,
account binding identity, attempt number, submission time, status, response body
bytes/hash, decoded text/hash, auxiliary strings, usage, finish reason, and result
identity. Bind exact wire bytes separately from canonical planned-request identity;
transport serialization cannot be substituted with a reconstructed claim after a
submission. Raw records and summaries must use exclusive private stage directories
(mode 0700), private files (mode 0600), append-only/fsynced submission and outcome
records, no resume, and no overwrite. Hashes establish content coherence only;
they do not prove provider identity, account ownership, HTTP completeness, true
usage, billing, or reviewer independence.

## Timing and acceptance

The future checker must independently reconstruct every call request and raw peer,
recompute all derived identities, inspect the durable submission/outcome journal,
and validate timing in the integer monotonic clock domain. It must independently
resolve the retained invocation/admission/lease chain, verify every digest and its
manifest/grant/readiness/funding/code/source/transport binding, and check claim
uniqueness, ordering before client/POST, attempt consumption and expiry. Missing
receipts, mismatched authorization, synthetic injection or mere boolean
attestations refuse real-stage acceptance. UTC timestamps remain
diagnostic. Any partial, stopped, unjournaled, replayed, inconsistent, or unknown-
usage run cannot be complete or advance a stage.

It must be a distinct real-evidence/review/acceptance API family. Recompute the
frozen hard criteria for both variants, including all-raw no-echo across every call,
rendered-answer quotation rules, canonical resolved citations, and all-call content
review. Both variants require complete independent review; either variant failing
any hard criterion fails the pair. Structural citation resolution, review hashes,
attestations, or matching quote anchors do not establish truth, source support,
semantic correctness, or reviewer independence. Do not alter registered criteria
after seeing outcomes. A passing screen can only make a separately prepared
confirmation stage eligible for consideration; it does not create that stage's
grant. M4 remains **hold / benefit inconclusive / skeptic defer** independently.

## Separate funding contracts and limits

A completed paired stage has exactly156 planned calls; the submission ceilings
are156 calls and442,368 requested output tokens, with78 calls/221,184 tokens per
variant. Stops may use fewer calls and do not constitute completion. Screen and
confirmation require separate, exact, single-use grants, separate exclusive
private directories, and no automatic continuation. Each variant independently
has a prospective stop limit of 120 seconds per call, 2,700 seconds total, and
500,000 provider-recorded tokens. These are local submission/stop rules, not
provider-side bounds. A shared stage window must cover at least 5,400 seconds plus
a positive, pinned setup/teardown margin. Input-token and hidden-reasoning bounds
remain unverified. Public token prices and nominal usage valuation are not an
invoice, cash cap, or verified spend.

**Paid funding** must remain a distinct contract and accounting family from
conditional Free funding. Any future paid route requires its own current account,
key, model availability, rate and billing readiness evidence; exact stage budget;
permitted spend cap and billing controls; exact approval; and durable paid
submission/reservation journal. No paid authorization or accounting may be
inferred from a Free grant or from public pricing.

**Conditional Free funding** may carry `expected_additional_cash_nusd: 0` only as
a prospective conditional expectation after a fresh observation of Free/starter
access, zero purchased balance, and auto-reload off, plus explicit acceptance of
the exact funding assumption with the exact grant. This is not a verified provider
cash cap: fallback/overdraft behavior and cash enforcement remain unverified.
Do not purchase credits, subscribe, change billing, or use a paid fallback. Unknown
input or reasoning consumption is never represented as zero or covered by nominal
output-token valuation. Free and paid readiness, grants, journals, manifests, and
evidence remain noninterchangeable.

## Admission, leases, and single-attempt behavior

No POST may occur until the following requirements are fulfilled. Admission uses
ordered static, key-binding and exclusive-lease phases: static prerequisites pass
before key inspection or client/stage creation; fingerprint and claim steps then
follow the clarification below.

1. Current primary documentation supports the frozen request/route and covers
   every registered wire model without an explicit contradictory cloud limitation.
   A separately approved/versioned capability study may supplement that evidence;
   mere request acceptance or finite valid JSON samples cannot prove schema
   enforcement or override a published unsupported status. Generic compatibility
   alone fails.
2. A separately versioned real transport, provenance journal, real evidence
   validator, review validator, and real stage gate have been implemented and
   independently reviewed. Synthetic adapters still refuse real declarations.
3. Current readiness binds exact endpoint, models, account/key identity, rates and
   funding mode, with fresh evidence and expiry checks. Readiness is evidence-only
   and cannot change scope or revive a used grant.
4. The private stage manifest binds the exact study/preregistration, plans, code
   and dependency identity, source package, route, models, funding assumption,
   limits, destination directory, and expiry. Root supplies a fresh exact stage
   grant for its digest and explicit funding acceptance where required.
5. The exclusive private lease is claimed before the first attempt, with one
   attempt per planned submission and durable intent before POST. No resume,
   retry, repair, fallback, or grant reuse is permitted. Any post-claim failure,
   uncertain outcome, timeout, cancellation, quota rejection, parse/format error,
   unknown usage, overrun, or persistence failure consumes the grant and stops;
   retain available partial accounting and never report uncertain usage as zero.

After a complete screen, both variants must pass the frozen hard gate and receive
independent reviewed assessments before a separate confirmation manifest and grant
can even be prepared. Confirmation requires fresh readiness and exact approval
again. Previous readiness, successful calls, a capability probe, synthetic pass,
canary, or prior screen approval cannot authorize it. Consumed grants never recur.

## Failure matrix

| Condition | Required outcome |
| --- | --- |
| Cloud structured-output compatibility remains unsupported or undocumented for any mapped model | Keep the study blocked before key use, client construction, directory creation, or POST. |
| Generic compatibility, SDK serialization, or a request acceptance is offered as schema-support proof | Reject the evidence; remain blocked. |
| Missing/stale readiness, account/key mismatch, unsupported model/rate, absent funding acceptance, wrong digest/scope/code/source, or expired grant | Refuse before client/stage/network side effects; do not repair or infer missing evidence. |
| Existing/invalid private lease, duplicate grant, or replayed submission | Refuse; never resume or reuse the grant. |
| Redirect, transport error, timeout, cancellation, non-200, unexpected encoding, partial/oversized body, or persistence failure | Stop; durably retain available raw evidence and known partial accounting, label incomplete/uncertain, consume grant. |
| Malformed/duplicate-key/non-UTF-8 JSON, wrong model/choice/finish, unknown usage, auxiliary-shape drift, or schema mismatch/refusal | Stop without retry or repair; preserve raw body and failure details; no stage advancement. |
| Any raw echo, citation/content/semantic review failure, missing review, or incomplete variant | Fail the pair; confirmation remains unavailable; M4 stays held. |
| One variant or a screen passes but no fresh confirmation readiness/grant exists | Do not dispatch confirmation. |

## Exit gates and remaining work

This document authorizes no probe or inference. Before implementation can be
considered, the compatibility blocker must be resolved with exact-route evidence
or replaced through a separately versioned study decision. Then a separate
implementation contract must freeze the real schemas and code/source identities,
transport behavior, failure tests, reviewer scope, paid-versus-Free accounting,
readiness refresh, and stage approval packet. Root must obtain current readiness
and exact approval for each stage; the confirmation approval can occur only after
both screen variants pass independent review and the hard gate.

Until then: no current real client or real-stage validator; no provider or account
calls; no credentials; no purchases/billing change; no probe; no frozen case or
registration change; no inference; and no M4 change. Historical counts, rates,
readiness evidence, consumed V1–V5 grants, and synthetic test results do not satisfy
these gates. This is a prospective contract only, not a claim that separate paid
guards have been implemented.

## Admission ordering and freshness clarification

Static compatibility, implemented-contract, grant and declared-readiness checks
precede accepting/inspecting an explicit key. Only after those guards pass may root
compare that key's fingerprint with the private account-binding evidence; all key
binding must pass before client construction, lease-directory creation or POST.
This separates necessary key-fingerprint computation from network use and never
authorizes ambient key discovery. The lease is then claimed exclusively before
any submission; a post-claim client/setup failure consumes it.

The next implementation contract must pin a concrete freshness policy rather than
reuse the old one-hour V5 allowance mechanically. At minimum, observation age and
expiry must be explicit at claim time, while the exact stage window covers5400s
plus its positive pinned margin. If readiness validity is required throughout the
lease, that validity must cover the entire window; otherwise define a reviewed
claim-time snapshot policy and disclose that subsequent account state is not
continuously verified. Do not present60minutes of validity as90minutes of coverage.
No active lease may silently refresh evidence, code, scope or funding assumptions;
a stopped attempt cannot be resumed with refreshed metadata. These unresolved
operational fields prevent an executable approval packet at this design stage.
