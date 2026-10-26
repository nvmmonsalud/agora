# Reasoning-aware protocol V2 — implementation checkpoint

Dependency: draft PR #14 at `f8ecb37`. The initial real V1 canary stopped after
two submitted attempts when a council answer exhausted its 512-token allowance
on reasoning without visible final content. It is not a completed canary, and
unused attempts are not permission to retry. Real artifacts remain private and
unchanged; no V2 inference is authorized by the V1 approval.

## Implemented

- Explicit V2 plans use 2048 tokens per council call and 12288 for the single
  model, retaining equal aggregate requested output across the three arms.
  The canary requests at most 36864 output tokens; the remaining scope 258048.
- Provider-default reasoning is explicit; thinking is not claimed disabled.
  V2 requires exact stop finish metadata. Empty, truncated and unknown-finish
  answers stop and never become selected final answers.
- V2 defaults are 120 seconds per call, 2700 seconds per batch and a retrospective
  500000-recorded-token stop. They are authorization limits, not latency forecasts,
  pre-submit token bounds, cash caps or a guarantee the scope completes.
- Typed sanitized failure metadata retains known failed-call usage exactly once
  while the call remains failed. Missing usage remains unknown. Historical
  stored records are not rewritten to retrofit the observability correction.
- V1's default digest, requests, output limits, record shape and finish behavior
  remain supported. Free budget versions are paired with their plan versions;
  paid budgets explicitly refuse V2. No paid accounting gate is relaxed.

## Local evidence and open work

GPT-6.1 Sol orchestrated GPT-6 Luna workers and integrated the changes. The focused
modules passed **206 tests without skips**, including V1 golden-digest/history
checks, strict version/cap rejection, known/unknown failed usage, fake V2 CLI,
and actual synthetic 13+91 HTTP exports with review, inspection and comparison.
JUnit: `captures/reasoning-budget-v2-2026-10-24/focused.xml`. Compile and diff
checks passed; full regression and formal independent PR/CI review are deferred
to November by user instruction.

The [frozen contract](../milestones/2026-10-24-reasoning-budget-v2.md) requires a
fresh exact V2 budget approval before another call. The initial stopped run
cannot be pooled with V2 or promoted into baseline evidence. Actual completed
canary, remaining scope, independent semantic findings, optional skeptic decision
and full M4 resilience remain open. No new live calls, purchases, billing changes,
private account reads or real output publication occurred in worker scope.
