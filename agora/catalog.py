"""Stable council member identities and model metadata.

Each member names its own ``provider``. The council is deliberately mixed across two
free-tier endpoints rather than pinned to one vendor: measured 2026-10-30 under ordinary
load, both Nous Portal and OpenRouter returned 429s, so a single-provider roster has a
single point of failure. ``agora/config.py`` owns endpoints and keys; this module owns
identity, model id and declared capability only.

Design note: the ``:free`` model ids below were benchmarked with mechanically scored
probes (arithmetic chain, citation marker, strict JSON, planted bug). That measured four
probes per model on 2026-10-30, not council quality, and it does not establish that a
mixed council beats one strong model.
"""

DEFAULT_PROVIDER = "openrouter"

COUNCIL = [
    {
        "id": "herald",
        "provider": "openrouter",
        "model": "nvidia/nemotron-3.5-lightning:free",
        "vision": False,
        "name": "The Herald",
        "emoji": "⚡",
        "role": "Classifies & routes",
        "system": "You are The Herald — sharp, brief, decisive.",
    },
    {
        "id": "scholar",
        "provider": "openrouter",
        "model": "nvidia/nemotron-3-ultra-550b-a55b:free",
        "vision": False,
        "name": "The Scholar",
        "emoji": "🔍",
        "role": "Long context",
        "system": (
            "You are The Scholar — patient, thorough, with vast memory. Surface hidden "
            "connections and synthesize large inputs."
        ),
    },
    {
        "id": "seer",
        "provider": "nous",
        "model": "ornith/ornith-1.5-122b:free",
        "vision": True,
        "name": "The Seer",
        "emoji": "👁️",
        "role": "Vision + code",
        "system": "You are The Seer — vivid, visual, creative. See images, code, and patterns others miss.",
    },
    {
        "id": "sage",
        "provider": "nous",
        "model": "reflection/beam-1.0-501b-a23b:free",
        "vision": False,
        "name": "The Sage",
        "emoji": "🧠",
        "role": "Deep reasoning",
        "system": "You are The Sage — rigorous, logical, methodical. Reason step by step.",
    },
    {
        "id": "moderator",
        "provider": "nous",
        "model": "poolside/laguna-s-2.1:free",
        "vision": False,
        "name": "The Moderator",
        "emoji": "🎭",
        "role": "Synthesizes",
        "system": (
            "You are The Moderator — diplomatic, clear, balanced. Synthesize voices, "
            "surface tensions, ask precise follow-ups."
        ),
    },
    {
        "id": "arbiter",
        "provider": "openrouter",
        "model": "nvidia/nemotron-3.5-super-vl:free",
        "vision": False,
        "name": "The Arbiter",
        "emoji": "👑",
        "role": "Final synthesis",
        "system": (
            "You are The Arbiter — decisive, synthesizing, final. Cite which members said "
            "what and write the strongest answer."
        ),
    },
]

COUNCIL_BY_ID = {m["id"]: m for m in COUNCIL}

PROVIDER_BY_MODEL = {m["model"]: m["provider"] for m in COUNCIL}
VISION_MODELS = {m["model"] for m in COUNCIL if m["vision"]}


def provider_for_model(model: str):
    """Return the provider id owning ``model``, or None when it is not a roster model.

    None is deliberate: callers keep a legacy single-provider fallback for models that
    never entered the roster rather than silently attributing a call to a vendor.
    """
    return PROVIDER_BY_MODEL.get(model)


def catalog_providers():
    """Provider ids the roster actually needs, in first-seen order."""
    seen = []
    for member in COUNCIL:
        if member["provider"] not in seen:
            seen.append(member["provider"])
    return seen


# Models that stream reasoning tokens before any visible answer. Reasoning is charged
# against max_tokens, so these need headroom or they return an empty answer.
#
# Measured 2026-10-30 on `nvidia/nemotron-3.5-lightning:free` answering "Reply with
# exactly: OK": at max_tokens=32 the reply is finish=length with 32 reasoning tokens and
# empty content; at 512 it returns "OK" from 101 reasoning + 3 answer tokens. Every model
# in this roster reasons, so none of them belongs in the default bucket.
REASONING_MODELS = {
    "nvidia/nemotron-3.5-lightning:free",
    "nvidia/nemotron-3-ultra-550b-a55b:free",
    "nvidia/nemotron-3.5-super-vl:free",
    "ornith/ornith-1.5-122b:free",
    "reflection/beam-1.0-501b-a23b:free",
    "poolside/laguna-s-2.1:free",
}
