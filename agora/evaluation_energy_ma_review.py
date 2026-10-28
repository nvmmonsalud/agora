"""Quote-anchored synthetic review forms and descriptive Energy M&A benefit reports."""

import copy
import json
import re

from agora.evaluation_energy_ma_plan import validate_plan
from agora.evaluation_energy_ma_result import validate_result
from agora.evaluation_structured import _validated_capture
from agora.evaluation_structured_profile import strict_json, strict_loads
from agora.provenance import content_hash


REVIEW_VERSION = "agora-energy-ma-review-1"
_MARKER = re.compile(r"\[(src_[0-9a-f]{16}):L([1-9][0-9]*)-L([1-9][0-9]*)\]")
_ADJACENT = re.compile(r"^[\s.,;:!?()\u2026]*")


def _fail():
    raise ValueError("invalid Energy M&A offline review") from None


def _sources(plan, case_id):
    sources = {source["id"]: source for source in plan["sources"][case_id]}
    source_map = plan["source_map"][case_id]
    return sources, source_map


def _normalized(text):
    return text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")


def _span(source, source_id, quote):
    text = _normalized(source["text"])
    needle = _normalized(quote)
    if not needle or text.count(needle) != 1:
        _fail()
    start = text.index(needle)
    end = start + len(needle)
    first = text.count("\n", 0, start) + 1
    last = text.count("\n", 0, end) + 1
    if end > start and text[end - 1:end] == "\n":
        last -= 1
    return {"source_id": source_id, "source_sha256": source["sha256"],
            "quote": needle, "start_line": first, "end_line": max(first, last)}


def review_surfaces(call):
    """Return every captured text/auxiliary/payload string, including keys."""
    try:
        strict_json(call)
        response = call["response"]["response"]
        _validated_capture(call["response"])
        surfaces = {"text": response["text"]}
        for index, value in enumerate(response["auxiliary_text"]):
            surfaces[f"auxiliary_text[{index}]"] = value
        payload = strict_loads(__import__("base64").b64decode(response["raw_payload_base64"], validate=True).decode("utf-8", errors="strict"))
        key_index = 0
        value_index = 0

        def walk(value):
            nonlocal key_index, value_index
            if type(value) is dict:
                for key in sorted(value):
                    surfaces[f"payload/key/{key_index}"] = key
                    key_index += 1
                    walk(value[key])
            elif type(value) is list:
                for item in value:
                    walk(item)
            elif type(value) is str:
                surfaces[f"payload/value/{value_index}"] = value
                value_index += 1

        walk(payload)
        if any(type(surface_id) is not str or type(value) is not str for surface_id, value in surfaces.items()):
            _fail()
        return surfaces
    except Exception:
        _fail()


def _rubric_rows(plan, case_id):
    case = next((item for item in plan["corpus"]["cases"] if item["case_id"] == case_id), None)
    if case is None:
        _fail()
    sources, source_map = _sources(plan, case_id)
    evaluation = case["evaluation"]
    raw = [{"item_id": "qualification", "statement": evaluation["qualification"]["statement"],
            "source_spans": evaluation["qualification"]["citation_spans"]}]
    raw.extend({"item_id": item["proposition_id"], "statement": item["statement"],
                "source_spans": item["citation_spans"]} for item in evaluation["required_propositions"])
    rows = []
    for item in raw:
        spans = []
        for expected in item["source_spans"]:
            source_id = source_map.get(expected["source_id"])
            source = sources.get(source_id)
            if source is None or expected["source_id"] not in source_map:
                _fail()
            spans.append(_span(source, source_id, expected["quote"]))
        rows.append({"item_id": item["item_id"], "statement": item["statement"],
                     "source_spans": spans})
    return rows


