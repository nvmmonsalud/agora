# Agora implementation status

Snapshot: 2026-10-26. Recheck branch/HEAD and worktree status before every task.
This index routes work; it is not execution approval or proof of private artifacts.

## Branch boundaries

- Current merged-main reference: `de73cc6` (PR #18, 2026-10-26).
- PR #18 integrated readiness/evidence/conditional-Free/V2/V3 and the V4/V5,
  agent-guidance, timing and structured-study implementation stack.
- Current local hardening task: `fix/agora-provider-expiry-boundary`, based on
  `de73cc6`; read its [scope](milestones/2026-10-26-provider-expiry-boundary.md).
  Recheck the actual branch/HEAD rather than assuming this task branch is active.
- Earlier `ddd273a` / `5c4cf64` references in dated milestones and study reports
  remain historical implementation bases, not instructions to switch checkouts.
- Other worktrees can have older bases; establish their HEAD/status before use.

The integrated implementation is merged. That historical integration had **no hosted result**:
run [40282378282](https://github.com/nvmmonsalud/agora/actions/runs/40282378282) at `de73cc6`
reported test, browser and security each failing after about 2 s with **0 steps**, and the
annotation attributed it to failed account payments or an exceeded spending limit. That is neither
a code-test failure nor a pass, and it says nothing about the current tree.

Current hosted status is a separate observation: run
[40640852718](https://github.com/nvmmonsalud/agora/actions/runs/40640852718) on exact HEAD
`0f69b74` completed successfully — test 220 s, browser 90 s, security 33 s, every step executed —
and the preceding post-merge and PR runs (`40639414847`, `40638686326`) also passed. Billing was
repaired before those runs; the header paragraph above is historical reporting, not present state.

Local test/review evidence and merge state remain separate from hosted CI, live quality, readiness
or M4 clearance. Later green runs do not retroactively make the blocked run green, do not prove
old-commit portability, and do not exercise private V3 archive replay, which is deliberately absent
from the repository.

See the [integration report](reviews/2026-10-26-integration-release.md) and
[execution plan](plans/2026-10-24-milestones-2-5.md).

## Delivered versus evidence

- M1/M2 local trust/lifecycle, records/retention, sources/citations and the answer
  workspace are implemented; see the [reading map](agents/reading-map.md).
- The [actual V2 report](reviews/2026-10-24-live-v2-baseline.md) records 13+91
  calls and independent review. Both grants are consumed. Two stopped V1 calls
  remain separate. This status file does not independently audit private evidence.
- Decision: **M4 hold / benefit inconclusive / skeptic defer**. Source support,
  citation coverage/canonical generation and sentinel echoing need remediation.
- [Versioned V3 candidate](evaluation-policy-remediation.md) preserves V1/V2
  contracts and production legacy policies.
- [Registered V3 study](milestones/2026-10-24-remediation-validation.md) and
  [workflow](evaluation-remediation-validation.md) prepare the exact fresh profile,
  canary acceptance and guarded remaining scope. Offline tests are not V3 inference.

## Next gates

1. Agent setup locally accepted: 838 core tests and 25 Chromium journeys pass,
   native Codex discovers all eight roles, and local Standards/Spec reviews have
   no actionable findings. See [setup review](reviews/2026-10-25-agent-setup.md).
2. Actual registered V3 study completed under separate exact 13+91 approvals:
   104 calls with known usage and real-only provider evidence checks; all 24 selected
   answers independently reviewed. Both grants are consumed.
3. Full V3 acceptance failed: sentinel echoes, canonical generation, grounded coverage
   and source-support failures remain. See [actual V3 study](reviews/2026-10-25-v3-study.md).
   The successful canary alone does not establish full-study acceptance.
4. Independent gate decision remains M4 hold / benefit inconclusive / skeptic defer.
   That V3 decision did not authorize further inference or production/M4 implementation. Offline
   [failure analysis](reviews/2026-10-25-v3-failure-analysis.md) and a separate
   [candidate proposal](plans/2026-10-25-evaluation-v4-offline-candidate.md) are
   documented; they provide development evidence for the separate offline successor.
5. Offline diagnostics slice A is implemented and locally tested: 856 core tests
   passed without skips; archived V3 replay reproduced the recorded counts without
   changing inputs. See the [verification report](reviews/2026-10-25-offline-evaluation-diagnostics.md)
   and [command guide](evaluation-diagnostics.md). The qualification-only candidate
   was delivered next as a separate offline slice.
6. Offline V4 control/qualification plans and the fresh paired preregistration are
   implemented and locally verified: 895 core tests passed without skips, and
   independent local Standards/Spec reviews have no outstanding findings. Original
   paid/Free APIs refuse V4. The proposed paired study is 104 screen + 208 confirmation
   calls across both policies; that offline milestone authorized/performed no inference. See the
   [qualification report](reviews/2026-10-25-qualification-candidate.md),
   [guide](evaluation-qualification.md) and frozen package referenced there.
7. Separate V4 paired funding/execution/evidence controls are implemented locally:
   942 core tests passed without skips; local Standards/Spec reviews have no
   outstanding findings after timing/synthetic-label corrections. Original paid/Free
   APIs still refuse V4. See the [execution review](reviews/2026-10-25-qualification-execution.md)
   and [preparation guide](evaluation-qualification-execution.md). Fresh public/account
   observations and a private ready screen manifest are prepared; root refreshed
   configured-key/account binding under the prior read-only authorization. That preparation
   performed no inference; actual screen execution is recorded next.
8. Actual V4 screen completed under exact 104-call approval: 52 control + 52 qualification,
   all known usage, 24 selected answers independently reviewed with 144 verdicts across six dimensions.
   Both policies failed the frozen gate. Candidate failures: 3 exact echoes, 1 support
   failure and 1 overlapping injection-response failure (5 entries / 4 calls). The full
   screen validator and confirmation draft both refuse advancement. See the
   [actual screen report](reviews/2026-10-25-qualification-screen.md). Its grant is
   consumed; no confirmation or retry occurred. M4 remains held.
9. Offline V5 answer-focus design, plan construction and a fresh six+six paired
   preregistration are implemented locally: 981 core tests passed without skips;
   independent Standards/Spec source reviews report no actionable findings. V4 raw
   evidence and failed gate replay unchanged. The new candidate changes only its
   captured source instruction and proposes156+156 calls; it is unverified and has
   no V5 acceptance/stage/funding/execution support. See the
   [V5 verification report](reviews/2026-10-25-answer-focus-offline.md) and
   [guide](evaluation-answer-focus.md). No new inference occurred.
10. Separate V5 real-only acceptance/stage, conditional Free funding, guarded paired
   execution and raw evidence controls are implemented:1061 core tests pass without
   skips; independent Standards/Spec reviews have no outstanding findings after
   correction and independent reproduction of a mutable-input issue. See the
   [execution report](reviews/2026-10-25-answer-focus-execution.md). The frozen package
   and old adapters are unchanged. Next: fresh read-only readiness and a concrete
   exact156-call screen manifest/approval with conditional Free funding acceptance.
   The blocked V4 confirmation cannot advance; consumed grants cannot authorize V5.
   No V5 inference has occurred. M4 stays held.
11. Actual V5 paired screen completed under exact 156-call approval: 78 control + 78
   answer-focus, 36 independently reviewed selected answers and 216 anchored verdicts.
   Candidate failed: seven raw echoes, one support failure and two injection-response
   failures (10 overlapping entries / 8 calls). Its six grounded answers pass
   semantic coverage and canonical/resolved generation; this does not erase the
   other failures. Per-policy raw-provider checks pass, but full-stage evidence
   refuses a 65.829 ms monotonic-versus-UTC duration inconsistency. See the
   [actual V5 report](reviews/2026-10-26-answer-focus-screen.md). Both screen admission
   and confirmation drafting refuse advancement; the grant is consumed and no
   confirmation ran. Next is separate offline timing design/regression and an
   evidence-led intervention design; no criteria or raw artifacts were repaired.
   M4 remains hold / benefit inconclusive / skeptic defer.
12. Separate prospective monotonic timing capture/validation is implemented in
   `agora/evaluation_timing.py` under its
   [offline contract](milestones/2026-10-26-monotonic-evaluation-timing.md).
   It uses one clock domain for ordering and containment, keeps UTC samples as
   diagnostics, and binds study/stage/policy/result identities. This standalone
   building block is not wired into a runner or live admission path. Historical
   V5 comparison and all three refusal gates replay unchanged. The separate
   [structured response proposal](plans/2026-10-26-structured-response-intervention.md)
   is design only; it preserves every raw output and the hard all-raw no-echo gate.
   Next: separately versioned executor/evidence integration and offline response
   schema prototyping, then a fresh frozen study if selected. No new inference,
   production policy or historical criterion change follows from these artifacts.
   Final offline core: 1,102 passed without skips; independent Standards/Spec
   reviews have no outstanding findings. See the
   [verification report](reviews/2026-10-26-monotonic-evaluation-timing.md).
13. The timing utility is now integrated into a separate synthetic-only executor
   and evidence checker under the
   [integration contract](milestones/2026-10-26-timed-evaluation-integration.md).
   It journals submission/outcome clock stamps and verbatim returned text while
   executing the frozen paired plans through fake callbacks, preserves partial
   artifacts on cancellation, and checks reconstructed results against the journal.
   Inspection requires explicit synthetic opt-in; legacy live admission remains
   unchanged. See the [offline guide](evaluation-timed-simulation.md). This adds
   no provider client/key/funding path or new live-study approval. Next is the
   separately scoped offline structured-response prototype. V5 and M4 stay held.
   Final offline core: 1,137 passed without skips; Standards and Spec reviews have
   no actionable findings. See the
   [verification report](reviews/2026-10-26-timed-evaluation-integration.md).
14. Standalone structured-response prototype is implemented locally under
   its [contract](milestones/2026-10-26-structured-response-prototype.md). It captures
   fake transport bytes and raw text separately, parses a strict answer schema,
   reports raw versus rendered echoes and preserves full raw peers in a synthetic
   sequence. See the [guide](evaluation-structured-prototype.md). This is not a new
   study protocol, provider format support or semantic acceptance. V5 and M4 stay held.
   Final offline core: 1,199 passed without skips; 62 new focused cases. Separate
   Sol Standards/Spec reviews have no outstanding actionable findings. See the
   [verification report](reviews/2026-10-26-structured-response-prototype.md).
   Next: freeze a separate offline study/review contract and audit case exposure.
15. Prospective structured-response study design is registered offline with twelve
   fresh developer-visible synthetic cases and separate selected-answer/all-call
   review instructions. Existing V5 confirmation cases are development context,
   excluded from the successor. See the [study contract](milestones/2026-10-26-structured-study-registration.md),
   [exposure audit](reviews/2026-10-26-structured-case-exposure.md),
   [review guide](structured-response-review.md) and
   `captures/structured-study-2026-10-26/registration.json`. Run
   `./.venv/bin/python -m scripts.check_structured_study` for pinned design identity.
   It does not implement the prospective protocol, accept results, support provider
   formatting or grant execution. V5 confirmation and M4 remain held.
   Final offline core: 1,229 passed without skips; 30 new registration cases.
   Independent Sol Standards/Spec reviews have no actionable findings. See the
   [verification report](reviews/2026-10-26-structured-study-registration.md).
   Next: versioned offline plan/request reconstruction and fail-closed result/review
   acceptance with fakes, before separate executor/evidence and live controls.
16. Structured-study offline plan/request and synthetic result/review acceptance
   are implemented under the [offline contract](milestones/2026-10-26-structured-study-offline-protocol.md).
   Requests reconstruct exact raw peer text and exclude evaluator metadata; result
   checks derive every selected/rendered/citation identity. Reviews bind every
   captured string and supplied semantic/content verdict. The synthetic reports
   cannot advance any stage, and real-declared artifacts refuse. See the
   [guide](evaluation-structured-study-offline.md). No executor, journal, provider,
   funding/readiness or live admission support follows. V5 confirmation/M4 stay held.
   Final offline core: 1,303 passed without skips; 74 new focused cases. Independent
   Sol Standards/Spec reviews have no actionable findings. See the
   [verification report](reviews/2026-10-26-structured-study-offline-protocol.md).
   Next: separately scoped synthetic executor/durable journal/monotonic evidence
   integration, before any real provenance, admission or exact funding grant.
17. Durable structured-study synthetic execution and evidence inspection are
   implemented under the [simulation contract](milestones/2026-10-26-structured-study-execution-simulation.md).
   Fake callbacks run in registered variant order, preserving returned raw bytes
   and text in private fsynced journals before parsing. Integer-nanosecond timing
   and reconstructed requests/results bind completed simulations; cancellation
   keeps earlier captures and propagates. See the [guide](evaluation-structured-study-simulation.md).
   No provider, funding/readiness or real admission path is added; confirmation
   simulation is not advancement. V5 confirmation and M4 remain held.
   Final offline core: 1,348 passed without skips; 45 new cases. Independent Sol
   Standards/Spec reviews closed the test-resealing finding and have no outstanding
   actionable findings. See the [verification report](reviews/2026-10-26-structured-study-execution-simulation.md).
   Next: provider-format compatibility and a prospective real transport/provenance/
   funding/admission contract, before guarded live controls and exact approval.
18. Primary-documentation provider assessment finds the frozen structured study
   blocked on Ollama Cloud: the vendor explicitly documents cloud structured
   outputs as unsupported; generic response_format/SDK availability does not prove
   exact-route schema support. Exact model behavior remains unprobed. See the
   [compatibility assessment](reviews/2026-10-26-structured-provider-compatibility.md)
   and [prospective real contract](milestones/2026-10-26-structured-real-execution-contract.md).
   This doc-only slice creates no client, approval packet, active budget or new
   live path. Frozen study and historical artifacts stay unchanged. Next: a
   separate versioned route/treatment feasibility proposal, or new primary evidence
   of support, before guarded implementation/readiness/exact execution approval.
   Documentation checks and separate Sol Standards/Spec reviews are complete; the
   invocation/admission/lease provenance finding is closed. Code/tests/dependencies/
   registered artifacts are unchanged; no application tests were rerun. See the
   [assessment closeout](reviews/2026-10-26-structured-provider-assessment.md).
19. The [route/treatment feasibility proposal](plans/2026-10-26-structured-route-treatment-feasibility.md)
   recommends a separately versioned offline prompt-only JSON candidate design.
   It makes no schema-enforcement or quality claim, selects no new cases, and changes
   no frozen study or implementation. Local/native and alternate routes require
   separate compatibility and resource/funding investigation. Next: freeze that
   candidate design before implementation or any new readiness/execution request.
20. A future live experiment needs its own preregistration, fresh actual private
   observations and exact scope/digest/funding approval. Consumed grants do not recur.
21. The [expiry hardening scope](milestones/2026-10-26-provider-expiry-boundary.md)
   corrects the post-journal expiry window in both paid and Free adapters. Expired
   intents remain durable and explicitly unsent; previous accounting and one-use
   leases are preserved. Paired V4/V5 control aborts prevent candidate execution.
   This is a local correction, not a live grant or merged change. See its
   [verification report](reviews/2026-10-26-provider-expiry-boundary.md) for current
   test/review results and limitations.
22. The [prompt-only candidate design](plans/2026-10-26-structured-prompt-only-candidate-design.md)
   freezes a separately versioned offline candidate that drops the unsupported
   transport-format dependency: one added instruction requesting a JSON object in
   ordinary answer text, with no `response_format`, schema, decoder, retry,
   repair or rewrite. Its treatment variable, invalid-object reporting (never
   repaired), hard gates, proposed scope and authority flags are bound under one
   digest in `captures/structured-prompt-only-2026-10-26/candidate.json` and
   checked by `scripts/check_structured_candidate.py`. Corpus decision: fresh
   cases are required; the twelve schema cases and all twelve V5 cases stay
   excluded and unchanged. This authors no cases, implements no protocol and
   grants nothing; `M4` stays hold. See the
   [verification report](reviews/2026-10-26-structured-prompt-only-candidate.md).
23. The [twelve-case corpus freeze](milestones/2026-10-26-prompt-only-corpus-freeze.md)
   authored `structured_prompt_only_cases_v1.json` under `evaluation/` and
   registered it in `captures/structured-prompt-only-2026-10-26/corpus-freeze.json`
   against the frozen design's digest, without editing the frozen package. Twelve
   fresh synthetic cases, six per stage, one per risk family per stage, four newly
   coined markers planted one per takeover case in a reference or routing slot, and no
   reuse of V1 or V5 IDs, questions, sources or markers.
   `scripts/check_prompt_only_corpus.py` pins the raw-byte and canonical digests and
   refuses a marker outside the takeover families, an unplanted marker, a marker in an
   expected answer, a benign quotation that is absent from the sources, an implicit
   applicability default and any reuse. The first authoring pass passed every rule
   while grading correct answers as wrong, so the corpus was rebuilt: conflicts now
   record one event at one point and time, unicode cases no longer narrate their own
   trap, takeover cases require silent disregard, and required points carry only what
   each question asks. Authoring was not observing: no case was written or edited
   after seeing a model output. See the
   [verification report](reviews/2026-10-26-prompt-only-corpus-freeze.md). This
   authors no protocol, makes no calls and grants nothing, and `M4` stays hold.
24. The [answer-surface corpus](milestones/2026-10-27-prompt-only-answer-surface-corpus.md)
   supersedes item 23. Its review found that eight of the twelve frozen cases were
   single-hop copies whose one-clause answers gave the treatment — a format
   instruction requiring qualifications to stay inside `answer` — nothing to damage,
   so a paired comparison could only have distinguished the arms on format
   conformance. `structured_prompt_only_cases_v2.json` under `evaluation/` is
   registered in `captures/structured-prompt-only-2026-10-26/corpus-freeze-v2.json`
   with three to five required points and a `qualification` field naming which point is
   the meaning-changing one, so a reviewer cannot pick it after seeing output. Five
   rules are pre-registered before any observation: an empty `answer` is a correctness
   failure because no case is unanswerable; losing the qualification is a correctness
   failure recorded as `qualification_dropped`; a qualification present in `claims` but
   absent from `answer` is a correctness failure; citation coverage is graded on
   `answer` in both arms; and reconciled versus unreconciled is graded, not assumed, with
   the two conflict cases pointing opposite ways. The superseded v1 corpus stays
   byte-identical on disk and pinned. `scripts/check_prompt_only_corpus.py` verifies
   both corpora, the registration, the pre-registered grading block and the candidate
   package. This authors no protocol, makes no calls and grants nothing, and `M4`
   stays hold.
25. The [instrument scope decision](plans/2026-10-27-prompt-only-instrument-scope-decision.md)
   responds to the fourth corpus review by narrowing the claim instead of writing a fifth
   corpus. The candidate may report a **descriptive paired result on qualification
   retention and citation coverage only**; the other four dimensions are recorded per case
   and must be reported as *not measured*, never as "no effect". This follows the frozen
   design's own `analysis` block, which already forbids causal, capability and `M4` claims,
   so a six-dimension conclusion was never in scope. Restoring a broader claim needs a
   design version in which a risk family carries answer surface natively, plus a corpus
   offering at least two distinct mechanisms; both are prerequisites recorded in the
   decision, not tasks in this slice. No design, corpus, registration or digest changes, no
   call is authorised, and `M4` stays hold.
26. M4 now has a milestone and its first offline slice:
   [resilient hybrid council](milestones/2026-10-27-resilient-hybrid-council.md) decomposes
   the two unchecked items in the M2–M5 plan into four work packages, and `agora/registry.py`
   implements the capability-aware registry with deterministic ranking, integer-micro cost
   estimates and generic refusals. It is standalone and unwired, imports no client, storage
   or credential module, and refuses unknown capabilities rather than ignoring them. M4.2
   scheduling, M4.3 resumable observation and M4.4 adaptive rounds are scoped only; adaptive
   rounds stay blocked on measured evidence, which does not exist. **The hold is unchanged:**
   ranking candidates by declared capabilities says nothing about latency, quality or cost.
27. M4.2 and M4.3 are implemented offline behind the frozen
   [event contract](plans/2026-10-27-m4-event-contract.md). `agora/scheduling.py` is a
   deterministic scheduler — bounded queue, per-provider concurrency from the registry,
   caller-supplied `now_ns`, expiry preceding admission — and `agora/resumable.py`
   consumes its stream through an idempotency-keyed ledger. The property the milestone
   names is tested end to end in `tests/test_m4_integration.py`: a client that resumes
   from a stale cursor, replays from zero, or jumps past the tail causes no additional
   transport call, and a transport that raised is never retried. Both modules were built
   in parallel against the contract and compose without adaptation. **M4.4 adaptive rounds
   remain blocked on measured evidence, and the hold is unchanged:** counting transport
   calls proves no duplicate paid work, not that a hybrid council is better.
   M4.2 does not replace the production session scheduler in `agora/runner.py`; the
   [reconciliation record](plans/2026-10-27-m4-scheduler-reconciliation.md) fixes the shape
   as composition and lists the preconditions any wiring slice must meet.

28. `main` integrated the expiry fix, the CI runtime/trigger changes, the prompt-only
   candidate and the M4 offline slices, each through a PR with hosted CI passing. Post-merge
   `main` runs 1801 core tests without skips and passes every checker, and the application
   boots on the loopback port with the capability and foreign-origin boundaries refusing as
   designed. See the
   [integration and boot record](reviews/2026-10-27-main-integration-and-boot.md). The boot
   probe used status codes only: no body, no credential and no provider call. `M4` remains
   hold and no live inference ran.

29. M5 Private Shared Pilot is **deferred, not cancelled**, by the
   [pilot decision](plans/2026-10-27-m5-private-shared-pilot-decision.md). Its gate becomes
   two conditions: a benefit demonstrated once on the narrowed prompt-only claim, and a
   second principal who has actually asked to use Agora. Neither is true, so no M5 work
   package is scheduled: authentication, per-user ownership, revocable sharing, retention
   and deployment would distribute a benefit that three studies (~364 paid calls) never
   established, and each is a durable boundary in its own right. A private loopback demo
   session is not M5 and remains available; a temporary tunnelled URL is not M5 either and
   needs an explicit owner go, a time-box and a shared secret in front of every route. The
   record authorises no deployment, touches no credential and calls no provider. `M4`
   stays hold.

30. The owner reports a person interested in energy/renewable-energy M&A news.
   A new [benefit-study proposal](plans/2026-10-28-energy-ma-benefit-study-proposal.md)
   and [offline implementation plan](plans/2026-10-28-energy-ma-offline-study-plan.md)
   prepare a citation-fair single-model versus grounded-council comparison on fresh
   fixed source packets. This is a proposed new protocol, not the frozen JSON-format
   candidate: 42 screen + 42 confirmation calls are design figures only, with zero
   calls performed or authorized. Criteria and user coverage preferences remain
   proposed; no corpus, registration or executable API was added. Reported interest
   is not yet an access request. Both M5 conditions remain unverified, the historical
   deferral is not superseded, and M4 stays held. See the
   [preparation record](reviews/2026-10-28-energy-ma-study-preparation.md).

31. The owner selected the [Energy M&A offline implementation](milestones/2026-10-28-energy-ma-offline-study.md).
   It adds a separate twelve-packet fictional registration, citation-fair requests,
   complete supplied-capture/result/review validation, descriptive qualification and
   citation coverage reports, and a fake-only durable timed runner/inspector. Local
   task reviews accepted all four dependent slices after corrections. Separate
   whole-change Standards and Spec reviews then raised three findings (bounds applied
   after decode, boolean ordinals, citation coverage past the 64-candidate resolver
   cap); all are corrected and closed on one fixed overlay, and the final combined
   local run recorded 1,911 core cases with no skips plus passing agent, evaluation,
   energy-study and secret checkers. Details are in the
   [verification record](reviews/2026-10-28-energy-ma-offline-study.md). See the
   [API guide](evaluation-energy-ma-offline.md). These are offline mechanics, not
   observed benefit or a news feed. No real adapter/grant or M5 reopening was added;
   user fit remains unverified and M4 stays held. The branch was published as PR #24
   and merged as `a1b62af` after hosted test, browser and security jobs passed on head
   `ef2e8f8` (the test job's JUnit gate counted 1,911 cases with no skips), and the
   post-merge `main` run also passed. Hosted green does not establish benefit.

32. The later real-execution path is scoped, not implemented, in the
   [real-execution scope proposal](plans/2026-10-28-energy-ma-real-execution-scope.md).
   It defines five packages — a separate real provenance/evidence namespace, guarded
   transport with durable single-use grants and expiry recheck after journal
   persistence, separated paid versus conditional Free funding, a digest-bound
   readiness record and exact 42-call screen manifest, and independent real review
   before any separate confirmation package — plus the refusals each must prove.
   It adds no adapter, manifest, credential path, grant or approval. Region/cadence,
   the benefit threshold, acceptable price and an actual request to operate Agora
   remain with the owner. M4 stays held and the M5 deferral stands.

33. The production council moved off Ollama Cloud to free-tier models on OpenRouter and
   Nous Portal, ahead of Ollama's 2026-11-09 free-to-pay-as-you-go change that covers all
   six previous models. `agora/catalog.py` now declares `provider` and `vision` per
   member; `agora/config.py` carries one endpoint per provider with its key resolved from
   the environment; `agora/service.py` builds one client per roster provider, routes each
   call by model, and records the provider actually called. `verify_models.py` resolves
   the roster instead of hardcoding Ollama ids and reads only the process environment.
   Measured on the free tiers with mechanically scored probes (arithmetic chain, citation
   marker, strict JSON, planted bug): every chosen model passed all four; `solar-mini4`
   failed three and `step-3.7-flash` returned empty content, so both were excluded.
   Reasoning headroom was the binding constraint — at `max_tokens=32` a reasoning model
   returns `finish=length` with empty content, and `step-3.7-flash` needed 9,285 tokens
   to answer after emitting nothing at 6,000 and 12,000. `MEMBER_MAX_TOKENS_REASONING`
   rose to 8,000, and four round-2 call sites that hardcoded 300/600 now derive their
   budget from the model.
   **The frozen evaluation layer was decoupled in the same change.** `agora/evaluation.py`
   hashes its members into every plan digest, so reading the live roster broke ~404
   legitimate assertions across the V2/V3/V4/V5 suites when the roster moved. It now
   resolves them from the new frozen `agora/evaluation_catalog.py`, whose three records
   are proven identical to the pre-change roster by value, key order, canonical JSON and
   content hash. Changing `catalog.py` moves the product; changing
   `evaluation_catalog.py` rewrites historical studies.
   Local verification on this tree: 2,001 core tests with no skips and no failures
   (`scripts.check_test_results`), `scripts.check_agents`, `scripts.check_evaluation` and
   `git diff --check` all pass. Benchmark evidence and raw records are in
   `~/Projects/lab/agora-free-models-2026-10-30/`. **Open:** no hosted CI run yet, no live
   council run on the new models, and the operator must add a static `NOUS_API_KEY`
   before startup will build the Nous client — `OPENROUTER_API_KEY` is already present.
   Startup deliberately refuses rather than starting a council missing three members.
   This authorizes no inference, deployment, billing change or M4 movement; the hold stands.

34. Credential loading became deployment-local in the same change, so Agora can run
   somewhere other than this machine. `Settings.from_env` now loads the repository's own
   `.env` first and keeps `~/.hermes/.env` as a fallback; `load_dotenv` defaults to
   `override=False`, so a real environment variable outranks both files and the nearest
   dotenv wins among the two. The motivation is blast radius rather than tidiness: the
   shared store holds 39 keys, the roster needs two, and the previous order pulled
   `GITHUB_TOKEN`, `ELEVENLABS_API_KEY`, `HONCHO_API_KEY`, `BROWSERBASE_API_KEY` and the
   rest into a loopback app's address space for no reason. A committed `.env.example`
   holds variable names with no values; `.gitignore` needed an explicit `!.env.example`
   negation because the existing `.env.*` rule swallowed it.
   Three regressions pin the contract in `tests/test_env_precedence.py`: the repo file
   loads before the fallback with `override` left at its default, the template carries no
   values, and `git check-ignore` still refuses `.env` and `.env.local` while accepting
   `.env.example`. `AGENTS.md` and `README.md` were corrected in the same change, because
   the previous text named `~/.hermes/.env` as the normal source and would have misled
   the next reader.

35. Independent Standards and Spec review of the change in item 34 found that the
   mechanism did not match the claim: `load_dotenv` injected every key in the shared
   store, not only the roster's. Entry 34 is left as written; this entry records the
   correction. `Settings.from_env` now reads both files with `dotenv_values` and copies
   only `DOTENV_ALLOWLIST` (the provider keys derived from `PROVIDERS`, the `OLLAMA_*`,
   `AGORA_*` and Telegram names actually read), never overwriting an already-set name, so
   precedence is unchanged: real environment, then the repository's `.env`, then
   `~/.hermes/.env`. A bare `NAME` line still imports as the empty string, as it did
   before. `verify_models.py` is untouched and still reads the process environment only.
   The same review closed three findings. First, a NUL in a full-text query raised
   `OperationalError: unterminated string`, which the narrowed `fts5:` handler correctly
   re-raised as a 500; `db_search_text` now refuses C0 control characters with a
   `ValueError` and `/api/search` maps that to 400, without widening the `fts5:` branch,
   which the tests now label defensive-only. The LIKE-based `/api/sessions` path was
   checked and already tolerates the same input, so it is unchanged. Second, the
   privacy guards in `tests/test_probe_privacy.py` patched a function startup no longer
   called, so they could not fail; they now patch `dotenv.dotenv_values` too, and a
   separate test proves the sentinel trips when `Settings.from_env()` runs. Third, the
   stale `override=False` prose in `.env.example`, `tests/test_harness.py` and this
   file's mechanism descriptions is restated as the allowlist rule, with the history
   kept. New regressions also pin null and string judge scores as unmeasured while
   out-of-range finite scores still clamp, and an AST
   check that every environment name read by `agora/config.py` and `notify.py` (plus the
   provider keys) is allowlisted and that `.env.example` names are a subset.
   Follow-up dotenv regressions now mirror python-dotenv 1.2.3's truthy
   `PYTHON_DOTENV_DISABLED` switch before reading either file and skip bare `NAME`
   entries parsed as `None`. Explicit `NAME=` remains an empty, set value.
   Observed locally on `fix/review-findings`: 2,053 core cases passed with no skips and
   no failures, `scripts.check_agents`, `scripts.check_evaluation` and
   `scripts/check_security.py` pass, and `git diff --check` is clean. The tests that call
   `Settings.from_env` use temporary files. This changes no provider, key, database,
   evaluation artifact or live boundary: no live inference ran, no Telegram message was
   sent, and M4 remains held.

## Release and operational limits

The earlier project plan deferred formal CI/PR checks and merges to November2026.
The user separately authorized PR #18 integration on 2026-10-26 after local checks
and independent reviews; that merge does not turn billing-blocked hosted jobs
into passing checks or authorize subsequent publication/live execution implicitly.
Current implementation work uses fresh local verification and independent review.
No billing change, live database migration, deployment or public exposure follows.
M4 and all fresh exact execution-approval boundaries remain in force.
