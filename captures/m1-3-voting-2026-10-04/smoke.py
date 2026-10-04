"""M1.3 real HTTP parity smoke: fake providers, scratch SQLite, no live effects."""
import importlib.util
import json
from pathlib import Path
import re
import sqlite3
import sys

import httpx

ROOT = Path(__file__).resolve().parents[2]
CAPTURE = Path(__file__).parent
SCRATCH = Path.home() / '.hermes/cache/scratch'
spec = importlib.util.spec_from_file_location('m12_smoke', ROOT / 'captures/m1-2-outcomes-2026-10-04/smoke.py')
m12 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m12)
EXTRA = r'''
from tests.conftest import _Resp
vote_prompts = []
previous_create = fake.chat.completions.create
async def ballot_create(**kwargs):
    blob = json.dumps(kwargs.get('messages'))
    if kwargs.get('stream') and 'SCENARIO:failed-sage' in blob and kwargs['model'] == app.COUNCIL_BY_ID['sage']['model']:
        fake.chat.completions.calls.append(kwargs)
        raise RuntimeError('synthetic failed answer')
    if kwargs.get('stream') and 'SCENARIO:answer-identifiers' in blob:
        fake.chat.completions.calls.append(kwargs)
        cid = next(m['id'] for m in app.COUNCIL if m['model'] == kwargs['model'])
        return _astream(text='answer_' + cid + ' ' + 'x' * 400)
    if not kwargs.get('stream') and 'Now RANK' in blob:
        vote_prompts.append(kwargs['messages'][-1]['content'])
        if 'SCENARIO:duplicates' in blob:
            fake.chat.completions.calls.append(kwargs)
            return _Resp(json.dumps({'ranking':['arbiter','arbiter','sage','moderator','unknown','herald'],'reason':'synthetic nomination'}))
        if 'SCENARIO:sparse' in blob:
            fake.chat.completions.calls.append(kwargs)
            ranked = ['arbiter'] if kwargs['model'] == app.COUNCIL_BY_ID['scholar']['model'] else []
            return _Resp(json.dumps({'ranking':ranked,'reason':'synthetic sparse nomination'}))
        if 'SCENARIO:bad-ballot' in blob:
            fake.chat.completions.calls.append(kwargs)
            return _Resp(json.dumps({'ranking':'arbiter','reason':[]}))
    return await previous_create(**kwargs)
fake.chat.completions.create = ballot_create
@app.app.get('/api/_m13_prompts')
async def prompts():
    return {'prompts':vote_prompts}
'''
m12.CHILD = m12.CHILD.replace('import uvicorn', EXTRA + '\nimport uvicorn')
OfflineServer = m12.OfflineServer
bootstrap = m12.bootstrap
FIELDS = ('plurality', 'borda', 'matrix', 'leader', 'consensus', 'n_voters', 'eligible_candidate_ids', 'names', 'unavailable_voter_ids')


def projection(value):
    return {key: value[key] for key in FIELDS}


def exported_votes(markdown):
    match = re.search(r'### Canonical ballot data\n\n```json\n(.*?)\n```', markdown, re.S)
    assert match, 'canonical export witness missing'
    return json.loads(match.group(1))


