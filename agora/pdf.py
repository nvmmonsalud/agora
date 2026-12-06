"""Bounded PDF import through a disposable, resource-limited worker."""

import hashlib
import json
import logging
from pathlib import Path
import subprocess
import sys

from agora.sources import MAX_SOURCE_BYTES

MAX_PDF_BYTES = MAX_SOURCE_BYTES
MAX_PDF_PAGES = 100
_PDF_TIMEOUT_SECONDS = 5
_REFUSAL_REASONS = frozenset({
    "invalid_pdf", "pdf_too_large", "too_many_pages", "no_visible_text",
    "encrypted", "extracted_text_too_large",
    # Threat model criteria 1, 3 and 4. Each names a mechanism, not a symptom.
    "image_content", "structure_invalid",
    "page_count_mismatch", "page_extraction_failed", "blank_page",
})

# No parser diagnostic may propagate into application logging.
_PYPDF_LOGGER = logging.getLogger("pypdf")
_PYPDF_LOGGER.handlers.clear()
_PYPDF_LOGGER.propagate = False
_PYPDF_LOGGER.setLevel(logging.CRITICAL + 1)


class PdfImportError(ValueError):
    """A document cannot be imported as a bounded text source."""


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
        return result
    except PdfImportError:
        raise
    except Exception:
        raise PdfImportError("invalid_pdf") from None
