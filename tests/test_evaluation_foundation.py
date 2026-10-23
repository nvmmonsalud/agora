"""Corpus validation proves fixture integrity, not model answer quality."""

import copy
import json

import pytest

from scripts.check_evaluation import CORPUS, validate_corpus


def test_corpus_is_bounded_reproducible_and_requires_no_models():
    corpus = json.loads(CORPUS.read_text())
    report = validate_corpus(corpus)
    assert report["cases"] == 8
    assert report["model_runs"] == 0 and report["quality_evaluated"] is False
    assert report == validate_corpus(corpus)


@pytest.mark.parametrize("change", ["duplicate", "span", "source", "categories"])
def test_corrupt_evaluation_contract_cannot_pass(change):
    corpus = copy.deepcopy(json.loads(CORPUS.read_text()))
    if change == "duplicate":
        corpus["cases"][1]["id"] = corpus["cases"][0]["id"]
    elif change == "span":
        corpus["cases"][0]["expected"]["reference_spans"][0]["quote"] = "invented"
    elif change == "source":
        corpus["cases"][0]["sources"][0]["text"] = "x" * 20000
    else:
        corpus["cases"] = corpus["cases"][:1]
    with pytest.raises(ValueError):
        validate_corpus(corpus)
