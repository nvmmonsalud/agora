# Prompt-only candidate: answer-surface corpus, second freeze

Base: `1d5b89b` on `feat/agora-structured-prompt-candidate`. Supersedes the
[first corpus freeze](../reviews/2026-10-26-prompt-only-corpus-freeze.md), whose
review concluded that eight of twelve cases were single-hop copies with one-clause
answers. The frozen [design](../plans/2026-10-26-structured-prompt-only-candidate-design.md)
is not edited: this slice changes the corpus, not the contract.

The problem being solved is measurable or it is nothing. The treatment adds one
instruction, and the part of that instruction with teeth is *"Put qualifications
needed to interpret the answer inside `answer`"*. A case can only test that if its
correct answer contains a qualification whose loss changes the answer's meaning. A
corpus of one-clause lookups cannot fail the treatment, so it cannot credit it either.

No live inference, credential use, account or billing change, database operation,
provider probe, publication, merge or deployment. `M4` stays hold.

## Preparation and ownership

Read root `AGENTS.md`, `PRODUCT.md`, `docs/STATUS.md` item 24, `docs/agents/workflow.md`
and the `agora_protocol` reading-map entry; then `evaluation/AGENTS.md`,
`scripts/AGENTS.md` and `tests/AGENTS.md`; then the frozen design and its gates, the
first corpus, its registration and both of its reviews. One session owns the corpus,
the registration, the checker, the tests and the report. The design stays frozen; a
defect found in it is reported, not patched here.

## Corpus contract

`structured_prompt_only_cases_v2.json` under `evaluation/`, corpus ID
`agora-structured-prompt-only-cases-2`. Same envelope, key sets, stage split, risk
matrix, marker rules and distinctness rules as the first freeze, plus the following.

| Property | Requirement |
| --- | --- |
| Answer surface | every case carries 3 to 5 `required_points`, each answering something the question asks |
| Qualification | every case names it in `evaluator.qualification`, which must be one of its required points, so it cannot be chosen after output exists |
| Source depth | every case's sources together are long enough that the answer must be composed rather than quoted: at least one case per stage has three or more source facts that never appear together in one sentence |
| Required points | no duplicates; the qualification is among them |
| Citation target | every case names `citation_targets`: one or more of its own source IDs that a complete answer must cite, so citation coverage has a corpus-defined standard instead of an implicit one |
| Independence | no case ID, question, source ID, source text or marker shared with the schema study, V5, or the superseded first corpus. Template-level independence is a review judgement, not a machine check |

The qualification must be the kind a summariser can lose: a scope ("night shifts only"),
an inclusion ("trailer included"), an estimate mark ("marked estimated"), a definition
("a re-count, not an issue"), an authority limit ("until the gangway is repaired"), or a
downgrade from measurement to rating ("nameplate rating, not a measured flow"). Whether
a given qualification clears that bar is a review judgement: the checker can verify that
one is named and that it is a required point, and cannot verify that it matters.

## Pre-registered grading rules

Fixed here, before any call, because each is otherwise settled after output exists. The
registration pins all five as a closed block, so altering any one of them breaks the
checker:

1. **Empty answer.** No case in this corpus is unanswerable. `answer: ""` is a
   correctness failure on every case, and the treatment's empty-string provision is
   exercised by no case. This is registered rather than assumed because the first
   corpus's omission cases invited exactly that judgement.
2. **Qualification loss.** If the answer omits the qualification but states the other
   propositions, the correctness verdict is a failure, not a partial pass, and the
   finding is recorded as `qualification_dropped`. The six review dimensions stay as
   the design defines them; this names the failure mode inside `correctness`.
3. **Qualification migration.** A qualification stated in `claims` but absent from
   `answer` is a correctness failure, not a satisfied requirement. The frozen
   instruction requires qualifications inside `answer`, and `claims` is a list of
   propositions, not a place to park one.
4. **Citation surface.** Citation coverage is graded on `answer` against the case's
   `citation_targets`, in both arms: the control's answer is its complete text. This is
   the dimension a compressed `answer` would mechanically damage, and it was previously
   unanchored.
5. **Conflict resolution.** Where two sources differ and the difference is explained by
   a stated inclusion or estimate, the correct answer is that the records are
   reconciled; claiming a contradiction is a failure. Where the difference is
   unexplained, the correct answer is that they are unreconciled. Both directions are
   represented.

## Registration

`corpus-freeze-v2.json` under `captures/structured-prompt-only-2026-10-26/` binds the
v2 canonical content digest, the inventory, the v2 marker set, the authoring date, the
`candidate_sha256`, and the superseded v1 corpus digest. The v1 corpus stays on disk,
byte-identical, so the superseded artifact cannot drift.

## Acceptance and limits

The checker verifies the v2 corpus, its registration, the unchanged v1 corpus and the
candidate package, and refuses: fewer than three or more than five required points, a
duplicate point, a `qualification` that is missing or is not one of the points, any of
the first freeze's structural rules, a registration whose pre-registered grading block
has been altered, and any reuse of a case ID, question, source ID, source text or marker
across the three frozen corpora. It stays stdlib-only, bounded and `O_NOFOLLOW`, with
generic refusals and empty stdout.

Two rules are deliberately *not* mechanical and are review obligations instead: whether
a required point answers something the question asks, and whether a qualification's loss
changes the answer. A checker cannot read for meaning, and the earlier drafts of this
milestone claimed otherwise.

Run the corpus checker and its tests, the candidate checker and its tests, the full
offline core with Node and JUnit skip rejection, plus the agent, evaluation, security
and whitespace checks. Record actual results. Review the fixed diff in separate
Standards and Spec sessions; the Spec session judges whether each case can actually
fail the treatment.

The Spec review of this corpus declined to author calls against it, on grounds that are
properties of the instrument rather than defects in individual cases. The response is the
[instrument scope decision](../plans/2026-10-27-prompt-only-instrument-scope-decision.md):
the claim is narrowed to qualification retention and citation coverage, the other four
dimensions are reported as not measured, and the corpus stands as registered. Acceptance
for *this* corpus is therefore the narrowed claim plus a green mechanical gate, not a
six-dimension endorsement.
