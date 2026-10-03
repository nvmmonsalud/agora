# M1.2 execution evidence

Only offline fake providers/notification transports and disposable SQLite databases are exercised. No runtime capability is saved to logs or files.

## Backend

```sh
.venv/bin/python -m pytest tests/test_run_states.py tests/test_async.py tests/test_tokens.py tests/test_stream.py tests/test_orchestrator.py -o addopts='' -q
.venv/bin/python -m pytest -o addopts='' -q --junitxml=captures/m1-2-outcomes-2026-10-04/test-results.xml
.venv/bin/python captures/m1-2-outcomes-2026-10-04/smoke.py
.venv/bin/python captures/m1-1-security-2026-10-04/smoke.py
uv pip check --python .venv/bin/python
```

`smoke.py` starts/stops its own Uvicorn process on an ephemeral loopback port, uses actual authorization bootstrap, checks legacy exports, default/template background runs, partial/failed outcomes, safe error text, terminal SSE, real HTTP disconnect, background cancellation, notifications after persistence, and SIGKILL/restart against the same scratch SQLite/WAL. Its JSON lists the checks rather than inventing browser proof. It hashes the live DB/WAL/SHM before/after without opening them with SQLite.

`tests/test_run_states.py` covers migration idempotence, startup recovery, typed member outcomes, partial stream persistence, no visible answer, selected modes, cancellation, immutable terminal rows, metric unavailability, durable queued admission, and SQLite backup/restore on an old-schema WAL scratch copy.

The changed reasoning-only token test now requires `member_end/no_answer`, not a green `done` or raw reasoning promoted to a final answer. Other baseline assertions remain intact.

## Browser and review

Current integrated evidence: **283 pytest**, **12 lifecycle HTTP**, **22 M1.1 security HTTP**, **16 actual Chrome journey checks**. Backend HTTP smoke alone does not establish browser behavior.

`browser_journey.py` runs system Chrome in an isolated optional Playwright venv, never the user's profile. Actual Marked/DOMPurify assets are cached under managed scratch and served locally; external browser requests are blocked. It verifies dispatch, reopen, failures, cancellation, hard restart, legacy replay, EOF/rejection cleanup, Markdown sanitization, live budget skips and stale observer ownership. Cancellation of a background run uses a **test-only** route, not a shipped cancel button.

```sh
/Users/nvmmonsalud/.hermes/cache/scratch/agora-m1-2-browser-venv/bin/python captures/m1-2-outcomes-2026-10-04/browser_journey.py
.venv/bin/python captures/m1-2-outcomes-2026-10-04/ui_review_probe.py
```

`ui_review_probe.py` statically extracts the actual HTML at `6badcb2` and the current worktree (no app import), then executes the same Node harness. Eight review regressions fail at the pinned pre-fix base; all 21 current scenarios pass. Deferred poll/session/votes and old foreground quota replies cannot overwrite a newer observation, nor leak its predecessor's error code. Python/JS terminal vocabulary is checked by pytest.

Exact advisory checks cover 32 application Python packages and 10 optional browser packages, with zero OSV/PyPI advisories in the recorded results. This does not audit Chrome/CDN dependencies or clear the deferred asset/CSP release gate.

Integrated UI review dispositions are in `docs/reviews/2026-10-04-m1-2-implementation.md`; independent backend reviews remain pending.

## Caveats

M1.3 voting correctness and replay parity, M1.4 complete usage accounting/phase-wide soft budgets, M1.5 scheduling/deadlines/reconnect, and M1.6 browser asset/CSP/privacy release checks remain separate, unstarted packages. A terminal outcome is not an audited token bill or proof of correct consensus. Legacy fields are retained, not rewritten as verified results. No live migration, provider probe, push, merge or deployment is part of this evidence run.