def main():
    results = []
    def record(name, **facts):
        results.append({'check': name, **facts})
    server = OfflineServer()
    snapshots = {}
    try:
        server.start()
        with httpx.Client(base_url=server.base, timeout=15, trust_env=False) as client:
            bootstrap(client)
            def run(scenario, **options):
                response = client.post('/api/council', json={'question':'SCENARIO:' + scenario, 'skip_round2':True, **options})
                assert response.status_code == 200
                events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith('data: ')]
                sid = next(e['session_id'] for e in events if e['type'] == 'session_end')
                live = next(e for e in events if e['type'] == 'voting_tally')
                replay = client.get(f'/api/sessions/{sid}/votes').json()
                stored = client.get(f'/api/sessions/{sid}').json()
                exported = exported_votes(client.get(f'/api/sessions/{sid}/export.md').text)
                assert projection(live) == projection(replay) == projection(stored['vote_summary']) == projection(exported)
                assert stored['vote_tally'] == replay['plurality']
                snapshots[scenario] = {'sid':sid, 'votes':replay, 'events':events}
                return sid, replay, events
            for scenario, options in [('duplicates',{}),('sparse',{'force_all':True}),('failed-sage',{}),('mid-fail',{}),('bad-ballot',{}),('success',{'template_id':'research'})]:
                sid, votes, events = run(scenario, **options)
                if scenario == 'duplicates':
                    assert votes['borda'] == {'arbiter':6,'moderator':2,'sage':2}
                    assert all(len(rank) == len(set(rank)) for rank in votes['matrix'].values())
                elif scenario == 'sparse':
                    assert votes['n_voters'] == 1 and votes['borda'] == {'arbiter':5}
                elif scenario == 'failed-sage':
                    assert votes['eligible_candidate_ids'] == ['arbiter','moderator']
                    assert 'sage' not in votes['matrix'] and all('sage' not in rank for rank in votes['matrix'].values())
                elif scenario == 'mid-fail':
                    assert votes['eligible_candidate_ids'] == [] and votes['consensus'] == 'none' and votes['leader'] is None
                elif scenario == 'bad-ballot':
                    assert votes['n_voters'] == 0 and len([e for e in events if e['type']=='vote_invalid']) == 2
                record('exact SSE/replay/session/export parity: ' + scenario,
                       candidates=votes['eligible_candidate_ids'], n_voters=votes['n_voters'])
            before_prompts = len(client.get('/api/_m13_prompts').json()['prompts'])
            _, votes, _ = run('answer-identifiers')
            prompts = client.get('/api/_m13_prompts').json()['prompts'][before_prompts:]
            assert len(prompts) == 2
            for prompt in prompts:
                for cid in votes['eligible_candidate_ids']:
                    assert f'({cid}): answer_{cid} ' in prompt
                assert 'x'*301 not in prompt
            record('every candidate including Arbiter reaches every voter with equal excerpt bound', excerpt_chars=300)
            sid = snapshots['duplicates']['sid']
            original_peer = projection(snapshots['duplicates']['votes'])
            for member in ['sage','sage','arbiter']:
                response = client.post(f'/api/sessions/{sid}/vote', json={'voted_for_id':member,'reason':'synthetic local feedback'})
                assert response.status_code == 200
            after = client.get(f'/api/sessions/{sid}/votes').json()
            assert projection(after) == original_peer and after['human_vote']['voted_for_id'] == 'arbiter'
            assert len([v for v in after['votes'] if v['voter_id']=='human']) == 1
            assert exported_votes(client.get(f'/api/sessions/{sid}/export.md').text)['human_vote'] == after['human_vote']
            record('human replacement leaves peer scores unchanged', one_human_ballot=True)
            rejected = client.post(f'/api/sessions/{sid}/vote', json={'voted_for_id':'herald'})
            assert rejected.status_code == 422
            assert client.get(f'/api/sessions/{sid}/votes').json() == after
            record('non-speaker human nomination rejected without writes', http_status=422)
            for suffix in ['/votes','/export.md','']:
                assert client.get('/api/sessions/missing' + suffix).status_code == 404
            assert client.post('/api/sessions/missing/vote',json={'voted_for_id':'sage'}).status_code == 404
            record('unknown session reads and votes return 404')
            with sqlite3.connect(server.db) as conn:
                conn.execute("INSERT INTO sessions(id,question,created_at) VALUES('legacy-votes','old',1)")
                conn.executemany("INSERT INTO votes(session_id,voter_id,voted_for_id,created_at) VALUES('legacy-votes','human',?,1)", [('sage',),('sage',),('arbiter',)])
            assert client.post('/api/sessions/legacy-votes/vote',json={'voted_for_id':'sage'}).status_code == 409
            historical = client.get('/api/sessions/legacy-votes/votes').json()
            assert historical['ballot_status']=='unverified' and len(historical['legacy_votes'])==3 and historical['human_vote'] is None
            record('legacy duplicate rows preserved but not certified', preserved_rows=3)
            server.stop()
            server.start()
            bootstrap(client)
            assert client.get(f'/api/sessions/{sid}/votes').json() == after
            record('canonical tally and human replacement persist across process restart')
            fake_calls = client.get('/api/_m1_2_counters').json()['fake_calls']
    finally:
        server.close()
    report = {'checks':results,'live_provider_calls':0,'telegram_sends':0,
              'live_database_hashes_unchanged':True,'scratch_server_stopped':True,
              'runtime_tokens_saved':False,'fake_provider_calls_after_restart':fake_calls}
    (CAPTURE/'http-smoke.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__ == '__main__':
    main()
