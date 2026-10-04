# M1.2 — inline UI outcome & background-dispatch fixes (2026-10-04)

Branch `fix/agora-m1-2-ui`, base `c95c800`. Scope: `app.py` inline HTML/JS
string ONLY (plus new behavior tests). No backend modules/routes touched; no
merge/push/deploy.

## What changed in the UI

- **Background dispatch (both modes).** Auto-routed AND curated background runs
  now POST `/api/council/async`; a curated council travels as
  `body.template_id`. Previously both modes posted to the foreground endpoints
  (`/api/council`, `/api/council/from-template`) and then tried to `.json()`
  an SSE stream.
- **Status-aware polling.** `pollBackground` checks HTTP status, treats
  `queued/running` as live, and treats `completed/partial/failed/cancelled/
  interrupted/legacy_unverified` as terminal. Unknown statuses and HTTP/network
  failures stop after a bounded retry budget (3) instead of polling forever.
- **EOF is not completion.** Foreground streams only reach a terminal phase via
  a `session_end` SSE event (`status`, `error_code`, `total_tokens`, `elapsed`,
  `metric_status`). Stream EOF without it renders
  `stream ended — no terminal status` — never "complete".
- **New SSE handlers.** `session_end` (authoritative terminal), `member_end`
  (non-success member outcomes, `answer_kind=no_visible_answer` rendered as
  "(no visible answer · <error_code>)"), `metric_unavailable` /
  `metric_status` labels the absence of the convergence metric. Stored/live
  text still flows through `marked.parse` + `DOMPurify.sanitize`.
- **Honest rendering of stored rows.** Only `status === "completed"` reads as
  complete; `partial/failed/cancelled/interrupted/legacy_unverified` are
  labeled as such, failed members never show "done", and partial sessions keep
  export + session links (replay/export still work). Null `tokens`/`elapsed`
  are labeled "tokens unknown"/"elapsed unknown" — never presented as zero.
- **Reopen via `?session=<id>`.** `history.replaceState` writes ONLY the
  session id (never a capability token); loading with `?session=` resumes
  polling (never re-queues). Session/export links are retained on failures.
- **`finally` controls cleanup.** Foreground request, stream-read and
  background queue/poll failures all restore the controls.

## Red → green

- `pytest-red-at-base.txt.gz`: all 13 new behavioral tests FAIL against `c95c800`
  (raw stdout retained losslessly in gzip; no whitespace-normalized output).
  (broken dispatch, EOF-as-complete, unbounded poll, no URL reopen).
- `pytest-node-behavior.txt`: 13/13 pass after the fix.
- `pytest-full.txt`: **250 passed** (237 baseline + 13 new); no existing
  UI-source assertion test needed adjustment.

## How the behavior tests work

`tests/test_m1_2_client.py` + `tests/node/ui_behavior.js` EXECUTE the real
shipped inline script in Node's `vm` with a stubbed DOM, virtual timers and a
scripted fake API — no network, no models, no credentials, no new
dependencies. 13 scenarios: default/template background dispatch URLs+bodies,
queued/running/completed vs partial/failed rendering, queue/poll HTTP failure
recovery with bounded retries, unknown-status stop, foreground no-terminal-EOF
rejection, `session_end` terminal handling, metric-unavailable labeling,
`member_end` honesty, and `?session=` reopen. `node-behavior-evidence.json`
holds the captured requests/DOM state per scenario.

## Browser journey (deferred to parent, by request)

Playwright 1.58.2 + cached Chromium (rev 1228) were verified working offline
via `executablePath` (probe: PLAYWRIGHT_EXEC_OK) — no install needed:
`~/.bun/install/cache/playwright-core@1.58.2` +
`~/Library/Caches/ms-playwright/chromium_headless_shell-1228/.../chrome-headless-shell`.
Per parent instruction, the integrated actual-browser/HTTP journey against the
parent's new backend is implemented independently after this commit; the Node
vm harness already executes the same real UI code paths end-to-end here.