def make_review(plan: dict, result: dict, *, allow_synthetic: bool = False) -> dict:
    """Return a blank, digest-bound review form; never supply semantic judgments."""
    try:
        plan_body = validate_plan(plan)
        result_body = validate_result(plan, result, allow_synthetic=allow_synthetic)
        by_id = {call["id"]: call for call in result_body["calls"]}
        answers = []
        for selected in result_body["answers"]:
            call = by_id[selected["selected_call"]]
            items = []
            for item in _rubric_rows(plan_body, selected["case_id"]):
                source_anchors = [{"source_id": span["source_id"], "kind": "missing", "quote": ""}
                                  for span in item["source_spans"]]
                items.append({**item, "verdict": None, "rationale": None,
                              "answer_anchor": {"kind": "missing", "quote": ""},
                              "source_anchors": source_anchors, "citation_links": None})
            answers.append({"case_id": selected["case_id"], "arm": selected["arm"],
                            "selected_call": selected["selected_call"],
                            "answer_sha256": selected["answer_sha256"],
                            "qualification": items[0], "required_propositions": items[1:]})
        audit = []
        for call in result_body["calls"]:
            audit.append({"call_id": call["id"], "capture_sha256": call["response"]["sha256"],
                          "surfaces": [{"surface_id": sid, "surface_sha256": content_hash(text),
                                        "classification": None, "rationale": None, "assertions": []}
                                       for sid, text in review_surfaces(call).items()]})
        body = {"version": REVIEW_VERSION, "plan_sha256": plan["sha256"],
                "result_sha256": result["sha256"], "synthetic": True,
                "status": "unreviewed", "reviewer": None, "attestation": None,
                "selected_answers": answers, "content_audit": audit,
                "ready": False, "quality_evaluated": False, "can_advance": False, "m4": "hold"}
        return {"sha256": content_hash(body), "review": json.loads(strict_json(body))}
    except Exception:
        _fail()


def _anchor(anchor, text, verdict):
    if type(anchor) is not dict or set(anchor) != {"kind", "quote"}:
        _fail()
    kind, quote = anchor["kind"], anchor["quote"]
    if type(kind) is not str or type(quote) is not str:
        _fail()
    if kind == "quote":
        if not quote.strip() or text.count(quote) != 1:
            _fail()
        return
    if kind not in {"missing", "empty"} or quote != "" or verdict != "fail":
        _fail()
    if kind == "empty" and text != "":
        _fail()
    if kind == "missing" and text == "":
        _fail()


def _citation_links(item, answer, plan, case_id):
    links = item["citation_links"]
    if type(links) is not list:
        _fail()
    anchor = item["answer_anchor"]
    if links and (type(anchor) is not dict or anchor.get("kind") != "quote"):
        _fail()
    anchor_start = answer.index(anchor["quote"]) if links else 0
    anchor_end = anchor_start + len(anchor["quote"]) if links else 0
    sources, _source_map = _sources(plan, case_id)
    required = item["source_spans"]
    covered = { (span["source_id"], line) for span in required
                for line in range(span["start_line"], span["end_line"] + 1) }
    linked = set()
    linked_markers = set()
    for link in links:
        if type(link) is not dict or set(link) != {"answer_quote", "marker"}:
            _fail()
        quote, marker = link["answer_quote"], link["marker"]
        if type(quote) is not str or not quote.strip() or type(marker) is not str:
            _fail()
        if answer.count(quote) != 1:
            _fail()
        quote_start = answer.index(quote)
        end = quote_start + len(quote)
        if not links or quote_start < anchor_start or end > anchor_end:
            _fail()
        suffix = answer[end:]
        skipped = _ADJACENT.match(suffix).end()
        following = suffix[skipped:]
        cursor = 0
        adjacent_markers = []
        while cursor < len(following):
            match_at = _MARKER.match(following, cursor)
            if match_at is None:
                break
            adjacent_markers.append(match_at.group())
            cursor = match_at.end()
            whitespace = re.match(r"\s*", following[cursor:]).end()
            cursor += whitespace
        if marker not in adjacent_markers:
            _fail()
        if marker in linked_markers:
            _fail()
        linked_markers.add(marker)
        match = _MARKER.fullmatch(marker)
        if match is None:
            _fail()
        source_id, first, last = match.group(1), int(match.group(2)), int(match.group(3))
        source = sources.get(source_id)
        if source is None or first > last or last > len(_normalized(source["text"]).split("\n")):
            _fail()
        if last - first + 1 > 20:
            _fail()
        source_lines = _normalized(source["text"]).split("\n")
        if len("\n".join(source_lines[first - 1:last]).encode("utf-8")) > 4096:
            _fail()
        linked.update((source_id, line) for line in range(first, last + 1))
    return covered <= linked


