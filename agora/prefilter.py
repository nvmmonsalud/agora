"""Offline pre-filter decisions and calibration against supplied human labels.

A mechanical decision identifies a checkable date, not truth or source support.
Calibration records provenance but cannot authenticate the supplied human labels.
"""

import hashlib
import json
import re
import re
from collections.abc import Mapping
from datetime import date


MIN_LABELLED = 100
MIN_DECISIONS = 10
# A filter that routes most items to humans cannot publish a precision as a property of itself.
MAX_ABSTENTION_RATE = 0.75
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


_IDENTIFIER = re.compile(r"[a-z0-9][a-z0-9._:-]{0,63}")
_HUMAN_ATTESTATION = re.compile(r"human:([A-Za-z0-9][A-Za-z0-9._@+-]{0,63})")
# Provenance is an ATTESTATION, not authentication and not detection. This module cannot prove a
# human held the pen, and a denylist of model names cannot either: "deepseek", "llama", "qwen",
# "o1" and "g.p.t" all pass a prefix-plus-markers check, and the list of names is unbounded. So the
# rule is a shape - `human:<name>` - and the contract says plainly what that is worth.
def _is_human_attestation(value):
    return isinstance(value, str) and bool(_HUMAN_ATTESTATION.fullmatch(value))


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
    seen_content = {}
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
        # A closed alphabet. Normalising was not enough: NUL, zero-width spaces, full-width digits
        # and case variants each produced a "distinct" identifier, and one repeated item with a
        # hundred invisible suffixes cleared the 100-item gate on its own.
        if not _IDENTIFIER.fullmatch(item_id):
            raise PrefilterError(f"invalid_item_id: {item_id!r}")
        if item_id in seen:
            raise PrefilterError(f"duplicate_item: {item_id}")
        if record["label"] not in LABELS:
            raise PrefilterError(f"invalid_label: {item_id}")
        # A unique id was not enough: one identical item copied under a hundred valid ids
        # published precision 1.0 and recall 1.0. Evidence is the content, so a renamed copy is
        # the same item and refuses, naming the id it collides with.
        # Casefold as well as whitespace: "Deadline: 2026-10-16" and "deadline: 2026-10-16" were
        # two items, so a hundred case variants of one passage published 1.0 and 1.0. The criterion
        # is normalised too, for the same reason.
        content_key = (
            " ".join(record["criterion"].split()).casefold(),
            " ".join(record["text"].split()).casefold(),
        )
        if content_key in seen_content:
            raise PrefilterError(
                f"duplicate_content: {item_id} duplicates {seen_content[content_key]}"
            )
        seen_content[content_key] = item_id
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
    abstained = sum(row["needs_human"] for row in confusion.values())
    if abstained / len(normalized) > MAX_ABSTENTION_RATE:
        raise PrefilterError(
            f"insufficient_coverage: {abstained} of {len(normalized)} items abstained, "
            f"more than {MAX_ABSTENTION_RATE:.0%} routed to a human"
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
