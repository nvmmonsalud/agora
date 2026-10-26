# Structured-response provider compatibility assessment

**Observed:** 2026-10-26. **Scope:** public documentation and the frozen local
request/transport contracts only. No provider endpoint, model-listing endpoint,
account service, credential, or inference request was accessed.

## Finding

The registered structured study is blocked on its frozen Ollama Cloud route.
Ollama's current structured-output page says, “Ollama’s cloud currently does not
support structured outputs.” It describes schema-constrained output separately
using the local `/api/chat` `format` field. This is documented cloud-wide
unsupported status; it does not establish whether the exact Cloud endpoint rejects
the frozen request, ignores its format field, or behaves differently for a
particular model. [Structured Outputs](https://docs.ollama.com/capabilities/structured-outputs)

The frozen route is `POST https://ollama.com/v1/chat/completions`. The design's
structured variant adds `response_format: {type: "json_schema", json_schema: ...}`
to the existing request. Ollama's OpenAI compatibility page documents direct
Cloud access at `https://ollama.com/v1`, documents `/v1/chat/completions` and lists
`response_format` among its supported request fields. It also lists JSON mode as
a supported feature. These generic compatibility entries do not claim that the
Cloud service enforces this JSON Schema object: the same vendor's Cloud-wide
structured-output note remains the relevant documented capability constraint.
[OpenAI compatibility](https://docs.ollama.com/api/openai-compatibility),
[API introduction](https://docs.ollama.com/api/introduction)

The existing Free adapter is direct HTTP through pinned `httpx==0.28.1`; it does
not use the installed Ollama or OpenAI client SDK for this route. Its frozen
request guard permits only `model`, `messages`, `max_tokens`, `temperature`, and
`stream`, so adding `response_format` currently fails local validation before a
submission. The synthetic structured-study request builder preserves the field,
but its fake executor does not establish provider support. HTTP JSON serialization,
field presence, or an ordinary-text success cannot demonstrate schema enforcement.
The current registered study is therefore blocked both by the provider's published
Cloud limitation and by the absence of a real adapter that admits this request;
the exact service response remains unknown. (Repository evidence: `requirements.txt`,
`agora/evaluation_free_provider.py`, `agora/evaluation_structured_plan.py` and
`agora/evaluation_structured_execution.py`.)

The locally installed OpenAI SDK is pinned to3.7.0 and its static types expose
`ResponseFormatJSONSchema` and a `strict` option. That is client argument support,
not Ollama Cloud capability. Root verified the installed type definitions without
creating a client; the current Free transport bypasses this SDK. Updating the SDK
would not itself resolve the documented service limitation. (Local evidence:
[`requirements.txt`](../../requirements.txt), installed OpenAI type definitions.)

## Registered model matrix

All rows share the documented Cloud-wide structured-output limitation. No exact
model-tag format request was sent or otherwise behaviorally probed. The wire names
below are the frozen study mapping, not a fresh `/api/tags` observation.

| Frozen logical model | Frozen wire model | Documentation-level status on Cloud route | Exact model behavior |
| --- | --- | --- | --- |
| `nemotron-3-nano:30b-cloud` | `nemotron-3-nano:30b` | Cloud structured outputs documented unsupported | Unprobed; no rejection/ignore/JSON-schema enforcement claim |
| `gpt-oss:120b-cloud` | `gpt-oss:120b` | Cloud structured outputs documented unsupported | Unprobed; no rejection/ignore/JSON-schema enforcement claim |
| `nemotron-3-ultra` | `nemotron-3-ultra` | Cloud structured outputs documented unsupported | Unprobed; no rejection/ignore/JSON-schema enforcement claim |

Ollama's pricing page currently includes `gpt-oss:120b`, `nemotron-3-nano`, and
`nemotron-3-ultra` among its priced cloud model entries. That is model/pricing
catalog context, not confirmation that the exact frozen wire tags are currently
listed for this account or that they support a request feature.
[Ollama pricing](https://ollama.com/pricing)

## Free access and evidence limits

The public pricing page describes a Free plan with starter usage credits and says
credits can be added to unlock all models. It gives no account-specific credit
balance or assurance that this study's calls fit starter access. No current cash
amount or zero-additional-cash outcome is claimed. The repository's conditional
Free budget already treats starter access, purchased balance, auto-reload, cash
charges, input accounting, and reasoning bounds as separate observations or
unverified assumptions. [Ollama pricing](https://ollama.com/pricing)

The public API error page documents general HTTP error classes, but does not
specify the response for this unsupported feature. Thus this note does not predict
an HTTP status or claim silent field dropping. Previous ordinary-text provider
success does not test the structured request shape or schema enforcement. No
retry, format downgrade, dropped field, prompt-only replacement, alternate
provider/model/endpoint, local proxy, or capability probe is authorized as the
same frozen study. [Ollama API errors](https://docs.ollama.com/api/errors)

## Decision and next evidence

Keep the frozen schema, format field, models, cases, raw-peer projection, and
acceptance rules unchanged. The current study cannot proceed on its Cloud route as
written. No live experiment or probe is authorized by this assessment. Any change
of transport, provider, model, or treatment requires a separately versioned
proposal and its own review and exact execution authority. A future capability
probe, if separately approved, would establish only its explicitly tested scope;
it would not authorize or establish acceptance of the paired study.

This assessment establishes documented compatibility status and request-shape
facts only. It does not establish exact-model behavior, current account readiness,
format quality, semantic answer quality, billing behavior, or M4 clearance.
