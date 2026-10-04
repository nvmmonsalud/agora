"""Run real Uvicorn HTTP smoke with fake providers and a scratch DB only.

From repo root: .venv/bin/python captures/m1-1-security-2026-10-04/smoke.py
No runtime capability values are logged or saved.
"""
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time

import httpx
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
SCRATCH = Path.home() / ".hermes/cache/scratch"
CAPTURE = Path(__file__).parent
CHILD = '''
import os
from tests.conftest import FakeClient
os.environ["AGORA_DB_PATH"] = os.environ["SMOKE_DB_PATH"]
import app
fake = FakeClient()
app.client = fake
def no_notify(*args, **kwargs): return False
app._telegram_send = no_notify
@app.app.get("/api/_offline_smoke_calls")
async def counters(): return {"fake_calls": len(fake.chat.completions.calls)}
import uvicorn
uvicorn.run(app.app, host="127.0.0.1", port=app.LOCAL_PORT, log_level="warning")
'''


def live_hashes():
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
            for name in ("agora.db", "agora.db-wal", "agora.db-shm") if (ROOT / name).is_file()}


def main():
    before = live_hashes()
    with tempfile.TemporaryDirectory(prefix="agora-m1-1-", dir=SCRATCH) as temp:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        base = f"http://127.0.0.1:{port}"
        env = {**os.environ, "AGORA_PORT": str(port), "SMOKE_DB_PATH": str(Path(temp) / "smoke.db"),
               "OLLAMA_API_KEY": "test-key-not-real", "TELEGRAM_BOT_TOKEN": "", "TELEGRAM_HOME_CHANNEL": ""}
        results = []
        def start():
            process = subprocess.Popen([sys.executable, "-c", CHILD], cwd=ROOT, env=env,
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    stdout, stderr = process.communicate()
                    raise RuntimeError(f"scratch server exited: {stdout} {stderr}")
                try:
                    if httpx.get(base + "/health", timeout=.5, trust_env=False).status_code == 200:
                        return process
                except httpx.TransportError:
                    pass
                time.sleep(.05)
            process.terminate()
            process.communicate(timeout=5)
            raise RuntimeError("scratch server did not become healthy")
        def stop(process):
            process.terminate()
            stdout, stderr = process.communicate(timeout=10)
            assert process.returncode in (0, -15), (process.returncode, stdout, stderr)
        process = start()
        try:
            with httpx.Client(base_url=base, timeout=15, trust_env=False) as client:
                def check(name, response, status):
                    assert response.status_code == status, (name, response.status_code)
                    results.append({"check": name, "status": status})
                    return response
                check("public shell", client.get("/"), 200)
                health = check("public health", client.get("/health"), 200)
                assert "db_path" not in health.json()
                check("unauthorized write", client.post("/api/council", json={"question": "offline smoke"}), 403)
                check("unauthorized private read", client.get("/api/quota"), 403)
                check("arbitrary Host", client.get("/", headers={"Host": "evil.example"}), 400)
                check("simple bootstrap forbidden", client.get("/api/local-capability"), 403)
                token = check("non-simple same-origin bootstrap", client.get("/api/local-capability", headers={"X-Agora-Bootstrap": "1", "Origin": base}), 200).json()["token"]
                headers = {"X-Agora-Capability": token}
                calls_before = client.get("/api/_offline_smoke_calls", headers=headers).json()["fake_calls"]
                check("read cookie navigation", client.get("/sessions"), 200)
                check("cookie cannot authorize write", client.post("/api/council", json={"question": "offline smoke"}), 403)
                check("foreign Origin even with token", client.post("/api/council", headers=headers | {"Origin": "https://evil.example"}, json={"question": "offline smoke"}), 403)
                check("null Origin", client.post("/api/council", headers=headers | {"Origin": "null"}, json={"question": "offline smoke"}), 403)
                check("wrong JSON scalar shape", client.post("/api/council/async", headers=headers, json=[]), 422)
                check("strict boolean", client.post("/api/council/async", headers=headers, json={"question": "offline smoke", "skip_vote": "false"}), 422)
                check("simple text/plain rejected", client.post("/api/council", headers=headers | {"Content-Type": "text/plain"}, content='{"question":"offline smoke"}'), 415)
                check("chunked body bounded", client.post("/api/council", headers=headers | {"Content-Type": "application/json"}, content=iter([b"x" * 1_000_000] * 8)), 413)
                assert client.get("/api/_offline_smoke_calls", headers=headers).json()["fake_calls"] == calls_before == 0
                stream = io.BytesIO()
                Image.new("RGBA", (2, 2), (1, 2, 3, 255)).save(stream, format="PNG")
                upload = check("verified image", client.post("/api/upload", headers=headers, json={"mime": "image/png", "data_base64": base64.b64encode(stream.getvalue()).decode()}), 200).json()
                assert len(base64.b64decode(upload["data_url"].split(",", 1)[1])) == upload["size_bytes"]
                question = {"question": "offline smoke", "skip_round2": True, "skip_vote": True, "image_data_url": upload["data_url"]}
                for path in ("/api/council", "/api/council/from-template"):
                    response = check(path + " streaming", client.post(path, headers=headers, json=question | ({"template_id": "research"} if path.endswith("from-template") else {})), 200)
                    assert '"type": "classify"' in response.text and '"type": "done"' in response.text
                queued = check("async API admission", client.post("/api/council/async", headers=headers, json=question | {"template_id": "research"}), 200).json()
                deadline = time.monotonic() + 5
                status = {"status": "queued"}
                while time.monotonic() < deadline:
                    status = client.get(queued["poll_url"], headers=headers).json()
                    if status["status"] == "completed":
                        break
                    time.sleep(.05)
                assert status["status"] == "completed", status
                check("completed export via read cookie", client.get(queued["export_url"]), 200)
                fake_calls = client.get("/api/_offline_smoke_calls", headers=headers).json()["fake_calls"]
                assert fake_calls > 0
                stop(process)
                process = start()
                check("old launch capability revoked", client.get("/api/quota", headers=headers), 403)
                new_token = client.get("/api/local-capability", headers={"X-Agora-Bootstrap": "1"}).json()["token"]
                assert new_token != token
                check("new launch authorized", client.get("/api/quota", headers={"X-Agora-Capability": new_token}), 200)
        finally:
            if process.poll() is None:
                stop(process)
    assert live_hashes() == before, "live DB changed during smoke; investigate before claiming non-interference"
    summary = {"checks": results, "fake_provider_calls": fake_calls, "live_provider_calls": 0,
               "telegram_sends": 0, "live_database_hashes_unchanged": True, "runtime_tokens_saved": False,
               "scratch_server_stopped": True}
    (CAPTURE / "http-smoke.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
