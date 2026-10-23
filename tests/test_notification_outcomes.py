"""Durable notification results never change the council's terminal outcome."""
import sqlite3

import pytest

import notify
from agora.config import Settings
from agora.service import Runtime
from agora.storage import Store
from tests.conftest import FakeClient


def test_notification_migration_is_additive_and_retains_unverified_history(tmp_path):
    path = tmp_path / 'legacy.db'
    conn = sqlite3.connect(path)
    conn.execute('''CREATE TABLE sessions (
        id TEXT PRIMARY KEY, question TEXT NOT NULL, intent TEXT, route TEXT,
        created_at REAL, elapsed_total REAL, total_tokens INTEGER,
        agreement_before REAL, agreement_after REAL, fault_line TEXT
    )''')
    conn.execute("INSERT INTO sessions(id, question) VALUES ('legacy', 'historical question')")
    conn.commit()
    conn.close()
    store = Store(path)
    store.db_init()
    assert store.db_get_session('legacy')['notification_status'] == 'unverified'
    store.db_begin_session('new', 'new question')
    assert store.db_get_session('new')['notification_status'] == 'not_requested'
    store.db_record_notification('new', 'sent')
    store.db_init()
    assert store.db_get_session('legacy')['notification_status'] == 'unverified'
    assert store.db_get_session('new')['notification_status'] == 'sent'
    assert store.db_list_sessions()[0]['notification_status'] == 'sent'
    with pytest.raises(ValueError, match='invalid notification outcome'):
        store.db_record_notification('new', 'private arbitrary status')


@pytest.mark.parametrize('case,expected', [
    ('default_disabled', 'disabled'),
    ('default_missing_credentials', 'unavailable'),
    ('default_rejected', 'unavailable'),
    ('default_sent', 'sent'),
    ('injected_rejected', 'unavailable'),
    ('injected_exception', 'unavailable'),
    ('injected_sent', 'sent'),
])
async def test_delivery_outcomes_are_separate_safe_and_persisted(
    case, expected, tmp_path, monkeypatch, caplog,
):
    monkeypatch.setenv('AGORA_TELEGRAM_ENABLED', '0' if case == 'default_disabled' else '1')
    monkeypatch.delenv('TELEGRAM_BOT_TOKEN', raising=False)
    monkeypatch.delenv('TELEGRAM_HOME_CHANNEL', raising=False)
    calls = []

    def sender(*args):
        calls.append(args)
        if case == 'injected_exception':
            raise RuntimeError('private-key-marker private-question-marker')
        return case.endswith('_sent')

    if case in {'default_rejected', 'default_sent'}:
        monkeypatch.setattr(notify, 'notify_session', sender)
    elif case == 'default_disabled':
        def forbidden(*args):
            pytest.fail('Default-off notifications must not reach transport')
        monkeypatch.setattr(notify, 'notify_session', forbidden)
    injected = sender if case.startswith('injected_') else None
    runtime = Runtime(Settings(db_path=tmp_path / 'outcome.db'),
                      client=FakeClient(), notification_sender=injected)
    runtime.store.db_init()
    await runtime._run_async_council('outcome', 'private-question-marker',
                                     skip_round2=True, skip_vote=True)
    session = runtime.store.db_get_session('outcome')
    assert session['notification_status'] == expected
    assert session['status'] == 'completed'
    assert session['total_tokens'] > 0
    assert session['usage']['calls'] > 0
    assert 'private-key-marker' not in caplog.text
    assert 'private-question-marker' not in caplog.text
    assert ('notification_unavailable' in caplog.text) == (expected == 'unavailable')
    if case.startswith('injected_'):
        assert 'private-question-marker' not in calls[0][0]
    # A fresh Store verifies that the outcome survived beyond runtime memory.
    assert Store(tmp_path / 'outcome.db').db_get_session('outcome')['notification_status'] == expected


async def test_poll_exposes_notification_outcome_without_changing_run_status(fake_client, monkeypatch):
    from tests.conftest import runtime, authorized_client
    monkeypatch.setattr(runtime, "_telegram_send", lambda message: False)
    await runtime._run_async_council("poll-notification", "private question", skip_round2=True, skip_vote=True)
    with authorized_client(runtime.app) as client:
        response = client.get("/api/council/async/poll-notification")
    assert response.status_code == 200
    assert response.json()["status"] == "completed"
    assert response.json()["notification_status"] == "unavailable"
