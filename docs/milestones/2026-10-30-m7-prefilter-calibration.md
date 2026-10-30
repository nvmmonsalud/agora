# M7 — Calibrated instrumentation (pre-filter calibration)

Status: **frozen contract, amended under review**. `tests/test_prefilter.py` defines the seam.

The original sentence here said the tests "must pass unchanged". They did not, and saying so now
would be a false statement of fact, so this header records what changed and why. Verified from the
diff against the contract commit:

- **No assertion was removed or weakened.** Zero `assert` lines deleted, zero test functions
  deleted, all 15 original tests still present and still passing with their original expectations.
- **15 tests added.** Eleven close a specific exploit found in review (coverage ceiling, casefolded
  identity, content-bound identity, criterion-variant identity, identifier alphabet, invisible
  identifiers, renamed copies, high-abstention-with-enough-decisions, minimum-decision boundary,
  model-named attestation visibility, per-criterion dedup). **Two pin limitations rather than close
  them** - near-duplicates and ambiguity detection - because no code change can close either, and a
  limitation that is not tested is a limitation that quietly disappears. The remaining two cover the
  documented constants and the item-count boundary.
- **Two fixture lines changed** — the only deletions in the file, and the honest description is
  narrower than an earlier draft of this ledger gave: one fixture reused **12** distinct date
  strings across its mechanical items, the other reused **28** across 60, so several items shared a
  passage. Content-bound identity is now a refusal and those fixtures would legitimately trip it.
  The texts are now distinct per item. The behaviour asserted is unchanged — only the input stopped
  containing repeated passages, and no item's classification changed as a result.
- **One acceptance baseline replaced**: "per-class precision and recall" became "precision and
  recall for the mechanical class", because the report never had a judgment-class metric and the
  wording was the error.
- **Four claims withdrawn** across review, not one: *"a filter that abstains cannot produce a
  flattering number"* (25% coverage can publish 1.0), *"an identity naming a model refuses"* (the
  denylist accepted deepseek, llama, qwen, o1), *"routes ambiguous cases to a human by
  construction"* (a dated ambiguous clause returns mechanical), and *"decides which criteria are
  mechanically checkable"* (the predicate only finds dates). All four are recorded in the rules they
  touch, not only here.

Both of those are recorded below in the rules they touch, not only here. If a later change needs to
weaken an original assertion to go green, it must appear in this list with the reason, and it must
be visible in review - that is the whole point of writing the list down.

## What M7 is, in one sentence

A cheap pre-filter decides whether an item's text contains a value a program can extract — today
that value is an ISO date and nothing else — and a calibration report states how often that decision
agrees with **human labels**, with the denominators attached, and refuses to exist if the evidence is
too thin.

It does **not** decide whether a criterion is *checkable*, and the earlier version of this sentence
claimed it did. The predicate never looks at the criterion; it looks for a date in the text. A
criterion about entity-name consistency, applied to a sentence that happens to contain a date,
returns `mechanical`. What the report measures is the agreement of a date detector with human
judgement about what is mechanical — a narrower thing, and the only thing the code does.

The deliverable is a **confusion matrix**, not a claim. M7's own roadmap line says as much: the
acceptance is measured recall/precision on at least 100 labelled items, not an assertion that the
pre-filter is good.

## Why the refusals are the feature

Every previous milestone in this repository has failed first at the same place: a mechanism that
works on the happy path while quietly reporting more confidence than it earned. Here the failure
mode is worse than a bug, because the output is *a number people will trust*: "94% precision"
computed from eleven items, or from labels the same model wrote, is not a measurement — it is a
decoration.

So:

1. **Under 100 labelled items, there is no report.** `MIN_LABELLED = 100`. 99 refuses; 100 does not.
2. **Labels must be human.** Any record whose `labelled_by` does not start with `human:` refuses
   the whole run. A model grading the model it is being compared against is not a label, and the
   refusal names the offending record's `item_id` so it can be fixed rather than guessed at.
3. **Every rate carries its denominator.** No bare percentages. Each precision/recall entry is
   `{"value", "numerator", "denominator"}`, so a reader can see 3/3 for what it is.
4. **Abstention is a first-class outcome, not a rounding error.** Anything the pre-filter will not
   call mechanical is `needs_human`, counted and reported separately, and excluded from the
   precision denominator.

   What the output type buys is narrower than that, and an earlier draft of this contract claimed
   more. There is no `uncertain` third state, so a caller cannot mistake an abstention for a
   decision — that much is enforced by the type. But **the module does not detect ambiguity.** It
   applies one predicate, and a criterion that a careful reader would call ambiguous returns
   `mechanical` if its text contains an ISO date. "Routes ambiguous cases to a human by
   construction" is therefore **not** a property of this code; it is the roadmap's aim, and the
   calibration exists to measure how far short of it a single predicate falls. A test pins that
   limitation so the gap cannot be quietly forgotten.
5. **No duplicate items.** Two records for one `item_id` refuse the run; duplicates inflate
   denominators, which is the cheapest way to fake statistical power.
