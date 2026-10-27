"""Capability-aware provider registry for a hybrid local/cloud council.

Standalone and pure: this module describes which providers and models could serve a
request and in what order. It schedules nothing, calls nothing, reads no credential
and is not wired into the production council.

M4 remains on hold. A registry that can rank candidates is not evidence that a hybrid
council is better, cheaper or faster; that gate needs measured latency, quality and
cost, which this module cannot supply.
"""

import re


VERSION = "agora-provider-registry-1"

# Frozen capability vocabulary. A registry may not invent capabilities, because an
# unknown token would silently never match a requirement.
CAPABILITIES = frozenset(
    {"long-context", "reasoning", "vision", "tool-use", "json-output", "fast"}
)
TIERS = ("local", "cloud")

PROVIDER_KEYS = {"id", "tier", "concurrency", "models"}
MODEL_KEYS = {
    "name",
    "capabilities",
    "context_tokens",
    "cost_micro_per_1k_input",
    "cost_micro_per_1k_output",
}
REQUIREMENT_KEYS = {
    "capabilities",
    "min_context_tokens",
    "prefer_tier",
    "max_cost_micro_per_1k_input",
}

_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
_MAX_COST_MICRO = 10**12
_MAX_CONTEXT_TOKENS = 10**9
_MAX_CONCURRENCY = 10**4
_MAX_TOKENS = 10**12
_MAX_TOTAL_MICRO = 10**15


def _fail():
    raise ValueError("invalid provider registry") from None


def _refuse_selection():
    raise ValueError("no provider satisfies the requirement") from None


def _slug(value):
    return type(value) is str and bool(_SLUG_RE.match(value))


def _count(value, ceiling):
    return type(value) is int and not isinstance(value, bool) and 0 < value <= ceiling


def _cost(value):
    return (
        type(value) is int
        and not isinstance(value, bool)
        and 0 <= value <= _MAX_COST_MICRO
    )


def _capabilities(value):
    if type(value) is not list or not value:
        _fail()
    if not all(type(item) is str and item in CAPABILITIES for item in value):
        _fail()
    if len(set(value)) != len(value):
        _fail()
    return tuple(sorted(value))


def _model(raw, seen_models):
    if type(raw) is not dict or set(raw) != MODEL_KEYS:
        _fail()
    name = raw["name"]
    if not _slug(name) or name in seen_models:
        _fail()
    seen_models.add(name)
    if not _count(raw["context_tokens"], _MAX_CONTEXT_TOKENS):
        _fail()
    if not _cost(raw["cost_micro_per_1k_input"]) or not _cost(
        raw["cost_micro_per_1k_output"]
    ):
        _fail()
    return {
        "name": name,
        "capabilities": _capabilities(raw["capabilities"]),
        "context_tokens": raw["context_tokens"],
        "cost_micro_per_1k_input": raw["cost_micro_per_1k_input"],
        "cost_micro_per_1k_output": raw["cost_micro_per_1k_output"],
    }


def validate_registry(records):
    """Return the registry as normalized providers, or refuse.

    Refusals are generic: a caller learns that the registry is invalid, not which
    provider, model or field gave it away.
    """
    if type(records) is not list or not records:
        _fail()
    providers = []
    seen_providers = set()
    seen_models = set()
    for raw in records:
        if type(raw) is not dict or set(raw) != PROVIDER_KEYS:
            _fail()
        provider_id = raw["id"]
        if not _slug(provider_id) or provider_id in seen_providers:
            _fail()
        seen_providers.add(provider_id)
        if raw["tier"] not in TIERS:
            _fail()
        if not _count(raw["concurrency"], _MAX_CONCURRENCY):
            _fail()
        models = raw["models"]
        if type(models) is not list or not models:
            _fail()
        providers.append(
            {
                "id": provider_id,
                "tier": raw["tier"],
                "concurrency": raw["concurrency"],
                "models": tuple(_model(model, seen_models) for model in models),
            }
        )
    return tuple(providers)


