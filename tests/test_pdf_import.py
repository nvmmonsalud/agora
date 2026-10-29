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

from agora.pdf import (
    MAX_PDF_BYTES,
    MAX_PDF_PAGES,
    PdfImportError,
    extract_pdf_text,
)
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
    """The extracted text is text, so it enters the boundary as a text source.

    prepare_sources only accepts .txt/.md basenames (sources.py:56) and rejects control
    characters other than newline and tab (sources.py:60). The PDF name is carried as the
    display name; the filename the boundary sees describes what the content actually is.
    """
    result = extract_pdf_text(_minimal_pdf(["Registrar note about the filing"]))
    prepared = prepare_sources([
        {
            "name": "filing-note.pdf",
            "filename": "filing-note.txt",
            "text": result["text"],
        }
    ])
    assert len(prepared) == 1
    assert "Registrar note" in prepared[0]["text"]
    assert len(prepared[0]["text"].splitlines()) > 1


def test_extracted_text_contains_no_control_characters():
    """pypdf emits form feeds between pages; the source boundary rejects them.

    Extraction that succeeds and is then refused for containing \x0c would be a silent trap,
    so the text must already be plain: tabs and newlines only.
    """
    result = extract_pdf_text(_minimal_pdf(["First page", "Second page"]))
    offenders = {c for c in result["text"] if ord(c) < 32 and c not in "\n\t"}
    assert not offenders, f"control characters survived extraction: {offenders!r}"
    assert "\r" not in result["text"]


def _pdf_with_declared_pages(count):
    """Declare many pages while staying inside the byte cap: the cap must bound work too.

    Every page shares one content object, so the file grows by ~90 bytes per declared page and
    the page-count refusal is reached before the byte cap is.
    """
    kids = " ".join(f"{5 + i} 0 R" for i in range(count))
    content = "BT /F1 12 Tf 72 720 Td (page) Tj ET"
    objects = [
        (1, "<< /Type /Catalog /Pages 2 0 R >>"),
        (2, f"<< /Type /Pages /Kids [{kids}] /Count {count} >>"),
        (3, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"),
        (4, f"<< /Length {len(content)} >>\nstream\n{content}\nendstream"),
    ]
    for index in range(count):
        objects.append((
            5 + index,
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            "/Resources << /Font << /F1 3 0 R >> >> /Contents 4 0 R >>",
        ))
    out = bytearray(b"%PDF-1.4\n")
    offsets = {}
    for number, body in sorted(objects):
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


def test_a_document_declaring_too_many_pages_is_refused_before_extraction():
    import time

    started = time.monotonic()
    with pytest.raises(PdfImportError) as error:
        extract_pdf_text(_pdf_with_declared_pages(MAX_PDF_PAGES + 1))
    assert "too_many_pages" in str(error.value)
    assert time.monotonic() - started < 10, "the refusal must not walk every declared page"


def test_declared_page_count_bound_is_documented():
    assert isinstance(MAX_PDF_PAGES, int) and 0 < MAX_PDF_PAGES <= 5000


def test_a_structurally_truncated_pdf_is_refused_rather_than_partly_read():
    """Most of the text is not the document. A missing endobj means an incomplete file."""
    broken = _minimal_pdf(["First page", "Second page"]).replace(b"endobj", b"", 1)
    with pytest.raises(PdfImportError):
        extract_pdf_text(broken)


def test_truncated_later_content_does_not_return_partial_success():
    data = _minimal_pdf(["First page", "Second page"])
    cut = data.rindex(b"stream") + 20
    with pytest.raises(PdfImportError):
        extract_pdf_text(data[:cut])


def test_a_jbig2_document_is_refused_before_parsing():
    """That codec can call an external decoder and write temporary files. Neither may happen."""
    data = _minimal_pdf(["scan"]).replace(
        b"trailer", b"/Filter /JBIG2Decode trailer", 1
    )
    with pytest.raises(PdfImportError) as error:
        extract_pdf_text(data)
    assert "jbig2" in str(error.value).lower()


def test_parser_diagnostics_are_silenced(caplog):
    """A parser warning must never carry document content or internals into a log.

    pypdf installs its own handlers at import, so "no handlers" is not the property to assert.
    The property is that nothing propagates to the application's root logger, which is where
    records actually escape into stdout, files or a log shipping pipeline.
    """
    import logging

    logger = logging.getLogger("pypdf")
    assert logger.propagate is False

    with caplog.at_level(logging.DEBUG, logger="pypdf"):
        extract_pdf_text(_minimal_pdf(["quiet page"]))
    leaked = [record for record in caplog.records if record.name.startswith("pypdf")]
    assert not leaked, f"parser diagnostics reached the root logger: {leaked[:2]}"


def test_extraction_runs_out_of_process(tmp_path, monkeypatch):
    """The memory claim is only true if extraction does not run in the caller's process."""
    import subprocess as subprocess_module

    seen = []
    real_run = subprocess_module.run

    def recording_run(*args, **kwargs):
        seen.append(args[0] if args else kwargs.get("args"))
        return real_run(*args, **kwargs)

    monkeypatch.setattr(subprocess_module, "run", recording_run)
    extract_pdf_text(_minimal_pdf(["runs elsewhere"]))
    assert seen, "extraction ran in-process; a decompression bomb would hit the caller"


def test_a_decompression_bomb_is_contained(tmp_path):
    """The parent must not absorb the expansion, whatever the worker decides."""
    import resource
    import zlib

    payload = zlib.compress(b"BT /F1 12 Tf " + b"(AAAAAAAA) Tj " * 400_000)
    assert len(payload) < MAX_PDF_BYTES, "bomb must fit inside the input cap to be interesting"
    stream = payload
    objects = [
        (1, "<< /Type /Catalog /Pages 2 0 R >>"),
        (2, "<< /Type /Pages /Kids [4 0 R] /Count 1 >>"),
        (3, "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"),
        (4, "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            "/Resources << /Font << /F1 3 0 R >> >> /Contents 5 0 R >>"),
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = {}
    for number, body in objects:
        offsets[number] = len(out)
        out += f"{number} 0 obj\n{body}\nendobj\n".encode("latin-1")
    offsets[5] = len(out)
    out += b"5 0 obj\n<< /Length " + str(len(stream)).encode() + b" /Filter /FlateDecode >>\nstream\n"
    out += stream + b"\nendstream\nendobj\n"
    xref_at = len(out)
    out += f"xref\n0 6\n".encode("latin-1")
    out += b"0000000000 65535 f \n"
    for number in range(1, 6):
        out += f"{offsets[number]:010d} 00000 n \n".encode("latin-1")
    out += f"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{xref_at}\n%%EOF\n".encode("latin-1")
    bomb = bytes(out)
    assert len(bomb) < MAX_PDF_BYTES

    before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    try:
        extract_pdf_text(bomb)
    except PdfImportError:
        pass
    after = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    growth_mb = (after - before) / (1024 * 1024 if after > 10_000_000 else 1024)
    assert growth_mb < 64, f"the caller absorbed {growth_mb:.1f} MB of decompression"
