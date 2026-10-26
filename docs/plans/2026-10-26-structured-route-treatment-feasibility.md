# Structured response route and treatment feasibility

**Status:** versioned feasibility proposal only; no candidate protocol, executor,
provider capability, acceptance contract, readiness, funding or execution is
approved or implemented here. The frozen `agora-structured-study-protocol-1`
remains blocked on its existing Ollama Cloud route. The provider assessment
records Ollama's published Cloud limitation for structured outputs and says
exact request/model behavior was not probed. Root rechecked the
[official capability documentation](https://docs.ollama.com/capabilities/structured-outputs)
on 2026-10-26; the Cloud limitation remains explicit.
[Assessment](../reviews/2026-10-26-structured-provider-compatibility.md)

## Decision

Do not change or reinterpret the frozen schema study. It requires a
`response_format` JSON Schema treatment; generic compatibility documentation,
SDK serialization and ordinary-text success do not establish schema enforcement
on the registered endpoint. The prospective real-execution contract remains
blocked until the route limitation is resolved with exact-route evidence or a
separately versioned study and exact approval for a supported route.
[Frozen execution contract](../milestones/2026-10-26-structured-real-execution-contract.md)

The next bounded slice should be an **offline, separately versioned prompt-only
JSON candidate design**. This is the most feasible route to investigate next
because it removes the unsupported transport-format dependency while preserving
the existing cloud route and models. It tests an instruction to format an answer
as JSON text; it makes no claim of JSON Schema enforcement, provider-native
structured output, guaranteed valid JSON, or improved answer quality. This note
does not define that candidate's final protocol or authorize its implementation.

## Options

| Option | Treatment and route | Feasibility now | Main limitation / next evidence |
| --- | --- | --- | --- |
| Frozen schema study | Existing Cloud route; existing `response_format` and exact schema | Blocked as written | Published Cloud limitation and no real admission adapter. Keep its registered protocol, cases, schema, criteria, and evidence unchanged. |
| Prompt-only JSON answer | Existing Cloud route; add a generic instruction requesting one JSON answer, with no `response_format` field | Suitable for a bounded offline candidate design | It measures a prompt-format request only. Parsing and strict local validation can report conformance, but cannot turn the request into provider schema enforcement. A new protocol and acceptance rules are required before any study. |
| Local/native or alternate provider schema route | A separately selected route with its own native format mechanism and explicit model mapping | Unverified; requires route feasibility work | Investigate hardware/model availability and limits, exact format semantics, adapter support, transport capture, and funding/account fit. Changing route or models changes the study and cannot inherit frozen approval. |

The second option is a distinct treatment from both ordinary-text control and
the frozen schema bundle. If advanced, its treatment variable must be exactly
the added generic prompt instruction. Do not include a schema field, hidden
constrained decoder, retry, repair, fallback, or output rewriting. Any parser
would be an observer of captured text, not an enforcement mechanism.

## Boundaries for a future prompt-only candidate design

The candidate design should be separately versioned and explicitly state:

- **Scope and variants:** compare the unchanged ordinary-text control with one
  prompt-only JSON-answer variant on a newly specified design. Freeze the exact
  added instruction and report that any requested JSON shape may be malformed.
  Do not claim causal superiority from a descriptive paired comparison.
- **Unchanged inputs:** preserve model/persona, temperature, modes, topology,
  selection, normalized source passages, source instructions, citation policy,
  and the registered raw `{member_id,text}` previous-round peer projection and
  order, unless a later separately reviewed protocol deliberately changes them.
  JSON text returned by a peer remains raw text in peer context. Raw answers,
  hashes, auxiliary strings, and payload evidence remain captured and immutable.
- **Separate review:** define a new selected-answer surface and review schema.
  If the prompt requests an object, specify how an invalid object is reported;
  never repair, strip, or substitute it. Review semantic correctness, source
  support, coverage, citations, and raw marker echoes as distinct properties.
  Preserve every applicable all-raw no-echo and all-call content gate; a clean
  parsed/rendered field cannot clear a raw failure. Not reported does not imply
  absence, randomization, blinding, or study design.
- **Fresh acceptance and preregistration:** freeze the prompt, candidate
  protocol ID, corpus identity, request construction, output/stop rules,
  selection, review instructions, hard gates, resource accounting, and analysis
  limits before any provider observation. Define separate acceptance and
  evidence validators. A prompt-only candidate must not pass the frozen schema
  protocol's validators or be described as that registered study.
- **Authority:** an offline design or synthetic exercise grants no provider
  capability, readiness, budget, funding assumption, approval, or stage
  advancement. Any real execution needs implemented and independently reviewed
  route-specific transport/provenance/evidence controls, fresh readiness,
  explicit funding acceptance, and a new exact digest-bound single-use stage
  grant. Confirmation needs its own later grant. M4 remains held independently.

The existing twelve-case registration and every frozen protocol, review rule,
capture, simulation, and historical artifact must remain byte-for-byte
unchanged. Whether a future candidate should use newly authored synthetic cases
or another explicitly justified corpus is a decision for that offline design
slice; this proposal does not select, edit, or authorize reuse of cases.

## Route investigation gates

Before selecting a local/native or alternate provider route, establish from
current primary documentation and bounded local compatibility work: the exact
endpoint and request field; whether enforcement is actually documented for every
proposed model; model/version mapping and availability; local hardware and
resource limits where applicable; raw-response capture and failure semantics;
adapter and provenance changes; and route-specific paid versus conditional-Free
funding assumptions. Keep model listings, account readiness, cash outcomes and
behavioral claims marked unverified until independently observed under a
separate authorized scope. A finite successful response sample alone does not
prove strict schema enforcement.

## Remaining work and limits

Next: separately scope the offline prompt-only candidate design, with no edits to
the frozen corpus, registration, protocol, or artifacts. No implementation,
tests, provider probe, account access, credentials, network model call, billing
change, live grant, inference, or M4 decision follows from this proposal. The
prompt-only route's real behavior and quality are unknown; local/native and
alternate-provider compatibility, hardware/model fit, and funding are also
unknown. See the dated compatibility assessment and the blocked prospective
real-execution contract for the evidence and authorization boundary.
