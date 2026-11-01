# M7 — Calibrated instrumentation (pre-filter calibration)

Status: **frozen contract, amended under review**. `tests/test_prefilter.py` defines the seam.

The original header said the tests "must pass unchanged". They did not, so this records what moved.
Verified from `git diff 7aecebf..HEAD -- tests/test_prefilter.py`:

- **No assertion was removed or weakened.** Zero `assert` lines deleted, zero test functions
  deleted; all 15 original tests are present with their original expectations, still passing.
- **One original test renamed**, no assertion touched:
  `test_model_produced_labels_refuse_the_run_and_name_the_item` is now
  `test_labels_without_a_human_attestation_refuse_the_run_and_name_the_item`. The old name asserted
  the withdrawn "model detection" claim while the body always tested a malformed attestation. A
  name that outlives its claim is how a false guarantee gets re-read as true.
- **17 tests added at the original PR head.** Eleven close an exploit found in review. **Two pin
  limitations that no code change can close** (near-duplicates, ambiguity), because an untested
  limitation quietly disappears. The others cover constants, coverage and evidence.
- **Two fixture lines changed**, the only deletions in the file. One fixture generated **six**
  distinct date strings (dates appear only on even indices, and `index % 12` over even indices
  yields six months), the other **28** across 60 items. Content-bound identity is now a refusal and
  those fixtures would legitimately trip it, so texts are distinct per item. No item's
  classification changed as a result.
- **Four claims withdrawn**: "a filter that abstains cannot produce a flattering number" (25%
  coverage can publish 1.0), "an identity naming a model refuses" (the denylist accepted deepseek,
  llama, qwen, o1), "routes ambiguous cases to a human by construction" (a dated ambiguous clause
  returns mechanical), and "decides which criteria are mechanically checkable" (the predicate never
  reads the criterion).

## What this module is

A predicate that reports whether an item's text contains a **calendar date written `YYYY-MM-DD`**,
and a calibration harness that measures how often that report agrees with human labels, refusing to
produce anything when the evidence is too thin.

It is **not** a checkability judge. The predicate never reads the criterion. Basic-format
(`20261016`), week-date (`2026-W42-5`, `2026W425`) and ordinal (`2026-285`) ISO 8601 forms are **not
matched** — the pattern is the extended calendar form only, validated by `date.fromisoformat`.

The deliverable is a **confusion matrix**, not a claim.

## What the code refuses

Every row raises `PrefilterError`, and the named test provokes that exact refusal. Verified by
reading each test body, and by mutation testing: deleting the guarded line makes the named test fail.

| Refusal | Error code | Test that provokes it |
|---|---|---|
| fewer than 100 labelled items | `min_labelled` | `test_the_threshold_is_a_hundred_and_ninety_nine_refuses`, `test_exactly_the_threshold_produces_a_report` |
| `labelled_by` not matching `human:<name>` | `label_not_human` | `test_labels_without_a_human_attestation_refuse_the_run_and_name_the_item`, `test_provenance_must_name_a_human_not_a_prefix` |
| empty `item_id` | `malformed_record` | `test_an_empty_item_id_refuses_as_a_malformed_record` |
| `item_id` outside `[a-z0-9][a-z0-9._:-]{0,63}` | `invalid_item_id` | `test_invisible_and_case_variant_identifiers_are_refused`, `test_ids_that_differ_from_their_normalised_form_are_refused` |
| repeated `item_id` | `duplicate_item` | `test_duplicate_item_ids_refuse_the_run` |
| repeated `(criterion, text)` after casefold and whitespace collapse | `duplicate_content` | `test_a_renamed_copy_is_the_same_item_and_refuses`, `test_case_variants_of_one_passage_are_one_item`, `test_criterion_whitespace_variants_do_not_create_new_items` |
| a label outside `LABELS` | `invalid_label` | `test_an_unknown_label_refuses_the_run` |
| a precision or recall denominator below 10 | `insufficient_decisions` | `test_precision_denominator_below_floor_refuses_independently`, `test_recall_denominator_below_floor_refuses_independently` |
| more than 75% of items abstained | `insufficient_coverage` | `test_high_abstention_with_enough_decisions_still_refuses`, `test_at_the_item_minimum_coverage_binds_before_the_decision_floor` |

`zero_denominator` exists in `_rate` as a guard and is **unreachable through `calibrate`**: the count
floor refuses a zero denominator before any rate is computed, and the abstention rate's denominator
is the item count, which is at least 100. No test provokes it and none is claimed to. It is retained
so that a future change to the gates cannot silently produce `nan` or `ZeroDivisionError`.

## What the code holds, checked by test

These are properties, not refusals. The test asserts the property; nothing raises.

