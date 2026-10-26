# Agora agent workflow

This is the working agreement for implementation and review in Agora. The
current milestone and its exact contract take precedence over this general
workflow. Begin with the [reading map](reading-map.md).

## Roles and authority

- **Sol coordinator / integration reviewer:** GPT-6.1 Sol owns preparation,
  contract checks, task boundaries, integration order, conflict resolution,
  final offline validation, and the integration review. Sol keeps the shared
  interface coherent and reports what was and was not verified.
- **Luna implementation workers:** GPT-6 Luna workers take bounded tasks with
  explicit file ownership and acceptance checks. They return a reviewable diff
  and handoff; they do not integrate each other's changes or expand scope.
- **Sol Standards review:** an independent local review against repository
  instructions, security and safety requirements, project conventions, and
  applicable standards. It is separate from implementation and from the formal
  PR process.
- **Sol Spec review:** an independent local review against the frozen product,
  milestone, protocol, and acceptance contracts. It is separate from
  implementation and from the formal PR process.
- **Code review:** use `agora_code_reviewer` for an independent implementation
  review after a worker's change is ready. The reviewer reports findings and
  evidence; the coordinator decides integration.
- **Semantic review:** use `agora_semantic_reviewer` only for an independent
  assessment of actual captured answer and source artifacts. It reads the
  exact selected answer and normalized source text, records literal quote
  anchors for both, and assesses the frozen dimensions. It must not invent
  scores, infer source support from citation resolution, or treat attestation
  and matching quotes as proof of correctness or reviewer independence.

The local Standards and Spec reviews are not formal GitHub checks or formal PR
reviews. Those formal checks and reviews are deferred to the November release
gate; do not describe a local review as clearing that gate.

## Prepare before delegating or editing

1. Confirm the repository root, current branch, `HEAD`, worktree state, and
   intended base. Do not assume a branch or clean tree from an earlier session.
2. Read root `AGENTS.md`, `CLAUDE.md`, `PRODUCT.md`, this workflow and the
   [reading map](reading-map.md). Then read the current status, the governing
   milestone/plan, the latest relevant review, and every nested `AGENTS.md`
   whose directory governs a proposed edit. Open referenced files explicitly:
   a link or mention in an instruction does not load that document for the
   agent. Project instruction discovery loads applicable `AGENTS.md` files;
   it does not replace this project-specific read-before-edit receipt.
3. Write a short preparation receipt before changing files:

   ```text
   Branch / HEAD / base:
   Worktree:
   Governing contract and current state:
   Instructions and evidence read (including nested AGENTS.md):
   Owned files / explicitly excluded files:
   Offline verification:
   Unresolved dependencies or decisions:
   ```

   Resolve a dirty tree, unexpected base, missing instruction, or contract
   conflict before dispatching work. Do not make up missing authorization or
   treat an old plan as current.

## Split and integrate work

Use a shallow hierarchy: one Sol coordinator with direct worker assignments;
normally the coordinator delegates directly to a small set of Luna workers.
Add a nested worker only when a bounded subtask has a clear owner, contract,
and handoff. Avoid delegation for work that is clearer or safer as one change.

Freeze shared interfaces, schemas, and acceptance criteria before parallel
implementation. Each concurrent worker needs disjoint file ownership and an
isolated branch/worktree. If a shared file must change, assign one owner or
serialize the edits. A task whose boundary is no longer disjoint returns to the
coordinator before further editing.

Typical dependency order is:

1. protocol, contracts, fixtures, and acceptance boundaries;
2. execution controls and artifact validation;
3. grounding and runtime/record integration;
4. UI and user-facing evidence views;
5. independent code, Standards, Spec, and (when real captured answers exist)
   semantic reviews;
6. coordinator final integration, combined offline checks, and a changed/remaining/
   blocked handoff.

The coordinator integrates changes one slice at a time, checks diffs against
the assigned ownership, resolves conflicts, and runs focused offline
verification on the combined result. Do not call deferred formal checks
passing. Do not commit, merge, publish, or deploy as part of worker tasks.

## Worker task and handoff

Give each worker a task with this shape:

```text
Role / task:
Governing contract and exact files to read:
Owned files:
Excluded files and actions:
Required behavior / acceptance checks:
Allowed verification (offline only unless root states an exact grant):
Dependencies / shared interfaces:
Required handoff:
```

The worker first confirms branch/base, reads the named instructions and
contract, and returns a concise receipt. The final handoff states:

```text
Changed:
Remaining:
Blocked:
Checks and results:
Files touched:
Contract deviations or risks:
```

Workers must keep tests local and offline: fake providers, disposable databases,
and synthetic artifacts only. Do not inspect credentials, open a live database,
contact a provider, send Telegram notifications, or claim production behavior.

## Evaluation and live execution boundary

Setup, code changes, plan preparation, fixture work, inspection, and synthetic
verification are not permission to run inference. Only the root operator may
perform live execution, and only with a fresh exact grant for the specific
scope; no worker may use ambient keys, infer approval from general task
authority, or reuse a consumed grant.

The current evaluation state is:

- V1 remains the default historical protocol; preserve its plan and evidence.
- The 104-call V2 baseline and its independent review remain frozen. Its two
  stopped V1 calls are separate and excluded.
- V3 is an explicit offline candidate. Only the exact registered fresh corpus
  and preregistration support conditional FreeBudgetV3. Generic V3 and paid V3
  remain refused; production behavior remains on legacy policies.
- V4 supports separate offline control/qualification plans and a fresh paired study
  package. Original paid and Free APIs refuse V4. The separate paired API requires
  exact new stage approval, funding acceptance and fresh readiness. Its 104-call
  screen and 208-call confirmation have separate grants and single-use leases;
  confirmation recomputes the reviewed screen. V3 grants remain consumed.
- The actual V4 screen failed and its104-call grant is consumed; confirmation
  cannot advance. V5 answer-focus has separate versioned acceptance and guarded
  funding/execution/evidence APIs under its execution contract. Its separate
  156-call stages need fresh readiness, exact stage approval and funding acceptance.
  The frozen offline package and all historical gates remain unchanged.
- M4 remains **hold / benefit inconclusive / skeptic defer**. The V3 study does
  not itself pass the M4 gate or authorize a skeptic experiment.
- The historical V3 live sequence was a 13-call canary, followed by independent
  review and hard acceptance checks, then a separate exact approval for the
  remaining 91 calls. A canary grant does not authorize the remainder, retries,
  or any other inference. Stop on uncertainty or failure and preserve the
  artifacts.

Follow [the registered V3 contract](../milestones/2026-10-24-remediation-validation.md),
[the offline evaluation workflow](../evaluation-remediation-validation.md), and
[the evaluation evidence guide](../evaluation-evidence.md). Never tune criteria
after seeing outcomes, turn synthetic review into a real judgment, or report
structural evidence validation as semantic proof.

## Agent configuration limits

Project agent files under `.codex/agents/` define role guidance and may select
models; they do not grant authority or create separate sandbox boundaries.
Subagents inherit the parent session's permissions and available tools.
Therefore the coordinator must enforce the scope, ownership, and execution
boundary in this document. See the official [AGENTS.md guidance](https://learn.chatgpt.com/docs/agent-configuration/agents-md)
and [subagents guidance](https://learn.chatgpt.com/docs/agent-configuration/subagents).
