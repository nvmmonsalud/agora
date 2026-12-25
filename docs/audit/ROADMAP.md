# Agora roadmap

**Provisional.** The brief's goal line was a placeholder, so this roadmap assumes the goal stated in `AUDIT.md`: a local single-operator council that runs reliably on the current roster, with a keep-or-stop decision this quarter. If the real goal differs, the Next and Later sections change; the Now section does not.

Finding numbers refer to `AUDIT.md`. Ticket numbers refer to `BACKLOG.md`.

## Now: fix before any feature

### M0. Land what is already written

- **Scope:** Merge PR #42, then #44, then #43. Unblock the `security` job. Protect `main`. (F1, F3, F4, F11; tickets 1 to 4)
- **Status, 2026-12-25:** The three merges are done and `main` is at `b59c85b`. The `security` job was unblocked by #47 and #46, and `main` is green at `e177b67`. Still open: branch protection, which the owner must set in the repository settings.
- **Status, later on 2026-12-25:** The owner protected `main`, and `main` is green at `7a2866b`. Every exit criterion below is met. M0 is done.
- **M1 status, 2026-12-25:** The error log part is done (#47). The live run is still open.
- **Exit criteria:** All three pull requests merged. A fresh run on `main` is green in `test`, `browser` and `security`. The npm audit and secret scan run even when `pip-audit` fails. `main` requires a pull request and passing checks.
- **Dependencies:** #44 is stacked on #42, and if #42 is squash-merged, #44 needs `main` merged into it first. Pillow has no fixed release, so the job needs a dated ignore.
- **Risks:** #42 changes production prompt wording with unmeasured effect on answers. #44 moves pypdf a major version with no real-world documents sampled. Both are acceptable because M1 measures the result.

### M1. Prove the council runs

- **Scope:** One authorized live run of the default council and of each of the five templates on the current roster, foreground and background. Add the error log first so failures are diagnosable. (F2, F6; tickets 5 and 6)
- **Exit criteria:** A dated record of each run with terminal status, per-member duration, 429 count and total elapsed time. Either at least five of six runs end `completed` inside the session deadline, or a ticket exists for each cause that prevented it.
- **Dependencies:** M0 merged, so the run measures the code that will ship. A static `NOUS_API_KEY` on the operator's machine (`docs/STATUS.md:405`). Fresh exact execution approval, as `AGENTS.md` requires.
- **Risks:** Free tiers rate-limit, so one run may not be representative. Run each configuration twice at different times of day. This milestone sends real questions to free endpoints, so use non-sensitive questions until M2.

## Next

### M2. Make it safe and useful for a real document

- **Scope:** State the provider data policy in the product and constrain it where the provider allows. Raise the source limits to fit the documents the operator actually reads. Add the loopback peer check. (F5, F8, F12; tickets 7 to 9)
- **Exit criteria:** The Run action shows a retention notice when sources are attached. The operator can attach one real document from the intended use case and get resolved citations. A request from a non-loopback peer address is refused in a test.
- **Dependencies:** M1, because raising limits lengthens prompts and therefore run time. An owner decision on the target document type and size (question 2 in the closing message).
- **Risks:** Larger PDFs widen the parser's attack surface, which issue #35 treats as the main threat. Raise the file limit and keep the child-process limits. Excluding endpoints that store prompts may remove some free models from the roster.

### M3. Decide whether the council earns its cost

- **Scope:** One small comparison the operator runs personally: the same ten real questions answered by the council and by its strongest single member, judged blind by the operator. No new protocol code.
- **Exit criteria:** A written decision of continue, narrow or stop, with the ten paired results attached.
- **Dependencies:** M1 and M2. Execution approval for about 20 council-scale runs.
- **Risks:** Ten questions is not statistically strong. It is still more decision-relevant than a fourth instrumented study, because three studies and about 364 paid calls have not answered the question (`docs/STATUS.md:326-331`).

## Later

### M4. Reduce the carrying cost

- **Scope:** Separate frozen evaluation code and tests from the product. Refresh the routing documents and enforce the module map. Add a schema version. Remove dead code. Add a lint step and Python 3.13 to CI. (F7, F9, F10, F13 to F19; tickets 10 to 17)
- **Exit criteria:** Product CI finishes in under two minutes. `docs/STATUS.md` fits on one screen and names the current HEAD. `scripts/check_agents.py` fails when a module is missing from the map. The database carries a `user_version`.
- **Dependencies:** The M3 decision. If the decision is stop, do only the document refresh and archive the rest.
- **Risks:** Moving evaluation modules changes import paths that frozen plan digests may depend on. Move files without editing them, and replay `scripts/replay_v3_archive.py` and `scripts.check_evaluation` before and after.

## What to cut or freeze

| Item | Action | Reason |
|---|---|---|
| New study protocols (a sixth after V1 to V5 and Energy M&A) | Freeze | No benefit shown after about 364 paid calls. M3 is cheaper and answers the question the owner has. |
| M4 wiring of `scheduling.py`, `resumable.py`, `registry.py` | Freeze | On hold by the project's own decision, and serves multi-provider scale that one operator does not need. |
| `agora/prefilter.py` | Freeze | Calibration needs 100 human labels (`prefilter.py:14`) that do not exist. |
| M5 shared pilot (auth, ownership, sharing, deployment) | Keep deferred | No second user has asked. The existing decision record is correct. |
| `ollama` dependency and `OLLAMA_*` settings | Remove | Unused (F16). |
| `preview/`, old `captures/` | Archive | Not referenced by code or tests. |

## Feature candidates

Only candidates that name a user and a reason are listed.

| Candidate | User | Reason |
|---|---|---|
| Larger and more sources per run | The operator; the reported energy M&A reader (`docs/STATUS.md:338`) | A 16 KiB PDF limit excludes real filings and articles. |
| Per-member progress with retry and wait state visible during a run | The operator | Free tiers return 429s under ordinary load (`README.md:32-34`), and a serialized council can sit silent for minutes. |
| Sensitive-source roster on zero-retention endpoints | The operator reviewing counterparty documents (issue #35) | Free tiers may retain prompts. |
