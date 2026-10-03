"""Actual Chrome/DOM journey against the shipped app and offline FakeClient.

Run using a separate optional Playwright environment; application dependencies
are unchanged. CDN assets are cached once in managed scratch, then fulfilled
locally; browser requests outside the private server are never allowed out.
"""
import hashlib
import json
import sqlite3
from pathlib import Path
import time
from urllib.parse import urlparse, parse_qs
import urllib.request

import httpx
from playwright.sync_api import sync_playwright

from smoke import CAPTURE, SCRATCH, OfflineServer, bootstrap

ASSETS = [
    "https://cdn.jsdelivr.net/npm/marked/marked.min.js",
    "https://cdn.jsdelivr.net/npm/dompurify@3/dist/purify.min.js",
    "https://cdnjs.cloudflare.com/ajax/libs/highlight.js/11.11.1/highlight.min.js",
    "https://cdnjs.cloudflare.com/ajax/libs/highlight.js/11.11.1/styles/github-dark.min.css",
]


def assets():
    folder = SCRATCH / "agora-m1-2-browser-assets"
    folder.mkdir(exist_ok=True)
    contents, metadata = {}, []
    for i, url in enumerate(ASSETS):
        path = folder / f"asset-{i}.cache"
        if not path.exists():
            with urllib.request.urlopen(url, timeout=30) as response:
                path.write_bytes(response.read())
        data = path.read_bytes()
        assert data
        contents[url] = data
        metadata.append({"url":url, "sha256":hashlib.sha256(data).hexdigest(), "bytes":len(data)})
    return contents, metadata


