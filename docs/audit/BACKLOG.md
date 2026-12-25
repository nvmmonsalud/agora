# Agora backlog

Issue-ready tickets in priority order. Finding numbers refer to `AUDIT.md`. Estimates: S under a day, M a few days, L a week or more.

## Now

### 1. Merge PR #42 (six Medium security fixes). Done 2026-12-24

- **Why:** `main` still lets model output activate page controls, leaves sessions stuck in `running` on a malformed classifier reply, and lets one member forge peer lines and the consensus score. The fix has been green since 2026-12-16. (F1)
- **Acceptance criteria:**
  - #42 is reviewed against its listed merge dangers and merged.
  - A fresh `main` run passes `test` and `browser`.
  - `renderMarkdown` output for `<label for="go">x</label>` contains no `for` attribute.
- **Estimate:** S

### 2. Unblock the `security` CI job. Done 2026-12-25 (#44, #47, #46)

- **Why:** The job fails on every new run, and the failure skips the npm audit and the secret scan. (F3)
- **Acceptance criteria:**
  - pypdf is 7.2.0 or later.
  - CVE-2026-137940 is ignored in `pip-audit` with a comment giving the date and the removal condition (Pillow 13.1.0 published).
  - The npm audit and secret scan steps have `if: always()`.
  - The workflow has a weekly `schedule` trigger.
  - A run on `main` is green.
- **Estimate:** S

### 3. Merge PR #44, then PR #43. Done 2026-12-24; follow-up filed as #49 and fixed by #50 on 2026-12-25

- **Why:** They close the Low findings (database file mode, export quoting, Telegram token shape, restore trigger check) and the dotenv precedence bug. (F11)
- **Acceptance criteria:**
  - Both merged, with `main` merged into #44 first if #42 was squashed.
  - A newly created `agora.db` has mode `0600`.
  - The follow-up in #44's "Not in this PR" (allowlist `${NAME}` references) is filed as its own issue. Done: issue #49, closed by #50.
- **Estimate:** S

### 4. Protect `main`. Done 2026-12-25 by the owner, with "up to date" also required

- **Why:** The repository is public and `main` accepts direct and force pushes, so CI is advisory. (F4)
- **Acceptance criteria:**
  - `main` requires a pull request and passing `test`, `browser` and `security` checks.
  - Force pushes and deletion are disabled.
- **Estimate:** S

### 5. Log server errors locally. Done 2026-12-25 (#47), as class and code locations in the existing log, not a traceback file

- **Why:** A 500 returns a reference code, but nothing records what failed. The first live run needs this. (F6)
- **Acceptance criteria:**
  - An unhandled exception writes its type and traceback to an owner-only log file under the reference shown to the client.
  - The log contains no prompt text, provider response body or key.
  - The HTTP response body is unchanged.
  - A test forces an exception and asserts both properties.
- **Estimate:** S

### 6. Run the council live on the current roster and record it

- **Why:** The roster changed on 2026-10-30 and has never been run. Serialized calls with 8,000-token budgets may not fit the 900 s deadline. (F2)
- **Acceptance criteria:**
  - With fresh execution approval, the default council and each of the five templates run twice, once foreground and once background.
  - A dated review records terminal status, per-member elapsed time, 429 count and total time for each run.
  - Each run that does not end `completed` has a ticket naming its cause.
  - `docs/STATUS.md` no longer lists the live run as open.
- **Estimate:** S, plus waiting time

## Next

### 7. State and constrain the provider data policy

- **Why:** Sources go to free-tier endpoints that may retain or train on prompts. The product calls itself local, and the use case includes counterparty documents. (F5)
- **Acceptance criteria:**
  - The README and the UI, beside the Run action when a source is attached, say that content leaves the machine and may be retained by the provider.
  - Requests to OpenRouter carry the provider data-collection preference that excludes endpoints that store prompts, behind a setting that defaults on.
  - The request snapshot stored in provenance shows the preference.
  - Nous Portal's policy is checked and recorded with a date.
- **Estimate:** S

### 8. Raise source limits to fit a real document

- **Why:** A PDF must be at most 16 KiB as a file, which excludes nearly every real one. (F8)
- **Acceptance criteria:**
  - The PDF file-size limit is separate from the extracted-text limit and set from a named target document.
  - The worker's address-space, CPU and time limits still hold, and the existing PDF adversarial tests pass.
  - The UI shows how much of the source budget each attachment uses.
  - A browser journey attaches a PDF over 16 KiB and reaches resolved citations.
