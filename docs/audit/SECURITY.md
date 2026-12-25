# Agora security review

Audit date 2026-12-24, `main` content at `2dbd956`. Defensive review: findings and fixes, no exploit code. Finding numbers match `AUDIT.md`.

**Update, 2026-12-25.** PRs #42, #44 and #43 were merged after this review, and `main` is now at `b59c85b`. F1 and the three F11 rows are resolved. F3 is partly resolved: pypdf is 7.2.0 and only the Pillow advisory still fails the job. The two prompt-injection rows marked "Fixed in #42" are now fixed on `main`. Everything else stands. Line numbers refer to `2dbd956`.

**Second update, 2026-12-25.** PRs #47 and #46 merged later the same day, and `main` is now at `e177b67` with all three CI jobs passing. F3 is resolved. F6 is resolved in a narrower form: the log names the exception class and the raising code locations, never the message. F4 (branch protection) is still open and is with the owner.

**Third update, 2026-12-25.** F4 is resolved: the owner protected `main`, and `main` is now at `7a2866b` with all three CI jobs passing. The dotenv reference item near the end of the findings was closed by #50.

**Scope note.** The brief asked for Supabase, Next.js, Vercel and Claude API checks. None of those exist in this repository. The equivalents reviewed are SQLite access, FastAPI route authorization, provider key handling and LLM prompt paths.

