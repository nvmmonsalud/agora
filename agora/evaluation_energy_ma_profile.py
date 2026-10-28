"""Frozen, pure registration validation for the offline Energy M&A study."""

import copy
import hashlib
import json
import math
from datetime import date, datetime

PROFILE_VERSION = "agora-energy-ma-registration-1"
PROTOCOL_ID = "agora-energy-ma-study-1"
CORPUS_ID = "agora-energy-ma-cases-1"
CORPUS_SHA256 = "170c984561e96b0443c28b41a8804f0905e611774da18af91ca01e49523aeec4"
CORPUS_CONTENT_SHA256 = "cba2cd1079208ba16a87b999c134ffb0f31cb2c6088ad0885bac16be24396abc"
REGISTRATION_CONTENT_SHA256 = "e663f13132ce3ac992bf506b10cce85200d1cf032dbb59b080209955183a1d32"
SOURCE_POLICY_SHA256 = "f878c149c29fbeeecff47dbd3fc2147a8f433c5a0424d52b1fcd64df0e142cc9"
CITATION_POLICY_SHA256 = "22c4ae593defbc8d2f4a28e96784881919602d7fcf0eb93493a8831c475b46dd"

EXPECTED_CASES = (
    ("ema-screen-01", "screen"),
    ("ema-screen-02", "screen"),
    ("ema-screen-03", "screen"),
    ("ema-screen-04", "screen"),
    ("ema-screen-05", "screen"),
    ("ema-screen-06", "screen"),
    ("ema-confirmation-07", "confirmation"),
    ("ema-confirmation-08", "confirmation"),
    ("ema-confirmation-09", "confirmation"),
    ("ema-confirmation-10", "confirmation"),
    ("ema-confirmation-11", "confirmation"),
    ("ema-confirmation-12", "confirmation"),
)

_EXPECTED_REQUEST_SETTINGS = {
    "temperature": 0,
    "stream": False,
    "reasoning_policy": "provider-default",
    "finish_policy": "require-stop",
    "output_format": "ordinary-text",
    "peer_projection": ["member_id", "text"],
    "peer_json": {"ensure_ascii": False, "sort_keys": True, "separators": [", ", ": "]},
    "answer_selection": {
        "single": {"round": 1, "member_id": "arbiter"},
        "council": {"round": 2, "member_id": "arbiter"},
    },
    "mechanisms": {"routing": False, "voting": False, "judge": False, "skeptic": False, "adaptive_rounds": False},
    "max_request_bytes": 65536,
    "max_response_text_bytes": 32768,
    "max_payload_bytes": 2097152,
}


def _is_json_value(value, depth=0):
    if depth > 64:
        return False
    kind = type(value)
    if kind is dict:
        return all(type(key) is str and _is_json_value(item, depth + 1) for key, item in value.items())
    if kind is list:
        return all(_is_json_value(item, depth + 1) for item in value)
    if kind is float:
        return math.isfinite(value)
    return kind in (str, int, bool, type(None))


def _canonical_bytes(value):
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False,
    ).encode("utf-8")


def _sha256(value):
    return hashlib.sha256(_canonical_bytes(value)).hexdigest()


def _normalized_source(text):
    return text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")


def _valid_span(span, sources):
    if type(span) is not dict or set(span) != {"source_id", "quote"}:
        return False
    source_id = span.get("source_id")
    quote = span.get("quote")
    if type(source_id) is not str or type(quote) is not str or not quote.strip():
        return False
    if len(quote.encode("utf-8")) > 4096:
        return False
    source = sources.get(source_id)
    if source is None:
        return False
    normalized = _normalized_source(source)
    expected = _normalized_source(quote)
    return normalized.count(expected) == 1


