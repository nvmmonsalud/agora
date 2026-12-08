"""Local launcher for the six-model, text-only free walkthrough."""
from decimal import Decimal, InvalidOperation

from agora.catalog import COUNCIL
from agora.llm import PreflightRefusal

# Explicit IDs matter: some providers also publish a paid variant of the same model.
ROSTER = {
    "herald": ("openrouter", "nvidia/nemotron-3.5-lightning:free"),
    "scholar": ("openrouter", "nvidia/nemotron-3-ultra-550b-a55b:free"),
    "seer": ("nous", "upstage/solar-mini-4-5:free"),
    "sage": ("openrouter", "google/gemma-4-31b-it:free"),
    "moderator": ("nous", "stealth/tinsel-alpha"),
    "arbiter": ("openrouter", "nvidia/nemotron-3.5-super-vl:free"),
}


def zero_price(pricing):
    return pricing_refusal(pricing) is None


def pricing_refusal(pricing):
    if not isinstance(pricing, dict) or not {"prompt", "completion"} <= pricing.keys():
        return "free_pricing_unverified"
    try:
        prices = [Decimal(str(price)) for price in pricing.values()]
    except InvalidOperation:
        return "free_pricing_unverified"
    if any(not price.is_finite() or price < 0 for price in prices):
        return "free_pricing_unverified"
    if any(not price.is_zero() for price in prices):
        return "free_model_nonzero_price"
    return None


async def free_request(client, provider, request):
    model = request["model"]
    if (provider, model) not in ROSTER.values():
        raise PreflightRefusal("free_model_outside_roster")
    try:
        page = await client.models.list()
    except TimeoutError:
        raise
    except Exception as exc:
        code = {
            401: "free_catalog_authentication",
            403: "free_catalog_authentication",
            429: "free_catalog_rate_limited",
        }.get(getattr(exc, "status_code", None), "free_catalog_unavailable")
        raise PreflightRefusal(code) from None
    items = getattr(page, "data", None)
    if not isinstance(items, list):
        raise PreflightRefusal("free_catalog_unavailable")
    match = next((item for item in items if getattr(item, "id", None) == model), None)
    if match is None:
        raise PreflightRefusal("free_model_unlisted")
    reason = pricing_refusal(getattr(match, "pricing", None))
    if reason:
        raise PreflightRefusal(reason)
    # The packet classifier exhausted 2,000 completion tokens before valid JSON.
    if model == ROSTER["herald"][1]:
        request = {**request, "max_tokens": max(request["max_tokens"], 8000)}
    if provider == "openrouter":
        return {**request, "extra_body": {"provider": {
            "allow_fallbacks": False, "max_price": {"prompt": 0, "completion": 0},
        }}}
    return {**request, "extra_body": {"tags": ["user=agora"]}}


def walkthrough_roster():
    members = []
    for member in COUNCIL:
        provider, model = ROSTER[member["id"]]
        role = "Code and design" if member["id"] == "seer" else member["role"]
        members.append({**member, "provider": provider, "model": model, "vision": False, "role": role})
    return members


def main():
    import uvicorn
    from agora.application import create_app
    from agora.config import Settings
    from agora.service import Runtime

    settings = Settings.from_env()
    runtime = Runtime(
        settings,
        profile="free_walkthrough",
        roster=walkthrough_roster(),
        request_policy=free_request,
        notification_sender=lambda *_: False,
    )
    app = create_app(runtime=runtime)
    uvicorn.run(app, host="127.0.0.1", port=settings.port, access_log=False)


if __name__ == "__main__":
    main()
