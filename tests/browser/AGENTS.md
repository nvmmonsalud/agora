# Actual Chromium journeys

Read root, `tests/AGENTS.md`, `agora/static/AGENTS.md` and the UI contract first.
Use the disposable loopback-only fake-provider fixtures in `conftest.py`.
Block external requests and inspect page errors/CSP behavior. Security fixtures
may intentionally trigger violations; assert expected restrictions explicitly.
Use state/navigation waits rather than arbitrary sleeps. Verify completion/replay,
partial/unavailable/error states, foreground/background stopping and narrow layouts
when affected. Save screenshots for UI changes. Install pinned browser requirements
and Chromium when missing; a skipped browser suite is not browser acceptance.
Ensure fixture servers, sockets and browsers close. Never use the running live app.
