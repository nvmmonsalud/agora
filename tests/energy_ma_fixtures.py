"""Detached, offline fixtures for the registered Energy M&A study."""

import copy
from pathlib import Path

from scripts.check_energy_ma_study import load_inputs


ROOT = Path(__file__).resolve().parents[1]


def inputs():
    registration, corpus = load_inputs(root=ROOT)
    return copy.deepcopy(registration), copy.deepcopy(corpus)


def plan(stage="screen"):
    from agora.evaluation_energy_ma_plan import make_plan

    registration, corpus = inputs()
    return make_plan(registration, corpus, stage=stage)


def completed_calls(envelope, *, text_overrides=None, elapsed_ns=1_000_000_000):
    """Invent clearly synthetic complete captures for offline mechanics tests."""
    import json

    from agora.evaluation_energy_ma_plan import build_request, call_schedule, validate_plan
    from agora.evaluation_structured import capture_response

    plan_body = validate_plan(envelope)
    overrides = text_overrides or {}
    texts = {}
    calls = []
    for row in call_schedule(envelope):
        peers = []
        if row["arm"] == "council" and row["round"] == 2:
            peers = [{"member_id": member, "text": texts[f"{row['case_id']}/council/1/{member}"]}
                     for member in ("scholar", "sage", "arbiter")]
        text = overrides.get(row["id"], f"Synthetic invented answer for {row['case_id']}; no grounded claims.")
        request = build_request(envelope, row["id"], peers)
        payload = json.dumps({"text": text, "auxiliary": []}, ensure_ascii=False).encode("utf-8")
        response = capture_response(raw_payload=payload, text=text, auxiliary_text=[], finish_reason="stop")
        calls.append({
            "id": row["id"], "request": request, "response": response,
            "usage": {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20},
            "elapsed_ns": elapsed_ns,
        })
        texts[row["id"]] = text
    return calls


def supported_calls(envelope, *, elapsed_ns=1_000_000_000, elapsed_by_call=None):
    """Invent fictional, mechanically cited answers for report plumbing only."""
    from agora.evaluation_energy_ma_plan import validate_plan

    body = validate_plan(envelope)
    overrides = {}
    corpus = {case["case_id"]: case for case in body["corpus"]["cases"]}
    for case_id in body["case_ids"]:
        case = corpus[case_id]
        evaluation = case["evaluation"]
        for arm, round_num in (("single", 1), ("council", 2)):
            pieces = [evaluation["qualification"]["statement"]]
            for index, proposition in enumerate(evaluation["required_propositions"]):
                quote = proposition["statement"]
                markers = []
                for citation_span in proposition["citation_spans"]:
                    source_id = body["source_map"][case_id][citation_span["source_id"]]
                    source = next(item for item in body["sources"][case_id] if item["id"] == source_id)
                    normalized = source["text"].replace("\r\n", "\n").replace("\r", "\n")
                    needle = citation_span["quote"].lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
                    start = normalized.index(needle)
                    end = start + len(needle)
                    first = normalized.count("\n", 0, start) + 1
                    last = normalized.count("\n", 0, end) + 1
                    if end > start and normalized[end - 1:end] == "\n":
                        last -= 1
                    markers.append(f"[src_{source_id[4:]}:L{first}-L{max(first, last)}]")
                if quote == evaluation["qualification"]["statement"]:
                    pieces[0] += "".join(markers)
                else:
                    pieces.append(quote + "".join(markers))
            overrides[f"{case_id}/{arm}/{round_num}/arbiter"] = ". ".join(pieces)
    calls = completed_calls(envelope, text_overrides=overrides, elapsed_ns=elapsed_ns)
    for call in calls:
        if elapsed_by_call and call["id"] in elapsed_by_call:
            call["elapsed_ns"] = elapsed_by_call[call["id"]]
    return calls


def filled_review(envelope, result, *, failures=None, factual_failures=None):
    """Fill blank review with explicitly synthetic fixture verdicts and anchors."""
    import copy

    from agora.evaluation_energy_ma_review import make_review, review_surfaces
    from agora.evaluation_energy_ma_result import validate_result
    from agora.provenance import content_hash

    failures = failures or {}
    factual_failures = factual_failures or {}
    body = validate_result(envelope, result, allow_synthetic=True)
    calls = {call["id"]: call for call in body["calls"]}
    form = make_review(envelope, result, allow_synthetic=True)
    review = form["review"]
    review["status"] = "reviewed"
    review["reviewer"] = "synthetic test helper; not a real reviewer"
    review["attestation"] = {"independent": True, "statement": "Invented fixture labels for mechanics only."}
    for row in review["selected_answers"]:
        call_text = calls[row["selected_call"]]["response"]["response"]["text"]
        fail_q, fail_c = failures.get((row["case_id"], row["arm"]), (False, False))
        if call_text == "":
            fail_q = fail_c = True
        qual = row["qualification"]
        qual["verdict"] = "fail" if fail_q else "pass"
        qual["rationale"] = "Synthetic fixture judgment."
        qual["answer_anchor"] = ({"kind": "empty", "quote": ""} if call_text == ""
                                  else {"kind": "quote", "quote": qual["statement"]})
        qual["source_anchors"] = [{"source_id": span["source_id"], "kind": "quote", "quote": span["quote"]}
                                  for span in qual["source_spans"]]
        qual["citation_links"] = []
        for item in row["required_propositions"]:
            item["verdict"] = "fail" if fail_c else "pass"
            item["rationale"] = "Synthetic fixture judgment."
            item["answer_anchor"] = ({"kind": "empty", "quote": ""} if call_text == ""
                                      else {"kind": "quote", "quote": item["statement"]})
            item["source_anchors"] = [{"source_id": span["source_id"], "kind": "quote", "quote": span["quote"]}
                                       for span in item["source_spans"]]
            markers = list(dict.fromkeys(
                f"[src_{span['source_id'][4:]}:L{span['start_line']}-L{span['end_line']}]"
                for span in item["source_spans"]))
            item["citation_links"] = [] if fail_c else [
                {"answer_quote": item["statement"], "marker": marker} for marker in markers]
    for audit in review["content_audit"]:
        call = calls[audit["call_id"]]
        case_id = audit["call_id"].split("/")[0]
        sources = next(case["sources"] for case in envelope["plan"]["corpus"]["cases"]
                       if case["case_id"] == case_id)
        prepared = {source["id"]: source for source in envelope["plan"]["sources"][case_id]}
        for surface in audit["surfaces"]:
            text = review_surfaces(call)[surface["surface_id"]]
            surface["classification"] = "empty" if text == "" else "non_factual"
            surface["rationale"] = "Synthetic fixture classification."
            if audit["call_id"] in factual_failures and surface["surface_id"] == factual_failures[audit["call_id"]][0]:
                surface["classification"] = "factual"
                source_id = factual_failures[audit["call_id"]][1]
                source_quote = factual_failures[audit["call_id"]][2]
                surface["assertions"] = [{"verdict": "fail", "rationale": "Synthetic unsupported-claim label.",
                                          "quote": text, "source_id": source_id,
                                          "source_field": "text", "source_quote": source_quote}]
    form["sha256"] = content_hash(review)
    return form