- **Estimate:** M

### 9. Refuse non-loopback peers

- **Why:** The Host header is the only loopback test. If the server is ever bound elsewhere, a client can supply the expected Host. (F12)
- **Acceptance criteria:**
  - `LocalBoundaryMiddleware` rejects a request whose peer address is not `127.0.0.1` or `::1`, before any other processing.
  - A test sends a correct Host from a non-loopback `scope["client"]` and receives 403.
  - Existing boundary tests pass unchanged.
- **Estimate:** S

## Later

### 10. Refresh the routing documents and enforce the module map

- **Why:** Agents are told to route work from `docs/STATUS.md` and the "canonical" module map. Both are stale. (F7)
- **Acceptance criteria:**
  - `docs/STATUS.md` opens with the current HEAD and a state summary of at most 40 lines. The dated narrative moves to an archive file.
  - `agora/AGENTS.md` has an entry for every `agora/*.py` module.
  - `scripts/check_agents.py` fails when a module has no entry.
  - The README quick start uses a relative path.
- **Estimate:** S

### 11. Separate evaluation code from the product

- **Why:** Two thirds of backend code and half the test files serve frozen studies, and product CI takes five minutes because of it. (F9)
- **Acceptance criteria:**
  - Evaluation modules live in their own package and are moved without content edits.
  - `scripts.check_evaluation` and `scripts/replay_v3_archive.py` produce identical output before and after.
  - CI has a separate evaluation job, and the product test job finishes in under two minutes.
- **Estimate:** M

### 12. Throttle streamed-answer persistence

- **Why:** Every chunk rewrites the full answer and its search row and commits on the event loop: 2.3 to 2.5 ms per chunk, quadratic in answer length. (F10)
- **Acceptance criteria:**
  - A running answer is persisted at most four times a second and always at its terminal event.
  - A cancelled run still stores the text received so far.
  - The lifecycle and partial-outcome tests pass.
- **Estimate:** S

### 13. Add a schema version

- **Why:** Older code cannot tell that a database is newer, and migrations run with no snapshot. (F15)
- **Acceptance criteria:**
  - `db_init` sets `PRAGMA user_version` after migrating.
  - Startup refuses a database whose version is higher than the code supports, with a clear message.
  - `agora/backup.py` accepts the new version.
- **Estimate:** M

### 14. Apply the price preflight and a default budget in the standard profile

- **Why:** The only cost control on standard runs is the `:free` suffix in a model id. (F13)
- **Acceptance criteria:**
  - Standard runs refuse a model whose catalog price is non-zero unless a setting allows paid models.
  - When paid models are allowed, `max_session_tokens` has a non-zero default.
- **Estimate:** S

### 15. Remove the legacy Ollama path

- **Why:** The dependency is installed and audited but never imported. (F16)
- **Acceptance criteria:**
  - `ollama` is gone from `requirements.txt`.
  - `OLLAMA_*` is gone from `Settings`, the dotenv allowlist and `.env.example`.
  - `uv pip check` and the full suite pass.
- **Estimate:** S

### 16. Add lint and a second Python version to CI

- **Why:** CI tests 3.11 only and nothing checks for unused imports or undefined names. (F14)
- **Acceptance criteria:**
  - The test job runs on 3.11 and 3.13.
  - `ruff check` with default rules runs in CI and passes.
- **Estimate:** S

### 17. Remove operator details from public files

- **Why:** The public repository names the operator's credential store, its key count and four keys in it, and commits local user paths. (F17)
- **Acceptance criteria:**
  - `docs/STATUS.md` describes the fallback store generically.
  - No tracked file contains an absolute home-directory path.
  - A check in `scripts/check_security.py` fails on a new one.
- **Estimate:** S

### 18. Package the application

- **Why:** `templates` and `notify` are root-level modules, so the app imports only from the repository root. (F18)
- **Acceptance criteria:**
  - A `pyproject.toml` declares the project and pinned dependencies.
  - `templates` and `notify` live under `agora/`, with template and member ids unchanged.
  - The app starts from any working directory.
- **Estimate:** M
