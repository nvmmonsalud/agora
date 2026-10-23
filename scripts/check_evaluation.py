"""Offline corpus contract check; never executes providers or scores model quality."""

import json
from pathlib import Path

from agora.evaluation_corpus import validate_corpus

CORPUS = Path(__file__).resolve().parents[1] / "evaluation" / "source_cases.json"


def main():
    report = validate_corpus(json.loads(CORPUS.read_text(encoding="utf-8")))
    print(
        json.dumps({key: value for key, value in report.items() if key != "manifest"})
    )


if __name__ == "__main__":
    main()
