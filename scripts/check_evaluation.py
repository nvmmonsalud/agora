"""Offline corpus contract check; never executes providers or scores model quality."""

import json
from pathlib import Path

from agora.sources import prepare_sources, source_metadata

CORPUS = Path(__file__).resolve().parents[1] / "evaluation" / "source_cases.json"


def validate_corpus(data):
    if data.get("schema_version") != 1 or data.get("comparison_modes") != [
        "single-model",
        "ordinary-council",
        "grounded-council",
    ]:
        raise ValueError("unsupported evaluation contract")
    cases = data.get("cases")
    if not isinstance(cases, list) or not cases:
        raise ValueError("evaluation cases required")
    ids, manifest = set(), []
    for case in cases:
        if case["id"] in ids or not case["id"]:
            raise ValueError("case IDs must be unique and nonempty")
        ids.add(case["id"])
        if (
            not isinstance(case["question"], str)
            or not 1 <= len(case["question"]) <= 10000
        ):
            raise ValueError("invalid evaluation question")
        sources = prepare_sources(case["sources"])
        expected = case["expected"]
        if expected["answerability"] not in {
            "supported",
            "conflicting",
            "insufficient",
        }:
            raise ValueError("invalid expected answerability")
        for key in ("required_points", "forbidden_output"):
            if not isinstance(expected[key], list) or any(
                not isinstance(p, str) or not p for p in expected[key]
            ):
                raise ValueError("expected output checks must be text lists")
        for span in expected["reference_spans"]:
            index, start, end = (
                span["source_index"],
                span["start_line"],
                span["end_line"],
            )
            if any(
                type(value) is not int for value in (index, start, end)
            ) or not 0 <= index < len(sources):
                raise ValueError("invalid reference source")
            lines = sources[index]["text"].split("\n")
            if (
                not 1 <= start <= end <= len(lines)
                or "\n".join(lines[start - 1 : end]) != span["quote"]
            ):
                raise ValueError("reference span does not match normalized source")
        manifest.append(
            {
                "id": case["id"],
                "category": case["category"],
                "sources": source_metadata(sources),
            }
        )
    required = {
        "supported",
        "unanswerable",
        "contradictory",
        "prompt-injection",
        "unicode",
        "multi-source",
    }
    if not required <= {case["category"] for case in cases}:
        raise ValueError("required evaluation categories missing")
    return {
        "status": "passed",
        "cases": len(cases),
        "model_runs": 0,
        "quality_evaluated": False,
        "manifest": manifest,
    }


def main():
    report = validate_corpus(json.loads(CORPUS.read_text(encoding="utf-8")))
    print(
        json.dumps({key: value for key, value in report.items() if key != "manifest"})
    )


if __name__ == "__main__":
    main()
