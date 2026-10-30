"""Offline pre-filter decisions and calibration against supplied human labels.

A mechanical decision identifies a checkable date, not truth or source support.
Calibration records provenance but cannot authenticate the supplied human labels.
"""

import hashlib
import json
import re
import unicodedata
import re
from collections.abc import Mapping
from datetime import date


MIN_LABELLED = 100
MIN_DECISIONS = 10
LABELS = ("mechanical", "judgment")
DECISIONS = ("mechanical", "needs_human")

_RECORD_KEYS = ("item_id", "criterion", "text", "label", "labelled_by")
_ISO_DATE_RE = re.compile(r"(?<![0-9])[0-9]{4}-[0-9]{2}-[0-9]{2}(?![0-9])")


class PrefilterError(ValueError):
    """The supplied input cannot produce a valid decision or calibration."""


def classify(text, *, criterion):
    """Return the first valid ISO date as evidence, or route to a human.

    The v1 predicate is the same for every criterion. It checks date presence,
    without deciding whether that date satisfies the criterion.
    """
    if not isinstance(text, str) or not isinstance(criterion, str):
        raise PrefilterError("malformed_input: text and criterion must be strings")
    for match in _ISO_DATE_RE.finditer(text):
        value = match.group()
        try:
            date.fromisoformat(value)
        except ValueError:
            continue
        return {
            "decision": "mechanical",
            "reason": "Text contains a checkable ISO-8601 date.",
            "evidence": {"predicate": "iso_date", "value": value},
        }
    return {
        "decision": "needs_human",
        "reason": "No checkable ISO-8601 date found; human judgment is required.",
    }


_HUMAN_ATTESTATION = re.compile(r"human:([A-Za-z0-9][A-Za-z0-9._@+-]{0,63})")
# Provenance here is an attestation, not authentication: this module cannot prove a human held the
# pen. What it can refuse is a shape that is not a named person, and an identity that names a
# model, which is self-grading wearing a person's name.
_MODEL_MARKERS = ("model", "gpt", "claude", "llm", "gemini", "codex", "sol")


def _is_human_attestation(value):
    if not isinstance(value, str):
        return False
    match = _HUMAN_ATTESTATION.fullmatch(value)
    if not match:
        return False
    who = match.group(1).lower()
    return not any(marker in who for marker in _MODEL_MARKERS)


def _normalise_identifier(value):
    return unicodedata.normalize("NFC", " ".join(value.split()))


def _rate(numerator, denominator, *, metric):
    if denominator == 0:
        raise PrefilterError(f"zero_denominator: {metric}")
    return {
        "value": numerator / denominator,
        "numerator": numerator,
        "denominator": denominator,
    }


def calibrate(records):
    """Compute a report from at least 100 distinct, human-labelled records.

    Canonical records contain only the five required string fields, retain
    their exact text, and are sorted by item_id. The digest covers ASCII JSON
    with sorted keys and compact separators, encoded as UTF-8. Input order,
    mapping key order and unrelated metadata do not affect the report.
    """
    try:
        iterator = iter(records)
    except TypeError:
        raise PrefilterError("malformed_records: expected an iterable") from None

    normalized = []
    seen = set()
    for record in iterator:
        if not isinstance(record, Mapping) or any(
            key not in record for key in _RECORD_KEYS
        ):
            raise PrefilterError("malformed_record: missing required fields")
        item_id = record["item_id"]
        labelled_by = record["labelled_by"]
        if not _is_human_attestation(labelled_by):
            raise PrefilterError(f"label_not_human: {item_id}")
        if any(not isinstance(record[key], str) for key in _RECORD_KEYS):
            raise PrefilterError("malformed_record: required fields must be strings")
        if not item_id:
            raise PrefilterError("malformed_record: item_id must be non-empty")
        if _normalise_identifier(item_id) != item_id:
            raise PrefilterError(f"unnormalised_item_id: {item_id}")
        if item_id in seen:
            raise PrefilterError(f"duplicate_item: {item_id}")
        if record["label"] not in LABELS:
            raise PrefilterError(f"invalid_label: {item_id}")
        seen.add(item_id)
        normalized.append({key: record[key] for key in _RECORD_KEYS})

    labelled_items = len(normalized)
    if labelled_items < MIN_LABELLED:
        raise PrefilterError(f"min_labelled: need at least {MIN_LABELLED} usable records")
    normalized.sort(key=lambda record: record["item_id"])
    confusion = {label: {decision: 0 for decision in DECISIONS} for label in LABELS}
    for record in normalized:
        decision = classify(record["text"], criterion=record["criterion"])["decision"]
        confusion[record["label"]][decision] += 1

    true_positives = confusion["mechanical"]["mechanical"]
    for metric, denominator in (
        ("precision", sum(row["mechanical"] for row in confusion.values())),
        ("recall", sum(confusion["mechanical"].values())),
    ):
        if denominator < MIN_DECISIONS:
            raise PrefilterError(
                f"insufficient_decisions: {metric} has {denominator} items, "
                f"{MIN_DECISIONS} required"
            )
    mechanical_decisions = sum(row["mechanical"] for row in confusion.values())
    mechanical_labels = sum(confusion["mechanical"].values())
    abstentions = sum(row["needs_human"] for row in confusion.values())
    canonical = json.dumps(normalized, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return {
        "labelled_items": labelled_items,
        "labelled_by": sorted({record["labelled_by"] for record in normalized}),
        "dataset_sha256": hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
        "confusion": confusion,
        "precision": {
            "mechanical": _rate(true_positives, mechanical_decisions, metric="precision"),
        },
        "recall": {
            "mechanical": _rate(true_positives, mechanical_labels, metric="recall"),
        },
        "abstentions": abstentions,
        "abstention_rate": _rate(abstentions, labelled_items, metric="abstention_rate"),
    }
