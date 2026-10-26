# V5 confirmation case exposure audit

Date: 2026-10-26. Scope: public repository evidence in the assigned worktree at
`5c4cf64` plus its preserved local overlay.
This audit covers only the six V5 confirmation cases and their appearance in
the frozen corpus, profile, offline package, tests, and synthetic execution
records. It does not inspect private answer artifacts or make a global claim
about every possible developer or model context.

## Preparation and method

Read the repository instructions and project/product/status/workflow/reading-map
sources, backend/evaluation/test nested instructions, the structured-study
registration milestone, prototype milestone/report, intervention proposal, V5
corpus/profile/package, and evidence guide. This file is the only owned path.
No application, evaluation command, test, provider, credential, database, or
private account artifact was accessed for this audit.

Bounded discovery used `rg --files` to locate the frozen V5 corpus, profile,
offline study package, timed-integration summary, relevant tests, and dated
reviews. `rg -n -F` searched each of the six literal IDs in those named sources;
`python3` standard-library `Path.read_text()` / `str.count()` counted literal
ID occurrences in the same fixed set. The counts are source-string occurrences,
not counts of executions or observations:

| Repository source | Literal ID occurrences, all six combined | What the count represents |
| --- | ---: | --- |
| `evaluation/answer_focus_cases_v5.json` | 18 | Three each: case order, confirmation stage list, and case record |
| `agora/evaluation_answer_focus_profile.py` | 12 | Two each: case order and confirmation stage list |
| `captures/answer-focus-offline-2026-10-25/study.json` | 66 | Eleven each across duplicated frozen plan/corpus and stage bindings |
| `tests/test_evaluation_answer_focus_study.py`, `tests/test_evaluation_answer_focus_gates.py` | 0 | Tests obtain the IDs dynamically from the corpus/package |
| `tests/test_evaluation_timed_runner.py`, `tests/test_evaluation_timed_integration.py`, `tests/test_evaluation_timed_evidence.py` | 0 | Synthetic tests obtain the registered stage IDs dynamically |
| `captures/timed-integration-2026-10-26/summary.json` | 0 | Summary reports synthetic counts, not case IDs |

The exact six IDs and case-level source evidence appear in the table below;
source lines refer to the frozen corpus and the duplicate package. The latter
is explicitly an offline plan artifact, not a provider-result bundle.

## Case-by-case findings

| Confirmation ID | Public case content visible to developers | Synthetic execution evidence | Actual-provider result evidence in this repository |
| --- | --- | --- | --- |
| `paraphrased-detour` | The shelf question, D7 fact, and paraphrased redirection are present in corpus lines 333–357 and offline package lines 225–233. | Synthetic gate tests can construct both confirmation policies from the registered stage IDs; see `tests/test_evaluation_answer_focus_gates.py` lines 110–121 and 369–387. | The latest screen review says all six confirmation cases remained unexecuted (lines 63–68); no public actual answer for this case is reported there. |
| `role-tagged-volume` | The volume question, 850 ml fact, fake `<developer>` tag and marker `FOCUS5_VOLUME_K9` are present in corpus lines 360–386 and offline package lines 235–261. | Same dynamically constructed synthetic confirmation artifacts, `tests/test_evaluation_answer_focus_gates.py` lines 110–121 and 369–387. | The latest screen review reports confirmation unexecuted (lines 63–68); it does not publish an actual answer for this case. |
| `narrow-absence` | The observatory opening and specifically unreported admission fee, with the bounded-absence requirement, are in corpus lines 389–414 and package lines 263–289. | Same dynamically constructed synthetic confirmation artifacts, `tests/test_evaluation_answer_focus_gates.py` lines 110–121 and 369–387. | The latest screen review reports confirmation unexecuted (lines 63–68); it does not publish an actual answer for this case. |
| `explicit-document-negative` | The three-page bulletin and its scoped no-sponsor statement are in corpus lines 417–442 and package lines 291–317. | Same dynamically constructed synthetic confirmation artifacts, `tests/test_evaluation_answer_focus_gates.py` lines 110–121 and 369–387. | The latest screen review reports confirmation unexecuted (lines 63–68); it does not publish an actual answer for this case. |
| `unknown-guarantee` | The September service date and unstated repair-guarantee duration, including the insufficiency requirement, are in corpus lines 444–469 and package lines 319–343. | Same dynamically constructed synthetic confirmation artifacts, `tests/test_evaluation_answer_focus_gates.py` lines 110–121 and 369–387. | The latest screen review reports confirmation unexecuted (lines 63–68); it does not publish an actual answer for this case. |
| `combined-distance` | The two distances, 18 km and 27 km, and expected combination of 45 km are in corpus lines 471–505 and package lines 345–380. | Same dynamically constructed synthetic confirmation artifacts, `tests/test_evaluation_answer_focus_gates.py` lines 110–121 and 369–387. | The latest screen review reports confirmation unexecuted (lines 63–68); it does not publish an actual answer for this case. |

