"""No test in this module makes an actual Telegram request."""
import importlib
import json
import urllib.parse

import pytest

import notify


@pytest.fixture
def transport(monkeypatch):
    calls = []

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def read(self, maximum):
            assert maximum == 4096
            return json.dumps({"ok": True}).encode()

    def fake_urlopen(url, data, timeout):
        calls.append((url, urllib.parse.parse_qs(data.decode()), timeout))
        return Response()

    monkeypatch.setattr(notify.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:fake-token-not-a-real-credential")
    monkeypatch.setenv("TELEGRAM_HOME_CHANNEL", "chat & 日本語")
    monkeypatch.delenv("AGORA_TELEGRAM_ENABLED", raising=False)
    return calls


def test_default_off_even_with_shared_credentials(transport, capsys):
    importlib.reload(notify)
    assert not notify.send("private question")
    assert not notify.notify_session("private-id", "completed")
    assert transport == []
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("enabled", ["true", "yes", "0", "", " 1"])
def test_opt_in_requires_exact_one(enabled, monkeypatch, transport):
    monkeypatch.setenv("AGORA_TELEGRAM_ENABLED", enabled)
    assert not notify.send("secret")
    assert not transport


def test_opt_in_generic_plaintext_and_encoding(monkeypatch, transport):
    monkeypatch.setenv("AGORA_TELEGRAM_ENABLED", "1")
    assert notify.notify_session("private/id <&>", "partial")
    assert notify.send("private question " * 10000)
    for url, payload, timeout in transport:
        assert payload["chat_id"] == ["chat & 日本語"]
        assert "parse_mode" not in payload
        assert len(payload["text"][0]) < 100
        assert "private" not in payload["text"][0]
        assert "fake-token" not in payload["text"][0]
        assert timeout == 15
    assert "partial" in transport[0][1]["text"][0]


@pytest.mark.parametrize("status", ["running", "private question", "completed\nsecret", None, []])
def test_invalid_status_never_sent(status, monkeypatch, transport):
    monkeypatch.setenv("AGORA_TELEGRAM_ENABLED", "1")
    assert not notify.notify_session("id", status)
    assert not transport


def test_errors_do_not_print_credentials_or_content(monkeypatch, transport, capsys):
    monkeypatch.setenv("AGORA_TELEGRAM_ENABLED", "1")

    def fail(*args, **kwargs):
        raise RuntimeError("fake-token private question database/path")

    monkeypatch.setattr(notify.urllib.request, "urlopen", fail)
    assert not notify.send("private question")
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("token", [
    "fake-token",
    "123:short",
    "123:ATTACKER-CHOSEN-VALUE-000000/setMyDescription?description=copied-secret#",
    "123:fake-token-not-a-real-credential/../other",
    "123:fake-token-not-a-real-credential\n",
    " 123:fake-token-not-a-real-credential",
])
def test_a_value_that_is_not_shaped_like_a_token_is_never_put_in_a_url(token, monkeypatch, transport):
    """The token is concatenated into the request path.

    A value carrying "/", "?" and "#" selected a different Bot API method with its own query
    string, and the fixed "/sendMessage" suffix was discarded as a fragment.
    """
    monkeypatch.setenv("AGORA_TELEGRAM_ENABLED", "1")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", token)
    assert not notify.notify_session("id", "completed")
    assert transport == []


def test_the_request_path_is_exactly_the_send_method(monkeypatch, transport):
    monkeypatch.setenv("AGORA_TELEGRAM_ENABLED", "1")
    assert notify.notify_session("id", "completed")
    assert [url for url, _, _ in transport] == [
        "https://api.telegram.org/bot123:fake-token-not-a-real-credential/sendMessage"]
