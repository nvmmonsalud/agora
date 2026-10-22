from agora.catalog import COUNCIL_BY_ID
from agora.catalog import COUNCIL
"""M1.3 approved seams: stream ballots, replay API, export and local human vote."""
import json

import pytest
from tests.conftest import _Resp, _Chunk, _astream, authorized_client

FIELDS = ('plurality', 'borda', 'matrix', 'leader', 'consensus', 'n_voters')


async def run_votes(app, sid, parse_sse, **kwargs):
    return parse_sse([chunk async for chunk in app.stream_council(
        'offline ballot regression', force_all=False, session_id=sid, skip_round2=True, **kwargs)])


async def test_sparse_ballots_use_identical_live_and_replay_candidate_scale(fake_client, parse_sse):
    from tests.conftest import runtime as app
    fake_client.chat.completions.route = ['scholar', 'sage', 'moderator', 'arbiter']
    original = fake_client.chat.completions.create

    async def sparse(**kwargs):
        if not kwargs.get('stream') and 'Now RANK' in json.dumps(kwargs['messages']):
            ranking = ['arbiter'] if kwargs['model'] == COUNCIL_BY_ID['scholar']['model'] else []
            return _Resp(json.dumps({'ranking': ranking, 'reason': 'one sparse nomination'}))
        return await original(**kwargs)

    fake_client.chat.completions.create = sparse
    events = await run_votes(app, 'm13-sparse', parse_sse)
    live = next(e for e in events if e['type'] == 'voting_tally')
    with authorized_client(app.app) as client:
        replay = client.get('/api/sessions/m13-sparse/votes').json()
    assert live['borda'] == {'arbiter': 4}
    assert {k: replay[k] for k in FIELDS} == {k: live[k] for k in FIELDS}


async def test_duplicate_rankings_cannot_inflate_points(fake_client, parse_sse):
    from tests.conftest import runtime as app
    fake_client.chat.completions.vote_ranking = ['arbiter', 'arbiter', 'sage', 'moderator', 'ghost']
    events = await run_votes(app, 'm13-duplicates', parse_sse)
    live = next(e for e in events if e['type'] == 'voting_tally')
    assert live['borda']['arbiter'] == 6
    for vote in app.store.db_get_votes('m13-duplicates'):
        ranked = json.loads(vote['ranking'])
        assert len(ranked) == len(set(ranked))
        assert vote['voter_id'] not in ranked and 'ghost' not in ranked


@pytest.mark.parametrize('failure', ['failed', 'no_answer', 'partial'])
async def test_only_completed_visible_round1_answerers_are_eligible(fake_client, parse_sse, failure):
    from tests.conftest import runtime as app
    original = fake_client.chat.completions.create

    async def prefix_then_fail():
        yield _Chunk(content='unfinished prefix')
        raise RuntimeError('synthetic partial')

    async def broken(**kwargs):
        if kwargs.get('stream') and kwargs['model'] == COUNCIL_BY_ID['sage']['model']:
            if failure == 'failed':
                raise RuntimeError('synthetic failure')
            return _astream(text='') if failure == 'no_answer' else prefix_then_fail()
        return await original(**kwargs)

    fake_client.chat.completions.create = broken
    sid = 'm13-eligible-' + failure
    events = await run_votes(app, sid, parse_sse)
    assert app.store.db_get_session(sid)['eligible_candidate_ids'] == ['arbiter', 'moderator']
    assert 'sage' not in [e['voter'] for e in events if e['type'] == 'vote_start']
    assert 'sage' not in json.dumps(next(e for e in events if e['type'] == 'voting_tally'))


async def test_every_eligible_answer_including_arbiter_reaches_every_voter(fake_client, parse_sse):
    from tests.conftest import runtime as app
    original = fake_client.chat.completions.create
    by_model = {m['model']: m['id'] for m in COUNCIL}
    async def answers(**kwargs):
        if kwargs.get('stream'):
            return _astream(text='answer_' + by_model[kwargs['model']] + ' ' + 'x' * 400)
        return await original(**kwargs)
    fake_client.chat.completions.create = answers
    await run_votes(app, 'm13-context', parse_sse)
    prompts = [call['messages'][-1]['content'] for call in fake_client.chat.completions.calls
               if 'Now RANK' in json.dumps(call['messages'])]
    assert len(prompts) == 2
    for prompt in prompts:
        for cid in ['arbiter', 'moderator', 'sage']:
            assert f'({cid}): answer_{cid} ' in prompt
        assert 'x' * 301 not in prompt