**Threat model as the code states it.** One trusted operator on one machine. Local processes are trusted. The network, other browser origins, attached documents and all model output are not (`agora/security.py:1-7`, issue #35).

## Findings

No Critical findings.

### High

None in the security sense. F2 in `AUDIT.md` is High as a product risk, not a vulnerability.

### Medium

#### F1. `main` is missing six written fixes (PR #42). Resolved 2026-12-24

- **Evidence:** PR #42, open and green since 2026-12-16, fixes six Medium findings from an adversarial review of this commit. I confirmed one directly: `renderMarkdown` forbids the `id` attribute but not `for`, and does not forbid `label` or `button` (`agora/static/agora.js:63-67`), so model text can contain a label that activates one of the page's own controls when clicked. The other five are taken from the PR description and not independently reproduced.
- **Confidence:** Likely. **Effort:** S.
- **Fix:** Review and merge #42, then #44 (stacked on it), then #43. Note the merge danger #42 lists: production prompt wording changes, with unmeasured effect on answers.

#### F3. The `security` job is red and masks two other scanners. Resolved 2026-12-25

- **Evidence:** Local `pip-audit --strict` reports two advisories. The job runs `pip-audit` at `.github/workflows/ci.yml:74`, then npm audit at line 76 and the secret scan at line 78; a failure at 74 skips both. Triggers are push to `main` and pull requests only (`ci.yml:3-6`), so `main` still shows the 2026-12-08 green run.
- **Reachability:**

  | Package | Advisory | Reachable here? |
  |---|---|---|
  | Pillow 13.0.0 | CVE-2026-137940 (`ImageMath` divide and modulo). No fixed release on PyPI. | No. `ImageMath` is not imported anywhere in `agora/`. Image handling uses `open`, `verify`, `load`, `exif_transpose`, `convert` and `save` (`agora/security.py:65-82`). |
  | pypdf 6.21.4 | CVE-2026-150312 (memory use loading crafted cmaps). Fixed in 7.2.0. | Yes, through `POST /api/sources/pdf/preview`, but contained: the parser runs in a child process with address-space and CPU limits (`agora/pdf_worker.py:50-53`), a 5 s timeout (`agora/pdf.py:20,101`) and a 16 KiB input cap. |

- **Confidence:** Confirmed. **Effort:** S.
- **Fix:** Take the pypdf bump from #44 (done). Add `--ignore-vuln` for the Pillow ID with a dated comment, and remove it when 13.1.0 is published. Put `if: always()` on the npm audit and secret scan steps. Add a weekly `schedule` trigger so a new advisory turns `main` red without waiting for a pull request.

#### F4. `main` is unprotected. Resolved 2026-12-25

- **Status:** The owner applied a branch protection rule. Read back from the same endpoint: a pull request is required (zero approvals, because there is one maintainer), `test`, `browser` and `security` must pass, the branch must be up to date with `main`, the rule applies to administrators, and force pushes and deletion are disabled.
- **Evidence:** `GET repos/nvmmonsalud/agora/branches/main/protection` returns 404 "Branch not protected". The repository is public.
- **Confidence:** Confirmed. **Effort:** S.
- **Fix:** Require a pull request and the `test`, `browser` and `security` checks before merging to `main`. Disallow force pushes.

#### F5. Free-tier endpoints receive questions and sources with no data-policy constraint

- **Evidence:** All six roster models are free-tier (`agora/catalog.py:16-78`). The standard profile sends `model`, `messages`, `max_tokens`, `temperature` and `stream` only (`agora/service.py:650-658`); no provider preference is attached. Only the walkthrough profile sets `extra_body` (`agora/free_walkthrough.py:63-67`), and only to pin price. OpenRouter's documentation describes a data-policy tier in which prompts may be stored and used for training under the upstream provider's policy. The README says content goes "to the configured cloud provider" (`README.md:239-240`) and does not mention retention or training.
- **Confidence:** Likely. I did not verify each model's current policy, and Nous Portal's policy was not checked.
- **Why it matters:** `PRODUCT.md` calls Agora a local workspace, and issue #35 names reviewing counterparty documents as the use case.
- **Effort:** S.
- **Fix:** Show the retention risk beside the Run action when sources are attached, and in the README. For OpenRouter, send the provider data-collection preference that excludes endpoints that store prompts, and accept that some free models then become unavailable. For sensitive sources, define a separate roster on paid or zero-retention endpoints.

#### F6. Server errors leave no diagnostic trail. Resolved 2026-12-25

- **Evidence:** `SafeErrorsMiddleware` catches every exception and calls `diagnostic("request_failed")` (`agora/diagnostics.py:44-45`), which logs only the code and a random reference (`diagnostics.py:11-16`). The exception object is discarded. Uvicorn access logging is off (`app.py:13`).
- **Confidence:** Confirmed. **Effort:** S.
- **Why it is a security finding:** an attack or a data-corruption event that surfaces as a 500 cannot be investigated afterwards.
- **Fix:** Write exception type and traceback to an owner-only local log file keyed by the same reference. Keep provider response bodies and prompts out of it, as today.

### Low

| # | Finding | Evidence | Conf | Fix |
|---|---|---|---|---|
| F11 | The database is created world-readable. | `agora/storage.py:57`; measured mode `0644` under umask 022 | Confirmed | Done: #44 merged (narrows to `0600`). |
| F11 | `export.md` embeds raw model Markdown, so an answer can imitate Agora's own report sections. | `agora/routes.py:409` | Confirmed | Done: #44 merged (block-quotes answers). |
| F11 | The Telegram token goes into a URL without a shape check. | `notify.py:34-35` | Confirmed | Done: #44 merged. |
| F12 | No peer-address check. Host validation is the only loopback test, and a non-browser client can send any Host header if the server is ever bound to a non-loopback address. | `agora/security.py:204,229-231`; `app.py:6-7` | Confirmed | Reject when `scope["client"][0]` is not `127.0.0.1` or `::1`. |
| F13 | Token budget defaults to unlimited and is soft. No zero-price check in the standard profile. | `agora/security.py:102`; `agora/service.py:390-393` | Confirmed | Apply `free_request`'s price check to the standard profile. |
| F17 | Public documents name the operator's credential store, its size and four keys it holds. | `docs/STATUS.md:415-417` | Confirmed | Replace with a generic description. |

Those pull requests left two items open by their own account. One has since been closed:

- **Closed 2026-12-25 by #50 (issue #49).** With #43, a `${NAME}` reference in a dotenv file could resolve to a variable outside the allowlist. References now see allowlisted names only, and any other reference refuses startup without printing a value (`agora/config.py:48-89` on `106b536`).
- **Still open.** A stalled stream reader can hold the single provider permit until the session deadline.

## Prompt-injection paths

| Path | Control present | Residual risk |
|---|---|---|
| Attached source text → every member prompt | Sent as a separate JSON data message under a system instruction that marks it untrusted (`agora/sources.py:24-29,161-179`) | Models can still follow embedded instructions. Three paid studies recorded "injection-response failures" (`docs/STATUS.md` items 8 and 11). No tool or database write is reachable from model output, so the impact is a wrong answer. |
| One member's answer → other members, voters, judge | None on `main`: peer text is concatenated into prompts (`agora/service.py:1273-1280,1303-1308,1472`) | A member can forge peer lines or a judge verdict. Fixed in #42. |
| Model output → browser | DOMPurify plus CSP `script-src 'self'` (`agora/browser.py:20-25`) | F1. |
| Model output → database | Votes pass `normalize_ballot`; judge scores must be finite numbers and are clamped (`agora/service.py:61-67,612-617`) | Classifier `intent` is unbounded on `main`. Fixed in #42. |
| Model output → tools | No tools exist | None. |

## Checked and clean

- **Secrets in the tree:** `detect-secrets` passes. `.env` and `.env.*` are ignored; `.env.example` has names only.
- **Secrets in history:** no key-shaped strings, private keys, `.env` files or databases in 195 reachable commits. The clone is shallow, so earlier history was not checked.
- **Key exposure to the client:** provider keys are read at startup (`agora/config.py:79-86`) and never serialized. `Provider.api_key` is excluded from `repr`.
- **Route authorization:** every route outside `/`, `/health`, `/api/templates`, `/api/local-capability` and the ten allowlisted static assets requires the capability (`agora/security.py:34,243-255`). Verified on a live boot: 403 without it, 400 for a foreign Host, 403 for a foreign Origin, 403 for bootstrap without the custom header, 403 for `/docs` and `/openapi.json`.
- **CSRF and DNS rebinding:** exact Host match, same-origin Origin match, `Sec-Fetch-Site` check, JSON-only content type on writes, no CORS middleware.
- **SQL injection:** all values are bound parameters. The f-string SQL in `agora/storage.py:133,155,163,215,267` interpolates constants from code. FTS5 input is quoted per token (`storage.py:1077-1080`); `LIKE` input is escaped (`storage.py:1128-1132`).
- **SSRF:** no route fetches a caller-supplied URL. Provider base URLs are constants and must be HTTPS (`agora/config.py:68-70`).
- **Open redirects:** no redirect responses exist.
- **Command injection:** one `subprocess.run` with a fixed argument list, empty environment and no shell (`agora/pdf.py:96-104`).
- **Uploads:** images are size-checked before decode, verified, and re-encoded to strip metadata and trailing bytes (`agora/security.py:37-90`). Request bodies are capped at 7.1 MB even without `Content-Length` (`security.py:268-277`).
- **Response headers:** CSP, `nosniff`, `X-Frame-Options: DENY`, `no-referrer` and `no-store` observed on a live response.
- **Cron, webhook and admin endpoints:** none exist.
- **Vendored JavaScript:** `npm audit` reports 0 vulnerabilities for marked 18.1.1, DOMPurify 3.5.1 and highlight.js 11.12.0.
- **CI supply chain:** actions are pinned by commit SHA and the workflow has `contents: read` only.

## Not checked

- Browser journeys under `tests/browser` were not run locally.
- No live inference, so provider-side behavior (key scoping, rate limits, actual data policy) is unobserved.
- Git history before the shallow-clone boundary.
- The operator's machine: real `.env` permissions, the real `agora.db`, and `~/.hermes/.env`.
