"""Intentional live connectivity probes; import is side-effect free.

Run this script explicitly to consume provider quota. Output contains only fixed
model labels, elapsed times, and success/failure, never credentials or responses.
Credentials must already be present in the runtime environment.

The roster spans more than one provider, so this probe resolves each member's
endpoint from ``agora.config.Settings`` and skips (visibly) any provider whose key
is absent rather than reporting a false failure.
"""
import asyncio
import time

from agora.catalog import COUNCIL
from agora.config import Settings


PROMPT = "Reply with OK."


async def probe(client, model: str) -> dict:
    """Return only safe metadata, including when a provider leaks secrets in errors."""
    started = time.monotonic()
    try:
        stream = await client.chat.completions.create(
            model=model, messages=[{"role": "user", "content": PROMPT}],
            max_tokens=64, temperature=0, stream=True,
        )
        try:
            async for _chunk in stream:
                pass
        finally:
            await stream.close()
        return {"ok": True, "elapsed": time.monotonic() - started}
    except Exception:
        return {"ok": False, "elapsed": time.monotonic() - started}


async def main() -> int:
    # Settings() reads the process environment only. from_env() would load the
    # operator's dotenv, which this probe must never do implicitly: it consumes live
    # quota and its credential source has to be explicit.
    settings = Settings()
    from openai import AsyncOpenAI

    clients = {}
    skipped = []
    for name in [m["provider"] for m in COUNCIL]:
        if name in clients or name in skipped:
            continue
        provider = settings.provider_for(name)
        if provider is None or not provider.api_key:
            skipped.append(name)
            continue
        clients[name] = AsyncOpenAI(
            api_key=provider.api_key, base_url=provider.base_url,
            timeout=120, max_retries=0,
        )

    if not clients:
        print("Provider key unavailable. Set NOUS_API_KEY and OPENROUTER_API_KEY.")
        return 1
    if skipped:
        print(f"Skipping {', '.join(skipped)}: no key in the runtime environment.")

    print(f"Running {len(COUNCIL)} intentional live connectivity probes.")
    passed = 0
    try:
        for member in COUNCIL:
            client = clients.get(member["provider"])
            if client is None:
                print(f"{member['name']}: skipped ({member['provider']} key absent)")
                continue
            result = await probe(client, member["model"])
            passed += result["ok"]
            print(f"{member['name']}: {'reachable' if result['ok'] else 'unavailable'} "
                  f"({result['elapsed']:.1f}s) [{member['provider']}]")
            await asyncio.sleep(1)
    finally:
        for client in clients.values():
            await client.close()
    print(f"{passed}/{len(COUNCIL)} models reachable.")
    return 0 if passed == len(COUNCIL) else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
