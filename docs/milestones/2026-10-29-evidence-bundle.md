# M6 — Agora evidence bundle (frozen contract)

Date: 2026-10-29. Base: `3cd1a00`. Status: **frozen**; changes require a bundle version bump.

## Purpose

A session currently lives in one SQLite file on one machine. The bundle makes a completed
session **portable and auditable**: someone who has never run Agora can open the directory,
read the question, the answers, the source passages and the citation resolution, and verify
nothing was altered.

This is the first sellable deliverable (see `agora-expansion-2026-10-29`). It is also the
market test: if a stranger will not open the artifact, no amount of further building matters.

## What the bundle is not

It is **not** a claim that any answer is correct, supported, or endorsed. `PRODUCT.md` is
binding: *"Consensus is not truth. Mechanical citation resolution does not establish claim
support."* Every bundle therefore carries, in its manifest:

```json
"mechanical_only": true,
"claim_support": "not_evaluated"
```

A consumer must be able to learn the limits of the artifact from the artifact itself, without
reading this repository. Stripping or flipping those two fields is a contract violation, not a
customisation.

## Files

```
<bundle>/
  manifest.json      required, hashes every other file
  session.json       required, question + roster + run outcome + usage
  answers.json       required, per-member answer text and selection status
  sources.json       required, source identity and passage text (may be empty)
  citations.json     required, every citation_report, each stored verbatim
  ballots.json       required, the peer ballots and tally behind the selection
  answer.md          required, the peer-selected answer with its ballot basis
  README.txt         required, plain-language limits, generated last
```

## What `ballots.json` carries

A bundle that says "this answer won" without the ballots is an assertion, not evidence. The
recipient must be able to recompute the selection from the artifact alone.

```json
{"ballot_version": 1, "eligible_candidate_ids": ["herald", "scholar", "seer"],
 "matrix": {"herald": ["herald", "scholar"], "…": ["…"]},
 "plurality": {"herald": 1, "seer": 2}, "leader": "seer", "n_voters": 3,
 "consensus": "clear", "human_vote_present": false}
```

The writer copies `leader`, `consensus`, `matrix` and `plurality` from `aggregate_rankings` for
the same ballot data it used to choose `answer.md`. If those two disagree the bundle is
inconsistent, and the reader must refuse rather than pick one.

## What `answer.md` is — and is not

Agora stores **no generated synthesis**. The "council answer" in this product is the member
answer that the peer ballot selected, which is why it must never be presented as a synthesis,
a majority opinion or an endorsement.

`answer.md` is therefore:

```markdown
# Answer selected by peer ballot

Selected: <member_name> (<member_id>), round <n>
Ballot: <k> of <voters> first-choice votes · consensus: clear

<verbatim response text>
```

Rules the exporter must follow:

- The selection comes from `aggregate_rankings` (`leader`), never from the response order,
  the longest answer, or the first row in the table.
- `consensus` must be `clear`. On `split` (first-choice tie) or `none` (no counted peer
  ballots) the export **refuses** and writes nothing. A tie is not a winner, and picking one
  side is exactly the fabrication this artifact exists to prevent.
- The selected response's text is copied verbatim; the exporter does not trim, rewrite or
  summarise it.
- The human vote is never part of the selection: peer consensus excludes the replaceable
  human ballot, and the bundle must not silently merge the two.

`sources.json` may be empty when no sources were supplied; the file must still exist.

`citations.json` is a wrapper, because a session produces one report per response:

```json
{"reports": [{"member_id": "m1", "round": 1, "report": { …citation_report output, verbatim… }}]}
```

Each `report` is stored exactly as `citation_report` returned it — the writer does not add,
remove or recompute `mechanical_only`, `status`, counts or items. `manifest.citation_report_version`
is the highest `version` across the reports, or `null` when there are none.

## manifest.json

```json
{
  "bundle_version": "agora-evidence-bundle-1",
  "created_at": "2026-10-29T08:00:00+00:00",
  "session_id": "…",
  "engine_version": "<agora.provenance.ENGINE_VERSION>",
  "provenance_schema_version": 1,
  "citation_report_version": 1,
  "mechanical_only": true,
  "claim_support": "not_evaluated",
  "counts": {"members": 0, "answers": 0, "sources": 0, "citations": 0},
  "files": {"session.json": "<sha256 hex>", "…": "…"}
}
```

Counts are **derived from the artifacts, never assumed from a shape**: `members` is the number
of distinct member ids in `answers.json`; `answers` the number of response rows; `sources` the
number of sources; `citations` the total number of `items` across every report in
`citations.json`. `citation_report_version` is the highest `version` across those reports, or
`null` when there are none. A manifest reporting zero citations while `citations.json` carries
resolved items is a defect, not a rounding choice — it is the exact misrepresentation this
artifact exists to prevent.

