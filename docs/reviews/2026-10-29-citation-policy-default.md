# Citation policy default: why V1 stays, and what actually needs fixing

Status: **decision record. No code change.** Written after a live run exposed a citation-accounting
gap, and after promising to flip the production default to V2 — a promise that reading the policy
definitions showed would have been wrong.

## What happened

A real council run produced a correct citation using fullwidth brackets:

```
The note records 2026-10-16 【src_25425fbba544498a:L3-L3】, so it was late.
```

The production V1 policy matches ASCII `[src_…]` only, so the report said `no_citations`. The
answer cited; the policy could not see it. An additive `citation_like_text` flag now records that
the text was *trying* to cite, without changing the historical status.

## The proposal, and why it is wrong

The obvious fix is to flip new sessions to `CITATION_POLICY_V2`, which parses the wrapped form.
Three pieces of evidence say no:

1. **The V2 policy refuses the wrapped form in its own words.**
   `remediation_policies.py:62` records
   `"wrapped_syntax_status": "parser compatibility only; noncanonical and not for generation"`.
   Flipping the default would make production accept, as its canonical syntax, the exact form the
   policy declines to call canonical.

2. **The repository forbids it in two places.** `agora/AGENTS.md`: *"V1 stays default; V2 and
   historical evidence stay valid"* and *"Production source and citation defaults stay legacy."*
   Root `AGENTS.md`: *"A parser accepting a wrapper is not canonical generation or improved
   semantic coverage."* A default flip is a boundary change, not an implementation detail, and
   editing a boundary because a change needs it is the failure mode this repository is built to
   refuse.

3. **The instruction is frozen into registered evidence.** `CITATION_INSTRUCTION` appears in the
   V3 evaluation tests and profiles. Rewriting it to forbid fullwidth brackets would alter material
   that preregistered studies depend on, and would rewrite the instruction those studies ran under.

## What the correct fix is

The defect is in **generation**, not parsing. The model was told to emit `[src_…]` and emitted a
visually-adjacent form; a parser that accepts it would paper over the generation failure and count
it as success.

- **Now:** the report stays truthful — `no_citations` with `citation_like_text: true`, which is a
  correct description of a legacy policy meeting a non-legacy answer.
- **Next, if citation accounting must count these answers:** a new *registered* policy version
  whose canonical syntax is the wrapped form, with its own preregistration, its own profile and
  its own evidence — the same path V2 itself took. Not a default flip of an existing version.
- **Also legitimate, and cheaper:** strengthen generation for future runs so ASCII markers are
  produced, accepting that historical instructions stay frozen and historical reports stay as they
  are.

## What this record is not

It is not a claim that V2 is broken; V2 does what it says. It is not a decision to rename the flag
into an acceptance; `citation_like_text` stays a flag, never a resolution. And it does not touch
any historical verdict: the pinned V3 integration test keeps `no_citations` for the CJK marker
under the legacy policy.

## Consequence for the demo artifact

`~/Projects/lab/agora-evidence-demo-2026-10-29/` is honest and stays as it is: it says the answer
cited nothing *under V1*, and now also says the answer contained citation-like text. A bundle that
resolves those citations has to come from a registered V2/V3 run, not from re-reading old evidence
under a new default.
