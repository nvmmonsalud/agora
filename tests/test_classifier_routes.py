from agora.catalog import COUNCIL_BY_ID
"""Untrusted classifier routes must not schedule a speaking member twice."""
import json

import pytest

from tests.conftest import _Resp


@pytest.mark.parametrize('route, expected', [
    (['moderator', 'sage', 'moderator', 'arbiter', 'sage', 'arbiter'],
     ['moderator', 'sage', 'arbiter']),
    (['unknown', {}, ['sage'], 7, None, 'sage', 'herald'], ['sage', 'arbiter']),
    (['arbiter', 'arbiter'], ['sage', 'arbiter']),
    ([], ['sage', 'arbiter']),
])
async def test_classifier_filters_and_deduplicates_route(fake_client, route, expected):
    from tests.conftest import runtime as app

    fake_client.chat.completions.route = route
    result = await app.classify('q')
    assert result['route'] == expected
    assert result['tokens'] == 7


@pytest.mark.parametrize('route', ['sage', {'sage': True}, 42])
async def test_classifier_rejects_non_array_routes(fake_client, monkeypatch, route):
    from tests.conftest import runtime as app

    async def create(**kwargs):
        return _Resp(json.dumps({'route': route}))

    monkeypatch.setattr(fake_client.chat.completions, 'create', create)
    result = await app.classify('q')
    assert result['route'] == ['sage', 'arbiter']
    assert result['error_code'] == 'classifier_unavailable'


@pytest.mark.parametrize('first_succeeds', [True, False])
async def test_duplicate_route_has_one_answer_and_consistent_ballots(
        fake_client, monkeypatch, parse_sse, first_succeeds):
    from tests.conftest import runtime as app

    completions = fake_client.chat.completions
    completions.route = ['sage', 'moderator', 'sage', 'arbiter', 'arbiter']
    original_create = completions.create
    sage_calls = 0

    async def create(**kwargs):
        nonlocal sage_calls
        if kwargs.get('stream') and kwargs['model'] == COUNCIL_BY_ID['sage']['model']:
            sage_calls += 1
            # A second execution would reverse the first outcome, previously
            # allowing an eligible stored answer to disagree with its excerpt.
            if (sage_calls == 1) != first_succeeds:
                raise RuntimeError('synthetic member failure')
        return await original_create(**kwargs)

    monkeypatch.setattr(completions, 'create', create)
    sid = 'dedup-success' if first_succeeds else 'dedup-failure'
    events = parse_sse([chunk async for chunk in app.stream_council(
        'q', force_all=False, skip_round2=True, skip_vote=False, session_id=sid,
    )])
    assert sage_calls == 1
    classification = next(event for event in events if event['type'] == 'classify')
    assert classification['route'] == ['sage', 'moderator', 'arbiter']
    assert app.store.db_get_session(sid)['route'] == ['sage', 'moderator', 'arbiter']
    summary = app.store.db_vote_summary(sid)
    assert ('sage' in summary['eligible_candidate_ids']) == first_succeeds
    vote_calls = [call for call in completions.calls
                  if not call.get('stream') and 'ranking' in json.dumps(call['messages']).lower()]
    assert len(vote_calls) == (2 if first_succeeds else 1)
    for call in vote_calls:
        prompt = call['messages'][-1]['content']
        assert ('(sage): ok done' in prompt) == first_succeeds
    sage_done = [event for event in events if event['type'] == 'done' and event['member'] == 'sage']
    assert len(sage_done) == int(first_succeeds)