| Property | Test |
|---|---|
| every rate is `{value, numerator, denominator}` and `value == numerator/denominator` | `test_every_rate_carries_its_denominator` |
| the confusion matrix has every label × decision cell and counts each item once | `test_the_confusion_matrix_counts_every_item_exactly_once` |
| a known sample yields a specific confusion matrix | `test_a_known_sample_produces_the_expected_confusion_matrix` |
| the report is byte-identical across runs and carries `dataset_sha256` | `test_the_report_is_deterministic_and_records_a_dataset_digest` |
| building a report makes no provider call | `test_building_a_report_makes_no_provider_call` |
| `mechanical` carries an evidence payload; `needs_human` carries none | `test_a_mechanical_decision_must_show_its_evidence` |
| the decision vocabulary has no third state | `test_the_decision_vocabulary_has_no_third_state` |
| the module imports neither `sources.py` nor `citations.py` | `test_the_module_does_not_import_the_files_m7_must_not_touch` |
| the report round-trips through JSON | `test_the_report_round_trips_through_json` |

Note what "no provider call" and "no forbidden import" mean: the first asserts a report can be built
with no client in scope, the second asserts the import graph. Neither is a sandbox. A property that
holds because the code cannot reach the network today is not the same as a guarantee that it never
will, and that distinction is why these sit in this table rather than the one above.

## What is an obligation, not an enforced check

These are duties on the person running the calibration. The code cannot verify them, and pretending
otherwise would be the failure this milestone exists to avoid.

| Obligation | Why the code cannot enforce it |
|---|---|
| The labels are real, and written by a person | `labelled_by` is an **attestation, not authentication**. `human:gpt`, `human:deepseek` and `human:model` all match the shape and are accepted, then **named in the report**. A denylist was tried and accepted deepseek, llama, qwen, mistral, o1 and g.p.t. |
| Synthetic labels are never published as a measurement | A test fixture is labelled `human:` in the fixture. Nothing in the module can tell a fixture from a study. The prohibition is a rule of the milestone, and the report's provenance field is the only trace. |
| Items are independent observations | Dedup is **exact after casefold and whitespace normalisation, and it is not semantic.** A paraphrase, a one-word edit, punctuation variants and passages at 99.98% similarity are separate items. Review demonstrated that a hundred such passages publish precision 1.0 and recall 1.0. Closing this belongs to the labelling rules and the pack validator — a human deciding whether two passages are one item. |
| An ambiguous criterion is not silently called mechanical | The module **does not detect ambiguity**. A clause whose effective date is disputed returns `mechanical` the moment its text contains a `YYYY-MM-DD` date. There is no `uncertain` third state, so a caller cannot mistake an abstention for a decision — a narrower guarantee than "ambiguity routes to a human". |

## Not claimed

- **Not truth.** `mechanical` means "the text contains a `YYYY-MM-DD` date". It does not mean the
  date is relevant to the criterion, that the criterion is checkable, or that a claim is supported.
- **Not quality.** A published precision describes agreement on the decided subset of one sample.
- **Not impossibility of a perfect score.** The rules bound the degenerate case; they do not
  abolish it.
- **Not independence of items**, and **not authorship**.

## Surface

```
agora/prefilter.py
  MIN_LABELLED = 100
  MIN_DECISIONS = 10
  MAX_ABSTENTION_RATE = 0.75
  LABELS      = ("mechanical", "judgment")     # what a human can say about an item
  DECISIONS   = ("mechanical", "needs_human")  # what the pre-filter is allowed to say
  PrefilterError

  classify(text, *, criterion) -> {"decision", "reason", "evidence"}
  calibrate(records) -> report
```

`classify` returns `"mechanical"` only when it can attach evidence a reader could re-run — today
that is the matched date itself. Absent evidence it returns `needs_human`.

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

The confusion matrix is complete: every label × decision cell is present, including zeros, and the
cells total `labelled_items`. Metrics are reported for the mechanical class; the judgment class is
read from the matrix rows, because the product decision depends on how often a mechanical claim is
wrong.

## What M7 must not do

- **Not touch `sources.py` or `citations.py`.** The roadmap assigns those to M6.
- **Not decide truth, and not decide checkability** (see *Not claimed*).
- **Not advance M4.** A calibration report is instrumentation, not a semantic verdict or study
  result, and it unlocks nothing the roadmap holds.

## Acceptance

A report built from 100+ attested-human-labelled items contains a complete confusion matrix,
precision and recall for the mechanical class each with numerator and denominator, the abstention
count and rate, the labelling provenance and a dataset digest; it is byte-identical across runs; and
every attempt to build one from too few items, duplicate ids, duplicate content, a malformed
attestation, a thin denominator or excessive abstention refuses with a specific reason.

What the acceptance does **not** include, because the code cannot check it: that the labels are
truly human, that the items are independent, or that the result means the filter is any good.
