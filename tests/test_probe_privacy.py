import importlib
import sys
from types import SimpleNamespace

import pytest

import verify_models


def test_import_has_no_configuration_or_network_effects(monkeypatch, capsys):
    import dotenv

    def fail(*args, **kwargs):
        pytest.fail("import must not load shared credentials")

    monkeypatch.setattr(dotenv, "load_dotenv", fail)
    monkeypatch.delenv("OLLAMA_API_KEY", raising=False)
    importlib.reload(verify_models)
    assert capsys.readouterr() == ("", "")


async def test_missing_key_clean_exit(monkeypatch, capsys):
    monkeypatch.delenv("OLLAMA_API_KEY", raising=False)
    assert await verify_models.main() == 1
    output = capsys.readouterr().out
    assert "Provider key unavailable" in output
    assert ".hermes" not in output


async def test_probe_suppresses_raw_provider_failures(monkeypatch, capsys):
    private = "private-key-fragment private.endpoint private/database.db"
    monkeypatch.setenv("OLLAMA_API_KEY", private)
    monkeypatch.setenv("OLLAMA_BASE_URL", "https://private.endpoint/v1")

    class Client:
        def __init__(self, **kwargs):
            assert kwargs["max_retries"] == 0
            raise RuntimeError(private)

    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(AsyncOpenAI=Client))
    result = await verify_models.probe("fake-model", "fake-persona")
    assert result["ok"] is False
    assert set(result) == {"ok", "elapsed"}
    assert capsys.readouterr() == ("", "")


async def test_probe_discards_response_content_and_closes_stream(monkeypatch):
    monkeypatch.setenv("OLLAMA_API_KEY", "fake-key")
    closed = []

    class Stream:
        def __aiter__(self):
            return self

        async def __anext__(self):
            if closed:
                raise StopAsyncIteration
            closed.append("read")
            return SimpleNamespace(content="private provider response")

        async def close(self):
            closed.append("stream")

    class Client:
        def __init__(self, **kwargs):
            self.chat = SimpleNamespace(completions=self)

        async def create(self, **kwargs):
            return Stream()

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            closed.append("client")

    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(AsyncOpenAI=Client))
    result = await verify_models.probe("fake-model", "fake-persona")
    assert result["ok"] is True
    assert set(result) == {"ok", "elapsed"}
    assert closed == ["read", "stream", "client"]