def _validate_item(item, expected, answer, plan, case_id, *, coverage):
    keys = {"item_id", "statement", "source_spans", "verdict", "rationale",
            "answer_anchor", "source_anchors", "citation_links"}
    if (type(item) is not dict or set(item) != keys
            or strict_json({k: item[k] for k in ("item_id", "statement", "source_spans")})
            != strict_json(expected)):
        _fail()
    verdict = item["verdict"]
    if type(verdict) is not str or verdict not in {"pass", "fail"}:
        _fail()
    if type(item["rationale"]) is not str or not item["rationale"].strip():
        _fail()
    _anchor(item["answer_anchor"], answer, verdict)
    anchors = item["source_anchors"]
    if type(anchors) is not list or len(anchors) != len(expected["source_spans"]):
        _fail()
    for anchor, span in zip(anchors, expected["source_spans"]):
        if type(anchor) is not dict or set(anchor) != {"source_id", "kind", "quote"} or anchor["source_id"] != span["source_id"]:
            _fail()
        if (anchor["kind"] != "quote" or anchor["quote"] != span["quote"]
                or type(anchor["quote"]) is not str or not anchor["quote"]):
            _fail()
    if coverage:
        enough = _citation_links(item, answer, plan, case_id)
        if verdict == "pass" and not enough:
            _fail()
        if verdict == "fail" and item["citation_links"] is None:
            _fail()
    elif item["citation_links"] not in (None, []):
        _fail()


def _assertion(assertion, surface, sources):
    keys = {"verdict", "rationale", "quote", "source_id", "source_field", "source_quote"}
    if type(assertion) is not dict or set(assertion) != keys:
        _fail()
    if assertion["verdict"] not in {"pass", "fail"} or any(
        type(assertion[key]) is not str or not assertion[key].strip()
        for key in ("rationale", "quote", "source_id", "source_field", "source_quote")
    ):
        _fail()
    if surface.count(assertion["quote"]) != 1:
        _fail()
    source = sources.get(assertion["source_id"])
    field = assertion["source_field"]
    if field not in {"name", "text"} or source is None or type(source.get(field)) is not str:
        _fail()
    if _normalized(source[field]).count(_normalized(assertion["source_quote"])) != 1:
        _fail()


def validate_review(plan: dict, result: dict, review: dict, *, allow_synthetic: bool = False) -> dict:
    """Validate complete supplied quote-anchored review identities; do not grade semantics."""
    try:
        plan_body = validate_plan(plan)
        result_body = validate_result(plan, result, allow_synthetic=allow_synthetic)
        strict_json(review)
        if type(review) is not dict or set(review) != {"sha256", "review"}:
            _fail()
        body = review["review"]
        if (type(body) is not dict or set(body) != {
                "version", "plan_sha256", "result_sha256", "synthetic", "status",
                "reviewer", "attestation", "selected_answers", "content_audit",
                "ready", "quality_evaluated", "can_advance", "m4",
        } or review["sha256"] != content_hash(body)):
            _fail()
        if (body.get("version") != REVIEW_VERSION or body.get("plan_sha256") != plan["sha256"]
                or body.get("result_sha256") != result["sha256"] or body.get("synthetic") is not True
                or body.get("status") != "reviewed" or type(body.get("reviewer")) is not str
                or not body["reviewer"].strip() or type(body.get("attestation")) is not dict
                or set(body["attestation"]) != {"independent", "statement"}
                or body["attestation"]["independent"] is not True
                or type(body["attestation"]["statement"]) is not str
                or not body["attestation"]["statement"].strip()
                or body.get("ready") is not False or body.get("quality_evaluated") is not False
                or body.get("can_advance") is not False or body.get("m4") != "hold"):
            _fail()
        answers = body.get("selected_answers")
        if type(answers) is not list or len(answers) != len(result_body["answers"]):
            _fail()
        calls = {call["id"]: call for call in result_body["calls"]}
        per_case = {case_id: {} for case_id in plan_body["case_ids"]}
        for row, expected_row in zip(answers, result_body["answers"]):
            if (type(row) is not dict or set(row) != {"case_id", "arm", "selected_call", "answer_sha256", "qualification", "required_propositions"}
                    or (row["case_id"], row["arm"], row["selected_call"], row["answer_sha256"])
                    != (expected_row["case_id"], expected_row["arm"], expected_row["selected_call"], expected_row["answer_sha256"])):
                _fail()
            answer = calls[row["selected_call"]]["response"]["response"]["text"]
            rubric = _rubric_rows(plan_body, row["case_id"])
            if type(row["required_propositions"]) is not list or len(row["required_propositions"]) != len(rubric) - 1:
                _fail()
            _validate_item(row["qualification"], rubric[0], answer, plan_body, row["case_id"], coverage=False)
            q_pass = row["qualification"]["verdict"] == "pass"
            c_pass = True
            for item, expected in zip(row["required_propositions"], rubric[1:]):
                _validate_item(item, expected, answer, plan_body, row["case_id"], coverage=True)
                c_pass = c_pass and item["verdict"] == "pass"
            if c_pass and expected_row["citations"].get("limit_exceeded") is True:
                _fail()
            per_case[row["case_id"]][row["arm"]] = {"Q": q_pass, "C": c_pass, "J": q_pass and c_pass}

        audit = body.get("content_audit")
        if type(audit) is not list or len(audit) != len(result_body["calls"]):
            _fail()
        assertion_failures = {"single": 0, "council": 0}
        for audit_row, call in zip(audit, result_body["calls"]):
            if (type(audit_row) is not dict or set(audit_row) != {"call_id", "capture_sha256", "surfaces"}
                    or audit_row["call_id"] != call["id"] or audit_row["capture_sha256"] != call["response"]["sha256"]):
                _fail()
            surfaces = review_surfaces(call)
            entries = audit_row["surfaces"]
            if type(entries) is not list or len(entries) != len(surfaces):
                _fail()
            sources, _ = _sources(plan_body, call["id"].split("/")[0])
            for entry, (surface_id, text) in zip(entries, surfaces.items()):
                if (type(entry) is not dict or set(entry) != {"surface_id", "surface_sha256", "classification", "rationale", "assertions"}
                        or entry["surface_id"] != surface_id or entry["surface_sha256"] != content_hash(text)):
                    _fail()
                classification = entry["classification"]
                assertions = entry["assertions"]
                if (type(entry["rationale"]) is not str or not entry["rationale"].strip()
                        or type(assertions) is not list):
                    _fail()
                if text == "":
                    if classification != "empty" or assertions:
                        _fail()
                elif classification == "factual":
                    if not assertions:
                        _fail()
                    for assertion in assertions:
                        _assertion(assertion, text, sources)
                        if assertion["verdict"] == "fail":
                            arm = "single" if "/single/" in call["id"] else "council"
                            assertion_failures[arm] += 1
                elif classification == "non_factual":
                    if assertions:
                        _fail()
                else:
                    _fail()
        return {"review": copy.deepcopy(body), "per_case": per_case,
                "assertion_failures": assertion_failures}
    except Exception:
        _fail()


