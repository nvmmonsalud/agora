"""One authorized, replaceable human vote; it never changes peer consensus."""
from tests.conftest import authorized_client
from tests.test_votes_parity import run_votes, FIELDS


async def test_human_vote_replaces_instead_of_inflating_peer_tally(fake_client, parse_sse):
    from tests.conftest import runtime as app
    await run_votes(app, 'm13-human', parse_sse)
    with authorized_client(app.app) as client:
        before = client.get('/api/sessions/m13-human/votes').json()
        for member in ['sage', 'sage', 'arbiter']:
            response = client.post('/api/sessions/m13-human/vote', json={'voted_for_id': member, 'reason': 'updated'})
            assert response.status_code == 200 and response.json()['ok']
        after = client.get('/api/sessions/m13-human/votes').json()
    assert len([v for v in app.store.db_get_votes('m13-human') if v['voter_id'] == 'human']) == 1
    assert {k: before[k] for k in FIELDS} == {k: after[k] for k in FIELDS}
    assert after['human_vote']['voted_for_id'] == 'arbiter'


async def test_human_cannot_endorse_non_speaker_or_missing_session(fake_client, parse_sse):
    from tests.conftest import runtime as app
    await run_votes(app, 'm13-human-eligible', parse_sse)
    with authorized_client(app.app) as client:
        assert client.post('/api/sessions/m13-human-eligible/vote', json={'voted_for_id': 'herald'}).status_code == 422
        assert client.post('/api/sessions/missing/vote', json={'voted_for_id': 'sage'}).status_code == 404
        assert client.get('/api/sessions/missing/votes').status_code == 404


def test_legacy_duplicates_are_preserved_but_not_recertified(fake_client):
    from tests.conftest import runtime as app
    app.store.db_begin_session('m13-historical', 'q')
    for member in ['sage', 'sage', 'arbiter']:
        app.store.db_save_vote('m13-historical', 'human', member, 'historical')
    with authorized_client(app.app) as client:
        before = app.store.db_get_votes('m13-historical')
        response = client.post('/api/sessions/m13-historical/vote', json={'voted_for_id': 'sage'})
        replay = client.get('/api/sessions/m13-historical/votes').json()
    assert response.status_code == 409
    assert app.store.db_get_votes('m13-historical') == before
    assert replay['ballot_status'] == 'unverified' and replay['human_vote'] is None
    assert replay['consensus'] == 'none'


async def test_concurrent_human_replacements_leave_exactly_one_ballot(fake_client, parse_sse):
    from tests.conftest import runtime as app
    from concurrent.futures import ThreadPoolExecutor
    await run_votes(app, 'm13-concurrent-human', parse_sse)
    with authorized_client(app.app) as client:
        def vote(member):
            return client.post('/api/sessions/m13-concurrent-human/vote', json={'voted_for_id': member}).status_code
        with ThreadPoolExecutor(max_workers=6) as pool:
            assert list(pool.map(vote, ['sage', 'arbiter', 'moderator'] * 4)) == [200] * 12
        final = client.get('/api/sessions/m13-concurrent-human/votes').json()
    assert len([v for v in final['votes'] if v['voter_id'] == 'human']) == 1
    assert len([v for v in app.store.db_get_votes('m13-concurrent-human') if v['voter_id'] == 'human']) == 1
    assert final['n_voters'] == 2 and 'human' not in final['matrix']


def test_old_schema_duplicate_migration_is_additive_and_idempotent(fake_client, monkeypatch, tmp_path):
    from tests.conftest import runtime as app
    import sqlite3
    database = tmp_path / 'historical-votes.db'
    with sqlite3.connect(database) as conn:
        conn.execute('CREATE TABLE sessions(id TEXT PRIMARY KEY,question TEXT NOT NULL,created_at REAL NOT NULL)')
        conn.execute("INSERT INTO sessions VALUES('old','q',1)")
        conn.execute('CREATE TABLE votes(id INTEGER PRIMARY KEY AUTOINCREMENT,session_id TEXT NOT NULL,voter_id TEXT NOT NULL,voted_for_id TEXT NOT NULL,reason TEXT,created_at REAL NOT NULL,ranking TEXT)')
        conn.executemany("INSERT INTO votes(session_id,voter_id,voted_for_id,reason,created_at) VALUES('old','human',?,'historical',1)", [('sage',),('sage',),('arbiter',)])
    monkeypatch.setattr(app.store, 'DB_PATH', database)
    app.store.db_init()
    before = app.store.db_get_votes('old')
    app.store.db_init()
    assert app.store.db_get_votes('old') == before
    assert len(before) == 3 and all(row['ballot_version'] == 0 for row in before)
    assert app.store.db_vote_summary('old')['human_vote'] is None
