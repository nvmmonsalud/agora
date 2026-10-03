import json
import os
from pathlib import Path
import subprocess
root = Path.cwd()
out = Path(os.getenv('AGORA_REVIEW_OUTPUT', str(Path.home() / '.hermes/cache/scratch/agora-review-recheck')))
out.mkdir(parents=True, exist_ok=True)
source = (root/'app.py').read_text()
convene = source[source.index('async function convene(opts) {'):source.index('// Keyboard shortcuts (Phase 8)')]
script = r'''
const vm = require('vm');
const results = [];
async function run(name, bg, template, fetchImpl) {
  const controls = [], requests = [], phases = [];
  const elements = {q:{value:'scratch'},budget:{value:'0'},bgRun:{checked:bg},footprint:{textContent:''}};
  const context = {document:{getElementById:id=>elements[id]},window:{},templateSelect:{value:template},
    setControlsDisabled:state=>controls.push(state),reset:()=>{},setPhase:s=>phases.push(s),
    pollBackground:async()=>{},handleEvent:()=>{},TextDecoder,
    fetch:async(url,opts)=>{requests.push(url);return fetchImpl(url,opts);}};
  vm.createContext(context);
  vm.runInContext(CONVENE,context);
  let error=null;
  try {await context.convene({force_all:false,skip_round2:false,skip_vote:false});}catch(e){error=e.message;}
  results.push({name,requests,controls,phases,error});
}
(async()=>{
  await run('background_default',true,'',()=>({json:async()=>({error:'SSE is not JSON'})}));
  await run('background_template',true,'research',()=>({json:async()=>({error:'SSE is not JSON'})}));
  await run('foreground_network_failure',false,'',()=>{throw Error('scratch network failure');});
  await run('foreground_http_400',false,'',()=>({status:400,ok:false,body:{getReader:()=>({read:async()=>({done:true})})},json:async()=>({error:'bad request'})}));
  console.log(JSON.stringify(results,null,2));
})();
'''.replace('CONVENE',json.dumps(convene))
r=subprocess.run(['node','-e',script],capture_output=True,text=True,check=True)
(out/'ui-probe-results.json').write_text(r.stdout)
print(r.stdout)
tracked=subprocess.check_output(['git','ls-files'],cwd=root,text=True).splitlines()
r=subprocess.run(['uvx','--from','detect-secrets','detect-secrets','scan','--no-verify',*tracked],cwd=root,capture_output=True,text=True)
(out/'secret-scan.json').write_text(r.stdout)
if r.returncode: print(r.stderr); raise SystemExit(r.returncode)
data=json.loads(r.stdout)
print(json.dumps({'tracked_files_scanned':len(tracked),'secret_findings':data['results']}))
