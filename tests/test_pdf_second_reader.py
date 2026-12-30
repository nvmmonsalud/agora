"""The second reader: PDFium reads what pypdf read, and a disagreement is a refusal."""

import io
import json
import logging
import subprocess
import sys
import warnings

import pytest

from agora import pdf
from agora.pdf import PdfImportError, extract_pdf_text
from tests.pdf_corpus import CLAUSE, FORM, OWN_FONT, SUMMARY, cases, page_doc, text_op
from tests.test_pdf_import import _stream


def pdf_corpus_stream(content):
    return _stream(content, FORM + OWN_FONT)

CASES = {label: (document, shown) for label, document, shown in cases()}

# Read by pypdf with every rule of the first worker taken away, each of these loses text a viewer
# shows. The second reader refuses every one with no rule written for it.
CAUGHT_ALONE = frozenset({
    'review 1, forms: A: form without /Resources',
    'review 1, forms: B: form with empty /Resources << >>',
    'review 1, forms: B2: form with /Resources null',
    'review 1, forms: B3: form /Resources only ProcSet',
    'review 1, decode parameters: [Flate ASCIIHex] noEOD /DecodeParms []',
    'review 1, decode parameters, spaced hex: D (array): [Flate ASCIIHex] /DecodeParms [null]',
    'review 1, decode parameters, spaced hex: D (form):  [Flate ASCIIHex] /DecodeParms [null]',
    'review 1, decode parameters, spaced hex: D (array): [Flate ASCIIHex] /DecodeParms [<< >>]',
    'review 1, decode parameters, spaced hex: D (form):  [Flate ASCIIHex] /DecodeParms [<< >>]',
    'review 1, decode parameters, spaced hex: D (array): [Flate ASCIIHex] /DecodeParms << >>',
    'review 1, decode parameters, spaced hex: D (form):  [Flate ASCIIHex] /DecodeParms << >>',
    'review 1, decode parameters, spaced hex: D (array): [Flate ASCIIHex] /DecodeParms null',
    'review 1, decode parameters, spaced hex: D (form):  [Flate ASCIIHex] /DecodeParms null',
    'review 1, decode parameters, spaced hex: D (form):  [Flate ASCIIHex] /DecodeParms []',
    'review 1, page tree: E: page 2 has /Type /Foo; Count 3, no filler',
    'review 1, page tree: E: page 2 has /Type /Foo; Count 3 + filler kid',
    'review 1, page tree: E: page 2 has /Type /page; Count 3, no filler',
    'review 1, page tree: E: page 2 has /Type /page; Count 3 + filler kid',
    'review 1, page tree: E: page 2 has /Type /Template; Count 3, no filler',
    'review 1, page tree: E: page 2 has /Type /Template; Count 3 + filler kid',
    'review 1, page tree: E: page 2 has /Type /Pages (no Kids); Count 3, no filler',
    'review 1, page tree: E: page 2 has /Type /Pages (no Kids); Count 3 + filler kid',
    'review 1, page tree: E: page 2 has /Type (Page) string; Count 3, no filler',
    'review 1, page tree: E: page 2 has /Type (Page) string; Count 3 + filler kid',
    'review 1, page tree: E: page 2 has /Type null; Count 3, no filler',
    'review 1, page tree: E: page 2 has /Type null; Count 3 + filler kid',
    'review 2: tj_extra_number',
    'review 2: tj_two_strings',
    'review 2: TJ_extra_number',
    'review 2: quote_extra',
    'review 2: dquote_extra',
    'review 2: do_extra_name',
    'review 2: nul_glued_ops',
    'review 2: nul_glued_ops2',
    'review 2: nul_after_tj',
    'review 2: nul_after_do',
    'review 2: tu_all_empty',
    'review 2: gs_font_switch_alters',
    'review 2: type0_adobe_japan1',
    'review 2: font_null',
    'review 2: font_int',
})

