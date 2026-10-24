"""Execute the shipped browser request adapter in Node (no DOM/model/network)."""
import json
import subprocess

import pytest
from tests.test_client_js import NODE, _inline_script


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_browser_capability_lifecycle_and_all_request_paths():
    # Adapter must be part of the actual served script, not a test-only helper.
    preamble = _inline_script().split("marked.setOptions(", 1)[0]
    program = """
const assert = require('node:assert/strict');
const vm = require('node:vm');
const calls = [];
let generation = 1;
let forceForbidden = false;
const response = (status, payload) => ({status, ok:status === 200,
    json:async () => payload, clone:() => response(status, payload)});
const context = vm.createContext({URL, Headers, location:{origin:'http://127.0.0.1:8765'},
    fetch:async (path, opts) => {
      calls.push({path, opts});
      if(path === '/api/local-capability') {
        assert.equal(opts.headers['X-Agora-Bootstrap'], '1');
        assert.equal(opts.credentials, 'same-origin');
        assert.equal(opts.redirect, 'error');
        return response(200, {token:'fake-generation-' + generation});
      }
      assert.equal(new Headers(opts.headers).get('X-Agora-Capability'), 'fake-generation-' + (generation === 2 && calls.filter(c=>c.path==='/api/local-capability').length===1 ? 1 : generation));
      assert.equal(opts.credentials, 'same-origin');
      assert.equal(opts.redirect, 'error');
      if(forceForbidden) return response(403, {error:'same-origin requests only'});
      if(generation === 2 && calls.filter(c=>c.path==='/api/local-capability').length===1)
        return response(403, {error:'local capability required; open / first or bootstrap the CLI'});
      return response(200, {ok:true});
    }});
vm.runInContext(PREAMBLE + '\\nglobalThis.request = agoraFetch;', context);
(async () => {
    const paths = ['/api/council','/api/council/from-template','/api/council/async',
                   '/api/upload','/api/sessions/id/vote','/api/quota',
                   '/api/council/async/id','/api/sessions/id','/api/sessions/id/votes'];
    await Promise.all(paths.map((p, i) => context.request(p, i<5 ? {method:'POST',headers:{'Content-Type':'application/json'},body:'{}'} : {})));
    assert.equal(calls.filter(c=>c.path==='/api/local-capability').length, 1);
    assert.equal(calls.length, paths.length + 1);
    const previous = calls.length;
    await assert.rejects(context.request('https://evil.example/steal'));
    assert.equal(calls.length, previous);
    generation = 2;
    assert.equal((await context.request('/api/quota')).status, 200);
    assert.equal(calls.filter(c=>c.path==='/api/local-capability').length, 2);
    forceForbidden = true;
    assert.equal((await context.request('/api/quota')).status, 403);
    assert.equal(calls.filter(c=>c.path==='/api/local-capability').length, 2);
    console.log('adapter: parallel bootstrap, all paths, no external token, one restart retry verified');
})().catch(error => {console.error(error); process.exitCode=1;});
""".replace("PREAMBLE", json.dumps(preamble))
    assert NODE is not None
    result = subprocess.run([NODE, "-e", program], capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr


def test_every_existing_ui_fetch_uses_the_adapter():
    script = _inline_script()
    body = script.split("marked.setOptions(", 1)[1]
    assert "fetch(" not in body
    for request in ["agoraFetch(endpoint", 'agoraFetch("/api/upload"', 'agoraFetch("/api/quota"', 'agoraFetch("/api/council/async/"', 'agoraFetch("/api/sessions/"', 'agoraFetch(`/api/sessions/']:
        assert request in body


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_rejected_foreground_request_is_not_shown_as_complete():
    script = _inline_script()
    function = "let displayGeneration" + script.split("let displayGeneration", 1)[1].split("// Keyboard shortcuts", 1)[0]
    program = """
const assert = require('node:assert/strict');
const vm = require('node:vm');
const controls = [];
const phases = [];
const elements = {go:{disabled:false}, q:{value:'q'}, budget:{value:'0'}, bgRun:{checked:false},
  forceAll:{checked:false}, skipR2:{checked:false}, skipVote:{checked:false},
  footprint:{textContent:''}, 'source-status':{textContent:''}, 'run-feedback':{},
  'stop-run':{addEventListener(){}}, 'stop-help':{}, 'answer-workspace':{}, 'empty-state':{}, 'member-details':{}};
const context = vm.createContext({window:{}, AbortController, document:{getElementById:id=>elements[id]},
    templateSelect:{value:''}, reset:()=>{}, collectSources:async()=>[], renderSources:()=>{}, setControlsDisabled:x=>{controls.push(x); elements.go.disabled=x;},
    setPhase:x=>phases.push(x), agoraFetch:async()=>({ok:false,status:422,
        json:async()=>({detail:[{msg:'Input should be a valid boolean'}]})})});
vm.runInContext(FUNCTION + ';globalThis.convene = convene;', context);
(async()=>{
    await context.convene({force_all:false,skip_round2:false,skip_vote:false});
    assert.deepEqual(controls, [true,false]);
    assert.equal(phases.at(-1),'request rejected');
    assert.match(elements.footprint.textContent,/valid boolean/);
    assert.ok(!phases.includes('complete'));
})().catch(error=>{console.error(error);process.exitCode=1;});
""".replace("FUNCTION", json.dumps(function))
    assert NODE is not None
    result = subprocess.run([NODE, "-e", program], capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
