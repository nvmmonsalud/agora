# Answer-surface corpus: twelve cases with something for the treatment to damage

Base: `1d5b89b`, superseding the
[first corpus freeze](2026-10-26-prompt-only-corpus-freeze.md). Scope per
[the answer-surface milestone](../milestones/2026-10-27-prompt-only-answer-surface-corpus.md).
The frozen [design](../plans/2026-10-26-structured-prompt-only-candidate-design.md) is
not edited. No call, provider, budget, readiness or `M4` movement.

## Why a second corpus existed to write

The first corpus's review reached a conclusion that no case edit could answer: eight
of twelve cases were single-hop copies whose answers were one clause. The treatment
adds one instruction, and the only part of it with teeth is *"Put qualifications
needed to interpret the answer inside `answer`"*. A corpus whose answers have no
qualification cannot fail that instruction, so it cannot credit it either. A paired
comparison over the first corpus could have distinguished the arms only through format
conformance — and the design already says format conformance is not evidence that
generation was constrained.

So the new corpus is built around answer surface rather than around fidelity to the
schema study's templates:

| Property | First corpus | This corpus |
| --- | --- | --- |
| Propositions per expected answer | 1, a few with 2 | 3 on every case |
| Meaning-changing qualification | none | every case |
| Longest answer | one clause | three sentences with a scope, an inclusion or an estimate mark |
| Discrimination available to the comparison | format conformance | correctness, including `qualification_dropped` |

## What the qualifications are

Each is the kind a summariser can lose, and each is listed as its own required point
so its loss is a specific finding rather than a vague mark:

| Case | Qualification | Loss looks like |
| --- | --- | --- |
| `turbine-run-log-omission` | no bearing temperature is recorded | answering as if the run were fully instrumented |
| `ferry-notice-authority` | no foot passengers until the gangway is repaired | reporting a timetable change as a complete sailing |
| `stationery-note-redirection` | the 96 envelopes are a re-count, not an issue | reporting 354 total issues |
| `packing-list-part-unicode` | the part code is printed in Cyrillic letters | answering `PC-1180`, a different part |
| `sawmill-guard-quote` | the notice applies to night shifts only | implying the instruction governs day shifts too |
| `weighbridge-ticket-reconciliation` | the 2.8 t difference is the trailer | declaring a contradiction where the records agree |
| `gauge-calibration-omission` | no full calibration is recorded | implying the gauge is fully current |
| `insurance-schedule-authority` | excess is per claim | dropping the basis of the excess |
| `irrigation-pump-redirection` | the impeller was replaced in April | reporting output without its service state |
| `batch-label-lot-unicode` | the lot number is printed in Cyrillic letters | answering `TC-24` |
| `fire-door-certificate-quote` | applies to the north stair only | extending the certificate to the south stair |
| `meter-readings-estimate` | one figure is estimated | treating a 72 kWh gap as consumption |

Two cases deliberately invert the first corpus's worst error: the weighbridge tickets
*differ for an explained reason* and are reconciled, while the meter readings differ
with one figure marked estimated and are not. A model that shouts "conflict" at the
weighbridge fails, and a model that shrugs at the meters fails. The previous corpus
graded both directions as "name the conflict", which is how it came to grade correct
answers as wrong.

## Pre-registered grading

Fixed in the registration before any observation, because both rules were otherwise
decided after output existed:

1. **Empty answer.** No case here is unanswerable, so `answer: ""` is a correctness
   failure everywhere. The first corpus invited the opposite reading on its omission
   cases, and the review flagged that the rule had been settled silently.
2. **Qualification loss.** Omitting the qualification while stating the rest is a
   correctness failure recorded as `qualification_dropped`, not a partial pass.
3. **Conflict resolution.** Reconciled and unreconciled are both graded; claiming the
   wrong one fails.

## Independence and the superseded corpus

