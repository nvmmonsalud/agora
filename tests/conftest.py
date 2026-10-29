"""Shared fake-backed fixtures for Agora.

The canonical Runtime uses a temporary Store and injected fake client. Tests
patch the owning runtime or Store directly; no import reads provider secrets,
opens the live database, or constructs a cloud client.
"""
import json
import os
import pathlib
import sys
import tempfile

import pytest
from contextlib import contextmanager
from fastapi.testclient import TestClient as RawTestClient


@contextmanager
def authorized_client(api):
    """Legacy regression tests use the real local handshake, not a guard bypass."""
    with RawTestClient(api, base_url="http://127.0.0.1:8765") as client:
        response = client.get("/api/local-capability", headers={"X-Agora-Bootstrap": "1"})
        assert response.status_code == 200
        client.headers["X-Agora-Capability"] = response.json()["token"]
        yield client

# --------------------------------------------------------------------------
# This block MUST run before `from tests.conftest import runtime as app` anywhere in the suite.
# --------------------------------------------------------------------------
_TMPDIR = tempfile.mkdtemp(prefix="agora-tests-")
os.environ["AGORA_DB_PATH"] = str(pathlib.Path(_TMPDIR) / "test.db")
os.environ["OLLAMA_API_KEY"] = "test-key-not-real"
os.environ["TELEGRAM_BOT_TOKEN"] = ""
os.environ["TELEGRAM_HOME_CHANNEL"] = ""

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
# --------------------------------------------------------------------------


# --------------------------------------------------------------------------
# Fake Ollama Cloud client (OpenAI-compatible shapes, duck-typed)
# --------------------------------------------------------------------------
class _Usage:
    def __init__(self, total):
        self.total_tokens = total


class _Delta:
    def __init__(self, content=None, reasoning=None):
        self.content = content
        self.reasoning = reasoning


class _Choice:
    def __init__(self, delta):
        self.delta = delta


class _Chunk:
    """One streamed chunk.

    A chunk carrying only ``usage`` (no choices) mimics the final usage-only
    chunk OpenAI emits when ``stream_options={"include_usage": true}`` is set.
    It is emitted here so tests for real token accounting can be written
    without touching the fake again.
    """

    def __init__(self, content=None, reasoning=None, usage=None):
        if content is None and reasoning is None:
            self.choices = []
        else:
            self.choices = [_Choice(_Delta(content, reasoning))]
        self.usage = usage


class _Message:
    def __init__(self, content, reasoning=""):
        self.content = content
        self.reasoning = reasoning


class _RespChoice:
    def __init__(self, content, reasoning=""):
        self.message = _Message(content, reasoning)


class _Resp:
    def __init__(self, content, reasoning="", usage_total=7):
        self.choices = [_RespChoice(content, reasoning)]
        self.usage = _Usage(usage_total)


async def _astream(text="ok done", usage_total=5, reasoning_text=None):
    """Yield content chunks, optional reasoning, then a usage-only chunk.

    usage_total=None omits the usage chunk entirely, simulating a provider that
    rejects or ignores stream_options={"include_usage": true}.
    """
    for word in text.split(" "):
        yield _Chunk(content=word + " ")
    if reasoning_text:
        yield _Chunk(reasoning=reasoning_text)
    if usage_total is not None:
        yield _Chunk(usage=_Usage(usage_total))


class Boom(Exception):
    """Stand-in for an OpenAI 429. Duck-typed via .status_code."""

    status_code = 429


