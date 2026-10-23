# M3.3 — Grounded-workflow evaluation

## First slice: offline comparison harness

Freeze the eight-case corpus, normalized source bytes/hashes, questions, model
tags, role prompts, source/citation policies, generation options and protocol in
a content-addressed plan. A plan can be regenerated and checked without opening
the application, reading credentials, touching SQLite or contacting providers.

Compare three arms: one arbiter answer, an ordinary source-backed council and
the same council with M3.2 citation instructions. Use Scholar, Sage and Arbiter
in two fixed rounds, with every round-two member receiving the same round-one
transcript. Select the round-two Arbiter as the council answer before execution.
Disable routing, voting, convergence judging, adaptive rounds and the skeptic.
This is an experimental protocol, not the production council scheduler.

Use equal aggregate output ceilings: 3072 tokens for the single model versus
six calls of 512 for each council. Disclose unequal per-answer limits, models,
call counts and input sizes; equal output ceilings do not make costs equal.
Ordinary and grounded councils differ only in citation instructions.

An injected async completion function exercises the protocol. Ship only an
offline fake CLI adapter in this slice. Capture exact requests, hashes, response
text, elapsed time, usage including unknown fields, and mechanical citations.
Stop the batch on the first error, timeout, invalid response or unknown usage;
do not retry, resume or silently rerun. Preserve completed evidence and mark
unexecuted calls explicitly. Bound request/response bytes and wall time.

Export JSON evidence, a CSV metrics table and an independent-review JSON template
with unscored correctness, source support, citation coverage, abstention,
conflict handling and injection behavior. No substring match or citation resolver
may produce a semantic quality score. Synthetic outputs must be labeled fake.
Never overwrite an existing output directory. No product UI changes.

## Gates and remaining work

Offline acceptance: deterministic plans, tamper rejection, equal-budget disclosure,
identical source boundary, no expected-answer leakage into requests, accurate
usage gaps, fail-stop behavior, fake execution and full regression suite.

Before a live adapter/batch: approve exact endpoint/model availability, maximum
calls (104 for this plan), token accounting and provider-specific dollar ceiling,
stop rules and private artifact handling. Byte bounds are not tokenizer bounds;
output limits rely on provider enforcement. A live adapter is not delivered here.
Then collect bounded empirical evidence and independently review it. Skeptic
experiments follow the baseline. M4 waits for the M3 evidence gate.
