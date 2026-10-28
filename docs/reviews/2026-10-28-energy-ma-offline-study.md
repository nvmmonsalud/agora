# Energy M&A offline study: implementation verification

Date: 2026-10-28. Base/HEAD: `f7603ee894c9a34dcc875a7dcfaa691a4e8a1e2f`.
Integration branch: `feat/agora-energy-ma-offline`; changes remain uncommitted.
Contract: [offline milestone](../milestones/2026-10-28-energy-ma-offline-study.md).
Usage: [API guide](../evaluation-energy-ma-offline.md).

## Delivered

The new `agora-energy-ma-study-1` family has twelve fictional developer-visible cases,
six per stage, frozen with exact roster, source/citation policies, request settings,
rubrics, counterbalanced schedule and resource bounds. The single arbiter and council
both request citations. Each stage has 42 fake submissions and twelve selections;
no routing, voting, judge, retry, repair, fallback or format treatment is introduced.

Pure APIs reconstruct plans, complete supplied captures, selected answers and supplied
quote-anchored review forms. Results bind raw bytes/text/auxiliary fields, requests,
usage and every payload string/key. Blank forms contain no invented verdicts.
Descriptive reports derive Q/C/J, wins/ties/losses and factual failures from supplied
reviews. A citation link must be local to its graded excerpt and cover the registered
source span. These checks do not establish semantic truth or reviewer independence.

The fake-only runner uses exclusive private files and durable intents/outcomes. It
preserves available bytes and known partial usage before content validation, stops
without extra dispatch on failure, and records normal stopped outcomes. Cancellation
survives a secondary clock failure; actual disk failure cannot promise persistence.
The inspector reconstructs completed evidence from journals, including receipt usage,
global monotonic order and exact copied boundaries. UTC jumps remain diagnostic.

All inspection requires literal synthetic opt-in and refuses real declarations.
Even positive fabricated comparisons retain false live/readiness/quality/advancement
flags and M4 hold. Requested output counts durable intents, not provider charges.
Per-call durations are lower bounds; operational timing is per packet, with complete
arm intervals required to include overhead.

## Preparation, ownership and review

Root confirmed cwd/branch/base and preserved the existing five preparation documents.
Read root/CLAUDE/product/status/workflow/map, accepted proposal/plan/milestone and all
applicable backend/evaluation/script/test instructions. Sol coordinated bounded Luna
protocol, evidence and runtime workers in an isolated managed worktree, integrating
only exact reviewed files. No worker children, commits or publication were authorized.

Each task received independent local Spec and code-quality review on hash-identified
uncommitted snapshots. Source/rubric completeness, date/status wording, strict native
JSON types, bounded descriptor reads, safe diagnostics and meaningful mutation tests
were corrected before the corpus/plan identity was released to dependent work.
Result/review corrections addressed excerpt-local citations, per-packet timing,
exact token-stop sequencing and pre-decode byte bounds. Runtime corrections addressed
capture-bound stops, usage/timing coherence, private/exclusive/nonblocking file I/O,
descriptor cleanup, cancellation priority, malformed Unicode receipts, durable normal
stops and requested-output accounting. All scoped task findings closed locally.

One early runtime review snapshot preceded final removal of a temporary debug
exception. The reviewer detected the mismatch before probing; it was replaced with
a fresh matching snapshot. No debug version was integrated. Local task ledgers and
fixed snapshots are retained outside the tracked deliverable; they do not constitute
formal CI/PR or actual model-answer semantic review.

The secret scanner found eight occurrences of five public new corpus/registration/
policy digests. Root recomputed each against the public artifacts before adding exact
path/type/hash allowlist entries. No broad exclusion or credential was added.

## Fresh verification

The original baseline ran 1,801 core tests with no skips and one existing
Starlette/AnyIO deprecation warning. After integration of Tasks 1–3, the 68 focused
cases passed in the primary checkout. The runtime worker's corrected seven-suite
run passed 103 cases with no skips; task reviewers separately ran targeted adversarial
and mutation probes. Those historical checkpoint results are not the final combined
verification.

The first whole-change result was 1,904 core cases with no skips, recorded before the
three whole-change findings below were corrected; it is a pre-fix checkpoint, not the
final result.