# The second reader reads these exactly as pypdf does, so it cannot object. Every reader salvages
# the same prefix of a cut stream, and PDFium reads page content only: no annotation, soft mask,
# pattern cell or Type 3 glyph. A rule in the first worker is the only thing that refuses each.
BLIND_BUT_RULED = frozenset({
    'review 1, object walk: form /Fm: content cut inside its text object (60%)',
    'review 1, object walk: form /Prev: content cut inside its text object (60%)',
    'review 1, object walk: form /Parent: content cut inside its text object (60%)',
    'review 1, object walk: form /Length: content cut inside its text object (60%)',
    'review 1, object walk: form via off-tree /Parent resources: cut inside text object',
    'review 1, page tree: page 2 /Type /Pages with empty Kids + own Contents; filler',
    'review 1, shapes: cut flate, filter /#46lateDecode',
    'review 1, shapes: cut flate, filter [/FlateDecode]',
    'review 1, shapes: cut flate, filter indirect name',
    'review 2: annot_freetext_ap',
    'review 2: annot_stamp_ap',
    'review 2: annot_square_ap',
    'review 2: annot_link_ap',
    'review 2: annot_widget_ap',
    'review 2: annot_widget_value_noap',
    'review 2: annot_freetext_noap',
    'review 2: tiling_pattern_text',
    'review 2: type3_glyph_text',
    'review 2: smask_form',
    'review 2: smask_visible',
})


def _read_without_rules(document):
    """pypdf's own text for each page, laid out as the first worker lays it out."""
    from pypdf import PdfReader

    from agora.pdf_worker import _page_text_lines

    logging.disable(logging.CRITICAL)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            lines, markers = [], []
            for number, page in enumerate(PdfReader(io.BytesIO(document), strict=False).pages, start=1):
                markers.append(len(lines))
                lines.append(f"[page {number}]")
                lines.extend(_page_text_lines(page.extract_text() or ""))
    finally:
        logging.disable(logging.NOTSET)
    return lines, markers


@pytest.mark.parametrize("label", sorted(CAUGHT_ALONE))
def test_the_second_reader_refuses_on_its_own(label):
    document, shown = CASES[label]
    lines, markers = _read_without_rules(document)
    assert not all(line in "\n".join(lines) for line in shown), "pypdf alone must lose text here"
    with pytest.raises(PdfImportError, match="readers_disagree|second_reader_failed"):
        pdf._cross_check(lines, markers, pdf._second_reading(document))


@pytest.mark.parametrize("label", sorted(BLIND_BUT_RULED))
def test_what_the_second_reader_cannot_see_is_refused_by_a_rule(label):
    document, shown = CASES[label]
    lines, markers = _read_without_rules(document)
    assert not all(line in "\n".join(lines) for line in shown)
    pdf._cross_check(lines, markers, pdf._second_reading(document))   # the two readers agree
    with pytest.raises(PdfImportError) as refusal:
        extract_pdf_text(document)
    assert str(refusal.value) not in ("readers_disagree", "second_reader_failed")


@pytest.mark.parametrize("label, reason", [
    # A Japanese CID font pypdf reads as "'FFEVF 64%" and control codes for "Fee due: 10,000 USD".
    # Only the second reader refused it at first; the first now refuses the control codes itself.
    ("review 2: type0_adobe_japan1", "unread_content"),
    # Fonts pypdf cannot decode, which it returned as runs of U+FFFD.
    ("review 2: font_null", "readers_disagree"),
    ("review 2: font_int", "readers_disagree"),
    # An empty /ToUnicode map: pypdf read nothing, PDFium fell back to the font's encoding.
    ("review 2: tu_all_empty", "readers_disagree"),
    # Text the page hides and pypdf would hand to a model: size zero, a zero text matrix.
    ("review 2: font_size_0", "readers_disagree"),
    ("review 2: tm_zero_scale", "readers_disagree"),
])
def test_documents_the_rules_of_2026_12_27_let_through(label, reason):
    with pytest.raises(PdfImportError, match=reason):
        extract_pdf_text(CASES[label][0])


@pytest.mark.parametrize("second_drawing", [
    text_op("Bold heading"),
    b"BT /F1 12 Tf 72.3 720 Td (Bold heading) Tj ET",
])
def test_text_overprinted_to_look_bold_is_refused(second_drawing):
    """A known cost, kept visible: PDFium keeps one copy of overprinted text and pypdf keeps two.

    A viewer shows the heading once, so nothing is lost by the import pypdf would make. The
    readers still disagree, and a disagreement is not second-guessed.
    """
    with pytest.raises(PdfImportError, match="readers_disagree"):
        extract_pdf_text(page_doc(text_op("Bold heading") + b" " + second_drawing))
    assert "Bold heading\nBold heading" in extract_pdf_text(
        page_doc(text_op("Bold heading") + b" " + text_op("Bold heading", 700)))["text"]


def _keys(*texts):
    return [pdf._visible_characters(text) for text in texts]