@pytest.mark.parametrize('payload', [
    ['arbiter'], {'ranking': 'arbiter'}, {'ranking': {'arbiter': 1}},
    {'ranking': ['arbiter', 1]}, {'ranking': ['arbiter'], 'reason': []},
    {'ranking': ['arbiter'], 'reason': 'r' * 2001},
    {'ranking': ['arbiter'] * 33}, {'ranking': ['x' * 65, 'arbiter']},
])
async def test_malformed_ballot_shapes_are_invalid_not_votes(fake_client, parse_sse, payload):
    from tests.conftest import runtime as app
    original = fake_client.chat.completions.create
    async def malformed(**kwargs):
        if not kwargs.get('stream') and 'Now RANK' in json.dumps(kwargs['messages']):
            return _Resp(json.dumps(payload))
        return await original(**kwargs)
    fake_client.chat.completions.create = malformed
    events = await run_votes(app, 'm13-malformed-' + str(len(json.dumps(payload))), parse_sse)
    assert len([e for e in events if e['type'] == 'vote_invalid']) == 2
    assert not [e for e in events if e['type'] == 'vote_done']


async def test_empty_eligibility_has_no_voters_or_winner(fake_client, parse_sse):
    from tests.conftest import runtime as app
    fake_client.chat.completions.fail_models = {m['model']: RuntimeError('synthetic') for m in COUNCIL if m['id'] != 'herald'}
    events = await run_votes(app, 'm13-empty', parse_sse)
    live = next(e for e in events if e['type'] == 'voting_tally')
    assert not [e for e in events if e['type'] == 'vote_start']
    assert live['leader'] is None and live['consensus'] == 'none' and live['n_voters'] == 0
    assert live['eligible_candidate_ids'] == []


async def test_stream_replay_session_json_and_export_share_the_same_tally(fake_client, parse_sse):
    from tests.conftest import runtime as app
    import re
    fake_client.chat.completions.vote_ranking = ['arbiter', 'arbiter', 'sage', 'moderator']
    events = await run_votes(app, 'm13-all-projections', parse_sse)
    live = next(e for e in events if e['type'] == 'voting_tally')
    with authorized_client(app.app) as client:
        client.post('/api/sessions/m13-all-projections/vote', json={'voted_for_id': 'sage'})
        replay = client.get('/api/sessions/m13-all-projections/votes').json()
        stored = client.get('/api/sessions/m13-all-projections').json()
        markdown = client.get('/api/sessions/m13-all-projections/export.md').text
    exported = json.loads(re.search(r'### Canonical ballot data\n\n```json\n(.*?)\n```', markdown, re.S).group(1))
    for projection in [replay, stored['vote_summary'], exported]:
        assert {k: projection[k] for k in FIELDS} == {k: live[k] for k in FIELDS}
        assert projection['eligible_candidate_ids'] == live['eligible_candidate_ids']
    assert stored['vote_tally'] == replay['plurality']
    assert exported['human_vote']['voted_for_id'] == 'sage'


async def test_skip_vote_has_no_peer_calls_and_explicit_empty_measurement(fake_client, parse_sse):
    from tests.conftest import runtime as app
    events = await run_votes(app, 'm13-skip-vote', parse_sse, skip_vote=True)
    assert not [e for e in events if e['type'] in ('vote_start', 'voting_tally')]
    with authorized_client(app.app) as client:
        replay = client.get('/api/sessions/m13-skip-vote/votes').json()
    assert replay['eligible_candidate_ids'] == ['arbiter', 'moderator', 'sage']
    assert replay['n_voters'] == 0 and replay['consensus'] == 'none'
