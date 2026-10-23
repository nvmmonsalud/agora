# Answer workspace — frozen UI contract

Approved direction: a production-ready answer-first workflow for Agora's local model council, using neutral light surfaces, one restrained accent, system sans text, and progressive detail. Preserve API contracts and the security boundary; no framework, external assets, backend endpoints, or live provider/database/Telegram calls. Workers do not commit or publish; the parent orchestrator handles the approved integration, review, and PR handoff.

## Markup and behavior contract

- Preserve every existing DOM ID and member card ID; `forceAll`, `skipR2`, `skipVote` become checkbox inputs in `details#run-options`. Only `button#go` launches; label it “Run analysis”.
- Keep `q`, `budget`, `template`, `vote-reason` and source inputs persistently labeled. `#run-feedback` is an always-rendered polite status paragraph, visible for validation/fetch/stream failures and stop explanations. Preserve inputs after failure.
- Add `button#stop-run` (hidden while idle), `p#stop-help`, `section#answer-workspace` (hidden initially) with `div#answer-content`, `p#answer-status`, `div#answer-citations`, `div#answer-dissent`. Keep answer rendering sanitized and citations resolved mechanically. Add `p#empty-state` as visible initial guidance.
- Add `div#participant-roster` for compact idle participant names and `details#member-details` containing existing `#grid`. Add `details#technical-details` containing classify/voting/convergence panels. Participants expand while working and collapse after terminal completion. Keyboard member shortcuts open the member details; voting shortcut opens technical details. Existing panels retain their IDs.
- Order results: Council answer, evidence/source passages and dissent, member details, then vote/convergence/routing details. Move `#source-run` near answer within the results area; source input composer stays above it. No empty output cards in initial visible content.
- Once a run is accepted, close the source and options editors without clearing their values. On terminal/replayed results, offer a semantic Read council answer link with a focusable answer target. The roster shows the selected template or actual routed participants, rather than unused council members.
- Foreground Stop aborts browser observation through AbortController and existing disconnect cancellation; describe cancellation request honestly without a claim of durable server confirmation. Background control reads “Stop watching”; its helper explicitly says the job continues. Preserve partial/replay/deadline/citation states and skipped-round-two fallback.
- A stop during asynchronous source preparation must prevent submission. An unavailable or empty Arbiter answer stays unavailable; peer responses never silently become the Council answer. Retained earlier Arbiter rounds and their citation reports remain matched when a later round is skipped. Run outcome and selected-answer status must both remain visible.
- Navigation uses semantic links and same-tab page transitions. Archive search/filter/export/trash stay available. Secondary page shells share neutral light typography and responsive overflow.

## Acceptance

- Prose 16px with approximately 70ch reading measure; body text contrast at least 4.5:1. Clear focus, native labels/disclosures, 44px touch controls, reduced motion, no horizontal viewport overflow at 375/768/1440 or 200% zoom.
- Exercise initial, sourced completion, background, replay, partial/cancelled, empty/error states using fake providers and disposable databases only. No external browser requests or CSP violations.
- Regression tests cover checkbox options without launching, one primary launch, visible error/empty feedback, truthful foreground/background stop, answer ordering and evidence/dissent, keyboard disclosures, and narrow layout. Full offline suite and actual Chromium fake journeys pass.
- Save initial/completed desktop and narrow browser screenshots. Review implementation against repository standards and this spec independently before handoff.
