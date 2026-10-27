"""Deterministic tests for the capability-aware provider registry.

No provider, credential, network, scheduler or database is involved: the registry is
pure data with a ranking rule, and these tests pin that rule.
"""

import pathlib
import subprocess
import sys

import pytest

from agora.registry import (
    CAPABILITIES,
    VERSION,
    describe,
    estimate_cost_micro,
    require_selection,
    select,
    validate_registry,
)


REFUSAL = "invalid provider registry"
ABSTENTION = "no provider satisfies the requirement"


def registry():
    return [
        {
            "id": "local-ollama",
            "tier": "local",
            "concurrency": 1,
            "models": [
                {
                    "name": "nemotron-nano",
                    "capabilities": ["fast", "json-output"],
                    "context_tokens": 128000,
                    "cost_micro_per_1k_input": 0,
                    "cost_micro_per_1k_output": 0,
                }
            ],
        },
        {
            "id": "cloud-frontier",
            "tier": "cloud",
            "concurrency": 3,
            "models": [
                {
                    "name": "astra-large",
                    "capabilities": ["long-context", "reasoning", "tool-use"],
                    "context_tokens": 1000000,
                    "cost_micro_per_1k_input": 3000,
                    "cost_micro_per_1k_output": 15000,
                },
                {
                    "name": "astra-small",
                    "capabilities": ["fast", "json-output", "reasoning"],
                    "context_tokens": 200000,
                    "cost_micro_per_1k_input": 250,
                    "cost_micro_per_1k_output": 1000,
                },
            ],
        },
    ]


def requirement(**overrides):
    base = {
        "capabilities": ["reasoning"],
        "min_context_tokens": 1,
        "prefer_tier": None,
        "max_cost_micro_per_1k_input": None,
    }
    base.update(overrides)
    return base


def test_version_is_pinned():
    assert VERSION == "agora-provider-registry-1"


def test_valid_registry_normalizes_capabilities():
    providers = validate_registry(registry())
    assert [provider["id"] for provider in providers] == ["local-ollama", "cloud-frontier"]
    assert providers[1]["models"][0]["capabilities"] == (
        "long-context",
        "reasoning",
        "tool-use",
    )


def test_selection_ranks_by_capability_then_cost():
    ranked = select(registry(), requirement())
    assert [(item["provider"], item["model"]) for item in ranked] == [
        ("cloud-frontier", "astra-small"),
        ("cloud-frontier", "astra-large"),
    ]


def test_preferred_tier_wins_over_cheaper_alternative():
    assert select(registry(), requirement(capabilities=["fast"]))[0]["provider"] == (
        "local-ollama"
    )
    assert select(registry(), requirement(capabilities=["fast"], prefer_tier="cloud"))[0][
        "model"
    ] == "astra-small"


def test_cost_ceiling_filters_candidates():
    ranked = select(registry(), requirement(capabilities=["reasoning"],
                                           max_cost_micro_per_1k_input=1000))
    assert [item["model"] for item in ranked] == ["astra-small"]


def test_context_floor_filters_between_same_capability_models():
    """Two models with the same capability and different windows, so the floor is the
    only rule that can change the answer."""
    payload = [
        {
            "id": "cloud-frontier", "tier": "cloud", "concurrency": 2,
            "models": [
                {"name": "large", "capabilities": ["long-context"], "context_tokens": 1000000,
                 "cost_micro_per_1k_input": 3000, "cost_micro_per_1k_output": 9000},
                {"name": "small-window", "capabilities": ["long-context"], "context_tokens": 16000,
                 "cost_micro_per_1k_input": 100, "cost_micro_per_1k_output": 300},
            ],
        }
    ]
    short = requirement(capabilities=["long-context"], min_context_tokens=8000)
    assert [item["model"] for item in select(payload, short)] == ["small-window", "large"]
    long = requirement(capabilities=["long-context"], min_context_tokens=500000)
    assert [item["model"] for item in select(payload, long)] == ["large"]


def test_context_floor_filters_candidates():
    ranked = select(registry(), requirement(capabilities=["long-context"],
                                           min_context_tokens=500000))
    assert [item["model"] for item in ranked] == ["astra-large"]


def test_no_candidate_is_an_empty_answer_not_an_error():
    assert select(registry(), requirement(capabilities=["vision"])) == ()
    with pytest.raises(ValueError, match=ABSTENTION):
        require_selection(registry(), requirement(capabilities=["vision"]))


def test_ordering_is_total_and_stable():
    first = select(registry(), requirement())
    second = select(list(reversed(registry())), requirement())
    assert [(item["provider"], item["model"]) for item in first] == [
        (item["provider"], item["model"]) for item in second
    ]


def test_cost_estimate_rounds_up_in_integer_micro_units():
    candidate = select(registry(), requirement(prefer_tier="cloud"))[0]
    assert estimate_cost_micro(candidate, 0, 0) == 0
    assert estimate_cost_micro(candidate, 1, 0) == 1
    assert estimate_cost_micro(candidate, 4, 0) == 1
    assert estimate_cost_micro(candidate, 4000, 0) == 1000
    assert estimate_cost_micro(candidate, 1000, 1000) == 1250
    assert isinstance(estimate_cost_micro(candidate, 4000, 0), int)


