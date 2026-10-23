"""Runtime notifications use persisted outcomes and disclose no question text."""
import pytest

import notify
from tests.conftest import runtime


@pytest.mark.parametrize('fail_member,expected_status', [(False, 'completed'), (True, 'partial')])
async def test_default_notification_receives_persisted_terminal_status(
    fake_client, monkeypatch, fail_member, expected_status,
):
    calls = []
    monkeypatch.setenv("AGORA_TELEGRAM_ENABLED", "1")
    monkeypatch.setattr(runtime, '_telegram_send', None)
    monkeypatch.setattr(notify, 'notify_session', lambda sid, status: calls.append((sid, status)) or True)
    if fail_member:
        from agora.catalog import COUNCIL_BY_ID
        fake_client.chat.completions.fail_models[COUNCIL_BY_ID['sage']['model']] = RuntimeError('private')
    await runtime._run_async_council('status-notification', 'private question marker',
                                     skip_round2=True, skip_vote=True)
    assert calls == [('status-notification', expected_status)]
    assert runtime.store.db_get_session('status-notification')['status'] == expected_status