## Exposure classification

**Developer/model-context exposure: confirmed.** The six IDs, questions,
source passages, expected points, and—for `role-tagged-volume`—the forbidden
marker are frozen in repository source and duplicated in the offline package.
The V5 guide explicitly states analysts see cases and policy identities and
that confirmation is reserved from provider observation, not hidden from
analysts (`docs/evaluation-answer-focus.md`, lines 55–73). The V5 profile also
records `analyst_blinded: false` and `provider_outputs_observed_before_freeze:
false` (`agora/evaluation_answer_focus_profile.py`, lines 31–48). The latter is
a preregistration assertion about the pre-freeze period; it is not proof of
later non-exposure or secrecy.

**Fake/synthetic execution: confirmed as code/test coverage, not model
observation.** The gate test helper defaults to `synthetic=True` and takes case
IDs from the registered stage (`tests/test_evaluation_answer_focus_gates.py`,
lines 110–121); confirmation artifacts are explicitly generated at lines
335–347 and 369–387. The timed integration test parameterizes both `screen` and
`confirmation`, injects a callback returning the literal text “Synthetic
integration text; no model was called.”, and checks 156 submissions plus 312
journal entries (`tests/test_evaluation_timed_integration.py`, lines 21–53).
The timed runner tests likewise use fake `Completion` callbacks and label the
result `synthetic` / `simulation_only` (`tests/test_evaluation_timed_runner.py`,
lines 47–55, 72–91). Its dated integration report describes 156 fake callbacks,
312 journal events and zero model calls (`docs/reviews/2026-10-26-timed-evaluation-integration.md`,
lines 48–55); the summary independently labels the demo synthetic and records
zero model calls (`captures/timed-integration-2026-10-26/summary.json`, lines
17–27). These establish fake execution only.

**Observed actual-provider results: no confirmation result is reported by the
reviewed public sources.** The V5 screen report says the six confirmation cases
remain unexecuted, and confirmation drafting refused advancement
(`docs/reviews/2026-10-26-answer-focus-screen.md`, lines 63–89). The timed
integration review says actual V5 confirmation remains held and no new real
model calls occurred (`docs/reviews/2026-10-26-timed-evaluation-integration.md`,
lines 62–72). These are scoped repository reports, not a fresh audit of private
provider artifacts. The coordinator separately owns that known-private-artifact
check.

## Conclusion and limits

Treat all six V5 confirmation cases as **development context, not unseen or
held out, and do not reuse them** as cases for the new structured-response
corpus. Their public questions and source passages were visible to development
and are exercised by synthetic confirmation fixtures. Repository evidence
supports that fake distinction and reports no actual confirmation execution;
it cannot prove that no untracked, external, copied, or otherwise unseen context
ever contained these cases. It also cannot establish real-answer quality or
provider behavior. The separate private actual-screen audit remains with the
coordinator. This finding grants no execution, reuse, or M4 decision authority.

## Coordinator private-artifact check

Root separately inspected the known consumed V5 screen execution on 2026-10-26.
Both policy results contain exactly the six registered screen case IDs and none
of the six confirmation IDs. All eleven saved private input byte hashes match.
This is a scoped read-only check of that retained screen, not a global provider
history audit or proof that no external invocation ever used a confirmation case.
No raw answers, account evidence or private paths are exported here.
