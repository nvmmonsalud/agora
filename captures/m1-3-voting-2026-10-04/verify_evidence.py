"""Static evidence validation; no app import, credentials or live DB access."""
import gzip
import json
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

CAPTURE=Path(__file__).parent
ROOT=CAPTURE.parents[1]


def junit(path,compressed=False):
    source=gzip.open(path,'rb').read() if compressed else path.read_bytes()
    document=ET.fromstring(source)
    suites=list(document.iter('testsuite'))
    counts={name:sum(int(s.attrib[name]) for s in suites) for name in ('tests','failures','errors','skipped')}
    cases=list(document.iter('testcase'))
    assert len(cases)==counts['tests']
    assert len({(c.attrib['classname'],c.attrib['name']) for c in cases})==len(cases)
    return counts


def main():
    red=junit(CAPTURE/'red-at-base.xml.gz',compressed=True)
    assert red=={'tests':26,'failures':26,'errors':0,'skipped':0},red
    review_red=junit(CAPTURE/'review-red.xml.gz',compressed=True)
    assert review_red == {'tests':11,'failures':7,'errors':0,'skipped':0},review_red
    green=junit(CAPTURE/'tests-green.xml')
    assert green['tests']==336 and all(green[k]==0 for k in ('failures','errors','skipped')),green
    counts={}
    for name,path,wanted in [
        ('voting_http',CAPTURE/'http-smoke.json',12),
        ('voting_chrome',CAPTURE/'browser-journey.json',8),
        ('security_http',CAPTURE/'regression-security/http-smoke.json',22),
        ('lifecycle_http',CAPTURE/'regression-lifecycle/http-smoke.json',15),
        ('lifecycle_chrome',CAPTURE/'regression-browser/browser-journey.json',16),
    ]:
        data=json.loads(path.read_text())
        checks=data['checks']
        assert len(checks)==wanted,(name,len(checks))
        assert len({json.dumps(c,sort_keys=True) for c in checks})==wanted,(name,'duplicate cases')
        assert data['live_provider_calls']==0 and data['telegram_sends']==0
        assert data['live_database_hashes_unchanged'] is True and data['scratch_server_stopped'] is True
        assert data['runtime_tokens_saved'] is False
        assert not data.get('page_errors') and not data.get('unexpected_external_requests')
        assert not data.get('blocked_unexpected_requests')
        counts[name]=wanted
    audits={}
    for name,wanted in [('osv-audit',32),('pypi-audit',32),('browser-osv-audit',10),('browser-pypi-audit',10)]:
        data=json.loads((CAPTURE/(name+'.json')).read_text())
        dependencies=data['dependencies']
        assert len(dependencies)==wanted and all('skip_reason' not in d and d.get('vulns')==[] for d in dependencies)
        assert len({(d['name'],d['version']) for d in dependencies})==wanted
        audits[name]={'dependencies':wanted,'known_advisories':0,'skipped':0}
    result={'review_status':'spec review reconciled; parent quality review completed; second delegate unknown, not counted as passed',
            'code_revision':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
            'base_revision':'0f92322b619cfb3fe315f4995edda1f811c85ab2',
            'baseline_red':red,'review_red':review_red,'full_green':green,'checks':counts,
            'http_total':sum(counts[k] for k in ('voting_http','security_http','lifecycle_http')),
            'chrome_total':sum(counts[k] for k in ('voting_chrome','lifecycle_chrome')),
            'advisory_audits':audits,'cdn_audit_included':False,
            'live_provider_calls':0,'telegram_sends':0,'live_database_unchanged':True}
    (CAPTURE/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    main()