6. **A metric needs a denominator worth trusting: `MIN_DECISIONS = 10` and
   `MAX_ABSTENTION_RATE = 0.75`.** Abstention shrinks
   denominators, and a shrunken denominator flatters a filter: 99 abstentions plus one lucky
   mechanical decision gives precision 1/1 and recall 1/1. A filter that decides almost nothing
   refuses with `insufficient_decisions` and states how many items it has. This is not a cosmetic
   guard: it is the difference between a measurement and a coincidence.

   What these rules do **not** do is make a perfect score impossible. At 74.99% abstention a filter
   that is right about every item it decides still publishes precision 1.0 — and that is the
   honest result for that sample, provided the abstention rate is printed beside it, which it is.
   An earlier draft of this contract claimed a filter that abstains could not produce a flattering
   number. That was false when written, and it is not true now; the rules bound the degenerate
   case, they do not abolish it. Read precision as "agreement on what the filter chose to decide",
   never as "quality of the filter".
   A floor alone is insufficient, which the second review proved: ten decisions out of ten thousand
   still published 1.0 and 1.0. The coverage ceiling refuses a report whose filter abstained on more
   than three quarters of the sample, because a filter that routes almost everything to a human has
   no precision to publish as a property of itself. At the 100-item minimum the ceiling binds
   first, requiring 25 decisions rather than 10.
7. **Identifiers use a closed alphabet.** `item_id` must match `[a-z0-9][a-z0-9._:-]{0,63}`.
   Normalising was not enough: NUL, zero-width spaces, full-width digits and case variants each
   produced a "distinct" identifier, and one repeated item with a hundred invisible suffixes
   cleared the 100-item gate by itself. Non-conforming ids are REFUSED, never silently rewritten.
   **Identity is the content, not the id.** One identical passage copied under a hundred valid ids
   published precision 1.0 and recall 1.0; a record whose `(criterion, text)` matches an earlier
   record refuses as `duplicate_content` and names the item it collides with. Text dedup is by
   casefolded whitespace for both the text and the criterion. The same passage under a
   *different* criterion is a different item, because labelling one passage against two criteria
   is legitimate work, not duplication.

   **This is exact-match dedup and it is not semantic.** Near-duplicate passages are not
   detected. A paraphrase, a one-word edit, or two
   passages that say the same thing in different words are counted as separate items, because
   detecting that reliably is a judgement call this function does not make. Review demonstrated the
   limit: a hundred passages at 99.98% similarity publish a perfect score. That is a real hole, it
   is stated here rather than papered over, and closing it belongs to the labelling rules and the
   pack validator — a human deciding whether two items are the same item — not to a string
   comparison pretending to be judgement.
8. **Provenance is a shape, and an attestation.** `labelled_by` must match `human:<name>`. This is
   an **attestation, not authentication and not detection**. An earlier draft refused names
   containing model markers; review showed the denylist accepted "deepseek", "llama", "qwen",
   "mistral", "o1" and "g.p.t", because no list of model names can be complete. The check is now
   shape only, a record attested as `human:deepseek` is **accepted and named in the report**, and
   that acceptance is pinned by a test. An incomplete guard that invites trust is worse than a
   documented limitation.
9. **Deterministic.** The same records produce a byte-identical report, including a
   `dataset_sha256` over the normalised records. A calibration report that changes between runs
   cannot be cited.
10. **Offline.** Building a report reads records and computes. No provider call, no network, no
   credentials. The pre-filter's own decisions are supplied or computed deterministically; M7's
   measurement step does not spend money.

## Surface

```
agora/prefilter.py
  MIN_LABELLED = 100
  MIN_DECISIONS = 10
  LABELS      = ("mechanical", "judgment")     # what a human can say about an item
  DECISIONS   = ("mechanical", "needs_human")  # what the pre-filter is allowed to say
  PrefilterError

  classify(text, *, criterion) -> {"decision", "reason", "evidence"?}
  calibrate(records) -> report
```

`classify` may return `"mechanical"` **only** when it can attach a machine-checkable `evidence`
payload — a predicate, a pattern, a numeric bound that a reader could re-run. Absent such
evidence it must return `needs_human`. A pre-filter that cannot show its work has not decided
anything.

`calibrate` returns:

```
{
  "labelled_items": int,
  "labelled_by": ["human:..."],
  "dataset_sha256": str,
  "confusion":    {"mechanical": {"mechanical": n, "needs_human": n},
                   "judgment":   {"mechanical": n, "needs_human": n}},
  "precision":    {"mechanical": {"value", "numerator", "denominator"}},
  "recall":       {"mechanical": {"value", "numerator", "denominator"}},
  "abstentions":  int,
  "abstention_rate": {"value", "numerator", "denominator"},
}
```

## What M7 must not do

- **Not touch `sources.py` or `citations.py`.** The roadmap assigns those to M6, and a milestone
  that edits the citation resolver while claiming to measure something else is measuring nothing.
- **Not decide truth, and not decide checkability.** A `mechanical` decision means "the text
  contains an ISO date". It does not mean the date is relevant to the criterion, that the criterion
  is checkable by a deterministic procedure, or that this claim is supported. Earlier drafts said
  the decision meant the criterion "can be checked by a deterministic procedure"; the predicate does
  not evaluate criteria at all, so the wording is narrowed to what the code returns. Support stays with the citation
  resolver and the review that reads it.
- **Not advance M4.** A calibration report is instrumentation. It is not a semantic verdict, not a
  study result, and it does not unlock anything the roadmap holds.
- **Not publish from synthetic labels.** Test fixtures exist and are labelled `human:` in the
  fixture only; a real report must come from real human labels, and the report records who
  labelled it so that fact cannot be lost.

## Acceptance

A report built from 100+ attested-human-labelled items contains a complete confusion
matrix, precision and recall for the mechanical class each with numerator and denominator (the
judgment class is read from the matrix rows, not a separate headline metric), the abstention count
and rate, the labelling provenance, and a dataset digest; it is byte-identical across runs; and
every attempt to build one from too few items, duplicate ids, duplicate content, or a malformed
attestation refuses with a specific reason.

Note what is **not** claimed: a malformed attestation is refused, but a well-formed one naming a
model is accepted, because this module does not attempt to detect model authorship. Earlier drafts
promised otherwise in this very section; that promise is withdrawn.
