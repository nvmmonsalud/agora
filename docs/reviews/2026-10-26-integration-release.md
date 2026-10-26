# Evaluation stack integration candidate

Date: 2026-10-26. Base `origin/main` (`ddd273a`), implementation HEAD `5c4cf64`
plus the preserved overlay. Current user authority: proceed, run checks and merge
into main. This supersedes the earlier November merge deferral for this candidate;
no provider inference, billing change, migration or deployment is authorized.

## Scope and behavior

Integrates the existing readiness/evidence/conditional-Free/V2/V3 commit stack,
V4 qualification and V5 answer-focus controls, offline diagnostics, monotonic
simulation, structured response prototype/registration/offline protocol/durable
simulation, project agent guidance and historical redacted study summaries.
Production keeps legacy policies; historical registrations, grants and failure
gates remain intact. All prior live grants are consumed. V5 confirmation and M4
remain held; the frozen structured study is blocked on its cloud format route.

The [new feasibility proposal](../plans/2026-10-26-structured-route-treatment-feasibility.md)
recommends a separately versioned offline prompt-only JSON design as the next slice.
It introduces no implementation, case reuse, capability claim or execution authority.

## Publication audit

A separate read-only Luna audit inspected the aggregate manifest, public capture
shapes, exact secret allowlist and workflow publication effects. No likely live
credentials, database/backups, raw provider journals or deployment workflow were
found. Two new private home/archive references in V3 narrative reports were
replaced with evidence-retention descriptions; private artifacts and frozen
registrations were untouched. Existing main-branch historical test captures were
not rewritten. Temporary test-report/example paths are local reproducibility
references, not exposed private contents or executable grants.

## Verification and review

Fresh checks and independent fixed-diff review results are recorded below before
publication. Tests use injected providers and disposable databases; they establish
exercised behavior, not real provider compatibility, semantic benefit or cash bounds.

- Node24 executed JavaScript checks in the core suite.
- Agent configuration, historical evaluation corpus and structured registration pass.
- 25 Chromium journeys pass without skips; the first sandbox attempt could not bind
  a loopback fixture socket, then the permitted fixture-only rerun passed.
- Python and npm advisory scans report no known vulnerabilities; installed package
  compatibility passes. The first uv invocation hit a cache sandbox restriction;
  rerunning with a writable temporary cache passed.
- Hosted historical checks failed before any job steps: GitHub reports recent
  account payments failed or spending limits need increasing. No billing setting
  was changed, and this is not a code-test failure or a passing hosted check.
- Final corrected offline core: 1,351 passed without skips (one upstream deprecation
  warning); the earlier pre-correction run passed1,348.
- Complete staged-source secret scan passes; separate Standards/Spec reviews
  independently reproduced closure of both V4 findings; neither reports an
  outstanding actionable finding on the corrected candidate. Standards ran42
  focused cases; Spec ran134 focused/boundary/integration cases, all without skips.
  These are local source reviews, not formal GitHub approvals.

## Integration corrections

Both independent reviews reproduced a V4 mutable-input gap: a retained budget
could be changed and resealed during control transport, redirecting the later
qualification child away from the approved lease. The runner now snapshots the
study, budget and optional prior-screen evidence before guards or awaits, matching
V5's existing detachment. Two regressions mutate the caller's budget or study and
require the original identities, directory and validated evidence to remain intact.

Review also confirmed V4's generic exporter created0644 files under private0700
directories. The V4 runner now exclusively creates all four evidence files0600
and fsyncs writes using a private exporter; historical general export behavior and
frozen registrations are unchanged. An explicit umask022 test checks both variants.
The 42-test focused V4/V5 provider/evidence run passes without skips. These fixes
change future guarded V4 behavior; no historical private files or evidence are
modified, and no new grant or actual execution follows.

Commands (offline, except public dependency advisory retrieval):

```sh
./.venv/bin/python -m pytest --ignore=tests/browser --junitxml=/private/tmp/agora-merge-core-final-20261026.xml
./.venv/bin/python scripts/check_test_results.py /private/tmp/agora-merge-core-final-20261026.xml
./.venv/bin/python -m pytest tests/browser --junitxml=/private/tmp/agora-merge-browser-20261026.xml
./.venv/bin/python scripts/check_test_results.py /private/tmp/agora-merge-browser-20261026.xml
./.venv/bin/python -m scripts.check_agents
./.venv/bin/python -m scripts.check_evaluation
./.venv/bin/python -m scripts.check_structured_study
./.venv/bin/python scripts/check_security.py
UV_CACHE_DIR=/private/tmp/agora-uv-cache uv pip check --python .venv/bin/python
./.venv/bin/python -m pip_audit --vulnerability-service pypi --strict
npm audit --package-lock-only --audit-level=low --prefix agora/static
git diff --cached --check
```

## Remaining gates

This report is a checked integration record, not formal hosted CI clearance.
Repository publication/merge state is recorded in the PR and final handoff. No
live quality, account readiness, provider schema enforcement, funding guarantee,
confirmation advancement or M4 release is established. Next is the separate
offline candidate design, followed by scoped implementation and independent review.
