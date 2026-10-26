# Conditional Free-quota execution — implementation checkpoint

Dependency: draft PR #13 at `e98a4d2`. Formal PR checks and independent PR review
are deferred to November; this slice is not merged or live execution evidence.

## Implemented

- A separate strict funding manifest preserves the frozen 13-call canary and
  91-call remaining scopes. It records expected additional cash of zero under
  an explicit prepaid-funding assumption, not a verified provider-side cash cap.
- Exact manifest approval and explicit acceptance of that residual assumption
  are required before creating a run path or client. Account/model/key-binding
  evidence is supplied privately; no keys or account discovery occurs here.
- The adapter serializes non-streaming requests without retries or fallbacks,
  enforces byte/time/call/requested-output limits, and journals attempts durably.
  Missing usage, quota errors, uncertain attempts and failures stop the scope.
- The remaining constructor validates actual canary evidence and independent
  review against the exact declared hashes before any further execution.
- Tagged free-journal inspection and comparison distinguish nominal usage from
  unverified cash charges. Input/hidden-reasoning bounds remain explicitly unknown.
  Paid budget/provider modules are unchanged from the dependency branch.

## Local validation and limits

GPT-6.1 Sol orchestrated GPT-6 Luna workers and integrated the modules. The nine
focused modules passed **181 tests without skips**. Tests cover synthetic actual
HTTP exports for both scopes, offline CLI, faults, strict types/digests/times,
key/approval/assumption gates, bounded responses, durable journals, path races,
forgeries, canary-review binding and truthful per-arm aggregation.

JUnit: `captures/free-quota-execution-2026-10-24/focused.xml`. Compilation and
diff checks passed. No full regression run or formal independent PR review is
claimed. Synthetic execution proves exercised mechanics, not provider contracts,
actual free funding enforcement, semantic quality or artifact authenticity.

No private account observations, fingerprints, budgets, API keys or actual
provider answers are committed. Actual inference and approval remain separate
operator actions. These modules do not complete the live canary, remaining
comparison, independent semantic assessment, optional skeptic or M4 resilience.
