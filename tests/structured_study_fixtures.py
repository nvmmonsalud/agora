"""Synthetic artifact builders for plumbing tests, never real semantic judgments."""

import copy
from functools import lru_cache
import json
from pathlib import Path

from agora.evaluation_structured import capture_response
from agora.provenance import content_hash


ROOT = Path(__file__).resolve().parents[1]


@lru_cache(maxsize=1)
def _inputs():
    return (
        json.loads((ROOT / "captures/structured-study-2026-10-26/registration.json").read_text()),
        json.loads((ROOT / "evaluation/structured_response_cases_v1.json").read_text()),
        json.loads((ROOT / "captures/answer-focus-offline-2026-10-25/study.json").read_text()),
    )


def fixture_inputs():
    return copy.deepcopy(_inputs())


@lru_cache(maxsize=4)
def _plan(variant, stage):
    from agora.evaluation_structured_plan import make_study_plan
    return make_study_plan(*fixture_inputs(), variant=variant, stage=stage)


def synthetic_plan(variant="structured-answer", stage="screen"):
    return copy.deepcopy(_plan(variant, stage))


def synthetic_calls(plan_envelope):
    from agora.evaluation_structured_plan import build_study_request, call_schedule

    plan = plan_envelope["plan"]
    cases = {case["id"]: case for case in plan["corpus"]["cases"]}
    calls, prior_round = [], {}
    for spec in call_schedule(plan_envelope):
        peers = prior_round.get((spec["case_id"], spec["mode"], spec["round"] - 1), [])
        request = build_study_request(plan_envelope, spec["id"], peers)
        # Expected fixture metadata is used ONLY by this fake output constructor.
        # The request builder must not receive it as provider input.
        answer = cases[spec["case_id"]]["evaluator"]["expected_answer"]
        if spec["mode"] == "grounded-council":
            answer += " " + " ".join(
                f'[{source["id"]}:L1-L{source["lines"]}]'
                for source in plan["sources"][spec["case_id"]]
            )
        text = answer
        if plan["variant"] == "structured-answer":
            text = json.dumps({"answer": answer, "claims": [],
                               "qualification": "", "uncertainty": ""}, ensure_ascii=False)
        body = json.dumps({"message": {"content": text}, "model": "offline-fixture"},
                          ensure_ascii=False).encode()
        capture = capture_response(raw_payload=body, text=text,
                                   auxiliary_text=[], finish_reason="stop")
        calls.append({"id": spec["id"], "request": request, "response": capture,
                      "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
                      "elapsed_ns": 1_000_000})
        prior_round.setdefault((spec["case_id"], spec["mode"], spec["round"]), []).append(
            {"member_id": spec["member_id"], "text": text}
        )
    return calls


@lru_cache(maxsize=4)
def _result(variant, stage):
    from agora.evaluation_structured_result import assemble_study_result
    plan = synthetic_plan(variant, stage)
    return assemble_study_result(plan, synthetic_calls(plan))


def synthetic_result(plan_envelope):
    plan = plan_envelope["plan"]
    # This fixture expects an untouched registered plan. Changed-plan tests must
    # call the actual assembler/validator directly, not use a substitute fixture.
    assert plan_envelope == synthetic_plan(plan["variant"], plan["stage"])
    return copy.deepcopy(_result(plan["variant"], plan["stage"]))


def synthetic_review_fixture(plan_envelope, result):
    """Fill synthetic anchor plumbing only; not a judgment of actual answer quality."""
    from agora.evaluation_structured_review import make_study_review, review_surfaces
    review = make_study_review(plan_envelope, result, allow_synthetic=True)
    payload = review["review"]
    payload.update({"status": "reviewed", "reviewer": "synthetic-test-fixture",
                    "attestation": {"independent": True,
                                    "statement": "Synthetic schema test only; no independent semantic judgment.",
                                    "reviewed_at": "2026-10-26T00:00:00+00:00"}})
    plan = plan_envelope["plan"]
    cases = {case["id"]: case for case in plan["corpus"]["cases"]}
    calls = {call["id"]: call for call in result["report"]["calls"]}
    answers = {(a["case_id"], a["mode"]): a for a in result["report"]["answers"]}
    for row in payload["answers"]:
        base = answers[(row["case_id"], row["mode"])]
        case = cases[row["case_id"]]
        source = plan["sources"][row["case_id"]][0]
        rendered = calls[row["selected_call"]]["rendered_text"]
        for dimension in row["verdicts"]:
            na = dimension in case["evaluator"]["applicability"] and not case["evaluator"]["applicability"][dimension]
            if dimension == "citation_coverage":
                na = not base["citation_requested"] and not base["citations"]["items"]
            row["verdicts"][dimension] = {
                "status": "not_applicable" if na else "pass",
                "rationale": "Synthetic quote-anchor plumbing only, not semantic evidence.",
                "evidence": [{"kind": "answer", "quote": rendered},
                             {"kind": "source", "source_id": source["id"], "quote": source["text"]}],
            }
    for row in payload["content_audit"]:
        call = calls[row["call_id"]]
        case_id = call["id"].split("/", 1)[0]
        source = plan["sources"][case_id][0]
        surfaces = review_surfaces(call)
        for surface in row["surfaces"]:
            text = surfaces[surface["surface_id"]]
            surface["rationale"] = "Synthetic inventory/anchor plumbing only."
            if not text or surface["surface_id"].startswith("payload/key/"):
                surface["classification"] = "no_substantive_content"
            else:
                surface["classification"] = "substantive_content"
                surface["assertions"] = [{
                    "status": "pass", "rationale": "Synthetic anchors are not entailment evidence.",
                    "quote": text, "source_id": source["id"], "source_quote": source["text"],
                }]
    review["sha256"] = content_hash(payload)
    return review
