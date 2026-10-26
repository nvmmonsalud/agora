# Provider expiry boundary verification

Date: 2026-10-26. Base merged main `de73cc6` (PR18); local branch
`fix/agora-provider-expiry-boundary`. Governing
[scope](../milestones/2026-10-26-provider-expiry-boundary.md). This is implementation
and offline verification, not live execution or publication authority.

## Corrected behavior

Paid and conditional-Free adapters now check UTC expiry again after the durable
reservation/submission journal write and before counters or HTTP entry. Equality
and past expiry stop the adapter and retain a distinct `aborted` / `not_submitted`
record with `expired_before_send`. The harness leaves that call not_run. Previous
submitted counts, requested tokens and known/uncertain accounting remain intact;
the unsent intent adds no submitted call, output allowance or paid reservation.
The paid journal retains its unused reservation intent for audit. This is a local
unsent-attempt observation, not a provider invoice or verified cash guarantee.

Abort-write OSError also stops without HTTP, preserving the original durable
intent and returning journal_failure without exception text. Two new fixed safe
refusal codes are allowed by the harness; arbitrary adapter messages stay sanitized.
The exclusive run directory stays consumed, with no retry, fallback or resume.
Completed validators continue refusing stopped evidence and extra abort events.
This closes the reproduced journal/fsync window; local pre-send checks do not
prove provider-side start time or establish synchronized distributed clocks.

The status index now identifies merged main `de73cc6`, preserves historical
implementation bases, and distinguishes PR18's completed merge from blocked hosted
CI and from authority for later work. Frozen corpora/registrations/results and
completed evidence schemas, funding assumptions and production policies are unchanged.

## Integration and verification

Sol coordinated two isolated Luna workers with disjoint paid and Free provider/test
ownership. Root owns the shared safe-reason allowlist, four paired V4/V5 regressions,
status, scope and this report. No worker published, used credentials or called a
provider. All transports and evidence in these tests are synthetic.

Pre-fix reproduction, re-measured on a disposable worktree at `de73cc6` carrying only
the allowlist change and the final test files: **15 failed, 113 passed**. Those 15 are
exactly the expiry-boundary cases, failing on expiry-specific assertions — `stop_reason`
reported `adapter_stopped` after the crossing call had already been sent, one extra
transport attempt, and a journal with no `aborted` record. The three just-before-expiry
controls pass on both sides, so the correction does not over-block. The two refusal
pinning tests also pass on both sides by design: they cover pre-existing validator and
allowlist behavior rather than this correction.

Post-fix, the same four touched modules pass 128 cases. Full offline core passes 1372
cases with zero skips, JUnit-checked by `scripts/check_test_results.py`. The browser
suite was run anyway (25 cases, zero skips) although no UI or trust-boundary code
changed. `check_agents` (8 roles), `check_evaluation` (8 cases, 0 model runs),
`check_security`, `pip-audit --strict`, `npm audit --all-levels` and `git diff --check`
all pass. Node 24 was present for the JS checks. Deterministic journal hooks advance UTC
only after the original write/fsync; equality, past and just-before controls, prior
accounting, abort-write failure, redaction, one-use leases, completed-evidence refusal
and no candidate continuation are exercised. No sleep-based timing assertion or actual
expiry grant is used.

Reach of the fix: the paid and Free adapters are the only two HTTP entry points in the
repository, and the V4/V5 `_PolicyAdapter` types subclass `FreeQuotaOllama` while
overriding only `__init__`, so all four adapters inherit the recheck. Other expiry gates
already refuse on equality (`instant >= expires`), so no mirror-image `>` defect exists
elsewhere.

## Independent review

Standards and Spec reviews ran as separate sessions against the fixed diff. Both reported
no Critical or High finding in the code, and Spec judged every contract clause met. Their
Medium findings were closed rather than deferred: one test now proves that a completed
bundle carrying an extra `aborted` record is refused by both evidence validators, and
another pins the arbitrary-text `adapter_refused` fallback after the allowlist change.
Style findings were applied: both adapters build the same named abort record, the
pre-existing journal-OSError paths now carry a comment explaining why their
reason/`stop_reason` pairing differs from the abort path (behavior unchanged and left for
separate work), the just-before control is its own Free test instead of an early-return
parameter, the transport-count assertion runs before report assertions, and the paired
validator assertions pin their specific refusal messages instead of any `ValueError`.

## Remaining gates

No hosted CI run, publication, merge, billing change, live database operation, provider
inference, Telegram delivery or deployment occurred; the correction exists only as a
local commit on `fix/agora-provider-expiry-boundary`. Existing main hosted CI was blocked
at startup by GitHub billing/spending limits; it was not a passing hosted check. Any
future live operation still requires its own fresh exact grant and readiness; consumed
grants stay consumed. V5 confirmation and M4 remain held; structured real execution
remains unsupported/blocked under its separate contract.
