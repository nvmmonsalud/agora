# V3 canary preparation — 2026-10-25

Base: `5c4cf64`, primary checkout on `feat/agora-remediation-validation`, with
known uncommitted agent setup preserved. This slice uses the existing offline
CLI and injected fake completion seam; no application/evaluation code, frozen
corpus, policy, historical result or acceptance criteria changed.

## Prepared artifacts

Private packet: `/private/tmp/agora-v3-preparation-20261025-qoa5wa8j`.
It contains the exact registered plan, a blocked canary budget draft, preflight,
command/refusal records, synthetic-canary evidence with unscored review forms,
a scope/limits packet and a verification record. Directories are 0700 and files
0600; the intended live run directory does not exist. Synthetic export initially
used its existing 0644 file defaults inside a private directory; preparation
explicitly tightened those generated files to 0600 and independently checked them.

The generated plan matches the immutable registered plan constant in
`agora/evaluation_validation_profile.py`, including corpus and preregistration
identity. The scoped FreeBudgetV3 draft binds the first case
`design-not-reported`, **13 calls** and **36,864 aggregate requested output tokens**.
The full registered plan still contains eight cases; only the draft canary scope
is proposed. The 91-call remaining scope has not been drafted or authorized.

Wire models are explicitly mapped from the registered Scholar, Sage and Arbiter
model tags. There is one Arbiter-only single-model call and two council arms of
six calls each. Each council call requests at most 2,048 output tokens; the single
call requests at most 12,288. Limits remain 65,536 request bytes, 120 seconds per
call, 2,700 seconds per batch, a 500,000-token retrospective stop, serial calls,
required stop finishes, provider-default reasoning and no retries. These do not
establish actual input/hidden-reasoning limits, completion or a verified cash cap.

Version distinction: the original Free-budget-1 milestone's 9,216/64,512 output
limits belong to V1. V2 and registered V3 use 36,864/258,048. Historical contracts
are preserved rather than rewritten to apply newer limits retroactively.

## Verification and local audit

- Plan generation and existing plan checker passed; V1/V2 hashes still match
  their frozen values in the independent protocol audit.
- Free preflight correctly returns blocked, zero provider calls and no account
  access. Draft account/key references, fingerprints and evidence claims are empty.
- A remaining-stage CLI request without accepted canary evidence refused with
  exit 2, before creating a remaining budget or run directory.
- Scoped synthetic rehearsal completed **13 fake harness calls** with three
  selected answers. Outputs and reviews remain explicitly synthetic/unscored;
  there is no semantic-quality claim or real provider journal.
- Preparation ran under Python audit guards refusing network connect/DNS events,
  protected credential/database file reads and SQLite connection attempts. All
  three attempt counters remained zero. This is scoped runtime evidence, not an
  OS sandbox or a claim about arbitrary unexercised code.
- Focused protocol, V2/V3 identity, remediation, validation, Free budget/provider/
  evidence and readiness regression modules: **153 passed**, zero failures/errors/
  skips, 4.70 seconds. JUnit: `/private/tmp/agora-v3-preparation-focused-20261025.xml`.
  The repository no-empty/no-skip validator passed. One existing Starlette/AnyIO
  deprecation warning remains.
- Configuration/read-path and diff checks passed. The complete 838-core/25-browser
  setup acceptance immediately preceding this slice was not repeated for new
  preparation artifacts and documentation; no production or UI code changed.

Two independent read-only Luna workers audited protocol identity/request boundaries
and execution-control gates against the generated packet; neither found an
identity/scope/gate defect. Sol integrated their findings, corrected the V1/V2
historical-limit interpretation above, and reviewed the preparation handoff.
These audits do not certify real model behavior, independent semantic judgments,
private execution authenticity or formal November PR clearance.

Compact public summary: [v3-preparation.json](../../captures/agent-setup-2026-10-25/v3-preparation.json).

## Exact next boundary

The packet is **offline prepared, live blocked**. Its draft digest is not ready
for execution approval and expires within one hour. Fresh truthful private evidence
must establish Free-plan funding, zero purchased balance, auto-reload off, same-
account key binding, per-model starter access and nominal rates. Refresh the
manifest timestamps and unique run path as needed, reseal it, and obtain explicit
approval of that exact new digest, 13-call scope and conditional funding assumption.
The ordinary-prepaid expectation of no additional cash is not a verified provider
cash cap. Do not reuse the consumed V2 grants or present the current draft as ready.

After an approved actual canary, independent quote-anchored review and all hard
criteria must pass before any remaining-scope draft. The remaining 91 calls need
a separate grant. This design-only canary does not exercise later attack/Unicode
cases. V1/V2 evidence, production legacy policies, M4 hold and skeptic defer stay
unchanged. No V3 inference, credentials/account inspection, live DB operation,
Telegram message, purchase, commit, publication, merge or deployment occurred.
