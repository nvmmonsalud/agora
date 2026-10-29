# V3 archive replay oracle — implementation contract (B1)

Track B milestone B1 from the roadmap proposal of 2026-10-28. Offline planning and
verification machinery only. No policy/protocol change, no provider eligibility, no
production/UI behavior, no semantic verdict, no historical gate change. V1/V2/V3
outputs and digests remain immutable; **M4 stays hold / benefit inconclusive /
skeptic defer**. This contract authorizes no inference, grant, stage or dispatch.

## Purpose

Make historical V3 failure parity a precondition for every later remediation change.
Replaying archived evidence must reproduce the recorded counts and criterion
identities *exactly*, or refuse. A pass here means "the archive still says what it
said", never "the model improved" and never "V3 now passes acceptance".

The existing `diagnose_result` (`agora/evaluation_diagnostics.py`) and
`scripts.evaluate diagnose` already derive mechanical observations. This slice adds
an **external frozen-expectation comparison, hash manifests and a receipt** — it does
not reimplement diagnostics, re-execute the study or regrade answers.

## Scope

**In:** an explicit file whitelist per archived scope (canary and remainder): plan,
results, optional review, optional acceptance. Before/after SHA-256 manifests. Exact
comparison of observed mechanical counts against a supplied expectation document.
A metadata-only receipt. Read-only archive inputs; exclusive private output.

**Out:** directory discovery, archive rebinding, budgets/grants, raw provider
journals, credentials or account evidence, semantic regrading, rewriting historical
acceptance, new execution, and publishing private quotes, tokens, answers or paths.

## Interface

New `scripts/replay_v3_archive.py`:

```sh
./.venv/bin/python -m scripts.replay_v3_archive \
  --canary-plan P --canary-results R [--canary-review V] [--canary-acceptance A] \
  --remaining-plan P --remaining-results R [--remaining-review V] [--remaining-acceptance A] \
  --expectations E --output O [--allow-synthetic]
```

At least one scope is required; `plan` and `results` are required per scope.
Review is optional; acceptance requires its matching review. Inputs are named
explicitly and bounded to 32 MiB each; no path is discovered or globbed. Imports
`evaluation_diagnostics.diagnose_result` and `evaluation_validation` unchanged.

## Guards and refusals (exit 2)

Refuse, with a sanitized message and no receipt, when: a required input is missing,
unreadable, oversized, not strict JSON, or fails existing plan/result validation;
synthetic artifacts are supplied without `--allow-synthetic` (and remain labeled
synthetic when permitted); the expectation document carries an unsupported version,
an empty `expected` block, a non-integer value, or a **repeated JSON key**; the output
path already exists, is not created exclusively with mode 0600, or lives inside a
supplied input's directory (the receipt must sit outside the archive under its own
0700 directory); or a forbidden module was imported by this process during the run
(network/DNS, credentials, SQLite, provider clients, runtime orchestration).

A structurally valid expectation key that the supplied artifacts cannot produce — an
unknown path, or an `acceptance.*` path when no acceptance artifact was supplied — is
**not** a refusal and **not** a pass: it is reported as an explicit mismatch (exit 3).
Silence and success must never be the same outcome.

Guards are scoped checks, not a sandbox claim.

## Observed and compared quantities

Compared by exact dotted path against the expectation document, fail-closed on any
unknown key: populations (all/selected/nonselected), echo counts (all/selected/
nonselected and by mode and by round), the five exposure counts, acceptance units
(`criterion_entries`, `unique_calls`, `case_arm_groups`, `cases`), and supplied
semantic review verdict counts when a review is included. Whole-receipt equality
includes criterion identities and review counts, not only headline totals. Unknown
stays unknown; an absent review or acceptance is `null`, never zero.

Two identities are **mandatory pins**, not optional extras. Every scope must pin
`input.plan_sha256`, the registered plan it was compared against; otherwise any V3
plan whose counts happen to match would report a reproduction. Every scope that
supplies an acceptance artifact must also pin `acceptance.failures_digest`, a digest
of the exact failure entries (`call_id`, `case_id`, `mode`, `criterion`); identical
counts can describe different failures. A missing pin is reported as an explicit
mismatch, so an unpinned run exits 3 rather than passing. Pins are 16 hex characters
for a digest and 64 for an artifact hash; counts stay integers.

The first replay against a new archive is therefore expected to exit 3 with the
observed pins in the receipt: pin them, re-run, and only then can it exit 0.