The whole-change Standards review raised two findings against the inspector and the
Spec review one against the citation report: receipts decoded before enforcing the
registered byte bounds (P2), boolean ordinals passed native-integer sequence checks
(P3), and citation coverage could count markers past the frozen 64-candidate resolver
limit, allowing a positive C verdict on unchecked required-point citations (P2). Root
confirmed each case from the reviewers' disposable fixtures, released one
bounded correction pass to a single worker, and had both reviewers recheck the same
fixed four-file overlay (manifest SHA-256
`0e4861fcfcfe31feb53561f87fc7d2c079b8e85cfdfbdffc27daf768f2c58b71`). Both recorded
scoped closure: receipt bounds are enforced before decode and recapture, both event
types require exact native integers, a C pass is refused when the selected answer's
derived citation report sets `limit_exceeded`, and exact-64 acceptance still holds.
Root then copied that overlay into the primary checkout and verified all four file
hashes.

Final combined checks in the primary checkout, after integrating the corrected
overlay:

- `./.venv/bin/python -m pytest --ignore=tests/browser -q --junitxml=…/final-core.xml`
  → **1,911 cases, 0 failures, 0 errors, 0 skips**, 169.9 s, one existing
  Starlette/AnyIO deprecation warning. The seven added regressions account for the
  increase over the 1,904 pre-fix checkpoint; Node-backed client/asset checks ran and
  were not skipped.
- `scripts/check_test_results.py` on that JUnit report → "1911 test cases executed
  without skips."
- `scripts/check_agents` → valid; `scripts/check_evaluation` → passed (8 frozen cases,
  0 model runs); `scripts/check_energy_ma_study` → `status: valid-offline-design-only`,
  12 cases, `live_enabled: false`, `m4: hold`, `model_calls: 0`;
  `scripts/check_security.py` → "Secret scan passed."
- `git diff --check` → clean.

This is local combined verification of the offline mechanics plus local reviewer
closure. It is not hosted/formal CI on its own; the hosted result is recorded below.

## Hosted merge

The branch was published and merged after those local checks, so the hosted gates that
this record originally listed as unrun have now run against the exact merged head.

- PR [#24](https://github.com/nvmmonsalud/agora/pull/24), head `ef2e8f8`, base `main`.
- Actions run `40638686326`: **test** passed in 4m30s, **browser** passed in 1m36s,
  **security** passed in 37s. The `test` job's own JUnit gate printed
  "1911 test cases executed without skips" — the same count as the local run, so the
  two agree on collection as well as on outcome.
- Merge commit `a1b62af`; local `main` fast-forwarded to `origin/main` and the merge
  tree hash checked equal to the PR head tree, so nothing changed in the merge itself.
- Post-merge `main` run `40639414847` (triggered by the merge push): test, browser and
  security all passed.

The browser job is what makes the earlier "browser journeys unrun" limitation
historical: those journeys now have hosted evidence on the merged commit. This is
still not semantic review of model answers — no model output has been observed, and
none of the study's benefit claims are established by a green CI run.

## Unrun and remaining gates

No live inference, provider compatibility probe, credential/account access, live DB
operation, app launch, Telegram, billing change, deployment or external exposure
occurred. No raw provider journal or filled live manifest was added.

Hosted CI did run after the merge: see [Hosted merge](#hosted-merge) above, which
supersedes the earlier statement that browser journeys and hosted gates were unrun.
The later real-execution path is scoped separately in the
[real-execution scope proposal](../plans/2026-10-28-energy-ma-real-execution-scope.md);
that document authorizes nothing.

Synthetic integration establishes mechanics, not real provider output, news recall,
freshness, benefit, latency, affordability or willingness to use Agora. Customer
coverage/cadence/current alternative and an actual access request remain unverified.
The [guide's later real-execution scope](../evaluation-energy-ma-offline.md#later-real-execution-work-package)
requires separate implementation, compatibility/readiness, funding terms and an exact
single-use grant for each stage. This task provides none of those live controls.

Historical V1–V5/schema/prompt-only contracts and artifacts remain unchanged. M4 stays
held. M5 remains deferred; adopting this different study as its evidence route requires
an explicit superseding decision. No numerical criterion was relaxed after observing
model output; no study model output was observed.
