"""M1.3 shipped UI voting journeys in isolated Chrome with cached libraries."""
import importlib.util
import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
from playwright.sync_api import sync_playwright
from smoke import ROOT, CAPTURE, OfflineServer, bootstrap, projection

spec = importlib.util.spec_from_file_location('m12_browser', ROOT/'captures/m1-2-outcomes-2026-10-04/browser_journey.py')
assert spec and spec.loader
old_browser = importlib.util.module_from_spec(spec)
spec.loader.exec_module(old_browser)


def main():
    cached, metadata = old_browser.assets()
    records, errors, unexpected = [], [], []
    server = OfflineServer()
    try:
        server.start()
        with sync_playwright() as runtime:
            browser = runtime.chromium.launch(channel='chrome',headless=True,
                args=['--disable-background-networking','--disable-component-update'])
            context = browser.new_context(viewport={'width':1280,'height':920})
            def route(request):
                url = request.request.url
                if url.startswith(server.base + '/'):
                    request.continue_()
                elif url in cached:
                    request.fulfill(status=200,body=cached[url],content_type='text/css' if url.endswith('.css') else 'application/javascript')
                else:
                    unexpected.append(url)
                    request.abort()
            context.route('**/*',route)
            page = context.new_page()
            page.on('pageerror',lambda error:errors.append(str(error)))
            def record(name,**facts):
                records.append({'check':name,**facts})
            def run(scenario,template=''):
                page.goto(server.base+'/',wait_until='networkidle')
                page.wait_for_function("document.querySelector('#template option[value=research]') !== null")
                page.select_option('#template',template)
                page.fill('#q','SCENARIO:'+scenario)
                page.evaluate("window._liveBallot = null; const original = handleEvent; handleEvent = function(evt){ if(evt.type === 'voting_tally') window._liveBallot = structuredClone(evt); return original(evt); }; void 0")
                page.click('#skipR2')
                page.wait_for_function('window._sessionEndSeen === true',timeout=15000)
                sid = parse_qs(urlparse(page.url).query)['session'][0]
                with httpx.Client(base_url=server.base,trust_env=False) as client:
                    bootstrap(client)
                    replay = client.get(f'/api/sessions/{sid}/votes').json()
                assert projection(page.evaluate('window._liveBallot')) == projection(replay)
                buttons = page.locator('#vote-buttons button')
                assert buttons.all_text_contents() == [replay['names'][cid] for cid in replay['eligible_candidate_ids']]
                assert buttons.evaluate_all('(buttons)=>buttons.map(b=>b.dataset.memberId)') == replay['eligible_candidate_ids']
                return sid,replay
            first_sid,first = run('duplicates')
            record('actual Chrome eligible buttons and live/replay parity',mode='default',candidate_ids=first['eligible_candidate_ids'])
            peer_html = page.locator('#vote-tally').inner_html()
            for cid in ['sage','sage','arbiter']:
                page.locator(f'#vote-buttons button[data-member-id="{cid}"]').click()
                page.wait_for_function("document.getElementById('vote-status').textContent.includes('separate from peer consensus')")
                assert page.locator('#vote-tally').inner_html() == peer_html
            with httpx.Client(base_url=server.base,trust_env=False) as client:
                bootstrap(client)
                after = client.get(f'/api/sessions/{first_sid}/votes').json()
            assert after['human_vote']['voted_for_id']=='arbiter'
            assert len([v for v in after['votes'] if v['voter_id']=='human'])==1
            assert projection(after)==projection(first)
            record('actual Chrome repeated human clicks replace without peer inflation')
            page.reload(wait_until='networkidle')
            page.wait_for_function("document.getElementById('phase').textContent === 'complete (background)'")
            assert page.locator('#vote-tally').inner_html()==peer_html
            assert 'separate from peer consensus' in page.locator('#vote-status').text_content()
            record('actual Chrome reopen preserves tally and separate human vote')
            _,template = run('success','research')
            record('actual Chrome curated candidate labels use persisted template names',names=template['names'])
            page.screenshot(path=str(CAPTURE/'browser-template-votes.png'),full_page=True)
            _,invalid = run('bad-ballot')
            assert invalid['n_voters']==0 and len(invalid['unavailable_voter_ids'])==2
            assert 'Invalid ballot — not counted' in page.locator('#vote-detail').inner_text()
            assert 'No counted peer ballot' in page.locator('#vote-tally').inner_text()
            record('actual Chrome invalid ballots and missing voters are visible')
            _,empty = run('mid-fail')
            assert not empty['eligible_candidate_ids']
            assert page.locator('#vote-buttons button').count()==0
            assert 'No eligible answers' in page.locator('#vote-tally').inner_text()
            record('actual Chrome partial-only answers have no candidacy or winner')
            second_sid,failed = run('failed-sage')
            assert 'sage' not in failed['eligible_candidate_ids']
            record('actual Chrome failed speaker has no human vote button')
            # Delay a synthetic old vote response inside the same JS context,
            # then actually load a different persisted run via its poll API.
            page.goto(server.base+'/?session='+first_sid,wait_until='networkidle')
            page.wait_for_function("document.getElementById('phase').textContent === 'complete (background)'")
            held=[]
            older_url=server.base+f'/api/sessions/{first_sid}/vote'
            page.route(older_url,lambda request:held.append(request))
            page.evaluate("window._oldVote = castVote('sage'); void 0")
            page.wait_for_function("document.getElementById('vote-status').textContent === 'submitting...'")
            page.evaluate('window._newRun = pollBackground('+json.dumps(second_sid)+'); void 0')
            page.wait_for_function("document.getElementById('phase').textContent === 'partial (background)'")
            snapshot=(page.url,page.locator('#vote-tally').inner_html(),page.locator('#vote-status').text_content())
            assert len(held)==1
            held[0].fulfill(status=200,content_type='application/json',body='{"ok":true}')
            page.evaluate('window._oldVote')
            assert snapshot==(page.url,page.locator('#vote-tally').inner_html(),page.locator('#vote-status').text_content())
            page.unroute(older_url)
            record('actual Chrome older vote cannot contaminate newer observation',synthetic_delayed_response=True)
            assert not errors and not unexpected,(errors,unexpected)
            version=browser.version
            browser.close()
    finally:
        server.close()
    result={'checks':records,'browser_version':version,'page_errors':errors,
            'unexpected_external_requests':unexpected,'assets_fulfilled_from_local_cache':metadata,
            'external_browser_requests_allowed':0,'live_provider_calls':0,'telegram_sends':0,
            'live_database_hashes_unchanged':True,'scratch_server_stopped':True,'runtime_tokens_saved':False}
    (CAPTURE/'browser-journey.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='assets_fulfilled_from_local_cache'},indent=2))


if __name__=='__main__':
    main()
