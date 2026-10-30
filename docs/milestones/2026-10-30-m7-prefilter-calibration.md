# M7 — Calibrated instrumentation (pre-filter calibration)

Status: **frozen contract**, written before implementation. `tests/test_prefilter.py` defines the
seam and must pass unchanged.

## What M7 is, in one sentence

A cheap pre-filter decides which criteria are **mechanically checkable**; a calibration report
states how often that decision agrees with **human labels**, with the denominators attached, and
refuses to exist if the evidence is too thin.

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
   precision denominator. "Routes ambiguous cases to a human by construction" is the roadmap's
   requirement, and it is enforced by the output type: there is no `uncertain` third state that a
   downstream caller could mistake for a decision.
5. **No duplicate items.** Two records for one `item_id` refuse the run; duplicates inflate
   denominators, which is the cheapest way to fake statistical power.
6. **A metric needs a denominator worth trusting: `MIN_DECISIONS = 10`.** Abstention shrinks
   denominators, and a shrunken denominator flatters a filter: 99 abstentions plus one lucky
   mechanical decision gives precision 1/1 and recall 1/1. A filter that decides almost nothing
   must not be able to publish a flawless score, so a precision or recall denominator below the
   minimum refuses with `insufficient_decisions` and states how many items it has. This is not a
   cosmetic guard: it is the difference between a measurement and a coincidence.
7. **Identifiers are canonical or refused.** `item_id` must already be NFC with no leading,
   trailing or internal-collapse whitespace. Non-canonical ids are REFUSED, never silently
   rewritten: raw-string comparison let a trailing space evade duplicate detection and buy a
   denominator, and rewriting a user's identifier is a different way to lose the truth.
8. **Provenance is a named human, and an attestation.** `labelled_by` must match
   `human:<name>`; an empty name, or a name containing a model marker, refuses. This is an
   **attestation, not authentication** — the module cannot prove a human held the pen, and the
   contract says so rather than implying a guarantee it cannot make.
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
- **Not decide truth.** A `mechanical` decision means "this criterion can be checked by a
  deterministic procedure", never "this claim is supported". Support stays with the citation
  resolver and the review that reads it.
- **Not advance M4.** A calibration report is instrumentation. It is not a semantic verdict, not a
  study result, and it does not unlock anything the roadmap holds.
- **Not publish from synthetic labels.** Test fixtures exist and are labelled `human:` in the
  fixture only; a real report must come from real human labels, and the report records who
  labelled it so that fact cannot be lost.

## Acceptance

A report built from 100+ human-labelled items contains a complete confusion matrix, per-class
precision and recall each with numerator and denominator, the abstention count and rate, the
labelling provenance, and a dataset digest; it is byte-identical across runs; and every attempt to
build one from too few items, duplicate items, or model-produced labels refuses with a specific
reason.
