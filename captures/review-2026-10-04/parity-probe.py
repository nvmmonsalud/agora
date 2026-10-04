import asyncio,json,os,sys,tempfile
from pathlib import Path
out=Path(os.getenv('AGORA_REVIEW_OUTPUT', str(Path.home() / '.hermes/cache/scratch/agora-review-recheck')))
out.mkdir(parents=True, exist_ok=True)
os.environ['TMPDIR']=str(out)
sys.path.insert(0,str(Path.cwd()))
import dotenv
dotenv.load_dotenv=lambda *a,**k:False
from tests.conftest import FakeClient,_Resp
import app as mod
from fastapi.testclient import TestClient
mod._telegram_send=lambda *a:False
mod.client=FakeClient(route=['sage','moderator','seer','arbiter'])
orig=mod.client.chat.completions.create
async def custom(**kw):
    if not kw.get('stream') and 'ranking' in json.dumps(kw['messages']).lower():
        mod.client.chat.completions.calls.append(kw)
        if kw['model'] == mod.COUNCIL_BY_ID['sage']['model']:
            return _Resp(json.dumps({'ranking':['arbiter'],'reason':'scratch'}))
        raise RuntimeError('scratch voter failed')
    return await orig(**kw)
mod.client.chat.completions.create=custom
async def run():
    raw=[e async for e in mod.stream_council('scratch',False,True,False,session_id='parity')]
    events=[json.loads(l[6:]) for r in raw for l in r.splitlines() if l.startswith('data: ')]
    live=next(e for e in events if e['type']=='voting_tally')
    with TestClient(mod.app) as c:
        stored=c.get('/api/sessions/parity/votes').json()
    result={'live_borda':live['borda'],'stored_borda':stored['borda'],'db_path':str(mod.DB_PATH)}
    (out/'parity-probe-results.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2))
asyncio.run(run())
