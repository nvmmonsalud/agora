"""PDF import: extraction is the easy half, refusal is the part that matters.

A scanned page, an encrypted file or a file named .pdf with nothing PDF inside will all happily
produce zero text. A source that is silently empty is worse than a rejected upload: the run
proceeds, the council answers without the evidence, and the citation report honestly says the
answer cited nothing.

Written before the implementation, against the frozen contract in
`docs/milestones/2026-10-29-pdf-import.md`.
"""

import hashlib
import json
import re
import subprocess
import sys
import os
from pathlib import Path

import pytest

from agora.pdf import (
    MAX_PDF_BYTES,
    MAX_PDF_PAGES,
    PdfImportError,
    extract_pdf_text,
)
from agora.sources import prepare_sources
from tests.conftest import authorized_client, runtime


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
    free = [number for number in range(1, size) if number not in offsets]
    free_next = {number: free[index + 1] if index + 1 < len(free) else 0
                 for index, number in enumerate(free)}
    out += f"{free[0] if free else 0:010d} 65535 f \n".encode("latin-1")
    for number in range(1, size):
        if number in offsets:
            out += f"{offsets[number]:010d} 00000 n \n".encode("latin-1")
        else:
            out += f"{free_next[number]:010d} 00000 f \n".encode("latin-1")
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
    assert any(reason in str(error.value) for reason in ("blank_page", "no_visible_text"))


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


def test_pdf_preview_route_returns_only_reviewable_extracted_text():
    import base64

    data = _minimal_pdf(["First preview page", "Second preview page"])
    with authorized_client(runtime.app) as client:
        response = client.post(
            "/api/sources/pdf/preview",
            json={"filename": "filing.pdf", "data_base64": base64.b64encode(data).decode("ascii")},
        )
    assert response.status_code == 200
    preview = response.json()
    assert set(preview) == {"name", "filename", "text", "page_count", "page_lines"}
    assert preview["name"] == "filing.pdf"
    assert preview["filename"] == "filing.txt"
    assert preview["page_count"] == 2
    lines = preview["text"].splitlines()
    assert lines[preview["page_lines"][1]] == "[page 2]"
    assert "First preview page" in preview["text"]
    assert "Second preview page" in preview["text"]
    assert runtime.store.db_list_sessions() == []
    assert runtime.client.chat.completions.calls == []


def test_the_preview_tells_the_operator_what_the_extracted_text_is_and_is_not():
    """The claim the importer makes is stated where the text is reviewed (issue #35).

    An import is the PDF's stored text as two readers agree on it. It is not a guarantee of what
    the page shows, and the operator's own check against the document is the last one there is.
    """
    import re

    from agora.ui import HTML

    preview = re.search(r'<section id="pdf-preview".*?</section>', HTML, re.DOTALL).group(0)
    claim = re.search(r'<p id="pdf-preview-claim" class="footnote">(.*?)</p>', preview, re.DOTALL).group(1)
    for phrase in ("text stored in the PDF", "two independent readers",
                   "not a guarantee of what the page shows", "Check it against the document"):
        assert phrase in claim
    # Static markup: it is there whenever the preview is, and no script clears or rewrites it.
    assert "pdf-preview-claim" not in (Path(__file__).resolve().parents[1] / "agora/static/agora.js").read_text()
    assert preview.index('id="pdf-preview-claim"') < preview.index('id="pdf-preview-text"')
    assert 'aria-describedby="pdf-preview-claim"' in preview


def test_pdf_preview_rejects_oversize_schema_and_busy_without_worker(monkeypatch):
    import base64

    from agora import routes

    called = []
    monkeypatch.setattr(routes, "extract_pdf_text", lambda data: called.append(data))
    encoded_oversize = base64.b64encode(b"%PDF-" + b"x" * MAX_PDF_BYTES).decode("ascii")
    with authorized_client(runtime.app) as client:
        response = client.post(
            "/api/sources/pdf/preview",
            json={"filename": "filing.pdf", "data_base64": encoded_oversize},
        )
    assert response.status_code == 422
    assert called == []

    assert routes._PDF_PREVIEW_SLOTS.acquire(blocking=False)
    assert routes._PDF_PREVIEW_SLOTS.acquire(blocking=False)
    try:
        with authorized_client(runtime.app) as client:
            busy = client.post(
                "/api/sources/pdf/preview",
                json={"filename": "filing.pdf", "data_base64": base64.b64encode(b"%PDF-test").decode("ascii")},
            )
        assert busy.status_code == 429
        assert called == []
    finally:
        routes._PDF_PREVIEW_SLOTS.release()
        routes._PDF_PREVIEW_SLOTS.release()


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
    free = [number for number in range(1, size) if number not in offsets]
    free_next = {number: free[index + 1] if index + 1 < len(free) else 0
                 for index, number in enumerate(free)}
    out += f"{free[0] if free else 0:010d} 65535 f \n".encode("latin-1")
    for number in range(1, size):
        if number in offsets:
            out += f"{offsets[number]:010d} 00000 n \n".encode("latin-1")
        else:
            out += f"{free_next[number]:010d} 00000 f \n".encode("latin-1")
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
    # The previous fixture injected "/Filter /JBIG2Decode" as loose bytes before the trailer,
    # which only a byte search could see — it was never a filter on any object. This is what a
    # JBIG2 document actually looks like: an image XObject declaring the codec.
    data = _document([_page(1)], image_filter=b"/JBIG2Decode")
    with pytest.raises(PdfImportError) as error:
        extract_pdf_text(data)
    # The reason code changed when the byte search became an object-graph allowlist; the intent
    # did not. A JBIG2 request must be refused as a decoder/image refusal, not as generic
    # malformedness.
    assert str(error.value) in {"external_decoder", "image_content"}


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


def test_worker_omits_ambient_environment_and_runs_from_any_cwd(tmp_path, monkeypatch):
    real_run = subprocess.run
    forwarded = {}

    def recording_run(*args, **kwargs):
        forwarded.update(kwargs["env"])
        assert args[0][0] == sys.executable
        return real_run(*args, **kwargs)

    monkeypatch.setenv("AGORA_PDF_SENTINEL_SECRET", "must-not-reach-worker")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(subprocess, "run", recording_run)

    result = extract_pdf_text(_minimal_pdf(["public worker succeeds"]))

    assert "public worker succeeds" in result["text"]
    assert forwarded == {}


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


# --- Threat-model criteria 1-6: the hardening pass ---------------------------------------
# Each test below is written so that DELETING the guard it targets makes it fail. A test that
# still passes with the guard removed is a test of nothing, which is what the M7 review proved
# two of my earlier tests were.

def _hand_built(objects, *, trailer_extra=b"", omit_pages=0):
    """Assemble a PDF from (number, body) pairs, with a correct xref."""
    bodies = list(objects)
    if omit_pages:
        bodies = bodies[: len(bodies) - omit_pages]
    out = bytearray(b"%PDF-1.4\n")
    offsets = {}
    for number, body in sorted(bodies):
        offsets[number] = len(out)
        out += f"{number} 0 obj\n".encode("latin-1") + body + b"\nendobj\n"
    xref_at = len(out)
    size = max(offsets) + 1
    out += f"xref\n0 {size}\n".encode("latin-1")
    free = [number for number in range(1, size) if number not in offsets]
    free_next = {number: free[index + 1] if index + 1 < len(free) else 0
                 for index, number in enumerate(free)}
    out += f"{free[0] if free else 0:010d} 65535 f \n".encode("latin-1")
    for number in range(1, size):
        if number in offsets:
            out += f"{offsets[number]:010d} 00000 n \n".encode("latin-1")
        else:
            out += f"{free_next[number]:010d} 00000 f \n".encode("latin-1")
    out += b"trailer\n<< /Size " + str(size).encode() + b" /Root 1 0 R" + trailer_extra + b" >>\n"
    out += b"startxref\n" + str(xref_at).encode() + b"\n%%EOF\n"
    return bytes(out)


def _page(n, parent=2, extra=b""):
    content = f"BT /F1 12 Tf 72 720 Td (page {n} text) Tj ET".encode("latin-1")
    return content


def _document(page_bodies, *, declared=None, image_filter=None, escape_filter=False,
              drop_page_object=False, skip_eof=False, xobject_subtype=b"/Image",
              subtype_indirect=False):
    """A small valid document, optionally carrying the payloads this hardening must refuse."""
    n = len(page_bodies)
    declared = n if declared is None else declared
    ids = [(4 + 2 * i, 5 + 2 * i) for i in range(n)]
    objects = [
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, (f"<< /Type /Pages /Kids [{' '.join(f'{p} 0 R' for p, _ in ids)}] "
             f"/Count {declared} >>").encode("latin-1")),
        (3, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"),
    ]
    if subtype_indirect:
        objects.append((101, xobject_subtype))
    xobject = b""
    if image_filter is not None:
        objects.append((100, (
            b"<< /Type /XObject /Subtype " + (b"101 0 R" if subtype_indirect else xobject_subtype) +
            b" /Width 1 /Height 1 /ColorSpace /DeviceGray "
            b"/BitsPerComponent 8 /Filter " + image_filter + b" /Length 4 >>\nstream\n\x00\x00\x00\x00\nendstream"
        )))
        xobject = b" /XObject << /Im0 100 0 R >>"
    for index, (page_id, content_id) in enumerate(ids):
        objects.append((page_id, (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >>{xobject.decode('latin-1')} >> "
            f"/Contents {content_id} 0 R >>").encode("latin-1")))
        body = page_bodies[index]
        objects.append((content_id, b"<< /Length " + str(len(body)).encode() + b" >>\nstream\n"
                                 + body + b"\nendstream"))
    data = _hand_built(objects, omit_pages=1 if drop_page_object else 0)
    if skip_eof:
        data = data.replace(b"%%EOF\n", b"")
    return data


def test_an_image_bearing_document_is_refused():
    """The supported class is image-free; refusing images deletes more code than it adds."""
    # FlateDecode is on the allowlist, so only the image rule can refuse this. With DCTDecode the
    # filter allowlist would refuse it too, and deleting the image rule would not fail the test.
    data = _document([_page(1)], image_filter=b"/FlateDecode")
    with pytest.raises(PdfImportError) as error:
        extract_pdf_text(data)
    assert "image_content" in str(error.value)


def test_a_document_declaring_more_pages_than_it_holds_is_refused():
    """Declared 3, contains 2. Success here is the silent partial extraction the review found."""
    data = _document([_page(1), _page(2)], declared=3)
    with pytest.raises(PdfImportError):
        extract_pdf_text(data)


def test_a_document_missing_its_eof_marker_is_refused():
    data = _document([_page(1)], skip_eof=True)
    with pytest.raises(PdfImportError):
        extract_pdf_text(data)


