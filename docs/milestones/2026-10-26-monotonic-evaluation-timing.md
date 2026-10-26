# Offline monotonic evaluation timing

Frozen before implementation on 2026-10-26. The
[actual V5 screen](../reviews/2026-10-26-answer-focus-screen.md) remains failed.
This slice implements a prospective measurement building block, not a replacement
V5 executor, evidence admission path, quality intervention or live grant.

## Preparation and ownership

Base: `5c4cf6429bd33965e4f99344f517eee4a2f51956` plus the intentional local
overlay, snapshotted before changes. Root Sol owns this contract, integration,
documentation and validation; a bounded Luna worker owns only new
`agora/evaluation_timing.py` and `tests/test_evaluation_timing.py` in an isolated
worktree. Read root instructions, PRODUCT/STATUS/workflow/reading map, nested
backend/test instructions, the V5 execution contract and latest screen report.
Separate Sol Standards and Spec sessions review the fixed slice afterward.

## Version and interfaces

Add a standard-library-only leaf module, with no application/provider imports,
file operations, credentials, network or import-time clock reads. Use
`agora-evaluation-timing-1` envelopes `{sha256, timing}`. Content hashing follows
the repository canonical JSON convention, preferably through its stdlib leaf.

- `capture_clock_anchor(*, clock_domain_id, monotonic_ns=..., utc_now=...)`
  records an explicit opaque domain, absolute monotonic nanoseconds and UTC sample.
- `capture_clock_boundary(anchor, *, monotonic_ns=..., utc_now=...)` records
  the same domain, nonnegative integer `offset_ns` and a separate observed UTC sample.
  Inject clock functions for deterministic tests; defaults read clocks only on call.
- `make_timing_capture(*, study_sha256, stage, synthetic, policy_order, anchor,
  stage_end, policy_intervals, results)` builds and seals a detached capture.
- `validate_timing_capture(envelope, *, study_sha256, stage, policy_order, results,
  allow_synthetic=False)` checks exact external bindings and returns redacted
  timing metrics, or a generic `ValueError` without raw input diagnostics.

The timing payload has exactly `version`, `study_sha256`, `stage`, `synthetic`,
`policy_order`, `anchor`, `stage_end`, `policy_intervals`, `results_sha256`.
Anchor keys: `clock_domain_id`, `monotonic_ns`, `observed_at_utc`. Boundary keys:
`clock_domain_id`, `offset_ns`, `observed_at_utc`. Each policy interval has exactly
`start` and `end` boundaries. There are exactly two ordered, distinct policy IDs
(lowercase letters/digits/hyphens, 1–64 characters); stage is screen or confirmation.
Domain is a nonempty bounded opaque string; digest strings are lowercase SHA-256.

`results` maps those exact IDs to supplied `{sha256, report}` envelopes. Validate
each report's canonical content hash, finite nonnegative `elapsed_seconds` and
matching literal boolean `synthetic`; other report fields remain protocol-owned.
`results_sha256` is the explicit mapping from each policy ID to that result's
SHA-256 (not a second digest of that mapping). The capture binds result hashes,
study, stage, policy order and synthetic identity.
This content coherence does not establish provenance or semantic correctness.

## Clock and compatibility boundaries

All nanosecond values are exact nonnegative integers bounded by signed 64-bit range;
booleans/floats are refused. Every boundary shares the anchor's domain. Offsets
must fit within the stage and each policy, with control-order nonoverlap and end
after start. Convert reported elapsed seconds conservatively to integer nanoseconds
using decimal-string arithmetic and ceiling; reject genuine containment overruns.
No tolerance is added to rescue the old artifact.

UTC samples must be valid UTC timestamps but may move backward or forward. They
are diagnostic observations only; ordering, elapsed and containment use monotonic
offsets exclusively. This does not change approval expiry, freshness or provider
submission checks, which remain responsibilities of the governing executor.

Do not modify V1–V5 results, policies, plans, corpora, schemas, runners, budgets,
gates or their UTC containment checks. Do not retrofit captures from legacy logs
or claim the standalone checker clears a failed study. A future executor must
capture these observations contemporaneously, bind them under a separately frozen
execution/evidence/budget contract and obtain a fresh exact grant. No such adapter,
CLI or inference support is added here; production defaults and M4 hold remain.

## Acceptance and verification

Deterministic synthetic regressions reproduce the observed 65.829 ms wall-clock
discrepancy while same-domain monotonic containment passes. Also exercise backward
and forward UTC changes, true monotonic overrun/order/overlap, malformed hashes,
domains, types, offsets, UTC, unknown fields, result binding and synthetic identity,
input/output detachment and no import-time clock or external side effects.
Synthetic results remain explicitly labeled and require inspection opt-in.

Run focused tests, one full offline core suite with zero skips, agent/protocol,
explicit new-file secret and whitespace checks, and fixed-slice local reviews.
Root replays V5 failure/refusal without modifying private artifacts if available;
unavailable private evidence is a stated limit, not a passing replay.
Browser tests are outside this non-UI slice; formal CI/PR remains deferred.
