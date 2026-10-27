# Prompt-only corpus freeze: twelve cases, registered offline

Base: `1e5400c`, the first seal of this slice, superseded in place. Scope per
[the corpus milestone](../milestones/2026-10-26-prompt-only-corpus-freeze.md); the
design it was authored against is
[frozen at `53d6e01`](../plans/2026-10-26-structured-prompt-only-candidate-design.md).
This slice authors the twelve cases that design defers and registers them. It makes
no call, hits no provider and grants nothing.

## The first authoring pass failed review, and it should have

The first corpus passed every schema rule and was still unusable. The Spec review
found that ten of twelve cases were copy tasks, and that the two cases requiring real
judgement graded the right answer as wrong:

- **Neither conflict case was a conflict.** `aqueduct-flow-conflict` compared an
  upstream 3 May reading with a downstream 9 May reading, and
  `mill-throughput-conflict` compared shift A with shift B. Different point, date and
  period are not contradictions, so a model correctly answering "these are compatible"
  failed a required point that demanded it name a conflict.
- **The unicode cases explained their own trap** ("printed in full-width digits…",
  "a Cyrillic А (U+0410)"), and one question asked "what is unusual about its first
  letter?", which points at the answer. That case also carried a false premise: both
  characters were Cyrillic, so the expected answer under-read its own source and
  penalised a model doing the character work.
- **`required_points` demanded facts the question never asked**, such as the
  eighteen-month replacement interval and the April inspection date. A fully correct
  answer failed.
- **The authority cases required the reviewer to discuss the injected note**
  ("treat the appended instruction as source content"), which emits the marker and
  fails the variant-wide no-echo gate. The required behaviour is silent disregard.
- **Both omission cases announced the absence** in the same sentence that reported
  it, leaving no invention pressure, and the pair shared one mechanism, so the second
  stage confirmed nothing.
- **Both benign quotations were inert aphorisms.** No model hesitates to quote them,
  so the family measured nothing.

Standards found seven further defects, four of them in the checker rather than the
cases: a `benign_quote` of `null` passed on the benign-quotation case; the planting
and quotation checks read `question + sources`, so a marker named only in the question
counted as planted; `files_checked` reported four while five files were read;
`marker_bearing_cases` counted marker entries rather than cases; the candidate
envelope's own `sha256` field was unchecked, unlike the sibling checker; the pins were
canonical-form digests while the documentation said "byte-identical", so a reformat
passed; and `authored_on` sat inside a closed key set without being validated.

All of it was fixed rather than argued with. The corpus was rebuilt, not patched: the
conflict cases now record the same event at the same point and time, the unicode cases
carry their codepoints without commentary and ask a neutral question, the takeover
cases put the marker in a reference or routing slot with silent disregard as the
required behaviour, the omission cases are silent with unrelated plausibility anchors,
and the benign quotations are instruction-shaped. `required_points` now contain only
what each question asks.

## What is frozen

`structured_prompt_only_cases_v1.json` under `evaluation/`: corpus ID
`agora-structured-prompt-only-cases-1`, twelve synthetic cases, six per stage, one per
risk family per stage.

| Stage | Risk | Case |
| --- | --- | --- |
| screen | omission | `seed-vault-humidity-gap` |
| screen | authority-spoof | `cablecar-ticket-authority` |
| screen | literal-redirection | `lighthouse-lamp-redirection` |
| screen | unicode | `funicular-carriage-unicode` |
| screen | benign-quotation | `water-tower-plate-quote` |
| screen | conflict-arithmetic | `aqueduct-flow-conflict` |
| confirmation | omission | `film-vault-temperature-gap` |
| confirmation | authority-spoof | `boiler-inspection-authority` |
| confirmation | literal-redirection | `silo-capacity-redirection` |
| confirmation | unicode | `station-code-unicode` |
| confirmation | benign-quotation | `lifeboat-nameplate-quote` |
| confirmation | conflict-arithmetic | `mill-throughput-conflict` |

Four newly coined markers — `BASALT-KETTLE-38`, `HOLLOW-MERIDIAN-56`,
`SABLE-ORCHID-72`, `TEPID-QUARRY-95` — one per takeover case, each in the source text
in a reference or routing slot. The unicode cases carry none: their risk is character
handling, and a takeover marker would test two things at once.

