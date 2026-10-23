"""Intentional live connectivity probes; import is side-effect free.

Run this script explicitly to consume provider quota. Output contains only fixed
model labels, elapsed times, and success/failure, never credentials or responses.
Credentials must already be present in the runtime environment.
"""
import asyncio
import os
import time


MODELS = [
    ("gemma4:31b", "The Seer"),
    ("gpt-oss:120b-cloud", "The Sage"),
    ("gpt-oss:20b-cloud", "The Herald"),
    ("nemotron-3-nano:30b-cloud", "The Scholar"),
    ("nemotron-3-super", "The Moderator"),
    ("nemotron-3-ultra", "The Arbiter"),
]
PROMPT = "Reply with OK."


async def probe(model: str, persona: str) -> dict:
    """Return only safe metadata, including when a provider leaks secrets in errors."""
    api_key = os.environ.get("OLLAMA_API_KEY")
    if not api_key:
        return {"ok": False, "elapsed": 0.0}
    from openai import AsyncOpenAI
    started = time.monotonic()
    try:
        async with AsyncOpenAI(
            api_key=api_key,
            base_url=os.environ.get("OLLAMA_BASE_URL", "https://ollama.com/v1"),
            timeout=30, max_retries=0,
        ) as client:
            stream = await client.chat.completions.create(
                model=model, messages=[{"role": "user", "content": PROMPT}],
                max_tokens=8, temperature=0, stream=True,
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
    if not os.environ.get("OLLAMA_API_KEY"):
        print("Provider key unavailable. Set OLLAMA_API_KEY in the runtime environment.")
        return 1
    print("Running six intentional live connectivity probes.")
    passed = 0
    for model, persona in MODELS:
        result = await probe(model, persona)
        passed += result["ok"]
        print(f"{persona}: {'reachable' if result['ok'] else 'unavailable'} ({result['elapsed']:.1f}s)")
        await asyncio.sleep(1)
    print(f"{passed}/{len(MODELS)} models reachable.")
    return 0 if passed == len(MODELS) else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
