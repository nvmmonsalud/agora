# Agent setup acceptance — 2026-10-25

Base: `5c4cf64`, branch `feat/agora-remediation-validation`, primary checkout.
Setup is an uncommitted local overlay. The Orca bunyip worktree and merged main
remain at `ddd273a`; no checkout was merged or advanced as part of setup.

## Delivered

Eight project-scoped roles separate protocol, execution controls, evidence,
grounding, runtime/records, UI, independent code review and independent semantic
review. Sol coordinates/reviews, Luna implements, with at most two concurrent
subagents. Shared root/nested instructions, a canonical backend source map,
CLAUDE entry point, current-status index, reading map and workflow require a
preparation record before implementation. Every task carries explicit ownership,
contracts, checks and action limits. Code review runs as separate Standards and
Spec sessions; semantic review is independent of implementation and generation.

The standard-library checker validates TOMLs, role models, required reading,
local references and repository instruction sizes without starting the app,
loading credentials or contacting a provider. Six regression tests include
missing roles, malformed TOML, omitted reading, broken links and disabled agents.
Production/evaluation code and frozen experiment artifacts are unchanged.

## Verification

- Final core suite: **838 passed**, zero failures/errors/skips, 22.86 seconds.
- Actual Chromium journeys: **25 passed**, zero failures/errors/skips, 30.25 seconds.
- Configuration tests: **6 passed**, included in the final core total.
- Eight-case offline corpus check passed with zero model runs/quality evaluation.
- Agent checker, Python compilation, diff whitespace check, tracked-source secret
  scan and installed dependency compatibility check passed (61 packages).
  A separate explicit scan includes all untracked setup files and found no secrets;
  new files also passed whitespace checks.
- Both suites report one existing Starlette/AnyIO deprecation warning.

The first browser attempt produced 25 setup errors because Playwright's matching
Chromium executable was absent. Installing the pinned environment's Chromium
1248 repaired that prerequisite; all journeys passed on the actual rerun. No
application/test assertions were loosened and no running live app was used.

JUnit files are retained locally at:
- `/private/tmp/agora-agent-setup-core-final-20261025.xml`
- `/private/tmp/agora-agent-setup-browser-final-20261025.xml`
- `/private/tmp/agora-agent-setup-config-20261025.xml`

Both final JUnit reports passed the repository's no-empty/no-skip validator.
Compact results: [acceptance.json](../../captures/agent-setup-2026-10-25/acceptance.json).

## Native Codex discovery

Installed `codex-cli 0.164.0` accepted project settings via app-server
`config/read` with strict configuration enabled: Sol/high, agents enabled,
concurrency two, no warnings. An initialization/config read makes no model request.

`codex -C <checkout> debug prompt-input` rendered the actual model-visible prompt
without inference. It contained root guidance and all eight custom role names
and exact descriptions. Repeating from `<checkout>/tests/browser` confirmed the
root, tests and browser instruction chain and the same eight discovered roles.
Only structural summaries were retained; personal prompt context was not saved.
The installed debug command does not accept `--strict-config`; strict config
validation and prompt rendering were therefore separate checks.

This confirms native discovery, not actual configured-role model execution,
instruction obedience or permission isolation. Agent permissions inherit from
the parent. Definitions follow the official [custom-agent schema](https://learn.chatgpt.com/docs/agent-configuration/subagents#custom-agents)
and [instruction discovery](https://learn.chatgpt.com/docs/agent-configuration/agents-md).

## Independent local review

Separate GPT-6.1 Sol Standards and Spec sessions reviewed the complete setup
overlay against repository instructions, the proposed setup and current V3/V2
contracts. **Standards: 0 actionable findings; Spec: 0 actionable findings.**
Standards independently ran the checker and all six configuration tests; Spec
performed static review. Reviewers did not duplicate the full application suite,
inspect private experiment evidence, run inference or claim formal PR clearance.

## Remaining gates

Agent setup is locally accepted for the next explicitly scoped V3 preparation
slice. No V3 inference, private baseline reaudit, new semantic verdict, billing
change, live DB write, commit, publication, merge or deployment was performed.
V1/V2 history, consumed grants, production legacy policies and M4 hold remain.
Live V3 still requires the exact registered profile, fresh evidence and exact
13-call approval; remaining 91 calls require valid independent canary acceptance
and a separate approval. Formal CI/PR checks remain deferred to November 2026.
