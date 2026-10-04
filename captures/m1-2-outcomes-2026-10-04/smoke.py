"""Real HTTP lifecycle smoke. Isolated SQLite; fake models and notifications.

Run from repo root with .venv/bin/python captures/m1-2-outcomes-2026-10-04/smoke.py.
Also import OfflineServer from a browser probe: it owns start/stop and isolation.
Never logs or saves a launch capability. No production DB is opened.
"""
import hashlib
import json
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time

import httpx

ROOT = Path(__file__).resolve().parents[2]
SCRATCH = Path.home() / ".hermes/cache/scratch"
CAPTURE = Path(__file__).parent
CHILD = r'''
import os, json, asyncio
from tests.conftest import FakeClient, _Chunk, _astream
os.environ['AGORA_DB_PATH'] = os.environ['SMOKE_DB_PATH']
import app
fake = FakeClient()
original = fake.chat.completions.create
async def hold():
    yield _Chunk(content='durable visible prefix')
    await asyncio.Event().wait()
async def mid_fault():
    yield _Chunk(content='durable visible prefix')
    raise RuntimeError('private synthetic fault')
async def create(**kwargs):
    text = json.dumps(kwargs.get('messages'))
    if 'SCENARIO:classifier-fail' in text and not kwargs.get('stream') and kwargs['model'] == app.COUNCIL_BY_ID['herald']['model']:
        fake.chat.completions.calls.append(kwargs)
        raise RuntimeError('private synthetic classifier fault')
    if kwargs.get('stream'):
        if 'SCENARIO:hostile' in text:
            fake.chat.completions.calls.append(kwargs)
            return _astream(text="**safe bold** <img src='x' onerror='window.__xss=1'> <script>window.__xss=1</script> [bad](javascript:alert(1))")
        if 'SCENARIO:all-fail' in text or ('SCENARIO:one-fail' in text and kwargs['model'] == app.COUNCIL_BY_ID['sage']['model']):
            fake.chat.completions.calls.append(kwargs)
            raise RuntimeError('private synthetic fault')
        if 'SCENARIO:mid-fail' in text:
            fake.chat.completions.calls.append(kwargs)
            return mid_fault()
        if 'SCENARIO:hold' in text:
            fake.chat.completions.calls.append(kwargs)
            return hold()
    return await original(**kwargs)
fake.chat.completions.create = create
app.client = fake
notifications = []
def fake_send(message):
    sid = message.split('`')[1]
    state = app.db_get_session(sid)['status']
    assert state in app.TERMINAL_STATUSES
    notifications.append(state)
    return True
app._telegram_send = fake_send
@app.app.get('/api/_m1_2_counters')
async def counters():
    return {'fake_calls':len(fake.chat.completions.calls), 'notifications':list(notifications)}
@app.app.post('/api/_m1_2_cancel/{sid}')
async def cancel(sid: str):
    task = app.ASYNC_TASKS[sid]['task']
    task.cancel()
    try: await task
    except asyncio.CancelledError: pass
    return {'status':app.db_get_session(sid)['status']}
import uvicorn
uvicorn.run(app.app, host='127.0.0.1', port=app.LOCAL_PORT, log_level='warning')
'''


def live_hashes():
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
            for name in ("agora.db", "agora.db-wal", "agora.db-shm") if (ROOT / name).is_file()}


