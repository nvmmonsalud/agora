# Browser/privacy hardening and module extraction — 2026-10-22

Branch: `feat/agora-hardening-modules`. Base: `e501770` (384-test reliability integration).
Parallel browser, backend and privacy/CI worktrees were integrated locally by one
integrator. The only cherry-pick conflict preserved both runtime injection and
canonical external JavaScript test helpers.

## Delivered

- Exact local Marked 18.1.1, DOMPurify 3.4.17 and Highlight.js 11.12.0 assets;
  upstream archive integrity, licenses, SHA256 file manifest and audited lockfile.
- Canonical external UI JS/CSS and exact static allowlist; enforced header CSP
  denies inline scripts/handlers, remote scripts/connects, framing and objects.
  Sanitized model Markdown forbids media/images and unsafe links. Uploaded image
  previews remain supported. Existing inline styles remain a documented residual.
- Default-off Telegram with explicit opt-in and fixed plaintext terminal status;
  no prompt, answer, ID, URL or path is sent. Durable notification outcomes are
  disabled/sent/unavailable, separate from council outcomes. Historical outcomes
  remain unverified; migrations are additive and scratch-tested.
- Safe generic errors with correlation references and standard security headers;
  diagnostics/probes never print raw provider exceptions, prompts or key fragments.
- A 13-line launcher; explicit config, factory, Runtime orchestration, Store,
  routes, catalog and UI modules. Import does not load dotenv, open SQLite,
  construct a provider client or exit. Lifespan owns initialization/recovery and
  owned-client shutdown. Tests patch canonical injected owners.
- CI separates core and actual Chromium journeys, rejects skips, and performs
  strict Python/npm advisory and tracked-source secret scans. Pillow upgraded
  12.3.0→13.0.0 and certifi 2026.7.22→2026.10.19 after audit findings.

## Verification

- **428 core tests passed, zero skips/failures/errors**, Python 3.11, 12.73s.
- **6 actual Chromium journeys passed, zero skips/failures/errors**, 78.18s.
  Used installed Google Chrome through pinned Playwright 1.64.0, an ephemeral
  loopback Uvicorn server, injected fake providers, temporary SQLite and blocked
  external context requests. Exercised CSP/local assets, secondary pages,
  foreground curated councils, replay, closed background observer, malicious
  Markdown/CSP probes, upload preview and queue rejection/control recovery.
- Dependency compatibility: all 35 installed packages compatible.
- Strict PyPI advisory audit of the actual Python 3.11 environment: no known
  vulnerabilities found. npm lockfile audit: 0 vulnerabilities. Neither result
  establishes general vulnerability clearance or future advisory status.
- Tracked-source secret scan passed with an exact reviewed fixture/evidence
  allowlist; vendored third-party blobs are covered by integrity and advisory checks.
- Two independent read-only reviews found no High blockers. Additional gaps in
  error-response headers and separate notification outcomes were fixed and
  regression-tested. No tests use a live provider or Telegram transport.

Raw JUnit and screenshot evidence: [`captures/hardening-2026-10-22`](../../captures/hardening-2026-10-22).
The screenshot preserves the existing served design. CSP predicate errors found
in the initial Playwright harness were fixed using function predicates rather than
weakening script policy.

## Limits

Remote GitHub Actions has not executed because no push occurred. CI installs its
pinned Chromium build; the local actual-browser run used installed Google Chrome.
No live database migration, provider probe, Telegram send, merge or deployment was
performed. AGENTS.md remains unchanged; README/CLAUDE describe current ownership.
The app remains localhost-only and single-process, with soft budgets and explicit
usage uncertainty. Inline styles remain allowed for the existing layout.