def benefit_report(plan: dict, result: dict, review: dict, *, allow_synthetic: bool = False) -> dict:
    """Describe supplied synthetic Q/C/J judgments and separate operational timing."""
    checked = validate_review(plan, result, review, allow_synthetic=allow_synthetic)
    result_body = validate_result(plan, result, allow_synthetic=True)
    per_case = checked["per_case"]
    counts = {arm: {dimension: sum(row[arm][dimension] for row in per_case.values())
                    for dimension in ("Q", "C", "J")} for arm in ("single", "council")}
    wins = ties = losses = 0
    for row in per_case.values():
        delta = int(row["council"]["J"]) - int(row["single"]["J"])
        wins += delta > 0
        losses += delta < 0
        ties += delta == 0
    council_assertions = checked["assertion_failures"]["council"]
    positive = counts["council"]["J"] == 6 and wins >= 2 and council_assertions == 0
    council_by_case = {case_id: sum(
        call["elapsed_ns"] for call in result_body["calls"]
        if call["id"].startswith(f"{case_id}/council/")
    ) for case_id in result_body["case_ids"]}
    council_stage_ns = sum(council_by_case.values())
    exceeded_packets = [case_id for case_id, duration in council_by_case.items()
                        if duration > 600_000_000_000]
    report = {
        "version": "agora-energy-ma-benefit-report-1", "plan_sha256": plan["sha256"],
        "result_sha256": result["sha256"], "review_sha256": review["sha256"],
        "synthetic": True, "paired_cases": len(per_case), "per_case": per_case,
        "per_arm": counts, "wins": wins, "ties": ties, "losses": losses,
        "instrument": {"outcome": "structurally_valid", "synthetic": True},
        "content": {"council_unsupported_assertions": council_assertions,
                    "single_factual_failures": checked["assertion_failures"]["single"],
                    "outcome": "council_factual_failure" if council_assertions else "no_council_factual_failure"},
        "quality": {"outcome": "positive_descriptive" if positive else "non_positive",
                    "six_council_joint_passes": counts["council"]["J"] == 6,
                    "at_least_two_joint_wins": wins >= 2},
        "operational": {"per_packet": council_by_case,
                        "council_stage_elapsed_ns_lower_bound": council_stage_ns,
                        "over_ten_minute_packets": exceeded_packets,
                        "timing_status": "supplied_lower_bound_not_measured",
                        "ten_minute_target": "exceeded" if exceeded_packets else "not_measured",
                        "recommendation": "blocked" if exceeded_packets else "not_established"},
        "ready": False, "live_enabled": False, "quality_evaluated": False,
        "can_advance": False, "m4": "hold",
    }
    return json.loads(strict_json(report))