class OfflineServer:
    def __init__(self):
        self.temp = tempfile.TemporaryDirectory(prefix="agora-m1-2-", dir=SCRATCH)
        self.db = Path(self.temp.name) / "smoke.db"
        self.before = live_hashes()
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            self.port = sock.getsockname()[1]
        self.base = f"http://127.0.0.1:{self.port}"
        self.env = {**os.environ, "AGORA_PORT": str(self.port), "SMOKE_DB_PATH": str(self.db),
                    "OLLAMA_API_KEY": "test-key-not-real", "OLLAMA_BASE_URL": "http://127.0.0.1:1/v1",
                    "TELEGRAM_BOT_TOKEN": "", "TELEGRAM_HOME_CHANNEL": ""}
        self.process = None

    def start(self):
        self.process = subprocess.Popen([str(ROOT / '.venv/bin/python'), "-c", CHILD], cwd=ROOT, env=self.env,
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                raise RuntimeError("offline server exited: " + " ".join(self.process.communicate()))
            try:
                if httpx.get(self.base + "/health", timeout=.5, trust_env=False).status_code == 200:
                    return self
            except httpx.TransportError:
                pass
            time.sleep(.025)
        self.stop()
        raise RuntimeError("offline server health timeout")

    def stop(self, hard=False):
        if self.process is not None:
            if self.process.poll() is None:
                self.process.kill() if hard else self.process.terminate()
            stdout, stderr = self.process.communicate(timeout=10)
            assert self.process.returncode in ((-9,) if hard else (0, -15)), (stdout, stderr)
            self.process = None

    def close(self):
        self.stop()
        self.temp.cleanup()
        assert live_hashes() == self.before, "live DB modified by offline probe"


def bootstrap(client):
    response = client.get("/api/local-capability", headers={"X-Agora-Bootstrap": "1"})
    assert response.status_code == 200
    client.headers["X-Agora-Capability"] = response.json()["token"]


def await_status(client, sid, expected):
    deadline = time.monotonic() + 5
    payload = {}
    while time.monotonic() < deadline:
        response = client.get(f"/api/council/async/{sid}")
        assert response.status_code == 200
        payload = response.json()
        if payload["status"] in expected:
            return payload
        time.sleep(.025)
    raise AssertionError(f"status timeout: {payload}")


def main():
    results = []
    def record(name, **facts):
        results.append({"check": name, **facts})
    server = OfflineServer()
    # Legacy finalized and unfinished rows receive no invented certification.
    conn = sqlite3.connect(server.db)
    conn.execute("CREATE TABLE sessions (id TEXT PRIMARY KEY,question TEXT NOT NULL,intent TEXT,route TEXT,created_at REAL NOT NULL,elapsed_total REAL,total_tokens INTEGER,agreement_before REAL,agreement_after REAL,fault_line TEXT)")
    conn.execute("INSERT INTO sessions (id,question,created_at,elapsed_total,total_tokens) VALUES ('legacy-done','q',1,2,3),('legacy-open','q',1,NULL,NULL)")
    conn.commit()
    conn.close()
    try:
        server.start()
        with httpx.Client(base_url=server.base, timeout=10, trust_env=False) as client:
            bootstrap(client)
            for sid in ("legacy-done", "legacy-open"):
                state = await_status(client, sid, {"legacy_unverified"})
                export = client.get(f"/api/sessions/{sid}/export.md")
                assert export.status_code == 200 and "legacy_unverified" in export.text
                if sid.endswith("open"):
                    assert "Tokens: unavailable" in export.text and "Time: unavailable" in export.text
                record("legacy replay and null-safe export", state=state["status"], id=sid)
            for scenario, expected, template in (("success", "completed", None), ("success", "completed", "research"),
                                                 ("one-fail", "partial", None), ("all-fail", "failed", None),
                                                 ("mid-fail", "partial", None),
                                                 ("classifier-fail", "partial", None)):
                body = {"question": f"SCENARIO:{scenario}", "skip_round2": True, "skip_vote": True}
                if template:
                    body["template_id"] = template
                response = client.post("/api/council/async", json=body)
                assert response.status_code == 200
                queued = response.json()
                state = await_status(client, queued["session_id"], {expected})
                stored = client.get(f"/api/sessions/{queued['session_id']}").json()
                assert stored["status"] == state["status"] == expected
                assert stored["template_id"] == template
                assert stored["finished_at"] is not None
                assert all(row["status"] != "running" for row in stored["responses"])
                if scenario == "classifier-fail":
                    assert stored["error_code"] == "classifier_unavailable"
                    assert all(row["status"] == "completed" for row in stored["responses"])
                export = client.get(queued["export_url"])
                assert export.status_code == 200 and f"State:** {expected}" in export.text
                if scenario == "mid-fail":
                    assert all(row["text"] == "durable visible prefix" and row["status"] == "partial"
                               for row in stored["responses"])
                    assert "durable visible prefix" in export.text
                record("background " + scenario, state=expected, template=template)
            for template, expected in ((None, "failed"), ("research", "partial")):
                body = {"question":"SCENARIO:success", "skip_round2":True,
                        "skip_vote":True, "max_session_tokens":1}
                if template:
                    body["template_id"] = template
                queued = client.post("/api/council/async", json=body).json()
                await_status(client, queued["session_id"], {expected})
                stored = client.get(f"/api/sessions/{queued['session_id']}").json()
                assert any(row["status"] == "skipped" for row in stored["responses"])
                assert all(row["status"] != "running" for row in stored["responses"])
                assert bool(any(row["text"].strip() for row in stored["responses"])) == (expected == "partial")
                record("full budget skip background outcome", state=expected, template=template)
            # Terminal SSE agrees with a row persisted before the event.
            response = client.post("/api/council", json={"question":"SCENARIO:one-fail", "skip_round2":True, "skip_vote":True})
            events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
            terminal = [event for event in events if event["type"] == "session_end"]
            assert len(terminal) == 1 and terminal[0]["status"] == "partial"
            assert "private synthetic fault" not in response.text
            assert client.get(f"/api/sessions/{terminal[0]['session_id']}").json()["status"] == "partial"
            record("foreground terminal is durable and errors are safe", state="partial")
            # A real HTTP disconnect closes the provider and saves its visible prefix.
            sid = None
            with client.stream("POST", "/api/council", json={"question":"SCENARIO:hold", "skip_round2":True, "skip_vote":True}) as stream:
                for line in stream.iter_lines():
                    if line.startswith("data: "):
                        event = json.loads(line[6:])
                        if event["type"] == "session":
                            sid = event["session_id"]
                        if event["type"] == "delta":
                            break
            await_status(client, sid, {"cancelled"})
            stored = client.get(f"/api/sessions/{sid}").json()
            assert stored["responses"][0]["text"] == "durable visible prefix"
            record("foreground HTTP disconnect", state="cancelled", partial_text_preserved=True)
            # Background cancellation is explicit, never confused with EOF.
            queued = client.post("/api/council/async", json={"question":"SCENARIO:hold", "skip_round2":True, "skip_vote":True}).json()
            await_status(client, queued["session_id"], {"running"})
            cancelled = client.post(f"/api/_m1_2_cancel/{queued['session_id']}", json={})
            assert cancelled.status_code == 200, (cancelled.status_code, cancelled.text)
            assert cancelled.json()["status"] == "cancelled"
            record("background task cancellation", state="cancelled")
            # Kill (not graceful shutdown) with work in progress; same SQLite/WAL on restart.
            queued = client.post("/api/council/async", json={"question":"SCENARIO:hold", "skip_round2":True, "skip_vote":True}).json()
            await_status(client, queued["session_id"], {"running"})
            stored = client.get(f"/api/sessions/{queued['session_id']}").json()
            assert stored["responses"][0]["text"] == "durable visible prefix"
            counters = client.get("/api/_m1_2_counters").json()
            assert counters["fake_calls"] > 0
            assert "partial" in counters["notifications"] and "failed" in counters["notifications"]
            record("notifications use persisted terminal outcome", observed_states=sorted(set(counters["notifications"])))
            server.stop(hard=True)
            server.start()
            bootstrap(client)
            state = await_status(client, queued["session_id"], {"interrupted"})
            stored = client.get(f"/api/sessions/{queued['session_id']}").json()
            assert stored["responses"][0]["text"] == "durable visible prefix"
            assert state["elapsed"] is None
            export = client.get(queued["export_url"])
            assert export.status_code == 200 and "interrupted" in export.text and "Time: unavailable" in export.text
            record("hard process restart", state="interrupted", partial_text_preserved=True)
    finally:
        server.close()
    summary = {"checks":results, "live_provider_calls":0, "telegram_sends":0,
               "live_database_hashes_unchanged":True, "runtime_tokens_saved":False,
               "scratch_server_stopped":True, "fake_provider_calls_before_restart":counters["fake_calls"]}
    (CAPTURE / "http-smoke.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