def test_readers_may_differ_in_layout_and_nothing_else():
    first, second = _keys("Net position: -5,000 USD,\nnon-binding. \ufb01ne",
                          "non-binding.\r\nNet  position:\u00a0-5,000 USD, fine\ufffe\x02")
    assert first == second
    escaped, plain = _keys("\\[page 2]", "[page 2]")
    assert escaped == plain
    soft, hyphen = _keys("non\u00adbinding", "non-binding")
    assert soft == hyphen


@pytest.mark.parametrize("first, second", [
    ("Fee due: 1000 USD", "Fee due: 9000 USD"),
    ("Net position: 5,000", "Net position: -5,000"),
    ("Summary.", "Summary. Clause 7."),
    ("Total", "Tota1"),
])
def test_a_missing_or_different_character_is_a_disagreement(first, second):
    one, two = _keys(first, second)
    assert one != two


def test_pages_are_compared_one_by_one():
    lines, markers = ["[page 1]", "alpha", "[page 2]", "beta"], [0, 2]
    pdf._cross_check(lines, markers, ["alpha", "beta"])
    for second in (["alpha"], ["alpha", "beta", "gamma"], ["beta", "alpha"], ["alpha beta", ""]):
        with pytest.raises(PdfImportError, match="readers_disagree"):
            pdf._cross_check(lines, markers, second)


def _second_worker_answers(monkeypatch, answer):
    real = subprocess.run

    def run(command, *args, **kwargs):
        if "agora.pdf_second_worker" in command:
            return answer(command, *args, **kwargs)
        return real(command, *args, **kwargs)

    monkeypatch.setattr(subprocess, "run", run)


def _expired(command, *_args, **kwargs):
    raise subprocess.TimeoutExpired(command, kwargs["timeout"])


@pytest.mark.parametrize("answer", [
    lambda *_a, **_k: subprocess.CompletedProcess([], 1, b""),
    # A worker that failed is not believed even if it left a well-formed answer behind.
    lambda *_a, **_k: subprocess.CompletedProcess([], 1, json.dumps({
        "pages": [SUMMARY], "sha256": __import__("hashlib").sha256(page_doc(text_op(SUMMARY))).hexdigest()}).encode()),
    lambda *_a, **_k: subprocess.CompletedProcess([], 0, b"not json"),
    lambda *_a, **_k: subprocess.CompletedProcess([], 0, json.dumps({"pages": ["x"]}).encode()),
    lambda *_a, **_k: subprocess.CompletedProcess([], 0, json.dumps({"pages": ["x"], "sha256": "0" * 64}).encode()),
    lambda *_a, **_k: subprocess.CompletedProcess([], 0, json.dumps({"pages": "x", "sha256": ""}).encode()),
    _expired,
])
def test_a_second_reader_that_does_not_answer_properly_is_a_refusal(monkeypatch, answer):
    """Fail closed: a document only one reader could read has not been read twice."""
    _second_worker_answers(monkeypatch, answer)
    with pytest.raises(PdfImportError, match="second_reader_failed"):
        extract_pdf_text(page_doc(text_op(SUMMARY)))


def test_a_reply_for_other_bytes_or_with_a_page_that_is_not_text_is_a_refusal(monkeypatch):
    import hashlib

    document = page_doc(text_op(SUMMARY))
    digest = hashlib.sha256(document).hexdigest()
    _second_worker_answers(monkeypatch, lambda *_a, **_k: subprocess.CompletedProcess(
        [], 0, json.dumps({"pages": [5], "sha256": digest}).encode()))
    with pytest.raises(PdfImportError, match="second_reader_failed"):
        extract_pdf_text(document)


def test_the_second_worker_is_started_as_bare_as_the_first(monkeypatch):
    seen = []
    real = subprocess.run

    def run(command, *args, **kwargs):
        seen.append((command, kwargs))
        return real(command, *args, **kwargs)

    monkeypatch.setattr(subprocess, "run", run)
    extract_pdf_text(page_doc(text_op(SUMMARY) + b" " + text_op(CLAUSE, 600)))
    assert [command[-1] for command, _ in seen] == ["agora.pdf_worker", "agora.pdf_second_worker"]
    for command, kwargs in seen:
        assert command[:4] == [sys.executable, "-B", "-s", "-m"]
        assert kwargs["env"] == {} and kwargs["timeout"] == pdf._PDF_TIMEOUT_SECONDS
        assert kwargs["stderr"] == subprocess.DEVNULL


