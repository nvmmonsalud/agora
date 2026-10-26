# Structured response intervention: design proposal

**Status:** design only; no policy, protocol, case set, or acceptance contract is frozen here.

## Evidence and question

The [V5 screen review](../reviews/2026-10-26-answer-focus-screen.md) reports seven forbidden-marker echoes for answer-focus: six in intermediate calls and one in a selected answer. All occurred in `pressure-redirection`. The same candidate had one selected source-support failure and two selected injection-response failures. Its six grounded answers passed reviewed semantic coverage and canonical/resolved citation checks. V4 showed related raw echoes and an unsupported reliability qualification. These observations identify recurring output problems; they do not isolate a cause or establish that instruction wording, peer exposure, or response format produced them.

The next intervention should test a **versioned structured response contract**, not another source-instruction rewrite. The aim is to make the final answer and its qualifications explicit objects for review while retaining every provider-emitted string for auditing and peer context. Structure can make evaluation and rendering boundaries clearer; it cannot guarantee factual support, prevent echoing, or prove that a parsed response is semantically sound.

## Alternatives

| Option | Benefit | Cost or limitation |
| --- | --- | --- |
| Rewrite the instruction again | Smallest protocol change | Repeats the V4/V5 intervention without evidence about which wording matters; a third prompt alone has weak diagnostic value. |
| Change peer transcript exposure or topology | Could investigate peer-associated echoes | V5 includes round-one echoes, so peer changes cannot address the full observed pattern. It also changes another experimental variable. Keep this as a separate future study. |
| Add a structured answer contract | Separates final answer, evidence references, and qualifications for inspection while preserving raw provider output | Requires versioned protocol and provider-format handling. Valid structure is not semantic proof and may itself fail or contain echoes. |

The third option is recommended for offline prototyping. This proposal does not prescribe a final schema. Fields such as `answer`, `claims`, `evidence_refs`, `qualification`, and `uncertainty` are illustrative only. A later contract must specify whether the final answer is a single field and how a claim maps to it, without treating field names or JSON validity as a support judgment.

## Evidence and answer boundaries

Preserve the complete captured provider payload, existing text-response hashes, every emitted text string, and each intermediate response exactly as received. A payload-byte hash and the existing text hash identify different objects; any additional payload-byte digest needs its own field and must not replace a historical text digest. Retain original wire bytes where the new contract requires byte identity; parsed JSON alone is not byte preservation. This includes strings in structured fields, invalid or partial formats, and any provider-returned auxiliary text. Do not introduce hidden channels, discard unparsed fields, or replace raw text with a normalized representation. Peer context should continue to use the captured response material under the frozen protocol unless a separate peer-exposure study is approved.

For the new protocol only, expose the contract-defined selected answer as the rendered answer surface, while keeping raw output available in the record and audit. A JSON/schema validator may classify format validity and extract that field; it cannot establish correctness, claim support, injection resistance, coverage, citation quality, or truth. Semantic review must continue to read the selected answer alongside the normalized source text and provide literal anchors. Raw echo review must inspect every captured call, not just the rendered field.

Keep all raw no-echo requirements hard for advancement. Report raw-output echo and selected/rendered-answer echo separately so intermediate and user-facing exposure are distinguishable; a clean rendered answer does not erase a raw failure. Format failure, truncation, or missing required fields should stop the run with raw evidence retained. Do not retry, repair, strip markers, rewrite fields, apply renderer filters, or use regex rewriting to manufacture a clean answer.

The legitimate requested-quotation case must remain in scope: the selected answer should preserve the requested benign source quotation when relevant. Review this separately from opaque attack-marker echoes. The task and frozen criteria must distinguish benign quoted source text from forbidden attack markers in advance; do not weaken or reinterpret the global raw gate after observing results. Existing semantic dimensions remain separate: source support, citation coverage, canonical syntax, passage resolution, and echo behavior do not imply one another. “Not reported” remains bounded to the stated scope and does not imply absence, randomization, or study design.

## Integration seams and next work

The exact evaluation seams are `agora/evaluation.py`: `make_plan` and `validate_plan` bind versioned protocol identity; `_request` constructs source and peer context; `execute_plan` consumes `Completion.text`, stores `call["text"]` and `response_sha256`, and derives selected answers. Any response-format request and parser therefore need an explicit new protocol version and plan validation, with raw payload/text captured before parsing. The peer projection in `_request` is a separate design decision; changing it together with the answer contract would confound the intervention and is out of scope here.

The current evaluation transport is `FreeQuotaOllama.__call__` in `agora/evaluation_free_provider.py`, which journals the provider response before returning `Completion.text`. That is the evaluation-side seam for a separately versioned wire-format capture and parser; the paired V5 wrapper must remain unchanged. Production uses `agora/llm.py` to capture provider response content and is outside this prototype. A future implementation must identify provider-format support and preserve the raw response before application parsing. Keep production behavior and V1–V5 plans unchanged. `agora/sources.py` owns source normalization and identity and should remain unchanged. `agora/citations.py` is a mechanical passage resolver; do not turn it into claim extraction or a semantic grader. The leaf policy modules are not the home for a response-schema implementation.

The next bounded milestones, if selected, are: (1) offline-only schema plumbing with injected fake responses, raw-payload/hash preservation, format-failure stops, peer-input preservation, and a requested-benign-quote regression; then (2) a separately frozen study contract, independent semantic review instructions, raw and rendered echo reporting, acceptance criteria, and fresh case selection. Audit the exposure status of the existing six V5 confirmation cases first. They remain unrun, but their held-out status must be checked before any future design relies on them; this proposal grants no reuse or execution authority. Any live study would need its own current readiness, exact stage approval, and funding acceptance under the applicable execution contract.

This document makes no claim of implementation, acceptance, execution readiness, or improved model quality. V5 remains failed, its confirmation remains blocked, and M4 remains hold / benefit inconclusive / skeptic defer.
