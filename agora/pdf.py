"""Bounded PDF import through disposable, resource-limited workers.

What an import is: the document's text layer, as pypdf and PDFium both read it, shown to the
operator before it is used. It is refused when the two disagree about a page, when a stream is
damaged, or when the document carries something a viewer draws that neither reads. It is not a
statement of what the page displays. The claim and its limits are set out in the last section
of `docs/milestones/2026-10-29-pdf-import-threat-model.md`.
"""

import base64
import binascii
import collections
import hashlib
import json
import logging
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import unicodedata

from pydantic import BaseModel, ConfigDict, Field, field_validator

from agora.sources import MAX_SOURCE_BYTES

MAX_PDF_BYTES = MAX_SOURCE_BYTES
MAX_PDF_PAGES = 100
MAX_PDF_BASE64_CHARS = 4 * ((MAX_PDF_BYTES + 2) // 3)
_PDF_TIMEOUT_SECONDS = 5
_REFUSAL_REASONS = frozenset({
    "invalid_pdf", "pdf_too_large", "too_many_pages", "no_visible_text",
    "encrypted", "extracted_text_too_large",
    # Threat model criteria 1, 3 and 4. Each names a mechanism, not a symptom.
    "image_content", "structure_invalid",
    "page_count_mismatch", "page_extraction_failed", "blank_page",
    # A stream that stops before its own end: compressed data that does not reach its verified
    # final block, or page content that ends inside a text object.
    "stream_incomplete",
    # A compression with no way to tell a finished stream from a cut one.
    "unsupported_compression",
    # Something a viewer draws that the importer does not read: an annotation or form field, a
    # soft mask, a tiling pattern, a Type 3 glyph, a font set through a graphics state, or text
    # whose character codes map to no character.
    "unread_content",
})

# No parser diagnostic may propagate into application logging.
_PYPDF_LOGGER = logging.getLogger("pypdf")
_PYPDF_LOGGER.handlers.clear()
_PYPDF_LOGGER.propagate = False
_PYPDF_LOGGER.setLevel(logging.CRITICAL + 1)


class PdfImportError(ValueError):
    """A document cannot be imported as a bounded text source."""


def is_unreviewable(character):
    """True for a character a reader cannot see in the preview but a model would still receive.

    Format characters (Cf) cover the Unicode tag block, bidi overrides, zero-width marks and the
    soft hyphen. Noncharacters are named by code point because the unassigned category (Cn) also
    holds ideographs newer than this interpreter's Unicode tables, and dropping those would be a
    silent partial read. Private-use glyphs render as visible boxes and are left alone.
    """
    code = ord(character)
    return (
        unicodedata.category(character) == "Cf"
        or 0xFDD0 <= code <= 0xFDEF
        or code & 0xFFFE == 0xFFFE
    )


class PdfPreviewRequest(BaseModel):
    """Strict, bounded JSON input for an in-memory PDF preview."""

    model_config = ConfigDict(strict=True, extra="forbid")
    filename: str = Field(min_length=1, max_length=120)
    data_base64: str = Field(min_length=1, max_length=MAX_PDF_BASE64_CHARS)

    @field_validator("filename")
    @classmethod
    def pdf_basename(cls, value):
        if (
            not value.strip()
            or "/" in value
            or "\\" in value
            or ":" in value
            or PurePosixPath(value).suffix.lower() != ".pdf"
            or any(ord(char) < 32 or 127 <= ord(char) <= 159 for char in value)
        ):
            raise ValueError("PDF upload must have a .pdf basename")
        return value.strip()

    @field_validator("data_base64")
    @classmethod
    def encoded_pdf(cls, value):
        if len(value) % 4 or not re.fullmatch(r"[A-Za-z0-9+/]+={0,2}", value):
            raise ValueError("PDF data must be base64")
        padding = len(value) - len(value.rstrip("="))
        if padding > 2 or 3 * (len(value) // 4) - padding > MAX_PDF_BYTES:
            raise ValueError("PDF exceeds the 16 KiB source limit")
        return value

    def decode(self) -> bytes:
        try:
            data = base64.b64decode(self.data_base64, validate=True)
        except (binascii.Error, ValueError):
            raise ValueError("PDF data must be base64") from None
        if len(data) > MAX_PDF_BYTES:
            raise ValueError("PDF exceeds the 16 KiB source limit")
        return data


def _visible_characters(text):
    """What two readers of one page must agree on: its visible characters, however arranged.

    Extractors differ honestly in spacing, line breaks, reading order and ligatures, so those are
    taken out: compatibility forms are folded, white space and unseen characters dropped. A
    backslash is dropped too, because the first reading escapes a body line that looks like a
    page marker. The price is that text both readers hold in a different order compares equal.
    """
    text = unicodedata.normalize("NFKC", text.replace("\u00ad", "-"))
    return collections.Counter(
        character for character in text
        if character != "\\" and not character.isspace()
        and unicodedata.category(character) not in ("Cf", "Cc", "Cn", "Co")
    )


def _second_reading(data):
    """The text of each page as PDFium reads it, from a worker as disposable as the first."""
    try:
        completed = subprocess.run(
            [sys.executable, "-B", "-s", "-m", "agora.pdf_second_worker"],
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=_PDF_TIMEOUT_SECONDS,
            check=False,
            cwd=Path(__file__).resolve().parents[1],
            env={},
        )
        result = json.loads(completed.stdout) if completed.returncode == 0 else None
    except Exception:
        result = None
    if (
        not isinstance(result, dict)
        or set(result) != {"pages", "sha256"}
        or result["sha256"] != hashlib.sha256(data).hexdigest()
        or not isinstance(result["pages"], list)
        or not all(isinstance(page, str) for page in result["pages"])
    ):
        # Fail closed: a document only one reader could read has not been read twice.
        raise PdfImportError("second_reader_failed")
    return result["pages"]


def _cross_check(lines, markers, second_pages):
    """Refuse a document the two readers do not read alike, page by page."""
    if len(second_pages) != len(markers):
        raise PdfImportError("readers_disagree")
    ends = [*markers[1:], len(lines)]
    for start, end, second in zip(markers, ends, second_pages):
        first = "\n".join(lines[start + 1:end])
        if _visible_characters(first) != _visible_characters(second):
            raise PdfImportError("readers_disagree")


def extract_pdf_text(data: bytes) -> dict:
    """Return normalized text and zero-based page-marker line indices.

    Only the child imports the parser. Crashes, resource exhaustion, deadlines
    and malformed worker replies all refuse without exposing parser details.
    """
    if not isinstance(data, bytes):
        raise PdfImportError("invalid_pdf_bytes")
    if len(data) > MAX_PDF_BYTES:
        raise PdfImportError("pdf_too_large")
    if not data.startswith(b"%PDF-"):
        raise PdfImportError("invalid_pdf_header")

    try:
        # Resolve the module from this installation, independently of the caller's cwd.
        completed = subprocess.run(
            [sys.executable, "-B", "-s", "-m", "agora.pdf_worker"],
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=_PDF_TIMEOUT_SECONDS,
            check=False,
            cwd=Path(__file__).resolve().parents[1],
            env={},
        )
        if completed.returncode != 0:
            raise PdfImportError("invalid_pdf")
        result = json.loads(completed.stdout)
        if not isinstance(result, dict):
            raise PdfImportError("invalid_pdf")
        if set(result) == {"error"}:
            reason = result["error"]
            raise PdfImportError(reason if reason in _REFUSAL_REASONS else "invalid_pdf")
        if set(result) != {"text", "page_count", "sha256", "page_lines", "text_sha256"}:
            raise PdfImportError("invalid_pdf")
        text = result["text"]
        count = result["page_count"]
        markers = result["page_lines"]
        if (
            not isinstance(text, str)
            or not text.endswith("\n")
            or len(text.encode("utf-8")) > MAX_SOURCE_BYTES
            or any(ord(c) < 32 and c not in "\n\t" or 127 <= ord(c) <= 159 for c in text)
            # The reader approves this text by sight, so nothing in it may be invisible.
            or any(is_unreviewable(c) or c in "\u2028\u2029" for c in text)
            or type(count) is not int
            or not 1 <= count <= MAX_PDF_PAGES
            or not isinstance(markers, list)
            or len(markers) != count
            or result["sha256"] != hashlib.sha256(data).hexdigest()
            # The input digest proves the worker saw the bytes. This one proves the reply is
            # internally consistent: the parent recomputes the digest over the same text it will
            # publish. It does NOT prove the text came from the document - a compromised worker
            # is outside this threat model - so it is stated as consistency, not provenance.
            or result["text_sha256"] != hashlib.sha256(text.encode("utf-8")).hexdigest()
        ):
            raise PdfImportError("invalid_pdf")
        lines = text.split("\n")
        previous = -1
        for number, index in enumerate(markers, start=1):
            if (
                type(index) is not int
                or not previous < index < len(lines)
                or lines[index] != f"[page {number}]"
                or number == 1 and index != 0
            ):
                raise PdfImportError("invalid_pdf")
            previous = index
        # The markers are the only page attribution a model sees, so there may be no others.
        if sum(re.fullmatch(r"\[page [0-9]+\]", line) is not None for line in lines) != count:
            raise PdfImportError("invalid_pdf")
        # Only now, on bytes the validator and the first worker have both accepted.
        _cross_check(lines, markers, _second_reading(data))
        return result
    except PdfImportError:
        raise
    except Exception:
        raise PdfImportError("invalid_pdf") from None
