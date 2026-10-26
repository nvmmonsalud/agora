# Offline regression tests

Read root instructions and the owning domain's reading-map entry. Every worker
owns relevant regression tests within its assigned paths. Preserve `conftest.py`
setup before app imports, injected fake providers and disposable databases.
Patch canonical Runtime/Store seams; never open the live DB or load real keys.
No live provider probes, Telegram sends or billing/account operations. Keep real
versus synthetic artifact declarations explicit, including negative gate coverage.
Node must execute JS syntax/behavior checks. Record skipped tests explicitly;
use `scripts/check_test_results.py` with JUnit reports to reject empty/skipped suites.
Run scheduler suites sequentially; concurrent duplicates can distort timing.
Read `browser/AGENTS.md` for actual Chromium journeys. Do not rewrite assertions
or loosen timeouts merely to turn failures green; diagnose the behavior first.
