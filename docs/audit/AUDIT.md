# Agora audit

| | |
|---|---|
| **Repo** | `nvmmonsalud/agora` (public), `main` content at `2dbd956` (PR #41, 2026-12-08), audited on branch `claude/sleepy-lamport-52vo10` |
| **Audit date** | 2026-12-24 |
| **Goal (assumed)** | A local, single-operator workspace for asking a council of models a question and reading the answer beside source passages and dissent (`PRODUCT.md`). "Done this quarter" is assumed to be: the council runs reliably on the current free-tier roster, and the owner decides, on one demonstrated benefit, whether to keep investing. The brief's goal line was left as a placeholder, so this is inferred from `PRODUCT.md` and `docs/STATUS.md` items 29 to 33. |
| **Stage** | Pre-launch. One operator, loopback only, no second user, no deployment. |
| **Findings** | At audit: Critical 0 · High 1 · Med 8 · Low 10. Open after the 2026-12-25 updates: Critical 0 · High 1 · Med 4 · Low 9 |

## Update, 2026-12-25

The audit below describes `main` at `2dbd956`. Since then the owner had PRs #42, #44 and #43 merged, in that order, and `main` is now at `b59c85b`. Checked against that commit:

- **F1 is resolved.** The sanitizer now forbids `for` and related attributes (`agora/static/agora.js:79-82` on `b59c85b`), and the classifier intent is bounded (`agora/service.py:75`).
- **F11 is resolved.** The database is created owner-only (`agora/storage.py:74-78`), the Telegram token is shape-checked (`notify.py:17,30`), and restore refuses unknown triggers (`agora/backup.py:21-24`). The `export.md` quoting change was taken from #44's description and not re-checked.
- **F3 is partly resolved.** pypdf is 7.2.0, so only the Pillow advisory still fails `pip-audit`. The `security` job is still red on `main`, and the npm audit and secret scan are still skipped when it fails.
- **Everything else is unchanged,** including F17: `docs/STATUS.md:416` still names the keys, and eight local home paths remain in tracked files.
- Hosted CI on `b59c85b`: `test` and `browser` pass, `security` fails on Pillow only.

### Second update, 2026-12-25

PRs #47 and #46 merged later the same day, and `main` is now at `e177b67`. Checked against that commit:

- **F3 is resolved.** The Pillow advisory is ignored with a dated removal condition, the npm audit and secret scan run even when `pip-audit` fails, and the workflow runs weekly (`.github/workflows/ci.yml:9,80-86`). #46 added a test that fails if the Pillow pin moves while the ignore stays, or if `ImageMath` starts being used.
- **F6 is resolved, in a narrower form than the audit proposed.** The error log now names the exception class and the code locations that raised it (`agora/diagnostics.py:16-38`). It deliberately does not write a full traceback or the exception message, to keep the repository's rule against serializing exception text.
- **F4 is still open.** `main` is still unprotected. The audit session could not change branch-protection settings, so this is with the owner.
- Hosted CI on `e177b67`: `test`, `browser` and `security` all pass.

Still open in the Now list: F4 (branch protection) and F2 (a live council run).

### Third update, 2026-12-25

PR #50 merged, closing issue #49, and `main` is now at `106b536`. This update covers one item only; the other statuses above were not re-checked for it.

- **The dotenv reference gap is closed.** It was not a numbered finding: `SECURITY.md` listed it as an item #43 and #44 left open, and ticket 3 asked for it to be filed. A `${NAME}` reference could copy a variable outside `DOTENV_ALLOWLIST` into an allowlisted name. References now resolve against allowlisted names only, and any other reference raises `DotenvReferenceError` at startup, naming the setting and never the value, before anything from that file is imported (`agora/config.py:48-89,170` on `106b536`). Lines for names Agora does not read are never resolved, and a line whose name is already set is skipped. The private `dotenv.main.resolve_variables` import that #43 noted as a limit is gone.
- **What this can break:** a dotenv file that sets a setting Agora reads from a name outside the allowlist, such as `AGORA_DB_PATH=${HOME}/agora.db`, now stops startup until the value is written out.
- Hosted CI on `106b536`: `test`, `browser` and `security` all pass. The finding counts in the header are unchanged, because this item was never counted.

### Fourth update, 2026-12-25

`main` is now at `7a2866b`. This update covers F4 only.

- **F4 is resolved.** The owner protected `main` in the repository settings; the two agent sessions that tried were not permitted to change branch-protection settings. Read back from `branches/main/protection`, which returned 404 at audit time: a pull request is required (zero approvals, because there is one maintainer), `test`, `browser` and `security` must pass, the branch must be up to date with `main`, the rule applies to administrators, and force pushes and deletion are disabled. PRs #50 and #51 were merged under the rule.
- **What it costs:** with "up to date" required, every open pull request has to merge `main` in and re-run CI, about six minutes, each time `main` moves. With several agent sessions opening pull requests at once, they queue behind each other.
- M0's exit criteria in `ROADMAP.md` are now all met. Hosted CI on `7a2866b`: `test`, `browser` and `security` all pass.

Still open in the Now list: F2 (a live council run).

Line numbers elsewhere in these four documents refer to `2dbd956`.

## Brief versus repository

The audit brief describes a Next.js, Supabase, Claude API and Vercel application. This repository is none of those.

- **Actual stack:** Python 3.11+, FastAPI and SSE in one process, SQLite (WAL, FTS5), vanilla JavaScript with vendored marked, DOMPurify and highlight.js, OpenAI-compatible clients to OpenRouter and Nous Portal, GitHub Actions. No Node build, no TypeScript, no Supabase, no Vercel, no Claude API call.
- **`PROJECT_CONTEXT.md` does not exist.** The equivalents are `PRODUCT.md`, `AGENTS.md`, `agora/AGENTS.md` and `docs/STATUS.md`.
- The Supabase, Next.js, Vercel and Claude checklists are therefore not applicable. Each was replaced by its nearest equivalent: SQLite access and file permissions, FastAPI route authorization, provider key handling and prompt-injection paths.

## Executive summary

**The security boundary is in good shape and I could not break it.** The loopback Host and Origin checks, the per-process capability, the CSP, strict request schemas, image re-encoding and parameterized SQL all behaved as documented when I booted the app and probed it. No secret is in the tree or in the fetched history.

**The open risks are operational, and most have a fix already written.**

1. **`main` was missing security fixes that were already written.** An adversarial review of this exact commit produced PR #42 (six Medium fixes) and PR #44 (the Low fixes, stacked on #42). *Both merged on 2026-12-24, after the audit.*
2. **The `security` CI job failed on every new run.** *Fixed by #47 on 2026-12-25.* `pip-audit` flags Pillow (no fixed release yet, vulnerable function not called here). At audit time it also flagged pypdf, which #44 has since bumped to 7.2.0. Because the audit step runs first, its failure also skips the npm audit and the secret scan.
3. **The council has never been run live on its current roster.** `docs/STATUS.md` records this as open. Calls are serialized through one provider permit with 8,000-token reasoning budgets under a 900-second session deadline, so whether a full council finishes is unknown.
4. **Questions and attached sources go to free-tier endpoints with no data-policy constraint.** The README says content goes to a cloud provider but not that free tiers may retain or train on it. The stated use case in issue #35 is reviewing counterparty documents.
5. **`main` is unprotected on a public repository,** so the CI gate is advisory. *Protected on 2026-12-25, after the audit.*

**The product risk is larger than the security risk.** About 66% of backend code (12.8k of 19.4k lines) and 66 of 126 test files serve evaluation studies. `docs/STATUS.md` records roughly 364 paid calls across three studies with no demonstrated benefit, M4 on hold and M5 deferred. Meanwhile the user-facing path has a 16 KiB PDF limit that excludes almost any real document.

**Recommendation:** run one authorized live council, then stop building study machinery until that run shows the product works end to end.

## What was verified

| Check | Result |
|---|---|
| Offline tests (`pytest --ignore=tests/browser`) | 2,182 passed, 0 skipped, 300 s, Python 3.13.18 |
| `scripts.check_agents`, `scripts.check_evaluation` | Both pass |
| `scripts/check_security.py` (detect-secrets) | Pass |
| `pip-audit --strict` | **Fails:** Pillow 13.0.0 CVE-2026-137940, pypdf 6.21.4 CVE-2026-150312 |
| `npm audit` on vendored assets | 0 vulnerabilities |
| Git history scan for key patterns and secret files | Nothing found in 195 reachable commits. The clone is shallow, so older history was not checked. |
| Live boot on loopback with dummy keys and a temporary database | Boundary refuses as designed (status codes in `SECURITY.md`) |
| Browser journeys (`tests/browser`) | **Not run.** Hosted CI last passed them on 2026-12-24. |
| Live inference, Telegram, real database | **Not run.** Not authorized by `AGENTS.md`. |

## Findings

Ranked by risk against effort. Confidence: Confirmed, Likely or Unverified. Effort: S under a day, M a few days, L a week or more.

| # | Finding | Evidence | Sev | Conf | Effort | Fix |
|---|---|---|---|---|---|---|
| F1 | **Resolved 2026-12-24 by merging #42.** `main` lacks six Medium fixes already written and green in PR #42: model output can trigger page controls, a malformed classifier reply leaves a session `running`, an oversized provider token count breaks `/stats`, one member can forge peer lines and the consensus score, PDFs can be half-read silently, invisible characters pass PDF review. | `agora/static/agora.js:63-67` (sanitizer keeps `for`, allows `label` and `button`); PR #42 body. I confirmed the sanitizer case in code and took the other five from the PR. | Med | Likely | S | Review and merge #42, then #44. |
| F2 | The council has never run live on the current free roster. Calls are serialized through one permit with 8,000-token reasoning budgets and a 900 s session deadline. | `docs/STATUS.md:404-405`; `agora/service.py:47,198`; `agora/config.py:53` | High | Unverified | S | One authorized live run per template. Record durations, 429s and terminal status. Tune the deadline or permit count from the result. |
| F3 | **Resolved 2026-12-25 by #44, #47 and #46.** The `security` job fails on any new run, and the failure skips the npm audit and the secret scan. No scheduled run exists, so `main` still shows green from 2026-12-08. | `.github/workflows/ci.yml:3-6,73-78`; local `pip-audit` output | Med | Confirmed | S | Bump pypdf to 7.2.0 (in #44). Ignore the Pillow ID with an expiry note until 13.1.0 ships. Add `if: always()` to the two later steps. Add a weekly `schedule` trigger. |
| F4 | **Resolved 2026-12-25: the owner protected `main`.** `main` has no branch protection on a public repo. | GitHub API: `branches/main/protection` returns 404 "Branch not protected" | Med | Confirmed | S | Require the three CI jobs and a pull request for `main`. |
| F5 | Standard runs send no data-policy constraint to free-tier endpoints, and the README does not say free tiers may retain or train on prompts. | `agora/service.py:650-658`; `agora/catalog.py:16-78`; `README.md:239-240` | Med | Likely | S | State the retention risk beside the Run action and in the README. Send OpenRouter's provider data-collection preference where supported. Offer a paid or zero-retention roster for sensitive sources. |
| F6 | **Resolved 2026-12-25 by #47 (class and code locations, no message).** An unexpected error returns a reference code and logs only that code. No exception type or traceback is kept anywhere, and access logging is off. | `agora/diagnostics.py:11-16,44-45`; `app.py:13` | Med | Confirmed | S | Log exception type and traceback to a local owner-only file keyed by the reference. Keep the response body as it is. |
| F7 | Routing documents have drifted. `docs/STATUS.md` still names `de73cc6` and a 2026-10-26 snapshot and never mentions PDF import, backup, bundle export, worksheet or prefilter. The "canonical" module map omits ten modules. The README quick start uses a private path. | `docs/STATUS.md:3,8`; `agora/AGENTS.md` (no entry for `pdf.py`, `pdf_worker.py`, `pdf_structure.py`, `backup.py`, `bundle.py`, `prefilter.py`, `free_walkthrough.py`, three `evaluation_answer_focus_*`); `README.md:57` | Med | Confirmed | S | Replace the STATUS header with current HEAD and a one-screen state. Add the ten modules. Have `scripts/check_agents.py` fail when a module is missing from the map. |
| F8 | The source limits exclude real documents: a PDF must be at most 16 KiB as a file, each source 16 KiB, 32 KiB in total, four sources. | `agora/sources.py:12-14`; `agora/pdf.py:17`; `agora/routes.py:81-82` | Med | Confirmed | M | Decide the target document size from the real use case. Raise the PDF file limit independently of the extracted-text limit, then add excerpt selection for long text. |
| F9 | Evaluation scaffolding dominates the codebase and has not produced a benefit result. 1.3k lines of M4 modules are unwired. | 12,779 of 19,430 backend lines; 66 of 126 test files; `docs/STATUS.md:293-316,326-331`; `agora/scheduling.py`, `resumable.py`, `registry.py`, `prefilter.py` | Med | Confirmed | M | Freeze it. Move frozen studies to an `evaluation/` package with its own test job so product CI drops from five minutes. Build no new study until F2 passes. |
| F10 | Every streamed chunk, including reasoning chunks, opens a connection, rewrites the whole answer and its FTS row, and commits, synchronously on the event loop. | `agora/service.py:772-776`; `agora/storage.py:57-62,1207-1258,349-365`; measured 2.3 to 2.5 ms per chunk | Low | Confirmed | S | Persist on a 250 ms timer and at the terminal event. Reuse one connection per run. |
| F11 | **Resolved 2026-12-24 by merging #44.** Low findings already fixed in PR #44: the database is created world-readable, `export.md` embeds raw model Markdown, the Telegram token is placed in a URL unchecked, restore accepts a database with foreign triggers. | `agora/storage.py:57` (measured mode `0644`); `agora/routes.py:409`; `notify.py:34-35`; PR #44 body | Low | Confirmed | S | Merge #44. |
| F12 | Loopback trust rests on the Host header and the bind address. The middleware never checks the peer address, and `app.py` exports `app` for `uvicorn app:app`, where `--host` is the operator's choice. | `agora/security.py:204,229-231`; `app.py:6-7` | Low | Confirmed | S | Reject requests whose `scope["client"]` address is not loopback. |
| F13 | The session token budget defaults to unlimited and is a soft threshold. The zero-price preflight exists only in the walkthrough profile. | `agora/security.py:102`; `agora/service.py:390-393`; `agora/free_walkthrough.py:36-67` | Low | Confirmed | S | Apply the price preflight in the standard profile. Set a non-zero default budget before any paid model joins the roster. |
| F14 | CI tests only Python 3.11. There is no linter, type checker or coverage figure. | `.github/workflows/ci.yml:19,45,64`; `AGENTS.md` ("No separate build, formatter or linter") | Low | Confirmed | S | Add 3.13 to the test matrix. Add `ruff check` with the default rule set. |
| F15 | The schema has no version. `user_version` stays 0, migrations run at every startup with no prior snapshot, and older code cannot detect a newer database. | `agora/backup.py:16-18`; `agora/storage.py:65-418` | Low | Confirmed | M | Set `user_version` after migrating. Refuse to open a newer database. Snapshot with `scripts/backup.py` before a version change. |
| F16 | `ollama` is pinned but never imported, and the legacy `OLLAMA_*` settings feed only a display label. | `requirements.txt:14`; `agora/config.py:48-49,118-119`; `agora/service.py:287` | Low | Confirmed | S | Remove the dependency and the legacy settings. |
| F17 | The public repo names the operator's credential store, its key count and four of the keys it holds, and commits local user paths in captures. | `docs/STATUS.md:415-417`; `captures/m1-1-security-2026-10-04/pytest.txt:7` | Low | Confirmed | S | Replace with placeholders (partly done in #44). |
| F18 | The app is not a package. `templates` and `notify` are root-level modules, so imports work only from the repository root. | `agora/routes.py:33`; `agora/security.py:21`; `agora/service.py:465`; no `pyproject.toml` | Low | Confirmed | M | Add a `pyproject.toml` and move both modules into `agora/`. |
| F19 | Bus factor is one, and the process record is larger than the product: 124 files under `docs/`, 137 under `captures/`, a 469-line status file. | `git log` (one author, two identities); file counts | Low | Confirmed | M | Keep a one-screen status. Move dated reviews and captures to an archive directory or a release asset. |

## Map

### Architecture

One process. `app.py` launches uvicorn on `127.0.0.1:8765`. `agora/application.py:17` composes the app: a `Runtime` (`service.py`) owns provider clients, the session scheduler and background tasks; a `Store` (`storage.py`) owns SQLite. Middleware order, outermost first: browser CSP (`browser.py`), safe errors (`diagnostics.py`), loopback boundary (`security.py`).

A run goes: classify (Herald) → round 1 members → Arbiter draft → peer vote → Moderator follow-up → round 2 → Arbiter final → convergence judge. Events stream as SSE for foreground runs. Background runs drain the same generator and persist only.

### Data model

SQLite at `agora.db`, with tables `sessions`, `responses`, `votes`, `usage`, an FTS5 table `search_docs` kept by triggers, and worksheet storage. Migrations are additive `ALTER TABLE` statements run in `db_init()` at startup. Trash is a soft `trashed_at` flag; nothing is physically deleted.

### Authentication and trust boundaries

There are no users. A random per-process capability protects every write and every non-public read. A browser obtains it from `GET /api/local-capability` with a custom header, which a cross-origin page cannot send without a CORS preflight that the app never answers. Any local process can obtain it; the code states that local processes are trusted (`agora/security.py:1-7`).

Untrusted inputs are the question, attached sources, PDFs, images, and all model output. Model output is rendered through DOMPurify under a CSP with `script-src 'self'`.

### External services

| Service | Use | Where |
|---|---|---|
| OpenRouter | Three council members | `agora/config.py:22` |
| Nous Portal | Three council members | `agora/config.py:21` |
| Telegram Bot API | Opt-in, fixed-text status only | `notify.py:34` |

### Environment variables

All are read in `Settings.from_env()` (`agora/config.py:89-126`) or `notify.py`, at startup only. Dotenv files may supply only the names in `DOTENV_ALLOWLIST` (`agora/config.py:29-42`).

| Variable | Read at | Purpose |
|---|---|---|
| `NOUS_API_KEY`, `OPENROUTER_API_KEY` | `config.py:79-86` via `provider_for` | Provider keys. Startup refuses if one is missing (`service.py:262-263`). |
| `AGORA_DB_PATH`, `AGORA_PORT` | `config.py:117,121` | Database path, port |
| `AGORA_CALL_TIMEOUT`, `AGORA_SESSION_TIMEOUT`, `AGORA_HEARTBEAT_INTERVAL` | `config.py:122-124` | Deadlines |
| `AGORA_MAX_ACTIVE`, `AGORA_MAX_QUEUED` | `config.py:125-126` | Session scheduler capacity |
| `AGORA_TELEGRAM_ENABLED`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_HOME_CHANNEL` | `notify.py:17,23-24` | Opt-in notification |
| `OLLAMA_API_KEY`, `OLLAMA_BASE_URL` | `config.py:118-119` | Legacy, effectively unused (F16) |
| `PYTHON_DOTENV_DISABLED` | `config.py:102` | Skips both dotenv files |

### Built, stubbed, dead

| State | What |
|---|---|
| **Built and wired** | Council orchestration, SSE, background jobs, history and full-text search, Markdown export, decision record, trash and restore, text and PDF sources, citation resolution, reader worksheet, loopback boundary |
| **Built, CLI only** | `scripts/backup.py`, `scripts/export_bundle.py`, `scripts/rehearse_migration.py`, `agora/free_walkthrough.py` |
| **Built, deliberately unwired** | `agora/scheduling.py`, `resumable.py`, `registry.py` (M4, on hold), `prefilter.py`, synthetic-only evaluation runners |
| **Dead** | `ollama` dependency and `OLLAMA_*` settings, unused `HTML`/`STATS_HTML` imports in `app.py:4`, `preview/redesign.html` |

## SDLC health

- **Tests.** 2,182 offline cases, no skips, enforced by `scripts/check_test_results.py`. They inject fake providers and temporary stores, so they prove contracts and refusals, not answer quality or live provider behavior. About half the files test evaluation machinery. 26 Chromium journeys cover the UI.
- **CI/CD.** Three jobs with actions pinned by commit SHA and read-only permissions. There is no deployment, which is correct for a loopback tool. Gaps are F3, F4 and F14.
- **Migrations and rollback.** Additive and idempotent, so a crash mid-migration heals on restart. Rollback is restore-from-backup, and `agora/backup.py` is careful. Gap is F15.
- **Error handling.** Disciplined: fixed error codes, no raw provider strings to the client, partial outcomes preserved. The cost is F6.
- **Observability.** Three log statements in the runtime path. The SQLite call ledger is the real record and it is good.
- **Type-safety escapes.** Zero `type: ignore`, `noqa` or `pragma: no cover` in `agora/`. No type checker runs, so that number says little.
- **Docs.** Extensive and precise about limits, but the routing documents are stale (F7).
- **Bus factor.** One (F19).

## Product

See `ROADMAP.md`. In short:

- **Blocking the goal:** F2 (never run live), F8 (real documents do not fit), F5 (privacy stance for the stated use case).
- **Improve:** timing and failure visibility per member during a run, since free tiers return 429s by the README's own account.
- **Feature candidates:** only one passes the "names a user and a reason" test, which is larger sources for the reported energy M&A reader. Everything else waits for a second user.
- **Cut or freeze:** further study protocols, M4 wiring, `prefilter.py`, the legacy Ollama path.
