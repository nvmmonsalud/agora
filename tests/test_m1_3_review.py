import agora.storage as storage
"""Acceptance regressions for the reviewed candidate's concrete/latent gaps."""
import json
import pytest
from tests.conftest import authorized_client
from tests.test_votes_parity import run_votes


async def test_prompt_explicitly_discloses_equal_excerpt_limit(fake_client, parse_sse):
    from tests.conftest import runtime as app
    await run_votes(app, 'review-excerpts', parse_sse)
    prompts = [c['messages'][-1]['content'] for c in fake_client.chat.completions.calls if 'Now RANK' in json.dumps(c['messages'])]
    assert prompts and all('truncated to 300 characters' in p for p in prompts)


async def test_normalizer_failure_is_422_and_does_not_write(fake_client, parse_sse, monkeypatch):
    from tests.conftest import runtime as app
    await run_votes(app, 'review-validation', parse_sse)
    before = app.store.db_get_votes('review-validation')
    def reject(*args):
        raise ValueError('synthetic normalizer drift')
    monkeypatch.setattr(storage, "normalize_ballot", reject)
    with authorized_client(app.app) as client:
        response = client.post('/api/sessions/review-validation/vote', json={'voted_for_id':'sage'})
    assert response.status_code == 422
    assert app.store.db_get_votes('review-validation') == before


async def test_canonical_absent_voters_replay_without_raw_diagnostics(fake_client, parse_sse):
    from tests.conftest import runtime as app
    fake_client.chat.completions.vote_ranking = ['unknown']
    events = await run_votes(app, 'review-absent', parse_sse)
    live = next(e for e in events if e['type']=='voting_tally')
    with authorized_client(app.app) as client:
        replay = client.get('/api/sessions/review-absent/votes').json()
        markdown = client.get('/api/sessions/review-absent/export.md').text
    assert live['unavailable_voter_ids'] == replay['unavailable_voter_ids'] == ['moderator','sage']
    assert 'No counted peer ballot: moderator, sage' in markdown


async def test_skip_vote_does_not_label_requested_skips_as_missing(fake_client, parse_sse):
    from tests.conftest import runtime as app
    await run_votes(app, 'review-skipped', parse_sse, skip_vote=True)
    assert app.store.db_vote_summary('review-skipped')['unavailable_voter_ids'] == []


async def test_session_ballot_metadata_uses_same_read_owner(fake_client, parse_sse, monkeypatch):
    from tests.conftest import runtime as app
    await run_votes(app, 'review-snapshot', parse_sse)
    original = app.store.db_get_session
    def older_read(sid):
        row = original(sid)
        row['eligible_candidate_ids'] = None
        row['ballot_version'] = 0
        return row
    monkeypatch.setattr(app.store, 'db_get_session', older_read)
    with authorized_client(app.app) as client:
        session = client.get('/api/sessions/review-snapshot').json()
    assert session['eligible_candidate_ids'] == session['vote_summary']['eligible_candidate_ids']
    assert session['ballot_version'] == session['vote_summary']['ballot_version'] == 1
