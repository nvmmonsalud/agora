# M3.3 provider readiness and merged-main acceptance

Base: merged `main` at `ddd273a` (evaluation budget #10 and answer workspace #11).
Branch: `feat/agora-provider-readiness`.

## Merged-main acceptance

- 646 offline core tests and 25 actual Chromium journeys passed without skips.
- Eight-case corpus check passed with zero model runs and no quality evaluation.
- Strict PyPI advisory audit and npm lockfile audit found no known vulnerabilities.
- Dependency compatibility and tracked-source secret checks passed.
- All providers were fake; databases and loopback servers were disposable.

GitHub main run [40042732744](https://github.com/nvmmonsalud/agora/actions/runs/40042732744)
did not start any jobs because the account reported failed payments or a spending
limit. This is an external CI gate, not a test result. No billing settings were
changed, no credits purchased, and no required check was bypassed.

## Implementation and verification

The frozen contract is [inspectable execution readiness](../milestones/2026-10-24-provider-readiness.md).
Implementation commit: `2f9c869`.

- Shared `execution_readiness` reports manifest claims separately from supplied
  execution dependencies, with stable blocker codes and required actions.
- The offline CLI supplies no approval, key or counters and always reports live
  execution disabled. Inspection creates no files, invokes no counter functions,
  and constructs no HTTP client. Mapping registries retain compatibility.
- The guarded constructor uses the same check and retains atomic exclusive
  directory creation, reservation accounting, and all submission gates.
- 17 readiness regressions cover registration, missing dependencies, tampering,
  zero-side-effect inspection, blocked construction, and an exclusive-path race.
- Final validation: **663 offline core tests and 25 Chromium journeys passed**,
  with zero skips. Compilation, corpus, diff, secret and compatibility checks
  passed. Runtime/browser dependency manifests were unchanged; strict PyPI and
  npm audits passed on the merged baseline.
- One browser rerun was interrupted during Chromium launch after a stall;
  the diagnostic rerun passed all 25 journeys in 37.11 seconds without a dump.
  Tests report an existing Starlette/AnyIO deprecation warning.
- The secret scanner flagged 24 SHA-256 evidence fields. Each exact finding was
  reviewed and allowlisted by filename/type/hashed value; no scanner exclusions
  were added. No credentials or private account evidence are committed.

JUnit evidence is under `captures/provider-readiness-2026-10-24/`. All model calls
were synthetic or absent. No inference, private account inspection, purchases,
Telegram messages, live database writes, or deployment occurred. AGENTS.md and
the application UI/security contracts remain unchanged.

## Independent review

GPT-6.1 Sol orchestrated two GPT-6 Luna workers for official provider research
and bounded implementation. Separate GPT-6.1 Sol reviewers inspected the fixed
`ddd273a...2f9c869` diff.

### Standards

Zero documented-standard violations or actionable baseline smells. The reviewer
independently matched all 24 allowlist additions to actual digest fields and
confirmed exact-value matching and unchanged scanner scope.

### Spec

Zero missing/incorrect requirements or scope creep. The reviewer independently
passed 105 focused tests and verified packet, plan and budget hashes, recorded
readiness, ordered disjoint scope coverage and the 13+91 call limits.

Remaining findings: **Standards 0; Spec 0**. Remote CI must clear before merge;
local acceptance does not replace the user's merge condition.

## Live milestones

The next execution milestones remain the separately approved 13-call canary and
91-call remaining comparison with independent semantic review. Draft preparation
does not complete either live milestone. Public provider documentation does not
establish an exact pre-submit cloud counter/chat template or reasoning-inclusive
output enforcement. Account/credit confirmation and exact ready-budget approval
also remain required. No broad implementation authorization substitutes for
these missing accounting contracts.

See [operator guidance](../provider-execution.md) and the preparation artifacts
under `captures/provider-readiness-2026-10-24/preparation/`. They contain no
execution approval or live quality evidence.