The count expectations derived from the surviving summaries are frozen as
[2026-10-25-v3-replay-expectations.json](2026-10-25-v3-replay-expectations.json)
(`frozen-unpinned`, 35 paths), with the 27 documented hard-failure identities in
[2026-10-25-v3-failure-identities.json](2026-10-25-v3-failure-identities.json).
`verified_against_archive` is false: the private artifacts do not exist on the build
machine, so those identities are what the real archive must reproduce, not a replay
that happened. Both files are regenerable from the three `captures/v3-*` summaries by
`build_v3_expectations.py`, which asserts the arithmetic against the summaries' own
totals rather than trusting a transcription. The builder also computes source SHA-256s
and an identity digest; those stay in the uncommitted build draft because the
repository secret scanner flags bare high-entropy hex strings, and a line-bound
allowlist entry would break on every regeneration. The sources are in-repo, so the
hashes remain recomputable from git history.

The aggregation across two scopes sums only documented metadata using stable
identities; it never recomputes an unregistered merged result or double-counts the
shared plan. Disjointness is enforced on **executed call identities** and on results
artifact hashes, because the registered study shares one plan and partitions it by
which calls ran. A scope that records no executed calls is refused.

## Review record

This diff was reviewed four times by Codex (Sol/high), read-only, against the tree.
Each round found real defects in work whose own gates were green, so the record is
kept rather than summarised away:

1. **FAIL** — 4 P1 / 4 P2. Fatal: lazy imports put `socket`/`ssl` in the module set
   after the baseline snapshot, so every *valid* replay refused in a fresh process
   while tests passed because they preloaded the same modules. Also: failure
   identities dropped by count-only flattening; no scope-disjointness rule; `all()`
   labelled mixed synthetic/real evidence as real; expectations read twice with no
   hash binding; pre-existing output directory modes unchecked; dangling output
   symlink followed; non-object `expected` raised `AttributeError`.
2. **FAIL** — 6 of 8 fixed; two remained, plus two new P1s: the failure-digest pin was
   required but the loader only accepted integers, so pinning was impossible; and
   plan-hash disjointness would have refused the real study, whose canary and
   remainder scopes share one registered plan.
3. **FAIL** — F2, N1, N2 fixed, no new P1s; F3 survived: without an acceptance
   artifact any V3 plan with matching counts could pass.
4. **PASS** — F3 fixed by making `<scope>::input.plan_sha256` mandatory for every
   scope. Verdict scoped to static review; no execution, tests, edits or commits.

**Limits of this record:** the reviewer never executed the tool, and the tool has
never been run against the private V3 archive, which does not exist in this
repository. Execution evidence here is Hermes' own, and a passing static review is
not a replay result, study evidence or M4 clearance.


## Receipt

Written exclusively (0600 in a 0700 parent) outside the archive. Metadata only:
contract version, observation timestamp, scope count, per-input basename and
SHA-256, synthetic flag, observed-versus-expected comparison, explicit mismatch list,
`replayed` boolean, and `live_enabled: false`, `model_calls: 0`, `m4: "hold"`,
`quality_evaluated: false`, `semantic_support_evaluated: false`. No raw text, tokens,
quotes, marker strings, request bytes or absolute input paths.

Exit 0 means the archive reproduced the frozen expectations, including when the
historical acceptance still fails — reproducing a failure is success for this tool.
Exit 3 means the receipt was written but observed counts differ (a real finding to
investigate, never repaired here). Exit 2 means refusal.

## Acceptance for this milestone

All 12 baseline invariants of the roadmap replay table reproduce from actual
archived artifacts with unchanged hashes. **Missing or unavailable archive inputs
mean blocked for real replay, not a synthetic pass.** Synthetic fixtures prove
mechanics only and must be labelled in the receipt.

Current state: the private archive (plan/results/review/acceptance for both scopes)
is absent from this machine — `captures/v3-study-2026-10-25/` holds only
`summary.json`. Real replay is therefore **blocked pending the owner supplying the
exact whitelist**; the oracle, its guards and its tests are deliverable now.

## Verification

```sh
./.venv/bin/python -m pytest tests/test_v3_archive_replay.py -q
./.venv/bin/python -m pytest --ignore=tests/browser -q
./.venv/bin/python -m scripts.check_agents
./.venv/bin/python scripts/check_security.py
```

No live inference, provider probe, Telegram send, DB migration, deployment, commit
or publication follows from this contract.
