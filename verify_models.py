"""
verify_models.py — Connectivity check for all 6 Ollama Cloud free models.
Streams a tiny prompt from each one to confirm the key + endpoint + model tag all work.
"""
import os
import sys
import time
import asyncio
from pathlib import Path
from dotenv import load_dotenv

# Load key from ~/.hermes/.env
load_dotenv(Path.home() / ".hermes" / ".env")

api_key = os.getenv("OLLAMA_API_KEY")
base_url = os.getenv("OLLAMA_BASE_URL", "https://ollama.com/v1")

if not api_key:
    print("❌ OLLAMA_API_KEY missing in ~/.hermes/.env")
    sys.exit(1)

print(f"🔑 Key loaded (masked): {api_key[:8]}...{api_key[-4:]}")
print(f"🌐 Endpoint: {base_url}\n")

# The 6 free cloud models from the Ollama Cloud docs
MODELS = [
    ("gemma4:31b",      "The Seer (vision + coding)"),
    ("gpt-oss:120b-cloud",    "The Sage (deep reasoning)"),
    ("gpt-oss:20b-cloud",     "The Herald (fast triage)"),
    ("nemotron-3-nano:30b-cloud", "The Scholar (1M context)"),
    ("nemotron-3-super",      "The Moderator (multi-agent)"),
    ("nemotron-3-ultra",      "The Arbiter (frontier)"),
]

PROMPT = "Reply with ONLY your council member role and one sentence of wisdom."

async def probe(model: str, persona: str) -> dict:
    from openai import AsyncOpenAI
    client = AsyncOpenAI(api_key=api_key, base_url=base_url)
    t0 = time.time()
    try:
        stream = await client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": PROMPT}],
            max_tokens=80,
            temperature=0.7,
            stream=True,
        )
        chunks = []
        async for chunk in stream:
            if chunk.choices and chunk.choices[0].delta.content:
                chunks.append(chunk.choices[0].delta.content)
        text = "".join(chunks).strip()
        elapsed = time.time() - t0
        return {"ok": True, "model": model, "persona": persona, "elapsed": elapsed, "text": text}
    except Exception as e:
        elapsed = time.time() - t0
        return {"ok": False, "model": model, "persona": persona, "elapsed": elapsed, "error": str(e)}

async def main():
    print("🔬 Probing all 6 free cloud models (sequential — free tier = 1 concurrent)\n")
    results = []
    for model, persona in MODELS:
        print(f"  → {model} ({persona}) ...", end=" ", flush=True)
        r = await probe(model, persona)
        results.append(r)
        if r["ok"]:
            preview = r["text"][:100].replace("\n", " ")
            print(f"✅ {r['elapsed']:.1f}s — {preview}")
        else:
            print(f"❌ {r['elapsed']:.1f}s — {r['error'][:120]}")
        # Small gap so we don't hammer the queue
        await asyncio.sleep(1)

    print("\n" + "=" * 60)
    ok_count = sum(1 for r in results if r["ok"])
    print(f"📊 {ok_count}/{len(MODELS)} models reachable")
    if ok_count == len(MODELS):
        print("🏄 All clear — ready to scaffold Agora.")
    else:
        print("⚠️  Some models failed. Check the errors above.")

if __name__ == "__main__":
    asyncio.run(main())
