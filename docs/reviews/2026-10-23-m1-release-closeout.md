# M1 release candidate closeout — 2026-10-23

PR: https://github.com/nvmmonsalud/agora/pull/4 (unmerged).
Candidate: `2f0eec0d2ba2ce261bd255c080f5106c6d7325b2`.

- GitHub push and PR workflows both passed core, actual Chromium and security jobs.
  PR run: https://github.com/nvmmonsalud/agora/actions/runs/39901269824 .
- Read-only SQLite backup/migration/restore rehearsal of the existing local DB
  passed: 26 sessions, 142 responses, 159 usage rows, 46 votes. Original columns
  and rows survived additive migration twice; restored logical content matched;
  integrity checks returned `ok`. Source connected with `mode=ro/query_only`;
  migration/restore occurred only in disposable private temporary copies.
- Authorized live gateway smoke passed: two requests to the configured Ollama
  service using Seer, synthetic prompts, 64 output tokens/request, zero retries.
  Streaming and nonstreaming returned visible answers. Two ledger entries and
  40 recorded tokens matched session totals; zero unknown-usage calls.
  This is gateway/connectivity evidence, not a complete live council evaluation.
- No live schema migration, Telegram notification, merge or deployment occurred.
  Credentials, prompts and model answers are absent from stored smoke evidence.

The closeout helper and its regression tests are added after the candidate above;
remote CI must also pass on the PR's resulting head. User review remains the gate
for merging and choosing when to upgrade the running local application's DB.