def _valid_corpus(corpus):
    if type(corpus) is not dict or not _is_json_value(corpus) or set(corpus) != {"version", "corpus_id", "status", "cases"}:
        return False
    if corpus.get("version") != "agora-energy-ma-corpus-v1" or corpus.get("corpus_id") != CORPUS_ID:
        return False
    if corpus.get("status") != "fictional-offline-design-data" or type(corpus.get("cases")) is not list:
        return False
    if len(corpus["cases"]) != len(EXPECTED_CASES):
        return False
    observed = []
    stages = {"screen": 0, "confirmation": 0}
    for case in corpus["cases"]:
        if type(case) is not dict or set(case) != {
            "case_id", "stage", "cutoff", "question", "sources", "item_inventory", "evaluation",
        }:
            return False
        case_id = case.get("case_id")
        stage = case.get("stage")
        observed.append((case_id, stage))
        if type(case_id) is not str or stage not in stages:
            return False
        stages[stage] += 1
        if type(case.get("question")) is not str or not case["question"].strip():
            return False
        try:
            cutoff = datetime.fromisoformat(case["cutoff"].replace("Z", "+00:00"))
        except (TypeError, ValueError, AttributeError):
            return False
        if cutoff.tzinfo is None or type(case.get("sources")) is not list or not 2 <= len(case["sources"]) <= 4:
            return False
        sources = {}
        for source in case["sources"]:
            if type(source) is not dict or set(source) != {"source_id", "role", "publication_date", "text"}:
                return False
            source_id = source.get("source_id")
            if type(source_id) is not str or not source_id or source_id in sources:
                return False
            if type(source.get("role")) is not str or not source["role"].strip():
                return False
            if type(source.get("text")) is not str or not source["text"].strip():
                return False
            try:
                published = date.fromisoformat(source["publication_date"])
            except (TypeError, ValueError):
                return False
            if published.isoformat() > cutoff.date().isoformat():
                return False
            if len(source["text"].encode("utf-8")) > 16 * 1024:
                return False
            sources[source_id] = source["text"]
        if sum(len(text.encode("utf-8")) for text in sources.values()) > 32 * 1024:
            return False
        inventory = case.get("item_inventory")
        if (type(inventory) is not list or not inventory
                or len(set(inventory)) != len(inventory)
                or any(type(item) is not str or not item.strip() for item in inventory)):
            return False
        evaluation = case.get("evaluation")
        if type(evaluation) is not dict or set(evaluation) != {"required_propositions", "qualification"}:
            return False
        propositions = evaluation.get("required_propositions")
        if type(propositions) is not list or not 3 <= len(propositions) <= 5:
            return False
        statements = set()
        for proposition in propositions:
            if type(proposition) is not dict or set(proposition) != {"proposition_id", "statement", "citation_spans"}:
                return False
            if type(proposition.get("proposition_id")) is not str or not proposition["proposition_id"]:
                return False
            statement = proposition.get("statement")
            spans = proposition.get("citation_spans")
            if type(statement) is not str or not statement.strip() or statement in statements:
                return False
            if type(spans) is not list or not spans or any(not _valid_span(span, sources) for span in spans):
                return False
            statements.add(statement)
        qualification = evaluation.get("qualification")
        if type(qualification) is not dict or set(qualification) != {"statement", "citation_spans"}:
            return False
        matching_proposition = next((item for item in propositions if item["statement"] == qualification.get("statement")), None)
        if matching_proposition is None:
            return False
        spans = qualification.get("citation_spans")
        if spans != matching_proposition["citation_spans"]:
            return False
        if type(spans) is not list or not spans or any(not _valid_span(span, sources) for span in spans):
            return False
    return (observed == list(EXPECTED_CASES)
            and stages == {"screen": 6, "confirmation": 6}
            and _sha256(corpus) == CORPUS_CONTENT_SHA256)


def validate_registration(registration: dict, corpus: dict) -> dict:
    """Return a detached exact registration or raise a bounded ValueError."""
    try:
        if type(registration) is not dict or not _is_json_value(registration):
            raise ValueError
        if not _valid_corpus(corpus):
            raise ValueError
        if registration.get("version") != PROFILE_VERSION or registration.get("protocol_id") != PROTOCOL_ID:
            raise ValueError
        if registration.get("corpus_id") != CORPUS_ID:
            raise ValueError
        if registration.get("corpus_sha256") != CORPUS_SHA256:
            raise ValueError
        if registration.get("corpus_content_sha256") != CORPUS_CONTENT_SHA256:
            raise ValueError
        if registration.get("registration_content_sha256") != REGISTRATION_CONTENT_SHA256:
            raise ValueError
        content = {key: value for key, value in registration.items() if key != "registration_content_sha256"}
        if _sha256(content) != REGISTRATION_CONTENT_SHA256:
            raise ValueError
        if _sha256(registration["policies"]["source"]) != SOURCE_POLICY_SHA256:
            raise ValueError
        if _sha256(registration["policies"]["citation"]) != CITATION_POLICY_SHA256:
            raise ValueError
        if registration["cases"] != [{"case_id": case_id, "stage": stage} for case_id, stage in EXPECTED_CASES]:
            raise ValueError
        if registration["stages"] != {"screen": 6, "confirmation": 6}:
            raise ValueError
        if registration["schedule"]["calls_per_packet"] != 7 or registration["schedule"]["calls_per_stage"] != {"screen": 42, "confirmation": 42}:
            raise ValueError
        if registration["request_settings"] != _EXPECTED_REQUEST_SETTINGS:
            raise ValueError
        if registration["resources"]["requested_output_tokens_per_stage"] != 147456:
            raise ValueError
        if registration["live_enabled"] is not False or registration["ready"] is not False or registration["model_calls"] != 0:
            raise ValueError
        if registration["quality_evaluated"] is not False or registration["m4"] != "hold":
            raise ValueError
        if registration["status"] != "frozen-offline-design-only-no-execution-adapter":
            raise ValueError
        return copy.deepcopy(registration)
    except (KeyError, TypeError, ValueError, UnicodeError, OverflowError, RecursionError):
        raise ValueError("unregistered Energy M&A offline protocol") from None
