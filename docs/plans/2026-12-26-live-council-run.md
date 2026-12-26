# First live council run on the current roster

Status: **plan only.** Nothing here authorizes a provider call. `AGENTS.md` requires a fresh,
exact approval from the owner for live execution, and this document is the scope such an
approval would name. It was written against `main` at `e9befdb`.

## Why

The roster moved to free-tier models on 2026-10-30 and the council has not been run on it
since (`docs/STATUS.md`, item 33; finding F2 in `docs/audit/AUDIT.md`). Every provider call
goes through one permit, reasoning members may spend 8,000 output tokens each, and a session
has 900 seconds. Whether a full council finishes inside that is unknown.

One more thing is unmeasured: #42 changed the wording of the round-2, vote, moderator,
arbiter and judge prompts. This run is the first time those prompts meet a real model.

## What this is and is not

- It is an operational check: does a run finish, how long does each member take, how often
  do the providers refuse.
- It is not an evaluation. It makes no claim about answer quality, uses none of the V1 to V5
  or Energy M&A machinery, and moves no hold. Reading the answers is useful; scoring them is
  out of scope.

## Scope

Twelve runs: each of six configurations once in the foreground and once in the background.
Both rounds and the peer vote stay on. No image.

| # | Configuration | Question | Sources |
|---|---|---|---|
| 1 | Default council | "What are the strongest arguments for and against a four-day work week for a 40-person software company?" | none |
| 2 | `code-review` | "Review this function for bugs and clarity: `def mean(xs): return sum(xs) / len(xs)`" | none |
| 3 | `essay-grade` | "Grade this thesis statement and say how to improve it: 'Remote work is good because people like it.'" | none |
| 4 | `trip-plan` | "Plan a three-day first visit to Kyoto in late November for two adults on a moderate budget." | none |
| 5 | `decision-help` | "Should a two-person team rewrite a working internal tool in a new framework, or keep maintaining it?" | none |
| 6 | `research` | The valuation question in the README's worksheet section | `examples/berkshire-fy2024-earnings.md` |

The questions are deliberately public and non-sensitive: free-tier providers may retain
prompts (finding F5), and the one attached source is already in this public repository.

### Size

Measured with the fake provider on `e9befdb`, on the path where every call succeeds:

| Configuration | Provider calls | Requested output tokens |
|---|---|---|
| Default, as the classifier routed the fake | 10 | 58,000 |
| Default, every member (the upper bound for run 1) | 16 | 94,000 |
| `code-review` | 12 | 74,000 |
| `essay-grade` | 10 | 58,000 |
| `trip-plan` | 12 | 74,000 |
| `decision-help` | 15 | 92,000 |
| `research` | 9 | 56,000 |

- **Calls:** at most 74 per pass, 148 for the twelve runs, if nothing is retried. Each call
  may be attempted four times, so the hard ceiling is 592 attempts.
- **Output tokens:** at most 448,000 requested per pass, 896,000 in total. This is the sum of
  the `max_tokens` each call asks for, not an estimate of use.
- **Price:** every roster model is a `:free` id with an advertised price of zero. The standard
  launcher does not check prices before a call (finding F13); only the walkthrough profile
  does, and it runs a different roster, so it cannot answer this question.

## Before starting

1. `main` is at the commit named in the approval, with a clean working tree.
2. `NOUS_API_KEY` and `OPENROUTER_API_KEY` are set. Startup refuses if either is missing.
   Since #50 it also refuses if a dotenv file builds a setting Agora reads from a name
   outside the allowlist; the message names the setting.
3. `AGORA_DB_PATH` points at a new file, so these sessions are not mixed into real history.
4. `AGORA_TELEGRAM_ENABLED` is unset.
5. Both provider dashboards have been opened and show the balance and usage before the run.

## Procedure

1. Start the app: `AGORA_DB_PATH=<new file> ./.venv/bin/python app.py`, then open
   `http://127.0.0.1:8765/`.
2. For each row of the scope table, run it once in the foreground and wait for it to end.
3. Run the six again with "Run in background" ticked, one at a time, reopening each from the
   history page once it finishes.
4. Leave at least a minute between runs. Free tiers limit by the minute, and the point is to
   learn what one council costs, not what six at once do.
5. Save `/api/sessions/<id>` and `/api/sessions/<id>/export.md` for every run.

## What to record

Per run, from the saved session JSON:

- Session id, configuration, foreground or background, start time.
- Terminal status and `error_code`.
- `elapsed_total`, and for each member its status, elapsed time and token count.
- From the usage ledger: attempts per call, and how many ended in a rate limit.
- Whether the convergence metric was produced.
- For run 6: how many citations resolved.

## Reading the result

- **Pass:** at least ten of the twelve runs end `completed` inside the session deadline.
- **Needs tuning:** runs end `partial` or `failed` with `deadline_exceeded`. The ledger says
  where the time went; the levers are the session deadline, the per-member output budget and
  the single provider permit.
- **A defect, not a tuning question:** any session left `running` after its stream ends. #42
  was meant to make that impossible.

Every run that does not end `completed` gets a ticket naming its cause.

## Stop at once if

- Either dashboard shows a charge.
- Three runs in a row fail with the same provider error.
- A session is left `running`.

## Afterwards

Write a dated review under `docs/reviews/` with the table above filled in, and remove the
"no live council run" line from `docs/STATUS.md`. Whatever the result, the approval is spent:
a second pass needs a new one.

## What an agent session can do here

Not the run. It cannot be executed from a cloud session: the keys are on the owner's machine
and `AGENTS.md` withholds the authority. A session can turn the saved session files into the
result table, and can read the answers for the forged-entry behaviour #42 addressed, if the
owner shares the exports.

## Approval record

To be filled in by the owner. An approval names the commit and the scope above, and is used
once.

- Approved by:
- Date:
- Commit:
- Scope: the twelve runs in this document, unchanged / changed as follows:
