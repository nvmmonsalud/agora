"""PDF import: extraction is the easy half, refusal is the part that matters.

A scanned page, an encrypted file or a file named .pdf with nothing PDF inside will all happily
produce zero text. A source that is silently empty is worse than a rejected upload: the run
proceeds, the council answers without the evidence, and the citation report honestly says the
answer cited nothing.

Written before the implementation, against the frozen contract in
`docs/milestones/2026-10-29-pdf-import.md`.
"""

from pathlib import Path

import pytest

from agora.pdf import MAX_PDF_BYTES, PdfImportError, extract_pdf_text
from agora.sources import prepare_sources


def _minimal_pdf(pages):
    """Build a small, genuinely valid PDF with one text line per page."""
    objs = []
    page_ids, content_ids = [], []
    next_id = 4
    for _ in pages:
        page_ids.append(next_id)
        content_ids.append(next_id + 1)
        next_id += 2

    objs.append((1, "<< /Type /Catalog /Pages 2 0 R >>"))
    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objs.append((2, f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>"))
    objs.append((3, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"))
    for page_id, content_id, text in zip(page_ids, content_ids, pages):
        objs.append((
            page_id,
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>",
        ))
        stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET"
        objs.append((content_id, f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream"))

    out = bytearray(b"%PDF-1.4\n")
    offsets = {}
    for number, body in sorted(objs):
        offsets[number] = len(out)
        out += f"{number} 0 obj\n{body}\nendobj\n".encode("latin-1")
    xref_at = len(out)
    size = max(offsets) + 1
    out += f"xref\n0 {size}\n".encode("latin-1")
    out += b"0000000000 65535 f \n"
    for number in range(1, size):
        out += f"{offsets.get(number, 0):010d} 00000 n \n".encode("latin-1")
    out += (
        f"trailer\n<< /Size {size} /Root 1 0 R >>\nstartxref\n{xref_at}\n%%EOF\n"
    ).encode("latin-1")
    return bytes(out)


def test_extracts_text_and_marks_each_page():
    result = extract_pdf_text(_minimal_pdf(["Registrar note", "Second page"]))

    assert result["page_count"] == 2
    assert "Registrar note" in result["text"]
    assert "Second page" in result["text"]
    assert "[page 1]" in result["text"] and "[page 2]" in result["text"]
    assert len(result["page_lines"]) == 2
    # The marker for page 2 must sit at the recorded line, so citations can be mapped back.
    lines = result["text"].split("\n")
    assert lines[result["page_lines"][1]].strip() == "[page 2]"
    assert len(result["sha256"]) == 64


def test_extraction_is_deterministic():
    data = _minimal_pdf(["Deterministic text"])
    assert extract_pdf_text(data)["text"] == extract_pdf_text(data)["text"]


def test_a_file_that_is_not_a_pdf_is_refused():
    with pytest.raises(PdfImportError):
        extract_pdf_text(b"this is a text file pretending")
    with pytest.raises(PdfImportError):
        extract_pdf_text(b"")


def test_a_pdf_with_no_extractable_text_is_refused_not_imported_empty():
    """A scanned document has pages and no text layer. That is a refusal, not an empty source."""
    with pytest.raises(PdfImportError) as error:
        extract_pdf_text(_minimal_pdf([""]))
    assert "no_visible_text" in str(error.value)


def test_an_encrypted_pdf_is_refused_rather_than_guessed():
    import io

    from pypdf import PdfReader, PdfWriter

    blank = PdfReader(io.BytesIO(_minimal_pdf(["secret"])))
    writer = PdfWriter()
    for page in blank.pages:
        writer.add_page(page)
    writer.encrypt("hunter2")
    buffer = io.BytesIO()
    writer.write(buffer)

    with pytest.raises(PdfImportError) as error:
        extract_pdf_text(buffer.getvalue())
    assert "encrypted" in str(error.value).lower()


def test_oversized_input_is_refused_before_parsing():
    oversized = b"%PDF-1.4\n" + b"0" * (MAX_PDF_BYTES + 1)
    with pytest.raises(PdfImportError):
        extract_pdf_text(oversized)


def test_extracted_text_is_bounded_for_the_source_boundary():
    result = extract_pdf_text(_minimal_pdf(["short"]))
    assert len(result["text"].encode("utf-8")) <= MAX_PDF_BYTES


def test_it_composes_with_the_source_boundary():
    """The importer must produce something prepare_sources accepts, and not bypass its caps."""
    result = extract_pdf_text(_minimal_pdf(["Registrar note about the filing"]))
    prepared = prepare_sources([
        {"name": "filing-note.pdf", "filename": "filing-note.pdf", "text": result["text"]}
    ])
    assert len(prepared) == 1
    assert "Registrar note" in prepared[0]["text"]
    assert len(prepared[0]["text"].splitlines()) > 1
