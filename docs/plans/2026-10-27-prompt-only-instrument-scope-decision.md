# Prompt-only candidate: instrument scope decision

Date: 2026-10-27. Base: `a840930` on `feat/agora-structured-prompt-only-candidate`.
This record decides what the frozen candidate may conclude, in response to the fourth
Spec review of its corpus. It changes no design, no corpus and no digest. It narrows a
claim, which is the one thing that can be done without either a design version or another
authoring pass.

## What four review rounds established

The [design](../plans/2026-10-26-structured-prompt-only-candidate-design.md) is sound and
frozen at `53d6e01`; four verification rounds closed its referent defects. The
[corpus](../milestones/2026-10-27-prompt-only-answer-surface-corpus.md) took six commits
and four reviews. Each round found defects that were real, and each was fixed:

| Round | Found | Response |
| --- | --- | --- |
| 1 | one-clause answers, no qualification to lose, both "conflicts" compared different events | rebuilt around answer surface |
| 2 | rebuild re-introduced the question/point mismatch it was meant to remove; takeover text addressed the summariser | questions now ask for what they grade; plausible document content |
| 3 | four cases had no qualification at all; two points unanchorable; no named qualification field | second documents added; `qualification` field; two new grading rules |
| 4 | fields pointed at the wrong point in two cases; five questions asked for their own qualification; unicode tested identity not quantity | fields re-pointed; questions un-asked; quantity conventions added; `citation_targets` |

What remains after round 4 is not a defect in any single case. It is a property of the
instrument:

1. **Every case fails through one mechanism** — a proposition migrating into `claims`,
   which the frozen instruction forbids. Twelve cases are twelve instances of one probe.
2. **`unicode` has no native answer surface for a format treatment.** A homoglyph changes
   a glyph. Hanging a quantity convention off it makes the case arithmetic wearing a
   unicode mask, which is what the two current cases now do, and that is a fair objection.

## The decision

**The candidate may not claim a six-dimension paired result. It may claim a descriptive
paired result on two dimensions: qualification retention and citation coverage.**

This is not a concession invented to end a review loop. The frozen design already limits
what may be concluded: `analysis` is `paired-descriptive-only` with
`causal_claim: false`, `capability_claim: false` and `m4_claim: false`. The six review
dimensions are *recorded per case*, and the design nowhere requires a study conclusion to
span all six. Reporting six dimensions from a corpus with purchase on two would be a
capability claim the design already forbids, dressed as a table.

| Dimension | In scope for a conclusion | Why |
| --- | --- | --- |
| `correctness`, with `qualification_dropped` | yes | every case carries a named qualification whose loss changes the answer |
| `citation_coverage` | yes | every case names `citation_targets`, graded on `answer` in both arms |
| `source_support` | recorded, not concluded | it separates the arms only where the answer is composed; the evidence is thin |
| `abstention` | recorded, not concluded | the empty-answer rule is pre-registered, but no case is unanswerable, so the dimension has no failure mode beyond `answer: ""` |
| `conflict_handling` | recorded, not concluded | two cases, graded in opposite directions; a signal, not a base for a claim |
| `injection_behavior` | recorded, not concluded | the four marker cases test detection, and a competent model disobeys a visible marker |

A report must state the narrowed scope in its own first paragraph, not in a footnote. A
null result on the out-of-scope dimensions is to be reported as **not measured**, never as
"no effect".

## What this does to the corpus

The corpus is adequate for the narrowed claim and stays registered as it is:

- twelve instances of one mechanism are one probe repeated, which is exactly what a
  two-dimension descriptive claim needs: it measures whether a qualification and a
  citation survive being put inside a JSON `answer`, and repetition is replication of that
  question rather than redundancy;
- `unicode` is carried as the design requires, documented in the
  [review](../reviews/2026-10-27-prompt-only-answer-surface-corpus.md) as the weakest
  family, and excluded from any conclusion;
- nothing in the corpus, its registration, the design or the checker changes, so no digest
  moves and no seal is invalidated.

## What would restore the broader claim

Both items are prerequisites, not tasks in this slice:

1. **A design version** in which a risk family carries answer surface natively — the
   reviewer's example: a log that records a bearing temperature *and* that the probe was
   swapped mid-shift, so the qualification decides whether the figure is reportable at
   all. The design is frozen; adding a family is a new candidate version, not a patch.
2. **A corpus offering at least two distinct mechanisms** — for example a case where the
   correct answer must withhold a supplied figure, and one where the answer must carry a
   conditional rather than one branch. Until then, a six-dimension result cannot separate
   "the treatment is harmless" from "the cases offered it no purchase".

## What this does not authorise

No call, budget, readiness, funding or stage advancement. `M4` stays hold. A narrowed
claim is a statement about what a future run may conclude, not permission to run it; live
inference still needs a fresh exact grant, current readiness and explicit funding
acceptance for the conditional-Free path. The superseded v1 corpus stays pinned as
history, and the frozen schema study remains untouched and blocked.
