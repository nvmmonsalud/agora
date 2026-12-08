# Reader decision workspace

Base: `861343c` plus the local free-walkthrough changes. The intended reader is the local operator. The reference journey uses the fictional Mica Ridge Battery packet in `evaluation/energy_ma_cases_v1.json`.

## Acceptance

1. Before dispatch, the reader can inspect the execution mode, roster and input capabilities. A supported image reaches only capable council members through a normal run. The text-only launcher continues to refuse images after controls reset.
2. A saved run distinguishes a configured participant from one who received a request or returned an answer. A price or catalog refusal before inference records zero submitted inference attempts. A one-round or incomplete assessment explicitly identifies unassessed disagreement. A historical session does not inherit today's models.
3. A reader can preview the page-addressable text of a bounded PDF, confirm it as a source, and run the usual council action. Unconfirmed or refused PDFs supply no context. Confirmation retains the existing count, byte and trust limits.
4. From the completed or partial session the reader can record a decision, edit a named claim or value, select the supporting source lines, qualify the entry, and explicitly review it. Reopening and Markdown export preserve the reader's entries and evidence separately from generated answers. Concurrent edits do not silently overwrite one another. Trashed records follow existing access and retention rules.
5. Exercise the combined journey in Chromium against a disposable Store with fake providers. Verify image delivery, price refusals, source bounds, worksheet persistence, stale edits, export and historical replay independently. Run the repository's full offline and browser suites and reject skipped tests.

The [paired Energy M&A study](../evaluation-energy-ma-offline.md) separately addresses whether the council improves decisions over a single model. A software smoke test cannot establish that benefit. This milestone grants no provider calls, billing changes, live migration, publication or deployment.