def test_the_second_reader_is_not_started_for_a_document_the_first_refused(monkeypatch):
    seen = []
    real = subprocess.run

    def run(command, *args, **kwargs):
        seen.append(command[-1])
        return real(command, *args, **kwargs)

    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(PdfImportError, match="unread_content"):
        extract_pdf_text(CASES["review 2: annot_stamp_ap"][0])
    assert seen == ["agora.pdf_worker"]


def test_the_second_worker_cannot_write_a_file(tmp_path):
    target = tmp_path / "written"
    program = (
        "import sys\n"
        "from agora import pdf_second_worker\n"
        "pdf_second_worker._restrict()\n"
        "with open(sys.argv[1], 'wb') as handle:\n"
        "    handle.write(b'x' * 4096)\n"
    )
    completed = subprocess.run([sys.executable, "-B", "-c", program, str(target)],
                               capture_output=True, timeout=30, check=False)
    assert completed.returncode != 0
    assert not target.exists() or target.stat().st_size == 0


def test_the_second_worker_answers_with_each_pages_text_and_the_input_digest():
    import hashlib

    document = page_doc(text_op(SUMMARY) + b" " + text_op(CLAUSE, 600))
    completed = subprocess.run([sys.executable, "-B", "-s", "-m", "agora.pdf_second_worker"],
                               input=document, capture_output=True, timeout=30, check=False, env={})
    reply = json.loads(completed.stdout)
    assert set(reply) == {"pages", "sha256"} and reply["sha256"] == hashlib.sha256(document).hexdigest()
    assert len(reply["pages"]) == 1 and SUMMARY in reply["pages"][0] and CLAUSE in reply["pages"][0]


def _second_worker(payload):
    return subprocess.run([sys.executable, "-B", "-s", "-m", "agora.pdf_second_worker"],
                          input=payload, capture_output=True, timeout=30, check=False, env={})


@pytest.mark.parametrize("payload", [b"", b"%PDF-1.7\nnot a document\n"])
def test_the_second_worker_says_nothing_about_bytes_it_cannot_read(payload):
    completed = _second_worker(payload)
    assert completed.returncode != 0 and completed.stdout == b"" and completed.stderr == b""


def test_the_second_worker_does_not_read_a_document_over_the_size_limit():
    """Well formed and too long. The worker reads a bounded number of bytes and no more."""
    # The padding comes last, so the page itself is intact in the bytes the worker reads.
    padded = page_doc(text_op(SUMMARY), more=[(6, _stream(b"x" * pdf.MAX_PDF_BYTES))])
    assert len(padded) > pdf.MAX_PDF_BYTES
    assert _second_worker(padded).returncode != 0
    assert _second_worker(page_doc(text_op("x" * 2000))).returncode == 0


def test_the_second_worker_stops_at_far_more_text_than_a_first_reading_can_hold():
    # Sixty lines in the Form, each at its own height, and each invocation moved aside: PDFium
    # keeps one copy of text drawn twice in the same place.
    form = (6, pdf_corpus_stream(b" ".join(text_op("X" * 90, 12 * row) for row in range(60))))

    def invoking(times):
        drawn = b" ".join(b"q 1 0 0 1 %d 0 cm /Fm Do Q" % (700 * copy) for copy in range(times))
        return page_doc(text_op(SUMMARY) + b" " + drawn,
                        resources=b"/Font << /F1 3 0 R >> /XObject << /Fm 6 0 R >>", more=[form])

    assert _second_worker(invoking(2)).returncode == 0
    assert _second_worker(invoking(14)).returncode != 0


def test_the_second_worker_runs_under_the_first_workers_limits_and_one_more():
    program = (
        "import json, resource\n"
        "from agora import pdf_second_worker\n"
        "pdf_second_worker._restrict()\n"
        "names = ('RLIMIT_AS', 'RLIMIT_CPU', 'RLIMIT_CORE', 'RLIMIT_FSIZE')\n"
        "print(json.dumps({name: resource.getrlimit(getattr(resource, name))[0] for name in names}))\n"
    )
    completed = subprocess.run([sys.executable, "-B", "-c", program], capture_output=True, timeout=30, check=False)
    limits = json.loads(completed.stdout)
    assert limits["RLIMIT_CORE"] == 0 and limits["RLIMIT_FSIZE"] == 0
    assert 0 < limits["RLIMIT_CPU"] <= 5 and 0 < limits["RLIMIT_AS"] <= 1024 ** 3