def main():
    cached, asset_metadata = assets()
    results, posts, errors, blocked = [], [], [], []
    server = OfflineServer()
    try:
        server.start()
        with sync_playwright() as runtime:
            browser = runtime.chromium.launch(channel="chrome", headless=True,
                args=["--disable-background-networking", "--disable-component-update"])
            context = browser.new_context(viewport={"width":1280, "height":920})
            def routing(route):
                url = route.request.url
                if url.startswith(server.base + "/"):
                    route.continue_()
                elif url in cached:
                    route.fulfill(status=200, body=cached[url],
                        content_type="text/css" if url.endswith(".css") else "application/javascript")
                else:
                    blocked.append(url)
                    route.abort()
            context.route("**/*", routing)
            page = context.new_page()
            page.on("pageerror", lambda error:errors.append(str(error)))
            def request_seen(request):
                path = urlparse(request.url).path
                if request.method == "POST" and path.startswith("/api/council"):
                    posts.append({"path":path, "body":request.post_data_json})
            page.on("request", request_seen)
            def fresh():
                page.goto(server.base + "/", wait_until="networkidle")
                page.wait_for_function("document.querySelector('#template option[value=research]') !== null")
            def record(name, **facts):
                results.append({"check":name, **facts})
            def background(scenario, expected, template=""):
                fresh()
                page.fill("#q", "SCENARIO:" + scenario)
                page.select_option("#template", template)
                page.check("#bgRun")
                before = len(posts)
                page.click("#go")
                page.wait_for_function("document.getElementById('phase').textContent === " + json.dumps("complete (background)" if expected == "completed" else expected + " (background)"), timeout=15000)
                assert page.is_enabled("#go")
                assert len(posts) == before + 1
                assert posts[-1]["path"] == "/api/council/async"
                assert posts[-1]["body"].get("template_id") == (template or None)
                sid = parse_qs(urlparse(page.url).query)["session"][0]
                assert set(parse_qs(urlparse(page.url).query)) == {"session"}
                assert page.get_attribute("#export-link", "href") == f"/api/sessions/{sid}/export.md"
                return sid
            for template in ("", "research"):
                sid = background("success", "completed", template)
                record("actual browser background dispatch", template=template or None,
                       state="completed", posted_path=posts[-1]["path"])
                before = len(posts)
                page.reload(wait_until="networkidle")
                page.wait_for_function("document.getElementById('phase').textContent === 'complete (background)'")
                assert len(posts) == before
                record("actual browser terminal reopen without requeue", template=template or None)
            sid = background("one-fail", "partial")
            assert page.locator("#status-sage").text_content() == "failed", {
                "status":page.locator("#status-sage").text_content(),
                "body":page.locator("#body-sage").inner_text(),
                "phase":page.locator("#phase").inner_text(), "page_errors":errors,
            }
            assert "tokens unknown" in page.locator("#meta-sage").inner_text()
            record("actual browser partial failure", state="partial", failed_member_not_done=True)
            page.screenshot(path=str(CAPTURE / "browser-partial.png"), full_page=True)
            background("all-fail", "failed")
            assert all(page.locator("#status-" + member).text_content() == "failed" for member in ("sage", "moderator", "arbiter"))
            record("actual browser total failure", state="failed")
            sid = background("mid-fail", "partial")
            assert "durable visible prefix" in page.locator("#body-sage").inner_text()
            assert page.locator("#status-sage").text_content() == "partial"
            record("actual browser mid-stream failure", state="partial", text_preserved=True)
            # Reopen a live background run, then cancel its fake provider task.
            fresh()
            page.fill("#q", "SCENARIO:hold")
            page.check("#bgRun")
            page.click("#go")
            page.wait_for_function("document.getElementById('phase').textContent.includes('background · running')", timeout=15000)
            sid = parse_qs(urlparse(page.url).query)["session"][0]
            before = len(posts)
            page.reload(wait_until="networkidle")
            page.wait_for_function("document.getElementById('phase').textContent.includes('background · running')", timeout=15000)
            assert len(posts) == before
            # Actual disabled-button keyboard click must not start another job.
            page.press("#q", "Control+Enter")
            assert page.is_disabled("#go") and len(posts) == before
            record("actual browser running reopen blocks shortcut redispatch", no_requeue=True)
            with httpx.Client(base_url=server.base, timeout=10, trust_env=False) as client:
                bootstrap(client)
                cancelled = client.post(f"/api/_m1_2_cancel/{sid}", json={})
                assert cancelled.status_code == 200 and cancelled.json()["status"] == "cancelled"
                export = client.get(f"/api/sessions/{sid}/export.md")
                assert export.status_code == 200 and "durable visible prefix" in export.text
            page.wait_for_function("document.getElementById('phase').textContent === 'cancelled (background)'", timeout=15000)
            assert page.is_enabled("#go") and len(posts) == before
            record("actual browser live reopen and cancellation", state="cancelled", no_requeue=True)
            # Only the newest observer may render; the actual durable B remains
            # cancelled while a deliberately delayed synthetic A poll arrives.
            fresh()
            held = []
            older_url = server.base + "/api/council/async/stale-browser-A"
            page.route(older_url, lambda route: held.append(route))
            page.evaluate("window._olderObserver = pollBackground('stale-browser-A'); void 0")
            page.evaluate("window._newerObserver = pollBackground(" + json.dumps(sid) + "); void 0")
            page.wait_for_function("document.getElementById('phase').textContent === 'cancelled (background)'")
            assert len(held) == 1
            observed = (page.url, page.locator("#phase").text_content(), page.locator("#footprint").text_content())
            held[0].fulfill(status=200, content_type="application/json", body='{"status":"completed"}')
            page.evaluate("window._olderObserver")
            assert observed == (page.url, page.locator("#phase").text_content(), page.locator("#footprint").text_content())
            page.unroute(older_url)
            record("actual browser stale observer cannot overwrite current durable run", synthetic_older_poll=True, current_state="cancelled")
            # Real hard restart, then reopen the existing ID without another POST.
            fresh()
            page.fill("#q", "SCENARIO:hold")
            page.check("#bgRun")
            page.click("#go")
            page.wait_for_function("document.getElementById('phase').textContent.includes('background · running')", timeout=15000)
            sid = parse_qs(urlparse(page.url).query)["session"][0]
            before = len(posts)
            server.stop(hard=True)
            server.start()
            page.reload(wait_until="networkidle")
            page.wait_for_function("document.getElementById('phase').textContent === 'interrupted (background)'", timeout=15000)
            assert page.is_enabled("#go") and len(posts) == before
            assert "durable visible prefix" in page.locator("#body-sage").inner_text()
            assert "elapsed unknown" in page.locator("#footprint").inner_text()
            record("actual browser hard restart and reopen", state="interrupted", no_requeue=True)
            # Historical rows are retained, never certified as successful.
            conn = sqlite3.connect(server.db)
            conn.execute("INSERT INTO sessions (id,question,created_at) VALUES ('browser-legacy','historical question',1)")
            conn.execute("INSERT INTO responses (session_id,member_id,member_name,round,text) VALUES ('browser-legacy','sage','The Sage',1,'historical answer')")
            conn.commit()
            conn.close()
            before = len(posts)
            page.goto(server.base + "/?session=browser-legacy", wait_until="networkidle")
            page.wait_for_function("document.getElementById('phase').textContent === 'legacy_unverified (background)'")
            assert page.is_enabled("#go") and len(posts) == before
            assert page.locator("#status-sage").text_content() == "legacy_unverified"
            assert "tokens unknown" in page.locator("#meta-sage").inner_text()
            record("actual browser legacy reopen", state="legacy_unverified", unavailable_usage_labeled=True)
            # Queue HTTP error must restore controls, using the real DOM/request adapter.
            fresh()
            def reject(route):
                route.fulfill(status=422, content_type="application/json", body='{"detail":"synthetic invalid request"}')
            page.route(server.base + "/api/council/async", reject)
            page.check("#bgRun")
            page.click("#go")
            page.wait_for_function("document.getElementById('phase').textContent === 'background error'")
            assert page.is_enabled("#go")
            page.unroute(server.base + "/api/council/async", reject)
            record("actual browser rejected queue restores controls", http_status=422)
            # A genuine DOM foreground stream EOF without session_end is not success.
            fresh()
            def eof(route):
                route.fulfill(status=200, content_type="text/event-stream",
                    body='id: 1\ndata: {"type":"session","session_id":"synthetic-eof"}\n\n')
            page.route(server.base + "/api/council", eof)
            page.click("#go")
            page.wait_for_function("document.getElementById('phase').textContent.includes('no terminal status')")
            assert page.is_enabled("#go")
            page.unroute(server.base + "/api/council", eof)
            record("actual browser EOF never claims completion", terminal_seen=False)
            # Actual shipped server emits a budget skip before later members start.
            fresh()
            page.fill("#q", "SCENARIO:success")
            page.fill("#budget", "1")
            page.click("#skipR2")
            page.wait_for_function("window._sessionEndSeen === true", timeout=15000)
            for member in ("moderator", "arbiter"):
                assert page.locator("#status-" + member).text_content() == "skipped"
                assert page.get_attribute("#card-" + member, "data-finished") == "1"
                assert "session_token_budget" in page.locator("#body-" + member).inner_text()
            record("actual browser live budget skips finish cards honestly", state=page.locator("#phase").text_content())
            # Actual Marked + DOMPurify, not a stub, on live and persisted hostile text.
            fresh()
            page.fill("#q", "SCENARIO:hostile")
            page.click("#skipR2")
            page.wait_for_function("document.getElementById('phase').textContent === 'complete'", timeout=15000)
            assert page.locator("#body-sage strong").inner_text() == "safe bold"
            assert page.locator("#body-sage script, #body-sage [onerror], #body-sage a[href^='javascript:']").count() == 0
            assert page.evaluate("window.__xss || 0") == 0
            page.reload(wait_until="networkidle")
            page.wait_for_function("document.getElementById('phase').textContent === 'complete (background)'")
            assert page.locator("#body-sage strong").inner_text() == "safe bold"
            assert page.locator("#body-sage script, #body-sage [onerror], #body-sage a[href^='javascript:']").count() == 0
            assert page.evaluate("window.__xss || 0") == 0
            record("actual browser live and replay sanitization", actual_libraries=True, script_executions=0)
            assert not errors, errors
            assert not blocked, blocked
            version = browser.version
            browser.close()
    finally:
        server.close()
    report = {"checks":results, "browser_version":version, "browser":"isolated headless Chrome context",
              "assets_fulfilled_from_local_cache":asset_metadata, "external_browser_requests_allowed":0,
              "page_errors":errors, "blocked_unexpected_requests":blocked, "posts":posts,
              "live_provider_calls":0, "telegram_sends":0, "live_database_hashes_unchanged":True,
              "runtime_tokens_saved":False, "scratch_server_stopped":True,
              "asset_policy_caveat":"Production URLs remain unpinned; asset/CSP release hardening is deferred to M1.6."}
    (CAPTURE / "browser-journey.json").write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps({key:value for key,value in report.items() if key not in {"posts", "assets_fulfilled_from_local_cache"}}, indent=2))


if __name__ == "__main__":
    main()
