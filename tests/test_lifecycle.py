"""Factory isolation, resource ownership and import safety regressions."""
import os
from pathlib import Path
import subprocess
import sys

from fastapi.testclient import TestClient

from agora.application import create_app
from agora.config import Settings
from agora.service import Runtime
from tests.conftest import FakeClient


def test_import_entrypoint_has_no_database_credentials_or_provider_effects(tmp_path):
    """Import must work without a key even when any external initializer fails."""
    program = '''
import os, sqlite3
from pathlib import Path
import dotenv
import openai

def forbidden(*args, **kwargs):
    raise AssertionError("external initializer ran on import")
sqlite3.connect = forbidden
dotenv.load_dotenv = forbidden
openai.AsyncOpenAI = forbidden
import app
assert app.app is not None
assert not Path(os.environ["AGORA_DB_PATH"]).exists()
'''
    env = dict(os.environ, AGORA_DB_PATH=str(tmp_path / 'import.db'), HOME=str(tmp_path))
    env.pop('OLLAMA_API_KEY', None)
    result = subprocess.run([sys.executable, '-c', program], env=env,
                            cwd=Path(__file__).resolve().parents[1],
                            capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr
    assert not (tmp_path / 'import.db').exists()


def test_factory_instances_have_independent_store_clients_and_schedulers(tmp_path):
    first = Runtime(Settings(db_path=tmp_path / 'first.db'), client=FakeClient())
    second = Runtime(Settings(db_path=tmp_path / 'second.db'), client=FakeClient())
    first_api, second_api = create_app(runtime=first), create_app(runtime=second)
    assert not first.store.DB_PATH.exists()
    assert not second.store.DB_PATH.exists()
    with TestClient(first_api, base_url='http://127.0.0.1:8765'):
        first.store.db_begin_session('private-to-first', 'first question')
        with TestClient(second_api, base_url='http://127.0.0.1:8765'):
            assert second.store.db_get_session('private-to-first') is None
    assert first.client is not second.client
    assert first.SCHEDULER is not second.SCHEDULER
    assert first.ASYNC_TASKS is not second.ASYNC_TASKS
    assert first.PROVIDER_PERMIT_FACTORY.__self__ is not second.PROVIDER_PERMIT_FACTORY.__self__


def test_lifespan_recovers_interrupted_sessions_and_leaves_injected_client_open(tmp_path):
    class Client(FakeClient):
        closed = False
        async def close(self):
            self.closed = True

    client = Client()
    runtime = Runtime(Settings(db_path=tmp_path / 'recover.db'), client=client)
    runtime.store.db_init()
    runtime.store.db_begin_session('interrupted', 'question')
    with TestClient(create_app(runtime=runtime), base_url='http://127.0.0.1:8765'):
        assert runtime.store.db_get_session('interrupted')['status'] == 'interrupted'
    assert not client.closed


def test_lifespan_creates_and_closes_owned_provider_only_at_startup(tmp_path, monkeypatch):
    import openai
    clients = []

    class Client:
        def __init__(self, **kwargs):
            self.closed = False
            clients.append(self)
        async def close(self):
            self.closed = True

    monkeypatch.setattr(openai, 'AsyncOpenAI', Client)
    runtime = Runtime(Settings(db_path=tmp_path / 'owned.db', api_key='fake-key'))
    api = create_app(runtime=runtime)
    assert not clients and not runtime.store.DB_PATH.exists()
    with TestClient(api, base_url='http://127.0.0.1:8765'):
        assert len(clients) == 1
        assert runtime.owns_client
    assert clients[0].closed
    assert runtime.client is None and not runtime.owns_client


def test_deferred_factory_loads_configuration_at_startup_and_honors_port(tmp_path, monkeypatch):
    settings = Settings(db_path=tmp_path / 'deferred.db', port=18765, api_key='fake-key')
    calls = []
    monkeypatch.setattr(Settings, 'from_env', classmethod(lambda cls: calls.append(1) or settings))
    import openai
    class Client:
        def __init__(self, **kwargs):
            pass
        async def close(self):
            pass
    monkeypatch.setattr(openai, 'AsyncOpenAI', Client)
    api = create_app()
    assert not calls and not settings.db_path.exists()
    with TestClient(api, base_url='http://127.0.0.1:18765') as client:
        assert calls == [1]
        assert client.get('/health').status_code == 200
        assert client.get('/health', headers={'Host': '127.0.0.1:8765'}).status_code == 400
        assert settings.db_path.exists()
