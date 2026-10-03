"""Read-only repo review; all runtime state stays in scratch, no live calls."""
import asyncio
import json
import os
from pathlib import Path
import sys

ROOT = Path.cwd()
OUT = Path(os.getenv('AGORA_REVIEW_OUTPUT', str(Path.home() / '.hermes/cache/scratch/agora-review-recheck')))
OUT.mkdir(parents=True, exist_ok=True)
os.environ['TMPDIR'] = str(OUT)
sys.path.insert(0, str(ROOT))
import dotenv
dotenv.load_dotenv = lambda *a, **k: False
from tests.conftest import FakeClient, _Chunk
import app as mod
from fastapi.testclient import TestClient
mod.client = FakeClient()
mod._telegram_send = lambda *args: False
mod.RETRY_BASE_DELAY = 0.001
results = []

def add(name, **evidence):
    results.append({'name': name, **evidence})

def clear():
    conn = mod.get_conn()
    try:
        for table in ('votes', 'responses', 'sessions', 'usage'):
            conn.execute(f'DELETE FROM {table}')
        conn.commit()
    finally:
        conn.close()
    mod.ASYNC_TASKS.clear()

with TestClient(mod.app, raise_server_exceptions=False) as client:
    for name, payload in [('array_body', []), ('null_question', {'question': None}), ('invalid_budget', {'question':'q','max_session_tokens':'bad'})]:
        r = client.post('/api/council', json=payload)
        add(name, status=r.status_code, body=r.text[:150])
    r = client.post('/api/council', content='{', headers={'Content-Type':'application/json'})
    add('malformed_json', status=r.status_code)
    r = client.get('/health', headers={'Host':'attacker.example:8765'})
    add('untrusted_host', status=r.status_code, reveals_db_path='db_path' in r.text)
    mod.db_begin_session('probe-session', 'scratch session')
    r = client.post('/api/sessions/probe-session/vote', content=json.dumps({'voted_for_id':'sage'}), headers={'Content-Type':'text/plain','Origin':'https://attacker.example'})
    add('cross_origin_simple_post', status=r.status_code, body=r.text, cors_allow_origin=r.headers.get('access-control-allow-origin'))
    r = client.post('/api/council', content=json.dumps({'question':'scratch cross origin','skip_round2':True,'skip_vote':True}), headers={'Content-Type':'text/plain','Origin':'https://attacker.example'})
    add('cross_origin_council_post', status=r.status_code, fake_llm_calls=len(mod.client.chat.completions.calls), content_type=r.headers.get('content-type'))
    r2 = client.post('/api/sessions/probe-session/vote', json={'voted_for_id':'sage'})
    add('duplicate_human_vote', status=r2.status_code, stored_votes=len(mod.db_get_votes('probe-session')))
    r = client.post('/api/upload', json={'data_base64':'not!base64','mime':'text/html','filename':'test'})
    add('invalid_image_accepted', status=r.status_code, body=r.json())
    r = client.get('/api/council/async/probe-session')
    add('unfinished_session_after_restart', status=r.status_code, body=r.json())
    r = client.get('/api/sessions/probe-session/export.md')
    add('unfinished_export', status=r.status_code, body=r.text[:150])
    clear()

async def events(**kwargs):
    raw = [e async for e in mod.stream_council(question='scratch probe', force_all=False, skip_round2=kwargs.pop('skip_round2', True), **kwargs)]
    return [json.loads(line[6:]) for e in raw for line in e.splitlines() if line.startswith('data: ')]

async def run():
    clear()
    mod.client = FakeClient(reasoning_text='scratch reasoning only', stream_text='')
    ev = await events(skip_vote=True, session_id='reasoning-probe')
    session = mod.db_get_session('reasoning-probe')
    add('reasoning_fallback_not_persisted', thinking_events=sum(e['type']=='thinking' for e in ev), stored_texts=[r['text'] for r in session['responses']])
    clear()
    mod.client = FakeClient(vote_ranking=['arbiter','arbiter','sage','sage'])
    ev = await events(skip_vote=False, session_id='ranking-probe')
    add('duplicate_ranking', rankings=[v['ranking'] for v in mod.db_get_votes('ranking-probe')], tally=[e for e in ev if e['type']=='voting_tally'])
    calls = mod.client.chat.completions.calls
    vote_calls = [c for c in calls if not c.get('stream') and 'ranking' in json.dumps(c.get('messages')).lower()]
    add('arbiter_vote_context_missing', eligible_arbiter=any('arbiter' in c['messages'][-1]['content'].split('Rank only from these member IDs:')[-1] for c in vote_calls), prompt=vote_calls[0]['messages'][-1]['content'] if vote_calls else '')
    clear()
    mod.client = FakeClient()
    original = mod.client.chat.completions.create
    async def invalid_vote(**kwargs):
        from tests.conftest import _Resp
        if not kwargs.get('stream') and 'ranking' in json.dumps(kwargs.get('messages')).lower():
            mod.client.chat.completions.calls.append(kwargs)
            return _Resp('not JSON', usage_total=19)
        return await original(**kwargs)
    mod.client.chat.completions.create = invalid_vote
    ev = await events(skip_vote=False, session_id='usage-probe')
    reported = mod.db_get_session('usage-probe')['total_tokens']
    actual = sum(19 if not c.get('stream') and 'ranking' in json.dumps(c.get('messages')).lower() else 5 if c.get('stream') else 7 for c in mod.client.chat.completions.calls)
    add('invalid_vote_usage_omitted', invalid_events=sum(e['type']=='vote_invalid' for e in ev), reported_tokens=reported, fake_usage_sum=actual, ledger_tokens=mod.db_quota_today()['total_tokens'])
    clear()
    mod.client = FakeClient(stream_tokens=5)
    ev = await events(skip_round2=False, skip_vote=True, max_session_tokens=32, session_id='budget-probe')
    add('judge_after_exhausted_budget', calls=len(mod.client.chat.completions.calls), judge_calls=sum('agreement_before' in json.dumps(c['messages']) for c in mod.client.chat.completions.calls), reported_tokens=mod.db_get_session('budget-probe')['total_tokens'], limit=32)
    clear()
    mod.client = FakeClient()
    original = mod.client.chat.completions.create
    async def broken_stream(**kwargs):
        if kwargs.get('stream'):
            async def partial():
                yield _Chunk(content='partial ')
                raise RuntimeError('scratch stream interrupted')
            return partial()
        return await original(**kwargs)
    mod.client.chat.completions.create = broken_stream
    ev = await events(skip_vote=True, session_id='partial-probe')
    add('stream_error_then_done', event_types=[e['type'] for e in ev], texts=[r['text'] for r in mod.db_get_session('partial-probe')['responses']])
    clear()
    mod.client = FakeClient(fail_models={m['model']: RuntimeError('scratch provider failure') for m in mod.COUNCIL})
    mod.ASYNC_TASKS['failed-probe'] = {'status':'queued'}
    await mod._run_async_council('failed-probe','scratch',force_all=False,skip_round2=True,skip_vote=True)
    add('all_provider_failures_mark_completed', task_status=mod.ASYNC_TASKS['failed-probe']['status'], response_count=len(mod.db_get_session('failed-probe')['responses']))

asyncio.run(run())
(OUT / 'probe-results.json').write_text(json.dumps(results, indent=2), encoding='utf-8')
print(json.dumps({'db_path':str(mod.DB_PATH),'results':results}, indent=2))