class _Completions:
    """Records every create() call so tests can assert on the prompts sent."""

    def __init__(self, route=("sage", "moderator", "arbiter"),
                 stream_tokens=5, fail_times=0, vote_for=None,
                 stream_text="ok done", reasoning_text=None, fail_models=None,
                 vote_ranking=None, consensus_json=None,
                 judge_reasoning_only=False):
        self.route = list(route)
        self.stream_tokens = stream_tokens
        self.fail_times = fail_times
        self.vote_for = vote_for
        # Peer ranking returned by voters, best first. Members are allowed to
        # include themselves here on purpose: the server must filter that out.
        self.vote_ranking = vote_ranking
        # Strict-JSON body returned by the convergence judge (the Herald).
        self.consensus_json = consensus_json
        # Return it in `reasoning` with EMPTY content, reproducing what
        # gpt-oss:20b-cloud actually does when its token budget is too small.
        self.judge_reasoning_only = judge_reasoning_only
        self.stream_text = stream_text
        self.reasoning_text = reasoning_text
        # {model_tag: Exception} -> that model always fails (lets a test break
        # exactly one member, e.g. the arbiter, and see what happens downstream)
        self.fail_models = dict(fail_models or {})
        self.calls = []
        self._n = 0

    async def create(self, **kwargs):
        self.calls.append(kwargs)

        if kwargs.get("model") in self.fail_models:
            raise self.fail_models[kwargs["model"]]

        if kwargs.get("stream"):
            self._n += 1
            if self._n <= self.fail_times:
                raise Boom()
            return _astream(
                text=self.stream_text,
                usage_total=self.stream_tokens,
                reasoning_text=self.reasoning_text,
            )

        # Non-streaming: the classifier, the convergence judge and the voting
        # path all land here. Detect them from a token unique to each PROMPT.
        blob = json.dumps(kwargs.get("messages"))
        if "agreement_before" in blob:
            payload = self.consensus_json or json.dumps({
                "agreement_before": 40, "agreement_after": 75,
                "fault_line": "test fault line",
            })
            if self.judge_reasoning_only:
                return _Resp("", reasoning=payload)
            return _Resp(payload)
        if "ranking" in blob.lower():
            ranking = self.vote_ranking if self.vote_ranking is not None else list(self.route)
            return _Resp(json.dumps({"ranking": ranking, "reason": "test reason"}))
        if "SINGLE best response" in blob:
            return _Resp(json.dumps({
                "voted_for": self.vote_for or self.route[0],
                "reason": "test reason",
            }))
        return _Resp(json.dumps({"intent": "test intent", "route": self.route}))


class FakeClient:
    def __init__(self, **kwargs):
        self.chat = type("Chat", (), {"completions": _Completions(**kwargs)})()


# Canonical fake-backed application: no import-time provider/DB initialization.
from agora.application import create_app
from agora.config import Settings
from agora.service import Runtime
runtime = Runtime(Settings(db_path=pathlib.Path(_TMPDIR) / 'test.db', api_key='test-key-not-real'), client=FakeClient())
# Kept so tests can exercise the app without app.py's lifespan reading real credentials.
api = create_app(runtime=runtime)

# --------------------------------------------------------------------------
# Fixtures
# --------------------------------------------------------------------------
@pytest.fixture()
def fake_client(monkeypatch):
    """Patch the module-global LLM client. No network happens in any test."""
    from tests.conftest import runtime as app
    fc = FakeClient()
    monkeypatch.setattr(app, "client", fc)
    return fc


@pytest.fixture()
def fast_retry(monkeypatch):
    """Shrink the retry backoff so retry tests run in microseconds, not seconds."""
    from tests.conftest import runtime as app

    monkeypatch.setattr(app, "RETRY_BASE_DELAY", 0.001)
    return app.RETRY_ATTEMPTS


@pytest.fixture()
def tmp_db():
    """The temp database the suite is pinned to (real agora.db is never used)."""
    from tests.conftest import runtime as app
    app.store.db_init()
    return app.store.DB_PATH


@pytest.fixture(autouse=True)
def _clean_db(monkeypatch):
    """Wipe tables and disable notification transport before each test."""
    from tests.conftest import runtime as app
    monkeypatch.setattr(app, "_telegram_send", lambda message: False)
    app.store.db_init()
    conn = app.store.get_conn()
    try:
        for table in ("votes", "responses", "sessions", "usage"):
            conn.execute(f"DELETE FROM {table}")
        conn.commit()
    finally:
        conn.close()
    yield


@pytest.fixture()
def parse_sse():
    """Turn the raw strings from stream_council() into a list of event dicts."""

    def _parse(chunks):
        events = []
        for raw in chunks:
            for line in raw.split("\n"):
                if line.startswith("data: "):
                    events.append(json.loads(line[6:]))
        return events

    return _parse
