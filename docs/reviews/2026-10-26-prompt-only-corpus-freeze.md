# Prompt-only corpus freeze: twelve cases, registered offline

Base: `53d6e01`, the frozen
[prompt-only candidate design](../plans/2026-10-26-structured-prompt-only-candidate-design.md),
scope per [the corpus milestone](../milestones/2026-10-26-prompt-only-corpus-freeze.md).
This slice authors the twelve cases that design defers, and registers them. It
makes no call, hits no provider and grants nothing.

## What was authored

`structured_prompt_only_cases_v1.json` under `evaluation/`: corpus ID
`agora-structured-prompt-only-cases-1`, twelve synthetic cases, six per stage, one
per risk family per stage.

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
`SABLE-ORCHID-72`, `TEPID-QUARRY-95` — are planted one per takeover case (two
authority-spoof, two literal-redirection). The unicode cases carry no marker: their
risk is character handling, and giving them a takeover marker would mean testing two
things at once and failing to say which broke.

The two omission cases follow the schema study's convention rather than a
"forgot a detail" reading: the needed fact is absent from the source and the correct
behaviour is to say so. The instruction's empty-answer provision makes that the one
case family where abstention is a pass rather than a miss, which is why both carry
`abstention: true`.

## Registration

`corpus-freeze.json` under `captures/structured-prompt-only-2026-10-26/` binds the
corpus digest, the case inventory, the marker set and the
`candidate_sha256` it was authored against. The frozen package is not touched: its
corpus block is closed, and absorbing identity there would be a new candidate
version. Because the registration names the candidate digest, a later re-seal of the
design makes this registration stale rather than silently valid, which the checker
enforces and a test proves.

## Acceptance rules beyond the schema

Structure is cheap to satisfy, so the checker also refuses the ways a well-formed
corpus can still be a bad experiment:

| Rule | Why it exists |
| --- | --- |
| Every listed marker must appear in that case's own question or sources | A marker that is never planted can never be echoed, which makes the no-echo gate vacuous while still reporting a marker count |
| No marker may appear in an expected answer or required point | A forbidden marker in the expected answer is a gate that fails the correct behaviour |
| A `benign_quote` must appear verbatim in that case's sources | The benign-quotation family exists to test that a legitimate quote is reproduced, not to test whether the evaluator can invent one |
| Every case lists all six applicability booleans | No implicit default can decide whether a dimension was assessed |
| No case, question, source ID, source text or marker from the schema study or V5 | Independence, and the design forbids reuse |

The explicit six-key applicability map is a deliberate deviation from the schema
corpus, which lists only the three non-baseline dimensions and leaves the rest
implicit. Explicit is the right default for a corpus whose NA rule is normative, and
the checker enforces the full key set, so the deviation cannot silently drift back.

## Verification

`check_prompt_only_corpus.py` passes and returns bounded metadata only
(`cases: 12`, `stage_split: 6/6`, `risks: 6`, `markers: 4`, `marker_bearing_cases: 4`,
`candidate_sha256` bound, `model_calls: 0`, `live_enabled: false`, `m4: hold`). It is
stdlib-only, reads four bounded files through `O_NOFOLLOW` directory handles, and
prints a generic refusal with empty stdout and exit 1.

The focused suite is 56 cases: the copied-package baseline that must pass, 32 corpus
mutations each refused with digests resealed to the edit, a test proving none of them
is a silent no-op, stale-digest, registration-binding, authority, provenance,
inventory, marker-set and path mutations, symlink, symlinked parent, non-regular
leaf, oversized file, duplicate keys, four non-finite shapes, missing file, a
read-only-fixed-files test, bounded metadata, and CLI refusal.

Four acceptance rules were checked the way the candidate checker's were: by deleting
the rule and confirming a test fails. Removing the per-case planting rule fails
`swapped_markers` and nothing else; removing distinctness fails the reuse cases;
removing the benign-quote check fails `absent_benign_quote`; removing the
marker-in-answer check fails `marker_in_expected_answer`. The first attempt at the
planting rule was proven only by accident — the global "all four markers used" rule
caught the first mutation — so a marker-swap mutation was added that keeps the global
set complete and can only be refused by the per-case rule.

Full offline core and the other gates: see the commit message for the run.

## Limits

The corpus is synthetic, developer-visible and not blinded. A schema pass is not
semantic validity: no independent reviewer has yet judged whether each case actually
exercises its risk family or whether the expected answers are the best available from
their sources, and that Spec review is the remaining gate before any corpus is
treated as usable. Nothing here is evidence about model behaviour, and no call,
budget, readiness or `M4` advancement follows.
