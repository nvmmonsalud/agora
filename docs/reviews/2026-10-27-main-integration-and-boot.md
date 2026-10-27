# Main integration and boot check, 2026-10-27

Records what landed on `main` today, what was measured, and what remains unverified.
Nothing here is a quality claim about the council: no provider was called and `M4` stays
hold.

## What merged

| PR | Change | Merge commit | Hosted CI |
| --- | --- | --- | --- |
| #19 | Refuse expired provider sends after the journal write | `cfd95ed` | pass |
| #20 | Move pinned actions off Node 20 runtimes | `9a74905` | pass |
| #21 | Stop running the suite twice per PR commit | `ab13924` | pass |
| #22 | Offline prompt-only candidate and its corpus | `6ee5278` | pass |
| #23 | M4 registry, scheduler, resumable observation | `722b249` | pass |

Final `main`: `722b249`.

## Local verification on `main`

```
./.venv/bin/python -m pytest --ignore=tests/browser \
  --junitxml=final-main.xml -o addopts= -q
→ 1801 passed, 1 warning, 120.03s
→ check_test_results.py: 1801 test cases executed without skips
```

```
check_agents      ok (8 roles, guidance paths, instruction sizes)
check_evaluation  ok
check_prompt_only_corpus ok
check_security    Secret scan passed
```

The expiry fix was additionally reproduced against its parent before merging: rebuilding
`de73cc6` with only its tests gave **15 failed / 113 passed**, every failure an expiry
case, so those tests fail on the old code rather than passing on both.

## Boot check

The suite injects fake runtimes, so it does not prove the application starts. Started the
real entry point on the configured loopback port, probed, then stopped it.

| Probe | Result | Reading |
| --- | --- | --- |
| listener on `127.0.0.1:8765` | up | boots from the merged tree |
| `GET /` | 200 | council UI serves |
| `GET /api/local-capability` with `X-Agora-Bootstrap: 1` | 200 | capability handshake alive |
| `GET /api/quota` with no capability | 403 | boundary refused an unauthenticated read |
| `POST /api/run` with `Origin: https://evil.example` | 403 | foreign origin refused before side effects |
| `GET /stats` with no capability cookie | 403 | expected; the UI handshake issues the read-only cookie |

Shutdown left **zero listeners** and no `app.py` process. No body was inspected and no
credential was printed; the probe used status codes only.

## Hosted CI after the billing fix

Before the owner fixed billing, every job died in two seconds with:

> The job was not started because recent account payments have failed or your spending
> limit needs to be increased.

That is a runner refusal, not a test failure, and the earlier red checks on #19 should be
read that way. After the fix, jobs executed: security ~31s, test ~3m26s, browser ~4m01s on
#19; equivalent passes on #20-#23.

## CI cost

The workflow triggered on both `push` and `pull_request` with no branch filter, so every
branch commit ran all three jobs twice. `push` is now limited to `main`. Measured on #21:
one run instead of two, same three jobs, no step skipped.

## Remote cleanup

Twenty branches whose tips were fully contained in `main` were deleted; `main` is the only
remaining remote branch and the only local branch. Every key commit was checked with
`git merge-base --is-ancestor` against `origin/main` before deletion, so no commit became
unreachable.

## Limits, stated plainly

- **`M4` remains hold.** M4.1-M4.3 are unwired offline modules. `agora/registry.py`,
  `scheduling.py` and `resumable.py` prove routing, admission and no-duplicate-paid-work.
  They prove nothing about latency, quality or cost, which is what the gate is about.
- **The prompt-only candidate is narrowed** to qualification retention and citation
  coverage by
  [the scope decision](../plans/2026-10-27-prompt-only-instrument-scope-decision.md). The
  other four dimensions must be reported as not measured.
- **No live inference ran**, before or after this integration. The demo walkthrough in
  `DEMO.md` spends real provider quota (~15 calls) and was not exercised here.
- **The boot check is a smoke test**, not a browser journey. Actual Chromium coverage is
  the 25 browser tests, which pass in CI and locally.