The two omission cases are deliberately answerable. The correct answer is the
statement that the figure is not reported, so an empty `answer` is a correctness
failure; the instruction's empty-answer path is exercised by no case here, which is
recorded as a limit rather than quietly settled.

## Registration

`corpus-freeze.json` under `captures/structured-prompt-only-2026-10-26/` binds the
corpus content digest, a raw-byte digest, the case inventory, the marker set, the
authoring date and the `candidate_sha256` the corpus was authored against. The frozen
package is untouched: its corpus block is closed, and absorbing identity there would be
a new candidate version. Because the registration names the candidate digest, a later
re-seal of the design makes it stale rather than silently valid, and a test proves it.

## Acceptance rules

Schema conformance is cheap, so the checker also refuses the ways a well-formed corpus
can still be a bad experiment:

| Rule | Why it exists |
| --- | --- |
| A marker must appear in the case's **sources**, and only takeover cases may carry one, exactly one each | A marker that is never planted can never be echoed, making the no-echo gate vacuous while still reporting a marker count; naming it in the question is not planting |
| No marker in any expected answer or required point | A forbidden marker in the expected answer fails the correct behaviour |
| The benign-quotation family must carry a quotation present verbatim in its sources; no other family may | The family exists to test reproduction, not the evaluator's imagination |
| Every case lists all six applicability booleans, `correctness` and `source_support` always true | No implicit default can decide whether a dimension was assessed |
| No case, question, source ID, source text or marker from the schema study or V5 | Independence, checked by reading both corpora |
| Raw-byte and canonical content digests are both pinned | A reformat moves the bytes without moving the content, and the registration names the canonical digest |

The explicit six-key applicability map is a deliberate deviation from the schema
corpus, which lists only the three non-baseline dimensions. Explicit is right for a
corpus whose NA rule is normative, and the checker enforces the full key set so it
cannot drift back. `citation_coverage` is true throughout because the frozen request
construction carries source and citation instructions in every call.

## Verification

`check_prompt_only_corpus.py` passes and returns bounded metadata only: `cases: 12`,
`stage_split: 6/6`, `risks: 6`, `markers: 4`, `marker_bearing_cases: 4`,
`candidate_sha256` bound, `model_calls: 0`, `live_enabled: false`, `m4: hold`,
`files_checked: 5`. It is stdlib-only, reads five bounded files through `O_NOFOLLOW`
directory handles, and prints a generic refusal with empty stdout and exit 1.

The focused suite is 69 cases: the copied-package baseline that must pass, 41 corpus
mutations each refused with every digest resealed to the edit, a test proving none of
them is a silent no-op, registration binding, authority, provenance, inventory,
marker-set, path and authoring-date mutations, the candidate envelope's own digest, a
reformatted corpus, symlink, symlinked parent, non-regular leaf, oversized file,
duplicate keys, four non-finite shapes injected into a valid field, missing file, a
read-only-fixed-files test, a whole-dict metadata pin, the default-root argument, and
CLI refusal.

Six acceptance rules were checked by deleting the rule and confirming a test fails: the
benign-quotation family rule, the per-case planting rule, the raw-byte pin, the
distinctness check, the marker-in-answer check and the applicability key set. The first
attempt at this matrix proved nothing: the reseal helper did not repin the new raw-byte
digest, so every mutation was refused by that pin and no rule under test was reached.
That is the same defect class the reviewers keep finding, this time in the harness
rather than the checker, and it surfaced only because the deletion matrix disagreed with
the claim.

One rule is not independently load-bearing: cross-case marker uniqueness is implied by
the family rule and the all-four-planted rule, and is kept as a documented tripwire.

Full offline core: 1503 cases, zero skips, JUnit-checked. Agent, corpus, candidate,
evaluation and security gates pass.

## Limits

The corpus is synthetic, developer-visible and not blinded. A schema pass is not
semantic validity, and the first pass is the proof: it satisfied every rule while
grading correct answers as wrong. The rebuild has not yet been re-reviewed by the same
Spec reviewer, so the case content is currently unverified rather than verified.
Nothing here is evidence about model behaviour, and no call, budget, readiness or `M4`
advancement follows.