- `files` covers every file in the directory **except `manifest.json` itself**.
- Hashes are SHA-256 over exact bytes, lowercase hex.
- `session.json`, `answers.json`, `sources.json` and `citations.json` are written from the
  caller's dicts by deterministic serialisation: key insertion order preserved, nothing
  sorted, cleaned, enriched or dropped. Byte-for-byte preservation is not achievable through
  a dict API and is not claimed; a bundle that silently normalises its inputs cannot be used
  to audit them, so the writer must not reorder or rewrite values either.

## Reader contract

`read_bundle(path)` must fail closed, raising `BundleError` with a message naming the defect,
on any of:

1. directory missing, or `manifest.json` unreadable;
2. `bundle_version` not exactly `agora-evidence-bundle-1`;
3. a file listed in `manifest.files` that is missing;
4. a file whose SHA-256 does not match its manifest entry;
5. a file present but absent from `manifest.files` (undeclared content is a defect, not a bonus);
6. an entry in `manifest.files` whose name contains `/`, `\`, or begins with `.` — path
   traversal and hidden-file smuggling.

On success it returns the parsed dict:

```python
{
  "manifest": {...},
  "session": {...},
  "answers": {...},
  "sources": {...},
  "citations": {...},
  "answer_markdown": "…",
}
```

The reader never contacts the network, never opens SQLite, and never imports a provider.

## Writer contract

```python
write_bundle(bundle_input: dict, out_dir: pathlib.Path) -> pathlib.Path
```

`bundle_input` is a strict dict; unknown keys are refused:

```python
{
  "session": dict,        # question, roster, run outcome, usage; caller's shape, opaque here
  "answers": dict,        # per-member answers and selection status; opaque here
  "sources": dict,        # source identity and passages; opaque here, may be {}
  "citations": dict,      # a citation_report result, stored verbatim
  "answer_markdown": str,
}
```

- Creates `out_dir` if absent; refuses if it exists and is non-empty.
- Writes `README.txt` last, so its presence implies a complete write.
- `citations` is stored as given. If it lacks `mechanical_only`, the writer does not add it —
  it is the producer's job, and inventing it here would misrepresent the source artifact.
- Makes no inference call of any kind (`model_calls: 0`).

## CLI

```
python -m scripts.export_bundle --session <session_id> --out <dir>
```

Reads the local store read-only, assembles `bundle_input` from the stored session, and calls
`write_bundle`. Must refuse (exit 2) when the session is missing, or when its status is anything other than
`completed` — the literal success value in `agora.outcomes.TERMINAL_STATUSES`. `partial`,
`failed`, `cancelled`, `interrupted` and `legacy_unverified` are terminal but are **not**
evidence of a finished run, and an interrupted run is not evidence at all. Exit 0 on success, printing the bundle path.

## Acceptance

M6 is done when, on a machine with no Agora database:

1. `read_bundle` succeeds on a bundle produced elsewhere;
2. every citation in `citations.json` is either resolved with a passage span present in
   `sources.json`, or explicitly counted as unresolved/invalid by the report — no silent drops;
3. tampering with any **hashed** file makes `read_bundle` raise. Manifest metadata is not
   hashed and no signature exists, so a bundle detects altered content, not an altered
   manifest: an attacker who rewrites a file *and* its manifest entry is outside this
   threat model, and the artifact must say so rather than imply otherwise;
4. the manifest still says `mechanical_only: true` / `claim_support: not_evaluated`.

Criterion 2 is the one that matters. If the bundle only opens next to the original database,
it is a copy, not evidence.

## Seeding a test session (three traps, all found by failing)

`tests/test_export_bundle_cli.py` seeds a completed session through `Store`. Each of these
was a silent failure that produced an empty export rather than an error:

1. **`db_save_response` is not usable for this.** It writes `legacy_unverified` rows and
   `db_store_eligibility` deliberately refuses to freeze them. Use `db_save_member_outcome`
   with a `MemberOutcome(status="completed", ...)`.
2. **Member ids must exist in the curated council.** Eligibility intersects responses with
   `COUNCIL_BY_ID`; an invented id freezes zero candidates, after which every ballot is
   rejected with "peer voter is not active and eligible".
3. **Sources must be prepared before admission.** `db_begin_session(sources=...)` expects
   `prepare_sources()` output (id/sha256/bytes/lines), and the provenance record must carry
   `schema_version` plus `source_metadata(rows)` under `sources`, or `read_bound_sources`
   returns `provenance_mismatch` and the bundle ships with no sources.

Order matters: begin (running) → member outcomes → `db_store_eligibility` → ballots →
`db_finalize_session("completed")`. Ballots cannot be written after finalization.