def _requirement(raw):
    if type(raw) is not dict or set(raw) != REQUIREMENT_KEYS:
        _fail()
    required = _capabilities(raw["capabilities"])
    minimum = raw["min_context_tokens"]
    if not _count(minimum, _MAX_CONTEXT_TOKENS):
        _fail()
    prefer = raw["prefer_tier"]
    if prefer is not None and prefer not in TIERS:
        _fail()
    ceiling = raw["max_cost_micro_per_1k_input"]
    if ceiling is not None and not _cost(ceiling):
        _fail()
    return {
        "capabilities": required,
        "min_context_tokens": minimum,
        "prefer_tier": prefer,
        "max_cost_micro_per_1k_input": ceiling,
    }


def select(records, requirement):
    """Rank every provider/model that could serve the requirement.

    Ordering is total and deterministic: preferred tier first, then total token cost,
    then provider id, then model name. An empty result is a real answer - nothing in
    the registry can serve this request - and is not an error.
    """
    providers = validate_registry(records)
    need = _requirement(requirement)
    candidates = []
    for provider in providers:
        for model in provider["models"]:
            if not set(need["capabilities"]) <= set(model["capabilities"]):
                continue
            if model["context_tokens"] < need["min_context_tokens"]:
                continue
            ceiling = need["max_cost_micro_per_1k_input"]
            if ceiling is not None and model["cost_micro_per_1k_input"] > ceiling:
                continue
            prefer = need["prefer_tier"]
            tier_rank = 0 if prefer is None or provider["tier"] == prefer else 1
            candidates.append(
                (
                    (
                        tier_rank,
                        model["cost_micro_per_1k_input"] + model["cost_micro_per_1k_output"],
                        provider["id"],
                        model["name"],
                    ),
                    {
                        "provider": provider["id"],
                        "tier": provider["tier"],
                        "model": model["name"],
                        "capabilities": model["capabilities"],
                        "context_tokens": model["context_tokens"],
                        "cost_micro_per_1k_input": model["cost_micro_per_1k_input"],
                        "cost_micro_per_1k_output": model["cost_micro_per_1k_output"],
                    },
                )
            )
    candidates.sort(key=lambda pair: pair[0])
    return tuple(candidate for _, candidate in candidates)


def require_selection(records, requirement):
    """Return the registry's first ranked candidate, or refuse if none exists."""
    ranked = select(records, requirement)
    if not ranked:
        _refuse_selection()
    return ranked[0]


def _tokens(value):
    return type(value) is int and not isinstance(value, bool) and 0 <= value <= _MAX_TOKENS


def estimate_cost_micro(candidate, input_tokens, output_tokens):
    """Cost in integer micro-units, rounded up, from a selected candidate.

    Integer arithmetic throughout: money never becomes a float, and the rounding rule
    is stated here because a schedule that compares costs needs one.
    """
    if not _tokens(input_tokens) or not _tokens(output_tokens):
        _fail()
    if (
        type(candidate) is not dict
        or "cost_micro_per_1k_input" not in candidate
        or "cost_micro_per_1k_output" not in candidate
    ):
        _fail()
    rate_in = candidate["cost_micro_per_1k_input"]
    rate_out = candidate["cost_micro_per_1k_output"]
    if not _cost(rate_in) or not _cost(rate_out):
        _fail()
    total = -(-(input_tokens * rate_in) // 1000) + -(-(output_tokens * rate_out) // 1000)
    if total > _MAX_TOTAL_MICRO:
        _fail()
    return total


def describe(records):
    """Bounded, credential-free summary for diagnostics and tests."""
    providers = validate_registry(records)
    return {
        "version": VERSION,
        "providers": len(providers),
        "models": sum(len(provider["models"]) for provider in providers),
        "tiers": {
            tier: sum(1 for provider in providers if provider["tier"] == tier)
            for tier in TIERS
        },
        "capabilities": sorted(
            {capability for provider in providers for model in provider["models"]
             for capability in model["capabilities"]}
        ),
    }