def test_free_local_inference_costs_nothing():
    candidate = select(registry(), requirement(capabilities=["fast"]))[0]
    assert candidate["provider"] == "local-ollama"
    assert estimate_cost_micro(candidate, 10**6, 10**6) == 0


def test_describe_is_bounded_and_credential_free():
    summary = describe(registry())
    assert summary["providers"] == 2
    assert summary["models"] == 3
    assert summary["tiers"] == {"local": 1, "cloud": 1}
    assert summary["capabilities"] == sorted(CAPABILITIES & {
        "fast", "json-output", "long-context", "reasoning", "tool-use"})


def test_registry_refuses_an_unknown_provider_key():
    payload = registry()
    payload[0]["endpoint_url"] = "https://example.invalid/v1"
    with pytest.raises(ValueError, match=REFUSAL):
        validate_registry(payload)


def test_registry_refuses_a_duplicate_provider_id():
    payload = registry()
    payload[0]["id"] = "cloud-frontier"
    with pytest.raises(ValueError, match=REFUSAL):
        validate_registry(payload)


def test_registry_refuses_a_duplicate_model_name_across_providers():
    payload = registry()
    payload[0]["models"][0]["name"] = "astra-small"
    with pytest.raises(ValueError, match=REFUSAL):
        validate_registry(payload)


def test_registry_refuses_an_unknown_capability():
    payload = registry()
    payload[0]["models"][0]["capabilities"] = ["telepathy"]
    with pytest.raises(ValueError, match=REFUSAL):
        validate_registry(payload)


def test_registry_refuses_a_duplicated_capability():
    payload = registry()
    payload[0]["models"][0]["capabilities"] = ["fast", "fast"]
    with pytest.raises(ValueError, match=REFUSAL):
        validate_registry(payload)


@pytest.mark.parametrize("bad", [-1, 10**13, 1.5, True, "0"])
def test_registry_refuses_a_bad_cost(bad):
    payload = registry()
    payload[0]["models"][0]["cost_micro_per_1k_input"] = bad
    with pytest.raises(ValueError, match=REFUSAL):
        validate_registry(payload)


@pytest.mark.parametrize("bad", [0, -1, 1.5, True, 10**10])
def test_registry_refuses_a_bad_context_window(bad):
    payload = registry()
    payload[0]["models"][0]["context_tokens"] = bad
    with pytest.raises(ValueError, match=REFUSAL):
        validate_registry(payload)


@pytest.mark.parametrize("bad", [0, -2, 2.5, False])
def test_registry_refuses_bad_concurrency(bad):
    payload = registry()
    payload[0]["concurrency"] = bad
    with pytest.raises(ValueError, match=REFUSAL):
        validate_registry(payload)


def test_registry_refuses_an_unknown_tier():
    payload = registry()
    payload[1]["tier"] = "edge"
    with pytest.raises(ValueError, match=REFUSAL):
        validate_registry(payload)


@pytest.mark.parametrize("payload", [[], {}, None, "cloud-frontier"])
def test_registry_refuses_a_non_list(payload):
    with pytest.raises(ValueError, match=REFUSAL):
        validate_registry(payload)


def test_registry_refuses_a_provider_without_models():
    payload = registry()
    payload[0]["models"] = []
    with pytest.raises(ValueError, match=REFUSAL):
        validate_registry(payload)


def test_requirement_refuses_an_unknown_key():
    with pytest.raises(ValueError, match=REFUSAL):
        select(registry(), requirement(capabilities=["fast"], budget="cheap"))


def test_requirement_refuses_an_unknown_preference():
    with pytest.raises(ValueError, match=REFUSAL):
        select(registry(), requirement(prefer_tier="cheapest"))


def test_requirement_refuses_an_empty_capability_list():
    with pytest.raises(ValueError, match=REFUSAL):
        select(registry(), requirement(capabilities=[]))


def test_refusal_never_echoes_the_payload():
    payload = registry()
    payload[0]["models"][0]["capabilities"] = ["secret-capability-name"]
    with pytest.raises(ValueError) as caught:
        validate_registry(payload)
    assert "secret-capability-name" not in str(caught.value)
    assert "local-ollama" not in str(caught.value)


def test_cost_estimate_refuses_negative_tokens():
    candidate = select(registry(), requirement())[0]
    with pytest.raises(ValueError, match=REFUSAL):
        estimate_cost_micro(candidate, -1, 0)


def test_cost_estimate_refuses_non_finite_cost_fields():
    candidate = dict(select(registry(), requirement())[0])
    candidate["cost_micro_per_1k_input"] = float("inf")
    with pytest.raises(ValueError, match=REFUSAL):
        estimate_cost_micro(candidate, 10, 10)


def test_module_imports_no_provider_or_application_module():
    """The registry must stay a leaf: no client library, no service seam, no fact load."""
    source = pathlib.Path("agora/registry.py").read_text()
    forbidden = ("httpx", "openai", "anthropic", "requests", "agora.service",
                 "agora.llm", "agora.storage", "dotenv", "sqlite3")
    assert not [name for name in forbidden if name in source]


def test_module_import_has_no_side_effects():
    result = subprocess.run(
        [sys.executable, "-c",
         "import agora.registry as r; print(r.VERSION)"],
        capture_output=True, text=True,
    )
    assert result.returncode == 0
    assert result.stdout.strip() == VERSION
    assert result.stderr == ""
