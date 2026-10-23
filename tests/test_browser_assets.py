"""Exercise the shipped allowlist, security headers and vendored integrity."""
import hashlib
import json
import re

from fastapi import FastAPI
from fastapi.testclient import TestClient

from agora.browser import CSP, PUBLIC_ASSETS, STATIC_ROOT, install_browser
from agora.security import configure_local_security
from agora.ui import HTML, SESSIONS_HTML, STATS_HTML


def browser_client():
    api = FastAPI()
    configure_local_security(api, 8765)
    install_browser(api)
    return TestClient(api, base_url="http://127.0.0.1:8765")


def test_browser_assets_are_public_only_at_exact_loopback_paths():
    with browser_client() as client:
        for name in PUBLIC_ASSETS:
            response = client.get('/static/' + name)
            assert response.status_code == 200
            assert response.content == (STATIC_ROOT / name).read_bytes()
            assert response.headers['content-security-policy'] == CSP
            assert response.headers['x-content-type-options'] == 'nosniff'
        for name in ['package.json', 'package-lock.json', 'vendor-manifest.json',
                     'marked-LICENSE', 'missing.js', 'agora.js.map', '../security.py']:
            assert client.get('/static/' + name).status_code in {403, 404}
        assert client.get('/static/agora.js', headers={'Host': 'evil.example'}).status_code == 400
        assert client.get('/static/agora.js', headers={'Origin': 'https://evil.example'}).status_code == 403


def test_csp_is_enforced_on_rejections_and_html_has_no_inline_scripts():
    with browser_client() as client:
        response = client.get('/private')
        assert response.status_code == 403
        assert response.headers['content-security-policy'] == CSP
        assert 'content-security-policy-report-only' not in response.headers
    for page in [HTML, SESSIONS_HTML, STATS_HTML]:
        assert not re.search(r'<script(?![^>]*\bsrc=)', page)
        assert not re.search(r'\son\w+\s*=', page)
        assert not re.search(r'(?:src|href)=["\']https?://', page)
        for name in re.findall(r'(?:src|href)=["\']/static/([^"\']+)', page):
            assert name in PUBLIC_ASSETS
    assert "script-src 'self'" in CSP
    assert "script-src-attr 'none'" in CSP
    assert "connect-src 'self'" in CSP
    assert "frame-ancestors 'none'" in CSP


def test_vendor_assets_match_recorded_sha256_and_exact_lock_versions():
    manifest = json.loads((STATIC_ROOT / 'vendor-manifest.json').read_text())
    lock = json.loads((STATIC_ROOT / 'package-lock.json').read_text())
    packages = set()
    for name, record in manifest.items():
        assert hashlib.sha256((STATIC_ROOT / name).read_bytes()).hexdigest() == record['sha256']
        assert record['source'].startswith('https://registry.npmjs.org/')
        entry = lock['packages']['node_modules/' + record['package']]
        assert entry['version'] == record['version']
        assert entry['integrity'] == record['archive_integrity']
        assert entry['resolved'] == record['source']
        packages.add(record['package'])
    assert packages == {'marked', 'dompurify', '@highlightjs/cdn-assets'}
    for name in ['marked-LICENSE', 'dompurify-LICENSE', 'highlight-LICENSE']:
        assert name in manifest
        assert (STATIC_ROOT / name).stat().st_size > 200