def test_the_worker_reports_a_digest_of_the_text_it_produced():
    """Criterion 6: the parent checked the INPUT digest, which proves nothing about the text."""
    result = extract_pdf_text(_document([_page(1), _page(2)]))
    assert result["text_sha256"] == hashlib.sha256(result["text"].encode("utf-8")).hexdigest()


def test_extraction_creates_no_files(tmp_path, monkeypatch):
    """Criterion 2: a filesystem trap, not an inspection of the source."""
    trap = tmp_path / "trap"
    trap.mkdir()
    before = sorted(p.name for p in trap.rglob("*"))
    # Inject the trap at launch. Production workers drop the parent's HOME and TMPDIR.
    real_run = subprocess.run

    def run_in_trap(*args, **kwargs):
        kwargs["env"] = {**kwargs["env"], "TMPDIR": str(trap), "HOME": str(trap)}
        return real_run(*args, **kwargs)

    monkeypatch.setattr(subprocess, "run", run_in_trap)
    extract_pdf_text(_document([_page(1)]))
    assert sorted(p.name for p in trap.rglob("*")) == before


def test_extraction_installs_the_no_external_decoder_boundary(tmp_path):
    """The P1 from the third review: pypdf decodes XRef and object streams before any walk runs.

    The check runs in a FRESH PROCESS with a stub `jbig2dec` on PATH. In-process it proves nothing:
    pypdf's default configuration is built at import time, so on a machine without the binary the
    assertion holds whether or not the boundary is installed. Only a child process that sees the
    stub at import can tell the two apart, and removing the boundary must fail this test.
    """
    import base64

    stub = tmp_path / "jbig2dec"
    stub.write_text("#!/bin/sh\nexit 1\n")
    stub.chmod(0o755)
    document = base64.b64encode(_document([_page(1)])).decode()
    script = (
        "import base64, sys;"
        "sys.path.insert(0, %r);"
        "from agora.pdf_worker import _extract;"
        "_extract(base64.b64decode(sys.argv[1]));"
        "from pypdf import get_configuration;"
        "print(get_configuration().jbig2dec_binary)"
    ) % str(Path.cwd())
    completed = subprocess.run(
        [sys.executable, "-c", script, document],
        capture_output=True, text=True, timeout=120,
        env={**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}", "PYTHONDONTWRITEBYTECODE": "1"},
    )
    assert completed.returncode == 0, completed.stderr[-600:]
    assert completed.stdout.strip() == "None", (
        f"the decoder binary resolved to {completed.stdout.strip()!r}: the boundary is not installed"
    )


def test_a_forged_worker_reply_is_refused():
    """The caller's digest cross-check had no test: nothing forged a reply to prove it runs."""
    real_run = subprocess.run

    payload_bytes = b"%PDF-forged\n"

    def forged(*_args, **_kwargs):
        payload = {
            "text": "[page 1]\nfabricated text\n",
            "page_count": 1,
            "sha256": hashlib.sha256(payload_bytes).hexdigest(),
            "text_sha256": "0" * 64,            # does not match the text it carries
            "page_lines": [0],
        }
        return subprocess.CompletedProcess([], 0, json.dumps(payload).encode())

    subprocess.run = forged
    try:
        with pytest.raises(PdfImportError):
            extract_pdf_text(payload_bytes)
    finally:
        subprocess.run = real_run


def test_an_image_whose_subtype_is_an_indirect_reference_is_refused():
    """`/Subtype 101 0 R` resolving to /Image is still an image."""
    data = _document([_page(1)], image_filter=b"/FlateDecode", subtype_indirect=True)
    with pytest.raises(PdfImportError) as error:
        extract_pdf_text(data)
    assert "image_content" in str(error.value)


def test_object_headers_inside_a_stream_do_not_confuse_the_counters():
    """A stream body containing "9 0 obj" is not an object, and must not cause a false refusal."""
    # Inside a string: as loose content "obj" would be an operator no viewer knows, and that
    # is refused on its own account (see the operator tests further down).
    body = b"BT /F1 12 Tf 72 720 Td (decoy header below\n9 0 obj\n) Tj ET"
    data = _document([body])
    assert extract_pdf_text(data)["page_count"] == 1


