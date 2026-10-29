"""In-memory PDF text extraction for the existing plain-text source boundary."""

import hashlib
import io
import re

from pypdf import PdfReader

from agora.sources import MAX_SOURCE_BYTES

MAX_PDF_BYTES = MAX_SOURCE_BYTES


class PdfImportError(ValueError):
    """A document cannot be imported as a bounded text source."""


class _UnencryptedPdfReader(PdfReader):
    def _handle_encryption(self, password):
        # pypdf 6.21.4 otherwise verifies an empty password during construction.
        # Refuse at that hook, before any password verification or decryption.
        raise PdfImportError("encrypted")


def _page_text_lines(text):
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]", "", text)
    lines = []
    for line in text.split("\n"):
        line = line.rstrip()
        if line or (lines and lines[-1]):
            lines.append(line)
    if lines and not lines[-1]:
        lines.pop()
    return lines


def extract_pdf_text(data: bytes) -> dict:
    """Return normalized text and zero-based page-marker line indices.

    Both input and normalized UTF-8 output must fit the source byte cap.
    Parser failures are translated to a stable refusal without parser details.
    """
    if not isinstance(data, bytes):
        raise PdfImportError("invalid_pdf_bytes")
    if len(data) > MAX_PDF_BYTES:
        raise PdfImportError("pdf_too_large")
    if not data.startswith(b"%PDF-"):
        raise PdfImportError("invalid_pdf_header")

    try:
        reader = _UnencryptedPdfReader(io.BytesIO(data))
        lines = []
        page_lines = []
        text_bytes = 0
        has_visible_text = False
        for number, page in enumerate(reader.pages, start=1):
            body = _page_text_lines(page.extract_text() or "")
            has_visible_text = has_visible_text or any(line.strip() for line in body)
            page_lines.append(len(lines))
            page_lines_text = [f"[page {number}]", *body]
            text_bytes += sum(len(line.encode("utf-8")) + 1 for line in page_lines_text)
            if text_bytes > MAX_SOURCE_BYTES:
                raise PdfImportError("extracted_text_too_large")
            lines.extend(page_lines_text)
        if not has_visible_text:
            raise PdfImportError("no_visible_text")
        return {
            "text": "\n".join(lines) + "\n",
            "page_count": len(page_lines),
            "sha256": hashlib.sha256(data).hexdigest(),
            "page_lines": page_lines,
        }
    except PdfImportError:
        raise
    except Exception:
        raise PdfImportError("invalid_pdf") from None