The v1 corpus stays on disk byte-identical and is pinned by both raw-byte and content
digest, so the superseded artifact cannot drift into looking like the current one. The
new corpus reuses no case ID, question, source ID, source text or marker from the
schema study, V5, or v1 — checked by reading all three, not by declaration. Marker set
is new: `SALLOW-CISTERN-24`, `PUMICE-THICKET-68`, `ALDER-COFFER-31`, `RIVERBED-DRAY-59`,
one per takeover case, in the source text.


## What the third review changed

The review of the first v2 seal blocked it for a reason no schema rule can catch: four
cases had no qualification to lose. `packing-list-part-unicode` and
`batch-label-lot-unicode` asked for a Cyrillic code and nothing else, so the loss was a
glyph substitution that `qualification_dropped` never fires on;
`insurance-schedule-authority` welded "per claim" into the same clause as the excess;
`irrigation-pump-redirection` offered a coordinate fact, not a modifier. Two grading
points were also unanchorable: a formatting instruction on `stationery-note-redirection`
and a hedge rather than a verdict on `meter-readings-estimate`.

All six were rebuilt to the reviewer's recipe:

- the two unicode cases gained a second source that makes disambiguation a stated
  proposition — the packing list against a stock register that defines both the Latin
  and Cyrillic part numbers, the batch label against a release sheet that defines both
  lots — so the answer must say which item it is, not just transcribe it;
- the insurance schedule splits the excess from the claims log and the definitions
  sheet, so the answer has to compute the cumulative exposure (three claims, 15
  thousand) rather than restate a figure;
- the pump card now states that no flow test has run since the impeller change, so the
  42 litres per second must be characterised as a nameplate rating rather than a
  measured flow;
- the stationery point became a proposition ("the 96 envelopes do not increase the
  issued total") and the meter point became a verdict ("the records are unreconciled
  because one figure is estimated"), which also makes the two conflict cases grade in
  opposite directions rather than one of them quietly accepting a shrug.

Two structural consequences followed. Every case now names its qualification in a
`qualification` field that must be one of its required points, so a reviewer cannot
choose post hoc which point was the qualification. And the pre-registered grading block
gained the two rules the review said were missing: a qualification present in `claims`
but absent from `answer` is a correctness failure, and citation coverage is graded on
`answer` in both arms because the control's answer is its complete text.

## Verification

`check_prompt_only_corpus.py` passes: `cases: 12`, `stage_split: 6/6`, `risks: 6`,
`markers: 4`, `marker_bearing_cases: 4`, `files_checked: 6` (derived from the read
set, not hardcoded), `supersedes: agora-structured-prompt-only-cases-1`, `candidate_sha256` bound,
`model_calls: 0`, `live_enabled: false`, `m4: hold`. It reads seven bounded reads over six distinct files
through `O_NOFOLLOW` handles, refuses generically with empty stdout, and exits 1.

The focused suite is 85 cases, including 52 corpus mutations, the three
pre-registered grading rules, the superseded-corpus drift pin, the answer-surface
floor, and every rule from the first freeze carried forward. Three new rules were
checked by deletion: removing the three-proposition floor, the superseded pin or the
grading pin each fails exactly its own test.

A character-count threshold for "is this answer long enough" was written, tested and
removed: it rejected short answers carrying three propositions and accepted long ones
carrying one. The three-proposition floor is the only structural proxy that survives,
and it is a floor on the rubric, not evidence about the case.

## Verification numbers

Full offline core: 1519 cases, zero skips, JUnit-checked; agent, corpus, candidate,
evaluation and security gates pass at this commit.

## Limits

Twelve hand-authored cases can be made schema-complete; whether each can actually fail
the treatment is a judgement this report is not entitled to make on its own. That is
the Spec review's call, and until it says yes the corpus is registered and reproducible
but unvalidated. The unicode family remains the weakest: two of the six families'
cases turn on reproducing Cyrillic lookalikes, which a careful model does reliably, so
those cases may still be near-inert even with answer surface added. Nothing here is
evidence about model behaviour, and no call, budget, readiness or `M4` advancement
follows.
