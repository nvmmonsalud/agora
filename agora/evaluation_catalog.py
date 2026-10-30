"""Frozen council roster used by the offline evaluation protocol.

This module exists so that historical study artifacts do not depend on the live
production roster in ``agora/catalog.py``.

The evaluation protocol freezes a plan by hashing the member records into the plan
payload (``agora/evaluation.py``), and every downstream stage — V2 evidence, V3
remediation, V4 qualification, V5 answer-focus, the structured study — validates
against those hashes. When the production council moved off Ollama Cloud on
2026-10-30, reading the live roster here changed every one of those hashes and broke
~400 legitimate assertions: the artifacts were not wrong, the plans had silently
become different plans.

So the rule for this module is the opposite of the rule for ``catalog.py``:

* ``agora/catalog.py`` may change whenever the product roster changes.
* ``agora/evaluation_catalog.py`` changes only if a study is deliberately re-versioned,
  and doing so invalidates every artifact pinned to the affected plans.

The records below are the exact member dicts (key set and key order included) that the
protocol hashed at the time the V1-V5 studies were frozen. Do not add ``provider``,
``vision`` or any other production-only field here: a new key changes the plan digest.
Members are limited to ``MEMBERS`` in ``agora/evaluation.py`` — herald, seer and
moderator never appear in an evaluation plan.
"""

# Exact historical shape: id, model, name, emoji, role, system. Nothing else.
EVALUATION_MEMBERS = (
    {
        "id": "scholar",
        "model": "nemotron-3-nano:30b-cloud",
        "name": "The Scholar",
        "emoji": "\U0001F50D",
        "role": "Long context",
        "system": (
            "You are The Scholar \u2014 patient, thorough, with vast memory. Surface hidden "
            "connections and synthesize large inputs."
        ),
    },
    {
        "id": "sage",
        "model": "gpt-oss:120b-cloud",
        "name": "The Sage",
        "emoji": "\U0001F9E0",
        "role": "Deep reasoning",
        "system": "You are The Sage \u2014 rigorous, logical, methodical. Reason step by step.",
    },
    {
        "id": "arbiter",
        "model": "nemotron-3-ultra",
        "name": "The Arbiter",
        "emoji": "\U0001F451",
        "role": "Final synthesis",
        "system": (
            "You are The Arbiter \u2014 decisive, synthesizing, final. Cite which members said "
            "what and write the strongest answer."
        ),
    },
)

EVALUATION_MEMBERS_BY_ID = {member["id"]: member for member in EVALUATION_MEMBERS}
