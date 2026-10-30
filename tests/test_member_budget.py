"""Per-call completion budget must leave room for reasoning *and* an answer.

Learned from a live run, not from theory: `nemotron-3-ultra` spent 1,182 tokens thinking and
returned no visible text at all (`failed` / `no_visible_answer`), while `gpt-oss:120b-cloud`
was cut off after 82 visible characters (`partial`). Both had been given a budget smaller than
their own reasoning output.

Reasoning tokens are charged against `max_tokens`, so a budget below the thinking cost cannot
produce an answer no matter how good the model is.
"""

from agora.catalog import COUNCIL, REASONING_MODELS
from agora.service import (
    MEMBER_MAX_TOKENS_DEFAULT,
    MEMBER_MAX_TOKENS_REASONING,
    member_max_tokens,
)


def test_reasoning_models_get_more_than_double_the_default():
    for model in REASONING_MODELS:
        assert member_max_tokens(model) == MEMBER_MAX_TOKENS_REASONING
        assert member_max_tokens(model) >= 2 * MEMBER_MAX_TOKENS_DEFAULT


def test_the_families_that_reason_are_classified():
    """A reasoning model streams thinking before content; misclassifying it starved the answer.

    Asserted against the roster rather than two vendor ids: every model the council can
    actually call is a reasoning model as of the 2026-10-30 free-tier roster, and one that
    silently fell into the 800-token default would return empty content at a real question.
    """
    from agora.catalog import COUNCIL

    for member in COUNCIL:
        assert member["model"] in REASONING_MODELS, member["id"]


def test_every_council_member_can_actually_emit_an_answer():
    """Reasoning families need headroom past their thinking; the rest just need a real budget."""
    for member in COUNCIL:
        budget = member_max_tokens(member["model"])
        assert budget >= MEMBER_MAX_TOKENS_DEFAULT, member["id"]
        if member["model"] in REASONING_MODELS:
            # The observed failures sat under 1,200 total tokens with nothing visible.
            assert budget > 1200, f"{member['id']} has no headroom past its reasoning"


def test_unknown_models_fall_back_to_the_default_budget():
    assert member_max_tokens("some-model-nobody-registered") == MEMBER_MAX_TOKENS_DEFAULT
