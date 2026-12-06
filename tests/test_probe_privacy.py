import importlib
import sys
from types import SimpleNamespace

import pytest

import verify_models


def _forbid_dotenv(monkeypatch):
    """Trip on either dotenv entry point; from_env reads with dotenv_values."""
    import dotenv

    def fail(*args, **kwargs):
        raise AssertionError("dotenv must not be loaded")

    monkeypatch.delenv("PYTHON_DOTENV_DISABLED", raising=False)
    monkeypatch.setattr(dotenv, "load_dotenv", fail)
    monkeypatch.setattr(dotenv, "dotenv_values", fail)


def test_the_dotenv_guard_is_live(monkeypatch):
    """The sentinels above can only protect the probe if a real read trips them."""
    from agora.config import Settings

    _forbid_dotenv(monkeypatch)
    with pytest.raises(AssertionError):
        Settings.from_env()


def test_import_has_no_configuration_or_network_effects(monkeypatch, capsys):
    _forbid_dotenv(monkeypatch)
    monkeypatch.delenv("NOUS_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    importlib.reload(verify_models)
    assert capsys.readouterr() == ("", "")


async def test_missing_key_clean_exit(monkeypatch, capsys):
    monkeypatch.delenv("NOUS_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    assert await verify_models.main() == 1
    output = capsys.readouterr().out
    assert "Provider key unavailable" in output
    assert ".hermes" not in output


async def test_main_never_loads_the_operator_dotenv(monkeypatch, capsys):
    """The probe consumes live quota, so its credential source must be explicit.

    Settings.from_env() would silently load the dotenv files, which is both a privacy
    boundary and a way for the probe to run against keys the caller never chose.
    """
    _forbid_dotenv(monkeypatch)
    monkeypatch.delenv("NOUS_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    assert await verify_models.main() == 1
    capsys.readouterr()


async def test_probe_suppresses_raw_provider_failures(monkeypatch, capsys):
    private = "private-key-fragment private.endpoint private/database.db"

    class Completions:
        async def create(self, **kwargs):
            raise RuntimeError(private)

    client = SimpleNamespace(chat=SimpleNamespace(completions=Completions()))
    result = await verify_models.probe(client, "fake-model")
    assert result["ok"] is False
    assert set(result) == {"ok", "elapsed"}
    assert capsys.readouterr() == ("", "")


async def test_probe_discards_response_content_and_closes_stream(monkeypatch):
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

    class Completions:
        async def create(self, **kwargs):
            return Stream()

    client = SimpleNamespace(chat=SimpleNamespace(completions=Completions()))
    result = await verify_models.probe(client, "fake-model")
    assert result["ok"] is True
    assert set(result) == {"ok", "elapsed"}
    assert closed == ["read", "stream"]


async def test_main_closes_every_provider_client_it_builds(monkeypatch, capsys):
    """Ownership: the probe opens one client per provider and must close them all."""
    built = []

    class Stream:
        def __aiter__(self):
            return self

        async def __anext__(self):
            raise StopAsyncIteration

        async def close(self):
            pass

    class Completions:
        async def create(self, **kwargs):
            return Stream()

    class Client:
        def __init__(self, **kwargs):
            assert kwargs["max_retries"] == 0
            self.closed = False
            self.chat = SimpleNamespace(completions=Completions())
            built.append(self)

        async def close(self):
            self.closed = True

    async def no_sleep(_seconds):
        return None

    monkeypatch.setenv("NOUS_API_KEY", "fake-nous")
    monkeypatch.setenv("OPENROUTER_API_KEY", "fake-openrouter")
    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(AsyncOpenAI=Client))
    monkeypatch.setattr(verify_models.asyncio, "sleep", no_sleep)

    assert await verify_models.main() == 0
    assert len(built) == 2, "one client per roster provider"
    assert all(client.closed for client in built)
    output = capsys.readouterr().out
    assert "6/6 models reachable" in output