def test_a_long_bookmark_chain_is_not_refused():
    """A depth cap counted linear /Next hops as nesting: 38+ bookmarks refused a valid report."""
    objects = [
        (1, b"<< /Type /Catalog /Pages 2 0 R /Outlines 10 0 R >>"),
        (2, b"<< /Type /Pages /Kids [4 0 R] /Count 1 >>"),
        (3, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"),
        (4, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 3 0 R >> >> /Contents 5 0 R >>"),
        (5, b"<< /Length 44 >>\nstream\nBT /F1 12 Tf 72 720 Td (page one text) Tj ET\nendstream"),
        (10, b"<< /Type /Outlines /First 11 0 R /Count 60 /Last 70 0 R >>"),
    ]
    for number in range(11, 71):
        tail = b" /Next %d 0 R" % (number + 1) if number < 70 else b""
        objects.append((number, b"<< /Title (chapter) /Parent 10 0 R" + tail + b" >>"))
    data = _hand_built(objects)
    assert extract_pdf_text(data)["page_count"] == 1


def test_cr_only_line_endings_are_accepted():
    """`(?m)^` does not see CR-only files, so a valid document counted zero objects."""
    data = _document([_page(1)]).replace(b"\n", b"\r")
    assert extract_pdf_text(data)["page_count"] == 1


def test_the_decoder_refuses_inside_the_worker_configuration(tmp_path):
    """The boundary was asserted as installed but nothing proved the decoder actually refuses.

    Runs in a fresh process with a stub `jbig2dec` that records its invocation, so a spawn would
    be visible. The decode must raise, and the stub must never run.
    """
    import base64

    marker = tmp_path / "invoked"
    stub = tmp_path / "jbig2dec"
    stub.write_text(f"#!/bin/sh\n: > {marker}\nexit 1\n")
    stub.chmod(0o755)
    script = tmp_path / "probe.py"
    script.write_text(
        "import base64, sys\n"
        f"sys.path.insert(0, {str(Path.cwd())!r})\n"
        "from agora.pdf_worker import _extract\n"
        "_extract(base64.b64decode(sys.argv[1]))\n"
        "from pypdf.filters import JBIG2Decode\n"
        "try:\n"
        "    JBIG2Decode.decode(b'\\x00\\x01', {})\n"
        "    print('DECODED')\n"
        "except Exception as error:\n"
        "    print('REFUSED', type(error).__name__)\n"
    )
    completed = subprocess.run(
        [sys.executable, str(script), base64.b64encode(_document([_page(1)])).decode()],
        capture_output=True, text=True, timeout=120,
        env={**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}", "PYTHONDONTWRITEBYTECODE": "1"},
    )
    assert completed.returncode == 0, completed.stderr[-600:]
    assert completed.stdout.startswith("REFUSED"), completed.stdout
    assert not marker.exists(), "the external decoder was invoked"


def test_the_object_visit_budget_refuses_a_document_that_exceeds_it(monkeypatch):
    """The only remaining ceiling is a resource bound; it must actually fire."""
    import agora.pdf_worker as worker

    monkeypatch.setattr(worker, "_MAX_OBJECTS", 1)
    with pytest.raises(PdfImportError) as error:
        worker._extract(_document([_page(1)]))
    assert "structure_invalid" in str(error.value)


def _flate_document(pages, corrupt_index=None):
    """A document whose content streams are Flate-compressed, optionally corrupted."""
    import zlib

    objects = [
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, b"<< /Type /Pages /Kids [" + b" ".join(b"%d 0 R" % (4 + 2 * i) for i in range(len(pages)))
            + b"] /Count " + str(len(pages)).encode() + b" >>"),
        (3, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"),
    ]
    for index, text in enumerate(pages):
        page_id, content_id = 4 + 2 * index, 5 + 2 * index
        objects.append((page_id, (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 3 0 R >> >> /Contents " + str(content_id).encode() + b" 0 R >>")))
        raw = b"BT /F1 12 Tf 72 720 Td (" + text.encode() + b") Tj ET"
        compressed = bytearray(zlib.compress(raw))
        if corrupt_index is not None and index == corrupt_index:
            compressed[len(compressed) // 2] ^= 0xFF
        objects.append((content_id, (
            b"<< /Length " + str(len(compressed)).encode() + b" /Filter /FlateDecode >>\nstream\n"
            + bytes(compressed) + b"\nendstream")))
    return _hand_built(objects)


def test_a_truncated_deflate_stream_refuses_instead_of_returning_partial_text():
    """The parser salvages a truncated stream silently; that is the failure this refuses.

    Verified against pypdf directly: a deflate stream cut to 60% of its bytes makes
    `extract_text()` return '' for that page with no exception, while the next page reads
    normally. The document would be reported as successfully imported with a missing page.
    A bit-flipped stream is NOT a valid fixture here - the parser raises on its own, so the
    test would pass with the guard removed.
    """
    import zlib

    raw = b"BT /F1 12 Tf 72 720 Td (page one text that will be cut short) Tj ET"
    cut = zlib.compress(raw)
    cut = cut[: int(len(cut) * 0.6)]
    plain = b"BT /F1 12 Tf 72 720 Td (page two text) Tj ET"
    objects = [
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, b"<< /Type /Pages /Kids [4 0 R 6 0 R] /Count 2 >>"),
        (3, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"),
        (4, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 3 0 R >> >> /Contents 5 0 R >>"),
        (5, b"<< /Length " + str(len(cut)).encode() + b" /Filter /FlateDecode >>\nstream\n"
            + cut + b"\nendstream"),
        (6, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 3 0 R >> >> /Contents 7 0 R >>"),
        (7, b"<< /Length " + str(len(plain)).encode() + b" >>\nstream\n" + plain + b"\nendstream"),
    ]
    with pytest.raises(PdfImportError) as error:
        extract_pdf_text(_hand_built(objects))
    # The emptiness check used to catch this one, because nothing at all was decoded. The
    # decompressor now refuses the unfinished stream first, which also covers the cuts that
    # leave some text behind (see the damage matrix at the end of this file).
    assert "stream_incomplete" in str(error.value)


def test_a_valid_flate_document_is_still_accepted():
    """The integrity check must not refuse the ordinary case."""
    result = extract_pdf_text(_flate_document(["first page text", "second page text"]))
    assert result["page_count"] == 2
    assert "second page text" in result["text"]


def test_a_dict_only_reference_cycle_does_not_exhaust_the_budget():
    """`node[key]` resolves through __getitem__, so a dict-only cycle never reached `seen`."""
    objects = [
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, b"<< /Type /Pages /Kids [4 0 R] /Count 1 >>"),
        (3, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"),
        (4, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 3 0 R >> /PieceInfo 20 0 R >> /Contents 5 0 R >>"),
        (5, b"<< /Length 44 >>\nstream\nBT /F1 12 Tf 72 720 Td (page one text) Tj ET\nendstream"),
        (20, b"<< /K 21 0 R /Type /StructElem >>"),
        (21, b"<< /P 20 0 R /Type /StructElem >>"),
    ]
    result = extract_pdf_text(_hand_built(objects))
    assert result["page_count"] == 1


def _document_with_title(title_payload):
    """A valid document plus one extra object carrying an adversarial title string."""
    content = b"BT /F1 12 Tf 72 720 Td (page one text) Tj ET"
    objects = [
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, b"<< /Type /Pages /Kids [4 0 R] /Count 1 >>"),
        (3, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"),
        (4, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 3 0 R >> >> /Contents 5 0 R >>"),
        (5, b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"\nendstream"),
        (6, b"<< /Title (" + title_payload + b") >>"),
    ]
    return _hand_built(objects)


def test_an_object_header_at_the_start_of_a_line_inside_a_string_is_not_counted():
    """The distinguishing case: lexical counting sees 6 objects and 5 terminators, the scanner 5/5.

    The payload must begin at a line start, because that is what the lexical counter anchors on;
    any other placement would pass whether or not the scanner exists.
    """
    data = _document_with_title(b"first line of the title\n9 0 obj second line of the title")
    assert extract_pdf_text(data)["page_count"] == 1


def _chained_flate_document(truncate=True, prefix=b"/ASCIIHexDecode", payload=None):
    """Flate behind another filter, optionally truncated inside the deflate layer."""
    import zlib

    text = b"BT /F1 12 Tf 72 720 Td (page one text) Tj ET"
    compressed = zlib.compress(text)
    if truncate:
        compressed = compressed[: int(len(compressed) * 0.6)]
    if payload is None:
        payload = compressed.hex().encode("ascii") + b">"
    content = b"BT /F1 12 Tf 72 720 Td (page two text) Tj ET"
    objects = [
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, b"<< /Type /Pages /Kids [4 0 R 6 0 R] /Count 2 >>"),
        (3, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"),
        (4, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 3 0 R >> >> /Contents 5 0 R >>"),
        (5, b"<< /Length " + str(len(payload)).encode() + b" /Filter [" + prefix.decode().encode()
            + b" /FlateDecode] >>\nstream\n" + payload + b"\nendstream"),
        (6, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 3 0 R >> >> /Contents 7 0 R >>"),
        (7, b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"\nendstream"),
    ]
    return _hand_built(objects)


def test_endobj_on_the_same_line_as_the_dictionary_close_is_accepted():
    """`>> endobj` is valid and common; anchoring the terminator at line start refused it."""
    assert extract_pdf_text(_document([_page(1)]).replace(b">>\nendobj", b">> endobj"))["page_count"] == 1


def _flate_with_filter_key(key, truncate=True):
    """A Flate content stream written with an arbitrary filter key (e.g. the /F alias)."""
    import zlib

    text = b"BT /F1 12 Tf 72 720 Td (page one text) Tj ET"
    compressed = zlib.compress(text)
    if truncate:
        compressed = compressed[: int(len(compressed) * 0.6)]
    other = b"BT /F1 12 Tf 72 720 Td (page two text) Tj ET"
    objects = [
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, b"<< /Type /Pages /Kids [4 0 R 6 0 R] /Count 2 >>"),
        (3, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"),
        (4, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 3 0 R >> >> /Contents 5 0 R >>"),
        (5, b"<< /Length " + str(len(compressed)).encode() + b" " + key + b" /FlateDecode >>\nstream\n"
            + compressed + b"\nendstream"),
        (6, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 3 0 R >> >> /Contents 7 0 R >>"),
        (7, b"<< /Length " + str(len(other)).encode() + b" >>\nstream\n" + other + b"\nendstream"),
    ]
    return _hand_built(objects)


def test_the_abbreviated_filter_key_is_read_like_the_long_one():
    """`/F` is the same key as `/Filter`; reading only `/Filter` let a truncated stream through."""
    with pytest.raises(PdfImportError) as error:
        extract_pdf_text(_flate_with_filter_key(b"/F"))
    # Compressed bytes read as content are operators nobody knows: `structure_invalid`.
    assert any(reason in str(error.value)
               for reason in ("blank_page", "invalid_pdf", "page_extraction_failed", "structure_invalid"))


def test_an_intact_stream_behind_the_abbreviated_key_is_refused_by_the_parser():
    """`/F` is not a filter key to pypdf: it parses the compressed bytes as content and fails.

    The guard reads `/F` defensively so a truncated stream refuses with the true reason rather
    than a parser error, but this module cannot make a `/F` document readable - only lenient
    readers such as mupdf accept it. Asserting acceptance here was wrong when first written.
    """
    with pytest.raises(PdfImportError) as error:
        extract_pdf_text(_flate_with_filter_key(b"/F", truncate=False))
    assert "invalid_pdf" in str(error.value) or "page_extraction_failed" in str(error.value)


def test_a_single_non_flate_filter_is_not_treated_as_flate():
    """The zlib check ran on every filtered stream, refusing valid ASCIIHex as `stream_corrupt`."""
    content = b"BT /F1 12 Tf 72 720 Td (page one text) Tj ET"
    payload = content.hex().encode("ascii") + b">"
    objects = [
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, b"<< /Type /Pages /Kids [4 0 R] /Count 1 >>"),
        (3, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"),
        (4, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 3 0 R >> >> /Contents 5 0 R >>"),
        (5, b"<< /Length " + str(len(payload)).encode() + b" /Filter /ASCIIHexDecode >>\nstream\n"
            + payload + b"\nendstream"),
    ]
    assert extract_pdf_text(_hand_built(objects))["page_count"] == 1


def _document_with_font_named(font_name):
    """The font object is LAST, so a false stream keyword swallows it and unbalances the count."""
    content = b"BT /F1 12 Tf 72 720 Td (page one text) Tj ET"
    objects = [
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, b"<< /Type /Pages /Kids [4 0 R] /Count 1 >>"),
        (4, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 6 0 R >> >> /Contents 5 0 R >>"),
        (5, b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"\nendstream"),
        (6, b"<< /Type /Font /Subtype /Type1 /BaseFont /" + font_name + b" >>"),
    ]
    return _hand_built(objects)


def test_a_font_name_containing_stream_is_not_a_stream_keyword():
    """`/BaseFont /BitstreamVeraSans-Roman` made the masker treat the rest of the file as a stream.

    The font is the final object, so without the token-boundary check everything from the name to
    end-of-file is discarded and the last object is left unterminated: a valid document refused.
    """
    assert extract_pdf_text(_document_with_font_named(b"BitstreamVeraSans-Roman"))["page_count"] == 1


def test_a_document_with_a_blank_page_is_refused():
    """The declared trade: a page that reads as empty refuses the document.

    This is the cost of using per-page emptiness as the completeness signal instead of parsing
    filters. It is accepted because a text-import module has no use for a document it cannot read
    on some page, and because a blank page is indistinguishable from a silently truncated one.
    """
    objects = [
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, b"<< /Type /Pages /Kids [4 0 R 5 0 R] /Count 2 >>"),
        (3, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"),
        (4, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 3 0 R >> >> /Contents 6 0 R >>"),
        (5, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 3 0 R >> >> >>"),
        (6, b"<< /Length 44 >>\nstream\nBT /F1 12 Tf 72 720 Td (page one text) Tj ET\nendstream"),
    ]
    with pytest.raises(PdfImportError) as error:
        extract_pdf_text(_hand_built(objects))
    assert "blank_page" in str(error.value)


def test_a_page_of_invisible_format_characters_is_not_text():
    """A glyph mapped to U+200B through /ToUnicode survived `strip()` and read as content.

    Two earlier fixtures proved nothing: raw UTF-8 bytes are decoded as PDFDocEncoding, and a
    UTF-16 BOM inside a simple string is not decoded by the parser either. Both produced visible
    junk text. This one maps code 0x00 to U+200B in a ToUnicode CMap, so the page genuinely
    extracts to a single zero-width space.
    """
    cmap = b"""/CIDInit /ProcSet findresource begin
12 dict begin
begincmap
/CMapName /ZW def
/CMapType 2 def
1 begincodespacerange
<00> <ff>
endcodespacerange
1 beginbfchar
<00> <200B>
endbfchar
endcmap
CMapName currentdict /CMap defineresource pop
end
end"""
    content = b"BT /F1 12 Tf 72 720 Td (\x00) Tj ET"
    objects = [
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, b"<< /Type /Pages /Kids [4 0 R] /Count 1 >>"),
        (3, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /ToUnicode 6 0 R >>"),
        (4, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 3 0 R >> >> /Contents 5 0 R >>"),
        (5, b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"\nendstream"),
        (6, b"<< /Length " + str(len(cmap)).encode() + b" >>\nstream\n" + cmap + b"\nendstream"),
    ]
    with pytest.raises(PdfImportError) as error:
        extract_pdf_text(_hand_built(objects))
    assert "blank_page" in str(error.value)


def test_text_containing_the_letters_bi_is_not_an_inline_image():
    """The inline-image check must not treat a text operand as an operator."""
    content = b"BT /F1 12 Tf 72 720 Td (Quarterly BI report) Tj ET"
    objects = [
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, b"<< /Type /Pages /Kids [4 0 R] /Count 1 >>"),
        (3, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"),
        (4, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 3 0 R >> >> /Contents 5 0 R >>"),
        (5, b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"\nendstream"),
    ]
    assert extract_pdf_text(_hand_built(objects))["page_count"] == 1


def test_an_inline_image_with_text_is_refused():
    content = (b"q BI /W 4 /H 4 /BPC 8 /CS /G ID \x00\x01\x02\x03 EI Q "
               b"BT /F1 12 Tf 72 720 Td (page one text) Tj ET")
    objects = [
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, b"<< /Type /Pages /Kids [4 0 R] /Count 1 >>"),
        (3, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"),
        (4, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 3 0 R >> >> /Contents 5 0 R >>"),
        (5, b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"\nendstream"),
    ]
    with pytest.raises(PdfImportError, match="image_content"):
        extract_pdf_text(_hand_built(objects))


def test_an_image_dictionary_without_a_subtype_is_refused():
    """Refusing on pixel dimensions rather than only on the /Subtype label."""
    content = b"BT /F1 12 Tf 72 720 Td (page one text) Tj ET"
    objects = [
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, b"<< /Type /Pages /Kids [4 0 R] /Count 1 >>"),
        (3, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"),
        (4, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 3 0 R >> /XObject << /Im0 6 0 R >> >> /Contents 5 0 R >>"),
        (5, b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"\nendstream"),
        (6, b"<< /Width 4 /Height 4 /BitsPerComponent 8 /ColorSpace /DeviceGray "
            b"/Length 4 >>\nstream\n\x00\x01\x02\x03\nendstream"),
    ]
    with pytest.raises(PdfImportError) as error:
        extract_pdf_text(_hand_built(objects))
    assert "image_content" in str(error.value)


def test_inline_image_in_form_is_refused():
    page = b"/Fm0 Do BT /F1 12 Tf 72 720 Td (page text) Tj ET"
    form = b"q BI /W 1 /H 1 /BPC 8 /CS /G ID \x00 EI Q"
    objects = [
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, b"<< /Type /Pages /Kids [4 0 R] /Count 1 >>"),
        (3, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"),
        (4, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> /XObject << /Fm0 6 0 R >> >> /Contents 5 0 R >>"),
        (5, b"<< /Length " + str(len(page)).encode() + b" >>\nstream\n" + page + b"\nendstream"),
        (6, b"<< /Type /XObject /Subtype /Form /BBox [0 0 10 10] /Length " + str(len(form)).encode() + b" >>\nstream\n" + form + b"\nendstream"),
    ]
    with pytest.raises(PdfImportError, match="image_content"):
        extract_pdf_text(_hand_built(objects))


def test_non_stream_in_content_array_is_refused():
    content = b"BT /F1 12 Tf 72 720 Td (page text) Tj ET"
    objects = [
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, b"<< /Type /Pages /Kids [4 0 R] /Count 1 >>"),
        (3, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"),
        (4, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents [5 0 R 42] >>"),
        (5, b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"\nendstream"),
    ]
    with pytest.raises(PdfImportError):
        extract_pdf_text(_hand_built(objects))


def test_inline_image_in_nested_compressed_form_is_refused():
    import zlib

    page = b"/Fm0 Do BT /F1 12 Tf 72 720 Td (page text) Tj ET"
    outer = b"/Fm1 Do"
    inner = zlib.compress(b"q BI /W 1 /H 1 /BPC 8 /CS /G ID \x00 EI Q")
    objects = [
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, b"<< /Type /Pages /Kids [4 0 R] /Count 1 >>"),
        (3, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"),
        (4, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> /XObject << /Fm0 6 0 R >> >> /Contents 5 0 R >>"),
        (5, b"<< /Length " + str(len(page)).encode() + b" >>\nstream\n" + page + b"\nendstream"),
        (6, b"<< /Type /XObject /Subtype /Form /BBox [0 0 10 10] /Resources << /XObject << /Fm1 7 0 R >> >> /Length " + str(len(outer)).encode() + b" >>\nstream\n" + outer + b"\nendstream"),
        (7, b"<< /Type /XObject /Subtype /Form /BBox [0 0 10 10] /Filter /FlateDecode /Length " + str(len(inner)).encode() + b" >>\nstream\n" + inner + b"\nendstream"),
    ]
    with pytest.raises(PdfImportError, match="image_content"):
        extract_pdf_text(_hand_built(objects))


@pytest.mark.parametrize("page_type, extra", [(b"", []), (b"/Type 6 0 R ", [(6, b"/Page")])])
def test_inline_image_refused_when_page_type_missing_or_indirect(page_type, extra):
    content = (b"q BI /W 1 /H 1 /BPC 8 /CS /G ID \x00 EI Q "
               b"BT /F1 12 Tf 72 720 Td (page text) Tj ET")
    objects = [
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, b"<< /Type /Pages /Kids [4 0 R] /Count 1 >>"),
        (3, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"),
        (4, b"<< " + page_type + b"/Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents 5 0 R >>"),
        (5, b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"\nendstream"),
        *extra,
    ]
    with pytest.raises(PdfImportError, match="image_content"):
        extract_pdf_text(_hand_built(objects))


def test_inline_image_in_xobject_with_missing_subtype_is_refused():
    page = b"/Fm0 Do BT /F1 12 Tf 72 720 Td (page text) Tj ET"
    form = b"q BI /W 1 /H 1 /BPC 8 /CS /G ID \x00 EI Q"
    objects = [
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, b"<< /Type /Pages /Kids [4 0 R] /Count 1 >>"),
        (3, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"),
        (4, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> /XObject << /Fm0 6 0 R >> >> /Contents 5 0 R >>"),
        (5, b"<< /Length " + str(len(page)).encode() + b" >>\nstream\n" + page + b"\nendstream"),
        (6, b"<< /Type /XObject /BBox [0 0 10 10] /Length " + str(len(form)).encode() + b" >>\nstream\n" + form + b"\nendstream"),
    ]
    with pytest.raises(PdfImportError):
        extract_pdf_text(_hand_built(objects))


@pytest.mark.parametrize("xobject_type", [b"", b"/Type 7 0 R "])
def test_inline_image_in_xobject_missing_subtype_refused_without_direct_type(xobject_type):
    page = b"/Fm0 Do BT /F1 12 Tf 72 720 Td (page text) Tj ET"
    form = b"q BI /W 1 /H 1 /BPC 8 /CS /G ID \x00 EI Q"
    objects = [
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, b"<< /Type /Pages /Kids [4 0 R] /Count 1 >>"),
        (3, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"),
        (4, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> /XObject << /Fm0 6 0 R >> >> /Contents 5 0 R >>"),
        (5, b"<< /Length " + str(len(page)).encode() + b" >>\nstream\n" + page + b"\nendstream"),
        (6, b"<< " + xobject_type + b"/BBox [0 0 10 10] /Length " + str(len(form)).encode() + b" >>\nstream\n" + form + b"\nendstream"),
    ]
    if xobject_type:
        objects.append((7, b"/XObject"))
    with pytest.raises(PdfImportError):
        extract_pdf_text(_hand_built(objects))


def test_malformed_dictionary_is_refused_by_public_importer():
    data = _minimal_pdf(["surviving text"]).replace(b">>", b">X", 1)
    with pytest.raises(PdfImportError, match="structure_invalid"):
        extract_pdf_text(data)


# --- Silent partial reads and unreviewable characters (2026-12 adversarial review) ---

_FORM = b"/Type /XObject /Subtype /Form /BBox [0 0 612 792] "
_HELVETICA = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"


def _stream(body, extra=b""):
    return b"<< " + extra + b"/Length " + str(len(body)).encode() + b" >>\nstream\n" + body + b"\nendstream"


def _summary_then_form(objects_after_page, xobjects):
    """One page: a summary line drawn directly, then Form XObjects that carry the rest."""
    page = (b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font "
            b"<< /F1 3 0 R >> /XObject << " + xobjects + b" >> >> /Contents 5 0 R >>")
    return _hand_built([
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, b"<< /Type /Pages /Kids [4 0 R] /Count 1 >>"),
        (3, _HELVETICA),
        (4, page),
        *objects_after_page,
    ])


def _form_budget_document(outer_calls):
    """`outer_calls` x 70 empty Form invocations, then the Form holding the body text."""
    return _summary_then_form([
        (5, _stream(b"BT /F1 12 Tf 72 720 Td (Summary: no material risks.) Tj ET /Pad Do /Body Do")),
        (6, _stream(b"/B Do " * outer_calls, _FORM + b"/Resources << /XObject << /B 7 0 R >> >> ")),
        (7, _stream(b"/C Do " * 70, _FORM + b"/Resources << /XObject << /C 8 0 R >> >> ")),
        (8, _stream(b"", _FORM)),
        (9, _stream(b"BT /F1 12 Tf 72 600 Td (Section 7: the auditor withdrew its opinion.) Tj ET",
                    _FORM + b"/Resources << /Font << /F1 3 0 R >> >> ")),
    ], b"/Pad 6 0 R /Body 9 0 R")


def test_text_past_the_parser_form_budget_is_refused_not_dropped():
    """pypdf stops expanding Forms after 5000 invocations and only logs.

    The page then extracted as its summary line alone, reported as success. The control proves
    the fixture is otherwise a readable document, so the refusal is the budget and nothing else.
    """
    control = extract_pdf_text(_form_budget_document(2))
    assert "Summary: no material risks." in control["text"]
    assert "the auditor withdrew its opinion" in control["text"]

    with pytest.raises(PdfImportError, match="page_extraction_failed"):
        extract_pdf_text(_form_budget_document(71))


def test_a_form_the_parser_gave_up_on_is_refused_not_omitted():
    """An undecodable font inside a Form made pypdf skip that Form's text and carry on."""

    def document(tounicode):
        return _summary_then_form([
            (5, _stream(b"BT /F1 12 Tf 72 720 Td (Summary: no material risks.) Tj ET /Body Do")),
            (6, _stream(b"BT /F2 12 Tf 72 600 Td (Section 7: the auditor withdrew its opinion.) Tj ET",
                        _FORM + b"/Resources << /Font << /F2 7 0 R >> >> ")),
            (7, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica " + tounicode + b">>"),
            (8, _stream(b"xx", b"/Filter /Bogus ")),
        ], b"/Body 6 0 R")

    assert "the auditor withdrew its opinion" in extract_pdf_text(document(b""))["text"]
    with pytest.raises(PdfImportError, match="page_extraction_failed"):
        extract_pdf_text(document(b"/ToUnicode 8 0 R "))


def _mapped_document(mapping, content):
    """A page whose font maps single bytes to arbitrary characters through /ToUnicode."""
    entries = b"\n".join(
        b"<%02X> <%s>" % (code, text.encode("utf-16-be").hex().upper().encode())
        for code, text in mapping.items()
    )
    cmap = (b"/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n/CMapName /X def\n"
            b"/CMapType 2 def\n1 begincodespacerange\n<00> <FF>\nendcodespacerange\n"
            + str(len(mapping)).encode() + b" beginbfchar\n" + entries
            + b"\nendbfchar\nendcmap\nCMapName currentdict /CMap defineresource pop\nend\nend")
    return _hand_built([
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, b"<< /Type /Pages /Kids [4 0 R] /Count 1 >>"),
        (3, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /ToUnicode 6 0 R >>"),
        (4, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 3 0 R >> >> /Contents 5 0 R >>"),
        (5, _stream(content)),
        (6, _stream(cmap)),
    ])


@pytest.mark.parametrize("hidden, content, expected", [
    # Unicode tag characters: invisible in a textarea, read as ASCII by some models.
    ({1: "\U000E0049", 2: "\U000E0047", 3: "\U000E004E"}, b"(Quarterly report\x01\x02\x03)",
     "Quarterly report"),
    # Bidi override: the reader sees the digits reversed, a model sees the logical order.
    ({1: "‮", 2: "‬"}, b"(Pay \x01000,01$\x02 now)", "Pay 000,01$ now"),
    # U+00AD is the one exception: a PDF draws it as a hyphen, so it is kept as a visible one.
    ({1: "​", 2: "﻿", 3: "­", 4: "⁠"}, b"(a\x01b\x02c\x03d\x04e)", "abc-de"),
    ({1: "￾", 2: "﷐"}, b"(a\x01b\x02c)", "abc"),
])
def test_characters_the_reader_cannot_see_never_reach_the_reviewed_text(hidden, content, expected):
    """The reader approves extracted text by sight; a hidden character is an unreviewed instruction."""
    result = extract_pdf_text(_mapped_document(hidden, b"BT /F1 12 Tf 72 700 Td " + content + b" Tj ET"))
    assert result["text"] == f"[page 1]\n{expected}\n"


def test_unicode_line_separators_become_ordinary_line_breaks():
    result = extract_pdf_text(_mapped_document(
        {1: " ", 2: " "}, b"BT /F1 12 Tf 72 700 Td (first\x01second\x02third) Tj ET"))
    assert result["text"] == "[page 1]\nfirst\nsecond\nthird\n"


def test_visible_text_is_not_mistaken_for_hidden_text():
    """Stripping must not become a silent partial read of its own."""
    from agora.pdf import is_unreviewable

    # Kanji, kana, a variation selector (Mn), combining marks, private use and a supplementary
    # ideograph are all content a reader can see or that changes a visible glyph.
    for character in "語かタ️́\U00020000é€":
        assert not is_unreviewable(character), f"U+{ord(character):04X}"
    result = extract_pdf_text(_mapped_document(
        {1: "監", 2: "査", 3: ""}, b"BT /F1 12 Tf 72 700 Td (\x01\x02 report \x03) Tj ET"))
    assert result["text"] == "[page 1]\n監査 report \n"


@pytest.mark.parametrize("hidden", ["\U000E0041", "‮", "​", " ", "￾"])
def test_a_worker_reply_carrying_a_hidden_character_is_refused(hidden):
    """The parent does not trust the worker to have stripped: it checks the text it will publish."""
    real_run = subprocess.run
    payload_bytes = b"%PDF-forged\n"
    text = f"[page 1]\nvisible{hidden}text\n"

    def forged(*_args, **_kwargs):
        payload = {
            "text": text,
            "page_count": 1,
            "sha256": hashlib.sha256(payload_bytes).hexdigest(),
            "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            "page_lines": [0],
        }
        return subprocess.CompletedProcess([], 0, json.dumps(payload).encode())

    subprocess.run = forged
    try:
        with pytest.raises(PdfImportError):
            extract_pdf_text(payload_bytes)
    finally:
        subprocess.run = real_run


# --- Page attribution and guards that had no test of their own (2026-12 adversarial review) ---

def _layout_document(lines):
    """One page that draws each string on its own line."""
    content = b"BT /F1 12 Tf 72 700 Td " + b" 0 -14 Td ".join(
        b"(" + line + b") Tj" for line in lines) + b" ET"
    return _hand_built([
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, b"<< /Type /Pages /Kids [4 0 R] /Count 1 >>"),
        (3, _HELVETICA),
        (4, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 3 0 R >> >> /Contents 5 0 R >>"),
        (5, _stream(content)),
    ])


def test_a_document_cannot_print_its_own_page_markers():
    """`[page N]` lines are the only page attribution a model sees, and the body could forge them.

    A one-page document read as three pages with a different total on "page 2".
    """
    result = extract_pdf_text(_layout_document(
        [b"Invoice total: 100 EUR", b"[page 2]", b"Invoice total: 999 EUR", b"[ Page  7 ]", b"signed"]))

    assert result["page_count"] == 1 and result["page_lines"] == [0]
    assert result["text"] == (
        "[page 1]\nInvoice total: 100 EUR\n\\[page 2]\nInvoice total: 999 EUR\n\\[ Page  7 ]\nsigned\n")
    markers = [line for line in result["text"].split("\n") if re.fullmatch(r"\[page \d+\]", line)]
    assert markers == ["[page 1]"]


def test_text_that_only_mentions_a_page_is_left_alone():
    result = extract_pdf_text(_layout_document([b"see [page 2] for details", b"[pages 2-3]", b"page 2"]))
    assert result["text"] == "[page 1]\nsee [page 2] for details\n[pages 2-3]\npage 2\n"


def _forged_reply(monkeypatch, payload_bytes, second_pages=("fabricated text",), **reply):
    """Make the worker answer with `reply`, completed with consistent digests unless given.

    The second reader answers with `second_pages`, which by default agrees with the forged text.
    """
    text = reply.setdefault("text", "[page 1]\nfabricated text\n")
    reply.setdefault("page_count", 1)
    reply.setdefault("page_lines", [0])
    reply.setdefault("sha256", hashlib.sha256(payload_bytes).hexdigest())
    reply.setdefault("text_sha256", hashlib.sha256(text.encode("utf-8")).hexdigest())
    second = {"pages": list(second_pages), "sha256": hashlib.sha256(payload_bytes).hexdigest()}

    def run(command, *_args, **_kwargs):
        answer = second if "agora.pdf_second_worker" in command else reply
        return subprocess.CompletedProcess([], 0, json.dumps(answer).encode())

    monkeypatch.setattr(subprocess, "run", run)


def test_a_well_formed_worker_reply_is_accepted(monkeypatch):
    """The control for the refusals below: without it they would pass on any reply at all."""
    _forged_reply(monkeypatch, b"%PDF-forged\n")
    assert extract_pdf_text(b"%PDF-forged\n")["text"] == "[page 1]\nfabricated text\n"


def test_a_well_formed_reply_the_second_reader_does_not_confirm_is_refused(monkeypatch):
    """A first worker that invents text is no longer believed on its own word."""
    _forged_reply(monkeypatch, b"%PDF-forged\n", second_pages=("what the document says",))
    with pytest.raises(PdfImportError, match="readers_disagree"):
        extract_pdf_text(b"%PDF-forged\n")


@pytest.mark.parametrize("reply", [
    # A second marker the worker did not account for in page_lines.
    {"text": "[page 1]\nreal\n[page 2]\ninvented page\n"},
    # page_lines pointing somewhere other than the marker, or disagreeing with page_count.
    {"text": "[page 1]\nreal\n", "page_lines": [1]},
    {"text": "[page 1]\nreal\n", "page_lines": [0, 1], "page_count": 2},
    {"text": "[page 2]\nreal\n"},
    # The digest of bytes other than the ones this caller supplied.
    {"sha256": hashlib.sha256(b"%PDF-another document\n").hexdigest()},
    # Control characters the source boundary would reject later.
    {"text": "[page 1]\nform\x0cfeed\n"},
    {"text": "[page 1]\nescape\x1bsequence\n"},
    {"text": "[page 1]\nnext\x85line\n"},
    {"text": "[page 1]\nno trailing newline"},
    {"page_count": True},
])
def test_the_parent_checks_each_part_of_a_worker_reply(monkeypatch, reply):
    _forged_reply(monkeypatch, b"%PDF-forged\n", **reply)
    with pytest.raises(PdfImportError):
        extract_pdf_text(b"%PDF-forged\n")


@pytest.mark.parametrize("control", ["\x00", "\x1b", "\x85", "\x0c", "\x7f"])
def test_text_that_reads_as_a_control_code_is_refused_in_the_worker(control):
    """These were stripped, and this test once asserted `abcdef` came back.

    The third independent pass showed what the strip costs: a glyph the page draws whose code
    reads as a control character vanished from an import both readers agreed on. A code that
    maps to no character is now a refusal, and the worker is still where it happens.
    """
    with pytest.raises(PdfImportError, match="unread_content"):
        extract_pdf_text(_mapped_document({1: control}, b"BT /F1 12 Tf 72 700 Td (a\x01b) Tj ET"))


@pytest.mark.parametrize("layout", ["\t", "\r", "\n"])
def test_text_that_reads_as_a_tab_or_a_line_end_is_layout_and_is_kept(layout):
    result = extract_pdf_text(_mapped_document({1: layout}, b"BT /F1 12 Tf 72 700 Td (a\x01b) Tj ET"))
    assert "".join(result["text"].split()) == "[page1]ab"


def test_the_worker_is_run_with_a_deadline_and_a_timeout_is_a_refusal(monkeypatch):
    from agora import pdf as pdf_module

    seen = {}

    def expired(command, **options):
        seen.update(options)
        raise subprocess.TimeoutExpired(command, options["timeout"])

    monkeypatch.setattr(subprocess, "run", expired)
    with pytest.raises(PdfImportError, match="invalid_pdf"):
        extract_pdf_text(_minimal_pdf(["slow"]))
    assert seen["timeout"] == pdf_module._PDF_TIMEOUT_SECONDS
    assert 0 < pdf_module._PDF_TIMEOUT_SECONDS <= 10


def test_the_worker_sets_its_limits_before_it_reads_the_document(monkeypatch):
    """Nothing asserted that the limits are installed at all: the suite passed without them."""
    from agora import pdf_worker

    order = []

    class Exited(Exception):
        pass

    class Stdin:
        class buffer:
            @staticmethod
            def read(_limit):
                order.append("read")
                return b""

    def leave(code):
        raise Exited(code)

    monkeypatch.setattr(pdf_worker, "_set_limits", lambda: order.append("limits"))
    monkeypatch.setattr(pdf_worker.sys, "stdin", Stdin)
    monkeypatch.setattr(pdf_worker.os, "_exit", leave)
    monkeypatch.setattr(pdf_worker.sys.stdout.buffer, "write", lambda _data: None, raising=False)
    with pytest.raises(Exited):
        pdf_worker.main()
    assert order[:2] == ["limits", "read"]


@pytest.mark.parametrize("work, expected", [
    # More memory than the worker may hold.
    ("bytearray(400 * 1024 * 1024)", "memory"),
    # More CPU time than the worker may spend.
    ("while True: pass", "cpu"),
])
def test_the_worker_limits_actually_bind(work, expected):
    """A decompression bomb test that measures the parent's memory proves nothing about the child."""
    import signal
    import sys
    import time
    from pathlib import Path

    started = time.monotonic()
    completed = subprocess.run(
        [sys.executable, "-c",
         "from agora import pdf_worker\npdf_worker._set_limits()\n"
         "try:\n    " + work + "\nexcept MemoryError:\n    raise SystemExit(86)\n"],
        cwd=Path(__file__).resolve().parents[1], capture_output=True, timeout=30,
    )
    elapsed = time.monotonic() - started
    # Without the limits the allocation succeeds and the process exits 0, and the loop runs
    # until this test's own timeout. How the child dies is the platform's business.
    assert completed.returncode != 0
    if expected == "cpu":
        assert completed.returncode in (-signal.SIGXCPU, -signal.SIGKILL), completed.returncode
        assert elapsed < 20


def test_a_page_tree_longer_than_its_declared_count_stops_at_the_page_limit():
    """The per-page bound, not the declared-count bound: /Count is the document's own claim."""
    data = _pdf_with_declared_pages(MAX_PDF_PAGES + 1)
    declared = f"/Count {MAX_PDF_PAGES + 1}".encode()
    assert data.count(declared) == 1
    understated = data.replace(declared, f"/Count {MAX_PDF_PAGES}".encode())
    assert len(understated) == len(data), "offsets must stay valid"
    with pytest.raises(PdfImportError, match="too_many_pages"):
        extract_pdf_text(understated)


def test_the_parser_never_attempts_decryption(monkeypatch):
    """The validator refuses /Encrypt first, so nothing reached the reader's own refusal."""
    import io

    from pypdf import PdfReader, PdfWriter

    from agora import pdf_structure, pdf_worker

    writer = PdfWriter()
    for page in PdfReader(io.BytesIO(_minimal_pdf(["secret"]))).pages:
        writer.add_page(page)
    writer.encrypt("")  # an empty user password is what a parser would try on its own
    buffer = io.BytesIO()
    writer.write(buffer)

    monkeypatch.setattr(pdf_structure, "validate_pdf_structure", lambda _data: None)
    with pytest.raises(PdfImportError, match="encrypted"):
        pdf_worker._extract(buffer.getvalue())


# --- A damaged stream is refused, never partly read (issue #35) ---

_THIRTY_LINES = [f"Line {n:02d}: obligation {n} survives termination." for n in range(1, 31)]
# One text object per line, as real producers write them. A stream cut between two of them
# still parses as well-formed content, so only the decompressor can tell that it is unfinished.
_THIRTY_LINE_CONTENT = b"\n".join(
    b"BT /F1 9 Tf 40 %d Td (%s) Tj ET" % (780 - 12 * index, line.encode())
    for index, line in enumerate(_THIRTY_LINES))
# The same page as a single text object: a cut anywhere inside leaves it open.
_ONE_TEXT_OBJECT = (
    b"BT /F1 9 Tf 40 780 Td "
    + b" 0 -12 Td ".join(b"(" + line.encode() + b") Tj" for line in _THIRTY_LINES) + b" ET")


def _one_page(stream_bytes, stream_dictionary=b"", more=()):
    return _hand_built([
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, b"<< /Type /Pages /Kids [4 0 R] /Count 1 >>"),
        (3, _HELVETICA),
        (4, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 3 0 R >> >> /Contents 5 0 R >>"),
        (5, _stream(stream_bytes, stream_dictionary)),
        *more,
    ])


def _lines_read(data):
    """How many of the thirty lines an import returned, or None when it was refused."""
    try:
        text = extract_pdf_text(data)["text"]
    except PdfImportError:
        return None
    return sum(line in text for line in _THIRTY_LINES)


def _deflate_in_blocks(raw):
    """Deflate with a full flush every few lines, so a cut leaves whole, decodable blocks."""
    import zlib

    compressor = zlib.compressobj()
    output = b""
    for index, line in enumerate(raw.split(b"\n")):
        output += compressor.compress(line + b"\n")
        if index % 3 == 2:
            output += compressor.flush(zlib.Z_FULL_FLUSH)
    return output + compressor.flush()


def _damage_matrix():
    """(label, document, must be complete) for every way the page stream is damaged here."""
    import base64
    import random
    import zlib

    from pypdf._codecs._codecs import LzwCodec

    raw = _THIRTY_LINE_CONTENT
    flate = b"/Filter /FlateDecode "
    single, blocks = zlib.compress(raw), _deflate_in_blocks(raw)
    rng = random.Random(35)
    cases = [
        ("uncompressed, intact", _one_page(raw), True),
        ("flate, intact", _one_page(single, flate), True),
        ("flate in blocks, intact", _one_page(blocks, flate), True),
        # Bytes after a finished stream are an old producer quirk, and lose nothing.
        ("flate, trailing bytes", _one_page(single + b"\r\n\x00junk", flate), True),
        ("flate in blocks, trailing bytes", _one_page(blocks + b"junk" * 4, flate), True),
        ("flate inside flate, intact", _one_page(zlib.compress(blocks), b"/Filter [/FlateDecode /FlateDecode] "), True),
        ("ASCIIHex, intact", _one_page(raw.hex().encode() + b">", b"/Filter /ASCIIHexDecode "), True),
        ("ASCII85, intact", _one_page(base64.a85encode(raw) + b"~>", b"/Filter /ASCII85Decode "), True),
    ]
    for label, payload in (("flate", single), ("flate in blocks", blocks)):
        for percent in (5, 20, 40, 50, 60, 70, 80, 95):
            cut = payload[: max(3, len(payload) * percent // 100)]
            cases.append((f"{label}, cut to {percent}%", _one_page(cut, flate), False))
        cases.append((f"{label}, checksum removed", _one_page(payload[:-4], flate), False))
        cases.append((f"{label}, checksum wrong", _one_page(payload[:-4] + b"\x00" * 4, flate), False))
        for number in range(10):
            flipped = bytearray(payload)
            at = rng.randrange(2, len(flipped) - 4)
            flipped[at] ^= 1 << rng.randrange(8)
            cases.append((f"{label}, bit flipped at {at}", _one_page(bytes(flipped), flate), False))
        for number in range(4):
            zeroed = bytearray(payload)
            at = rng.randrange(len(zeroed) // 3, len(zeroed) - 12)
            zeroed[at:at + 6] = bytes(6)
            cases.append((f"{label}, six bytes zeroed at {at}", _one_page(bytes(zeroed), flate), False))
    cut = blocks[: len(blocks) * 60 // 100]
    cases += [
        # The same cut under every spelling the filter can be given.
        ("cut flate, filter in an array", _one_page(cut, b"/Filter [/FlateDecode] "), False),
        ("cut flate, hex-escaped name", _one_page(cut, b"/Filter /#46lateDecode "), False),
        ("cut flate behind ASCIIHex", _one_page(cut.hex().encode() + b">", b"/Filter [/ASCIIHexDecode /FlateDecode] "), False),
        ("cut flate behind ASCII85", _one_page(base64.a85encode(cut) + b"~>", b"/Filter [/ASCII85Decode /FlateDecode] "), False),
        ("cut flate inside intact flate", _one_page(zlib.compress(cut), b"/Filter [/FlateDecode /FlateDecode] "), False),
        ("cut flate, indirect filter name", _one_page(cut, b"/Filter 6 0 R ", more=[(6, b"/FlateDecode")]), False),
    ]
    # LZW has no checksum and its decoder cannot tell a cut stream from a finished one,
    # so even the intact stream is refused.
    lzw = LzwCodec().encode(raw)
    cases += [(f"LZW, cut to {percent}%", _one_page(lzw[: len(lzw) * percent // 100], b"/Filter /LZWDecode "), False)
              for percent in (30, 60, 90, 100)]
    hexed, a85 = raw.hex().encode(), base64.a85encode(raw)
    cases += [(f"ASCIIHex, cut to {percent}%", _one_page(hexed[: len(hexed) * percent // 100], b"/Filter /ASCIIHexDecode "), False)
              for percent in (30, 90)]
    cases += [(f"ASCII85, cut to {percent}%", _one_page(a85[: len(a85) * percent // 100], b"/Filter /ASCII85Decode "), False)
              for percent in (30, 90)]
    # Uncompressed content that stops inside a text object. (Cut between two text objects it
    # is simply a shorter, well-formed page: nothing in the file says more was meant.)
    whole = _ONE_TEXT_OBJECT
    cases += [(f"uncompressed, cut to {percent}% inside its text object",
               _one_page(whole[: len(whole) * percent // 100]), False) for percent in (30, 60, 90)]
    inside = raw.index(b"(Line 12")
    cases.append(("uncompressed, cut inside the twelfth text object", _one_page(raw[: inside + 9]), False))
    return cases


def test_a_damaged_stream_is_refused_or_read_whole_never_in_part():
    """The acceptance test issue #35 asked for: a truncation attack, kept in the suite.

    Before this, 21 of these inputs were imported with some of the page's thirty lines and
    reported as success: 15 lines from a stream cut between deflate blocks, 23 from one flipped
    bit, 8 from uncompressed content cut inside its text object. A partial read is the one
    outcome this importer may not have; refusing and reading everything are both acceptable.
    """
    matrix = _damage_matrix()
    partly_read, wrongly_refused, refused = [], [], 0
    for label, document, must_be_complete in matrix:
        lines = _lines_read(document)
        if lines is None:
            refused += 1
            if must_be_complete:
                wrongly_refused.append(label)
        elif lines != len(_THIRTY_LINES):
            partly_read.append((label, lines))
    assert partly_read == []
    assert wrongly_refused == [], "an intact document must still import"
    # Damage that leaves the text whole (a flipped bit in padding, say) may still be read.
    assert refused >= len(matrix) - 20, "the matrix must actually exercise the refusals"


@pytest.mark.parametrize("percent", [50, 70, 95])
def test_a_stream_cut_between_deflate_blocks_names_its_reason(percent):
    blocks = _deflate_in_blocks(_THIRTY_LINE_CONTENT)
    with pytest.raises(PdfImportError, match="stream_incomplete"):
        extract_pdf_text(_one_page(blocks[: len(blocks) * percent // 100], b"/Filter /FlateDecode "))


@pytest.mark.parametrize("filter_entry, reason", [
    (b"/Filter /LZWDecode ", "unsupported_compression"),
    (b"/Filter [/LZWDecode] ", "unsupported_compression"),
    (b"/Filter /#4CZWDecode ", "unsupported_compression"),
    # The inline-image abbreviation is refused before any decoder is reached.
    (b"/Filter /LZW ", None),
])
def test_lzw_streams_are_refused_because_nothing_says_they_are_whole(filter_entry, reason):
    """A stream cut at 30% decoded to 5 of 30 lines: running out of input reads as the end."""
    from pypdf import filters
    from pypdf._codecs._codecs import LzwCodec

    lzw = LzwCodec().encode(_THIRTY_LINE_CONTENT)
    # The premise, checked against the parser itself and not assumed.
    partly = filters.LZWDecode.decode(lzw[: len(lzw) * 3 // 10])
    assert 0 < partly.count(b"Tj ET") < 30
    for document in (_one_page(lzw, filter_entry), _one_page(lzw[: len(lzw) * 3 // 10], filter_entry)):
        with pytest.raises(PdfImportError, match=reason):
            extract_pdf_text(document)


def test_content_that_ends_inside_a_text_object_is_refused():
    """No decompressor is involved: the stream is whole, but its text object never closes."""
    cut = _ONE_TEXT_OBJECT[: len(_ONE_TEXT_OBJECT) * 6 // 10]
    with pytest.raises(PdfImportError, match="stream_incomplete"):
        extract_pdf_text(_one_page(cut))


def test_content_that_begins_inside_a_text_object_is_refused():
    """The tail of one text object and the head of another balance out by count alone."""
    assert _ONE_TEXT_OBJECT.endswith(b" ET")
    middle = b"0 -12 Td ET " + _ONE_TEXT_OBJECT[:-3]
    with pytest.raises(PdfImportError, match="stream_incomplete"):
        extract_pdf_text(_one_page(middle))


def test_a_damaged_stream_the_parser_reads_on_its_own_is_still_refused():
    """A font's /ToUnicode map is decoded deep inside the parser, which catches what it can."""
    import zlib

    cmap = zlib.compress(b"/CIDInit /ProcSet findresource begin\n" * 20)
    document = _hand_built([
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, b"<< /Type /Pages /Kids [4 0 R] /Count 1 >>"),
        (3, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /ToUnicode 6 0 R >>"),
        (4, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 3 0 R >> >> /Contents 5 0 R >>"),
        (5, _stream(b"BT /F1 12 Tf 72 700 Td (visible text) Tj ET")),
        (6, _stream(cmap[: len(cmap) // 2], b"/Filter /FlateDecode ")),
    ])
    with pytest.raises(PdfImportError, match="stream_incomplete"):
        extract_pdf_text(document)


def test_a_refusal_the_parser_swallows_is_still_a_refusal(monkeypatch):
    """pypdf catches errors in several places and carries on with what it has.

    The decompressor's refusal is therefore also recorded, and checked after every page,
    so a parser that swallowed it and returned salvaged text cannot turn it into a success.
    """
    from pypdf import PageObject, filters

    from agora import pdf_worker

    def tolerant_extract_text(self, *args, **kwargs):
        try:
            filters.decompress(b"not a finished zlib stream")
        except Exception:
            pass
        return "text the parser salvaged"

    monkeypatch.setattr(PageObject, "extract_text", tolerant_extract_text)
    with pytest.raises(PdfImportError, match="stream_incomplete"):
        pdf_worker._extract(_minimal_pdf(["anything"]))


def test_the_parser_keeps_its_own_decompressor_outside_an_extraction():
    """The strict decompressor is installed for one extraction and then put back."""
    from pypdf import filters

    from agora import pdf_worker

    before = filters.decompress
    result = pdf_worker._extract(_one_page(_deflate_in_blocks(_THIRTY_LINE_CONTENT), b"/Filter /FlateDecode "))
    assert all(line in result["text"] for line in _THIRTY_LINES)
    assert filters.decompress is before
    lzw_before = filters.LZWDecode.__dict__["decode"]
    blocks = _deflate_in_blocks(_THIRTY_LINE_CONTENT)
    with pytest.raises(PdfImportError, match="stream_incomplete"):
        pdf_worker._extract(_one_page(blocks[: len(blocks) // 2], b"/Filter /FlateDecode "))
    assert filters.decompress is before
    assert filters.LZWDecode.__dict__["decode"] is lzw_before


# --- A crafted document a viewer reads whole and the parser reads in part (issue #35) ---
#
# Found by an independent pass after the damage matrix above passed. In each case poppler shows
# the clause and pypdf, without a warning, does not.

_SUMMARY = b"BT /F1 12 Tf 72 720 Td (Summary: no material risks.) Tj ET"
_CLAUSE = b"BT /F1 12 Tf 72 600 Td (Clause 7: the auditor withdrew its opinion.) Tj ET"
_OWN_FONT = b"/Resources << /Font << /F1 3 0 R >> >> "


def _page_with_form(form_dictionary, form_content=_CLAUSE, *, name=b"/Fm", more=()):
    """A page that draws a summary itself and invokes one Form for the rest."""
    return _hand_built([
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, b"<< /Type /Pages /Kids [4 0 R] /Count 1 >>"),
        (3, _HELVETICA),
        (4, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font "
            b"<< /F1 3 0 R >> /XObject << " + name + b" 6 0 R >> >> /Contents 5 0 R >>"),
        (5, _stream(_SUMMARY + b" " + name + b" Do")),
        (6, _stream(form_content, _FORM + form_dictionary)),
        *more,
    ])


def test_a_form_with_its_own_resources_is_read_whole():
    text = extract_pdf_text(_page_with_form(_OWN_FONT))["text"]
    assert "Summary: no material risks." in text and "the auditor withdrew its opinion" in text


@pytest.mark.parametrize("form_resources", [
    b"", b"/Resources << >> ", b"/Resources null ", b"/Resources << /ProcSet [/PDF /Text] >> ",
])
def test_a_form_that_leans_on_the_pages_fonts_is_refused(form_resources):
    """A viewer falls back to the page's resources and draws the clause; pypdf returns nothing."""
    with pytest.raises(PdfImportError, match="structure_invalid"):
        extract_pdf_text(_page_with_form(form_resources))


@pytest.mark.parametrize("content", [
    b"BT 72 600 Td (text with no font selected in this stream) Tj ET",
    b"BT /F9 12 Tf 72 600 Td (a font this stream's resources do not define) Tj ET",
    b"BT /F1 12 Tf 72 600 Td (fine) Tj ET /Missing Do",
])
def test_content_may_only_use_what_its_own_resources_define(content):
    with pytest.raises(PdfImportError, match="structure_invalid"):
        extract_pdf_text(_page_with_form(_OWN_FONT, content))
    # The same holds for a page's own content, read with the page's resources.
    with pytest.raises(PdfImportError, match="structure_invalid"):
        extract_pdf_text(_one_page(content))


@pytest.mark.parametrize("name", [b"/Fm", b"/Prev", b"/Parent", b"/Length"])
def test_a_form_is_inspected_whatever_it_is_called(name):
    """The object walk stepped over keys named /Parent, /Length and /Prev in every dictionary."""
    cut = _ONE_TEXT_OBJECT[: len(_ONE_TEXT_OBJECT) * 6 // 10]
    with pytest.raises(PdfImportError, match="stream_incomplete"):
        extract_pdf_text(_page_with_form(_OWN_FONT, cut, name=name))
    image = b"q BI /W 1 /H 1 /BPC 8 /CS /G ID \x00 EI Q " + _CLAUSE
    with pytest.raises(PdfImportError, match="image_content"):
        extract_pdf_text(_page_with_form(_OWN_FONT, image, name=name))
    assert "the auditor withdrew its opinion" in extract_pdf_text(_page_with_form(_OWN_FONT, name=name))["text"]


def _two_filters(decode_parms):
    """Two content streams; the second is ASCIIHex inside Flate, with the given /DecodeParms."""
    import zlib

    encoded = zlib.compress(_CLAUSE.hex().encode() + b">")
    return _hand_built([
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, b"<< /Type /Pages /Kids [4 0 R] /Count 1 >>"),
        (3, _HELVETICA),
        (4, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 3 0 R >> >> /Contents [5 0 R 6 0 R] >>"),
        (5, _stream(_SUMMARY)),
        (6, _stream(encoded, b"/Filter [/FlateDecode /ASCIIHexDecode] " + decode_parms)),
    ])


@pytest.mark.parametrize("decode_parms", [b"", b"/DecodeParms [null null] ", b"/DecodeParms [<< >> << >>] "])
def test_filters_with_matching_parameters_are_all_applied(decode_parms):
    text = extract_pdf_text(_two_filters(decode_parms))["text"]
    assert "Summary: no material risks." in text and "the auditor withdrew its opinion" in text


@pytest.mark.parametrize("decode_parms", [
    b"/DecodeParms [null] ", b"/DecodeParms [<< >>] ", b"/DecodeParms << >> ", b"/DecodeParms null ",
    b"/DecodeParms [] ", b"/DecodeParms [null null null] ",
])
def test_filters_and_their_parameters_must_line_up(decode_parms):
    """pypdf pairs the two lists and stops at the shorter, so the second filter was skipped."""
    with pytest.raises(PdfImportError):
        extract_pdf_text(_two_filters(decode_parms))


def _three_pages(second_page, *, kids=b"[4 0 R 6 0 R 8 0 R]", count=3, more=()):
    def page(number, content_id):
        return (b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                b"/Resources << /Font << /F1 3 0 R >> >> /Contents " + str(content_id).encode() + b" 0 R >>")

    def text(words):
        return _stream(b"BT /F1 12 Tf 72 720 Td (" + words + b") Tj ET")

    return _hand_built([
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, b"<< /Type /Pages /Kids " + kids + b" /Count " + str(count).encode() + b" >>"),
        (3, _HELVETICA),
        (4, page(1, 5)), (5, text(b"Page one: summary of terms.")),
        (6, second_page), (7, text(b"Clause 7: the auditor withdrew its opinion.")),
        (8, page(3, 9)), (9, text(b"Page three: signatures.")),
        *more,
    ])


_SECOND_PAGE = (b"<< %s/Parent 2 0 R /MediaBox [0 0 612 792] "
                b"/Resources << /Font << /F1 3 0 R >> >> /Contents 7 0 R >>")
_FILLER = [(10, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font "
                b"<< /F1 3 0 R >> >> /Contents 11 0 R >>"),
           (11, _stream(b"BT /F1 12 Tf 72 720 Td (End of document.) Tj ET"))]


def test_three_ordinary_pages_are_all_read():
    result = extract_pdf_text(_three_pages(_SECOND_PAGE % b"/Type /Page "))
    assert result["page_count"] == 3 and "the auditor withdrew its opinion" in result["text"]


@pytest.mark.parametrize("page_type", [b"/Type /Foo ", b"/Type /page ", b"/Type /Template ", b"/Type /Pages "])
def test_a_page_the_parser_would_skip_cannot_be_replaced_by_a_filler(page_type):
    """pypdf skips a /Kids entry of any other type; one extra page made the total match /Count."""
    crafted = _three_pages(_SECOND_PAGE % page_type, kids=b"[4 0 R 6 0 R 8 0 R 10 0 R]", more=_FILLER)
    with pytest.raises(PdfImportError, match="structure_invalid"):
        extract_pdf_text(crafted)


@pytest.mark.parametrize("kids, count", [
    (b"[4 0 R 6 0 R 8 0 R 8 0 R]", 4),      # the same page listed twice
    (b"[4 0 R 6 0 R 8 0 R]", 2),            # /Count understates the pages beneath it
    (b"[4 0 R 6 0 R 8 0 R]", 4),            # and overstates them
])
def test_a_page_tree_that_does_not_add_up_is_refused(kids, count):
    with pytest.raises(PdfImportError, match="structure_invalid|page_count_mismatch"):
        extract_pdf_text(_three_pages(_SECOND_PAGE % b"/Type /Page ", kids=kids, count=count))


def _nested_tree(inner_type, inner_count):
    """Root -> [page one, an inner node holding the clause page, page three]."""
    inner = (b"<< " + inner_type + b"/Parent 2 0 R /Kids [6 0 R] /Count "
             + str(inner_count).encode() + b" >>")
    second = _SECOND_PAGE.replace(b"/Parent 2 0 R", b"/Parent 12 0 R") % b"/Type /Page "
    return _three_pages(second, kids=b"[4 0 R 12 0 R 8 0 R]", more=[(12, inner)])


def test_pages_under_an_inner_node_are_read():
    result = extract_pdf_text(_nested_tree(b"/Type /Pages ", 1))
    assert result["page_count"] == 3 and "the auditor withdrew its opinion" in result["text"]


def test_an_inner_node_of_another_type_is_not_descended_into():
    """pypdf skips it and everything beneath it; a walk that descended anyway would disagree."""
    with pytest.raises(PdfImportError, match="structure_invalid"):
        extract_pdf_text(_nested_tree(b"/Type /Foo ", 1))


@pytest.mark.parametrize("inner_count", [0, 2])
def test_every_count_in_the_tree_must_be_true_not_only_the_root(inner_count):
    """A viewer that seeks by /Count and a parser that walks /Kids would land on different pages."""
    with pytest.raises(PdfImportError, match="page_count_mismatch"):
        extract_pdf_text(_nested_tree(b"/Type /Pages ", inner_count))


def test_a_page_must_name_the_node_that_lists_it_as_its_parent():
    """Resources are inherited through /Parent; a page pointing elsewhere inherits from elsewhere."""
    elsewhere = [(12, b"<< /Type /Pages /Kids [6 0 R] /Count 1 >>")]
    second = _SECOND_PAGE.replace(b"/Parent 2 0 R", b"/Parent 12 0 R") % b"/Type /Page "
    with pytest.raises(PdfImportError, match="structure_invalid"):
        extract_pdf_text(_three_pages(second, more=elsewhere))


def test_the_parsers_stream_decoder_is_put_back_after_an_extraction():
    from pypdf import filters

    from agora import pdf_worker

    before = filters.decode_stream_data
    pdf_worker._extract(_two_filters(b""))
    assert filters.decode_stream_data is before


# --- Second independent pass: more ways a viewer and the parser read different text ---

def _winansi_page(content):
    return _hand_built([
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, b"<< /Type /Pages /Kids [4 0 R] /Count 1 >>"),
        (3, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"),
        (4, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 3 0 R >> >> /Contents 5 0 R >>"),
        (5, _stream(content)),
    ])


def test_the_hyphen_at_code_0xad_is_kept_as_a_hyphen():
    """It decodes to U+00AD, which was stripped as invisible: "-5,000" imported as "5,000"."""
    content = b"BT /F1 12 Tf 72 720 Td (Net position: \2555,000 USD, non\255binding) Tj ET"
    assert extract_pdf_text(_winansi_page(content))["text"] == (
        "[page 1]\nNet position: -5,000 USD, non-binding\n")


_SHOWN = b"(Clause 7: the auditor withdrew its opinion.)"


@pytest.mark.parametrize("showing", [
    b"0 " + _SHOWN + b" Tj",                       # a viewer shows the clause; pypdf read "0"
    b"(Summary) " + _SHOWN + b" Tj",
    b"0 [" + _SHOWN + b"] TJ",
    b"0 " + _SHOWN + b" '",
    b"9 0 0 " + _SHOWN + b' "',
    _SHOWN + b" Tj\x00",                           # NUL is white space to a viewer
    b"[" + _SHOWN + b" /Name] TJ",
    _SHOWN + b" Tj 1 2 3 Td",
    _SHOWN + b" Tj 9 0 obj",
    _SHOWN + b" Tj /F1 Tf",
    _SHOWN + b" Tj 12 Tj",                         # the right number of operands, the wrong kind
    _SHOWN + b" Tj (1) (2) Td",
])
def test_an_operator_with_the_wrong_operands_or_an_unknown_name_is_refused(showing):
    content = _SUMMARY + b" BT /F1 12 Tf 72 600 Td " + showing + b" ET"
    with pytest.raises(PdfImportError, match="structure_invalid"):
        extract_pdf_text(_one_page(content))


def test_an_extra_name_before_do_is_refused():
    """`/Empty /Body Do`: a viewer runs /Body, pypdf ran /Empty."""
    def page(invocation):
        return _hand_built([
            (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
            (2, b"<< /Type /Pages /Kids [4 0 R] /Count 1 >>"),
            (3, _HELVETICA),
            (4, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font "
                b"<< /F1 3 0 R >> /XObject << /Empty 7 0 R /Body 6 0 R >> >> /Contents 5 0 R >>"),
            (5, _stream(_SUMMARY + b" " + invocation)),
            (6, _stream(_CLAUSE, _FORM + _OWN_FONT)),
            (7, _stream(b"q Q", _FORM + _OWN_FONT)),
        ])

    assert "the auditor withdrew its opinion" in extract_pdf_text(page(b"/Empty Do /Body Do"))["text"]
    with pytest.raises(PdfImportError, match="structure_invalid"):
        extract_pdf_text(page(b"/Empty /Body Do"))


def test_ordinary_operators_are_all_accepted():
    content = (b"q 1 0 0 1 0 0 cm 0.5 w 0 J 0 j 10 M [3 2] 0 d /Perceptual ri 1 i "
               b"0 0 m 10 10 l 1 2 3 4 5 6 c 1 2 3 4 v 1 2 3 4 y h 0 0 5 5 re S "
               b"0 g 0 G 1 0 0 rg 1 0 0 RG 0 0 0 1 k 0 0 0 1 K /DeviceRGB cs /DeviceRGB CS "
               b"1 0 0 sc 1 0 0 SC 1 0 0 scn 1 0 0 SCN n W* n Q "
               b"/Span BMC /P << /MCID 0 >> BDC BT /F1 12 Tf 0 Tc 0 Tw 100 Tz 14 TL 0 Tr 0 Ts "
               b"1 0 0 1 72 720 Tm (one) Tj T* [(t) -20 (wo)] TJ 0 -14 Td (three) ' "
               b'0 0 (four) " 0 -14 TD (five) Tj ET EMC EMC')
    text = extract_pdf_text(_one_page(content))["text"]
    for word in ("one", "two", "three", "four", "five"):
        assert word in text


def _annotated(annotation, more=()):
    return _hand_built([
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, b"<< /Type /Pages /Kids [4 0 R] /Count 1 >>"),
        (3, _HELVETICA),
        (4, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Annots [6 0 R] "
            b"/Resources << /Font << /F1 3 0 R >> >> /Contents 5 0 R >>"),
        (5, _stream(_SUMMARY)),
        (6, annotation),
        *more,
    ])


_APPEARANCE = [(7, _stream(_CLAUSE, _FORM + _OWN_FONT))]
_RECT = b"/Type /Annot /Rect [72 590 500 612] "


def test_a_plain_link_is_not_a_reason_to_refuse():
    link = b"<< " + _RECT + b"/Subtype /Link /A << /S /URI /URI (https://example.test/) >> >>"
    assert "Summary: no material risks." in extract_pdf_text(_annotated(link))["text"]


@pytest.mark.parametrize("annotation, more", [
    (b"<< " + _RECT + b"/Subtype /FreeText /AP << /N 7 0 R >> >>", _APPEARANCE),
    (b"<< " + _RECT + b"/Subtype /Stamp /AP << /N 7 0 R >> >>", _APPEARANCE),
    (b"<< " + _RECT + b"/Subtype /Link /AP << /N 7 0 R >> >>", _APPEARANCE),
    (b"<< " + _RECT + b"/Subtype /Widget /FT /Tx /T (clause) /V (the auditor withdrew) >>", ()),
    (b"<< " + _RECT + b"/Subtype /FreeText /DA (/Helv 12 Tf) /Contents (the auditor withdrew) >>", ()),
    (b"<< " + _RECT + b"/Subtype /Text /Contents (the auditor withdrew) >>", ()),
])
def test_text_drawn_over_the_page_by_an_annotation_is_refused(annotation, more):
    with pytest.raises(PdfImportError, match="unread_content"):
        extract_pdf_text(_annotated(annotation, more))


def _with_resources(resources, content, more=(), fonts=b""):
    return _hand_built([
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, b"<< /Type /Pages /Kids [4 0 R] /Count 1 >>"),
        (3, _HELVETICA),
        (4, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font "
            b"<< /F1 3 0 R " + fonts + b">> " + resources + b" >> /Contents 5 0 R >>"),
        (5, _stream(content)),
        *more,
    ])


def test_a_plain_graphics_state_is_accepted():
    data = _with_resources(b"/ExtGState << /GS1 << /Type /ExtGState /LW 2 /SMask /None >> >>",
                           b"/GS1 gs " + _SUMMARY)
    assert "Summary: no material risks." in extract_pdf_text(data)["text"]


@pytest.mark.parametrize("resources, more", [
    # A font set through `gs`, which pypdf ignores: the viewer showed 1000 and pypdf read 9000.
    (b"/ExtGState << /GS1 << /Type /ExtGState /Font [3 0 R 12] >> >>", ()),
    (b"/ExtGState << /GS1 6 0 R >>", [(6, b"<< /Type /ExtGState /Font [3 0 R 12] >>")]),
    # A soft mask whose Form draws the clause.
    (b"/ExtGState << /GS1 << /Type /ExtGState /SMask << /Type /Mask /S /Luminosity /G 7 0 R >> >> >>",
     _APPEARANCE),
    # A tiling pattern whose cell draws the clause.
    (b"/Pattern << /P1 6 0 R >>",
     [(6, _stream(_CLAUSE, b"/Type /Pattern /PatternType 1 /PaintType 1 /TilingType 1 "
                           b"/BBox [0 0 612 792] /XStep 612 /YStep 792 " + _OWN_FONT))]),
])
def test_text_drawn_through_a_graphics_state_or_pattern_is_refused(resources, more):
    with pytest.raises(PdfImportError, match="unread_content"):
        extract_pdf_text(_with_resources(resources, b"/GS1 gs " + _SUMMARY, more))


def test_a_type3_font_is_refused():
    """Its glyphs are content streams: one "letter" can draw a sentence in another font."""
    glyph = _stream(b"600 0 d0 " + _CLAUSE)
    font = (b"<< /Type /Font /Subtype /Type3 /FontBBox [0 0 600 800] /FontMatrix [0.001 0 0 0.001 0 0] "
            b"/CharProcs << /a 7 0 R >> /Encoding << /Type /Encoding /Differences [97 /a] >> "
            b"/FirstChar 97 /LastChar 97 /Widths [600] " + _OWN_FONT + b">>")
    content = _SUMMARY + b" BT /T3 12 Tf 72 600 Td (a) Tj ET"
    with pytest.raises(PdfImportError, match="unread_content"):
        extract_pdf_text(_with_resources(b"", content, [(6, font), (7, glyph)], fonts=b"/T3 6 0 R "))
