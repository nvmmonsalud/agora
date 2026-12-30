"""The two defects the third independent pass confirmed, fixed as defects (issue #35).

`docs/reviews/2026-12-29-pdf-import-third-pass.md` is the record. These are not a fourth round
of rules against a review: the pass failed and stays failed.
"""

import base64
import hashlib
from pathlib import Path
import re

import pytest

from agora.pdf import PdfImportError, extract_pdf_text
from tests.pdf_corpus import CLAUSE, FORM, OWN_FONT, SUMMARY, page_doc, text_op
from tests.test_pdf_import import _stream

_STAMP = b"<< /Type /Annot /Subtype /Stamp /Rect [0 0 612 792] /F 4 /AP << /N 7 0 R >> >>"
_APPEARANCE = (7, _stream(text_op(CLAUSE, 600), FORM + OWN_FONT))


def _annotated(key, annotation=_STAMP):
    return page_doc(text_op(SUMMARY), page_extra=key + b"[6 0 R] ", more=[(6, annotation), _APPEARANCE])


def test_an_annotation_under_its_ordinary_key_is_refused_by_the_annotation_rule():
    with pytest.raises(PdfImportError, match="unread_content"):
        extract_pdf_text(_annotated(b"/Annots "))


def test_a_nul_after_the_annots_key_no_longer_hides_the_annotation():
    """Finding 1. pypdf read the key as "/Annots\\x00"; poppler read "/Annots" and drew the stamp."""
    with pytest.raises(PdfImportError, match="structure_invalid"):
        extract_pdf_text(_annotated(b"/Annots\x00"))


def test_a_nul_after_the_appearance_key_of_a_link_is_refused():
    link = (b"<< /Type /Annot /Subtype /Link /Rect [0 0 612 792] /F 4 /Border [0 0 0] "
            b"/AP\x00<< /N 7 0 R >> >>")
    with pytest.raises(PdfImportError, match="structure_invalid"):
        extract_pdf_text(_annotated(b"/Annots ", link))


@pytest.mark.parametrize("resources, content, more", [
    # The same byte on the other keys the first worker's rules look for. None was tried by the
    # reviewer; the record says to assume them open.
    (b"/Font << /F1 3 0 R >> /ExtGState\x00<< /GS1 << /Type /ExtGState /Font [3 0 R 12] >> >>",
     b"/GS1 gs " + text_op(SUMMARY), ()),
    (b"/Font << /F1 3 0 R >> /ExtGState << /GS1 << /Type /ExtGState /Font\x00[3 0 R 12] >> >>",
     b"/GS1 gs " + text_op(SUMMARY), ()),
    (b"/Font << /F1 3 0 R >> /ExtGState << /GS1 << /Type /ExtGState "
     b"/SMask\x00<< /Type /Mask /S /Luminosity /G 7 0 R >> >> >>", b"/GS1 gs " + text_op(SUMMARY), [_APPEARANCE]),
    (b"/Font << /F1 3 0 R >> /XObject\x00<< /Fm 7 0 R >>", text_op(SUMMARY), [_APPEARANCE]),
    (b"/Font\x00<< /F1 3 0 R >>", text_op(SUMMARY), ()),
])
def test_a_nul_after_any_key_is_refused(resources, content, more):
    with pytest.raises(PdfImportError, match="structure_invalid"):
        extract_pdf_text(page_doc(content, resources=resources, more=list(more)))


@pytest.mark.parametrize("document", [
    page_doc(text_op(SUMMARY), page_extra=b"/Rotate\x000 "),
    page_doc(text_op(SUMMARY), page_extra=b"/Rotate 0\x00"),
    page_doc(text_op(SUMMARY), page_extra=b"/Annots [\x00] "),
    page_doc(text_op(SUMMARY), resources=b"\x00/Font << /F1 3 0 R >>"),
])
def test_a_nul_between_any_two_tokens_is_refused(document):
    with pytest.raises(PdfImportError, match="structure_invalid"):
        extract_pdf_text(document)


def test_a_nul_inside_a_string_is_data_and_is_accepted():
    document = page_doc(text_op(SUMMARY), page_extra=b"/Note (before\x00after) ")
    assert SUMMARY in extract_pdf_text(document)["text"]


# Finding 2, the reviewer's own document: a page that draws the clause with an embedded TrueType
# subset whose character codes are 0x01 to 0x15 and which has no /ToUnicode map. The review
# record carries it, with its digest, so that the finding can be rebuilt; it is read from there.
_RECORD = Path(__file__).resolve().parents[1] / "docs/reviews/2026-12-29-pdf-import-third-pass.md"


def _recorded_document():
    record = _RECORD.read_text(encoding="utf-8")
    block = re.search(r"base64:\n\n```\n(.*?)\n```", record, re.DOTALL).group(1)
    document = base64.b64decode("".join(block.split()))
    assert hashlib.sha256(document).hexdigest() in record, "the record's document and digest must agree"
    return document


def test_the_reviewers_subset_font_document_is_refused():
    """Both readers returned control codes, both were stripped, and the clause was gone."""
    document = _recorded_document()
    assert document.startswith(b"%PDF-") and b"/FontFile2" in document and b"/ToUnicode" not in document
    with pytest.raises(PdfImportError, match="unread_content"):
        extract_pdf_text(document)


def _second_font(font, shown, more=()):
    return page_doc(text_op(SUMMARY) + b" BT /F2 12 Tf 72 600 Td " + shown + b" Tj ET",
                    resources=b"/Font << /F1 3 0 R /F2 6 0 R >>", more=[(6, font), *more])


_SYMBOLIC = (b"<< /Type /Font /Subtype /TrueType /BaseFont /AAAAAA+Subset /FirstChar %d /LastChar %d "
             b"/Widths [600 600 600 600] /FontDescriptor 7 0 R >>")
_DESCRIPTOR = (7, b"<< /Type /FontDescriptor /FontName /AAAAAA+Subset /Flags 4 /FontBBox [0 0 1000 1000] "
                  b"/ItalicAngle 0 /Ascent 800 /Descent -200 /CapHeight 700 /StemV 80 >>")
_CID_FONT = [
    (7, b"<< /Type /Font /Subtype /CIDFontType2 /BaseFont /AAAAAA+Subset /CIDSystemInfo << /Registry (Adobe) "
        b"/Ordering (Identity) /Supplement 0 >> /FontDescriptor 8 0 R /DW 600 /CIDToGIDMap /Identity >>"),
    (8, _DESCRIPTOR[1]),
]
_TYPE0 = b"<< /Type /Font /Subtype /Type0 /BaseFont /AAAAAA+Subset /Encoding /Identity-H /DescendantFonts [7 0 R] >>"


@pytest.mark.parametrize("document", [
    _second_font(_SYMBOLIC % (1, 4), b"<01020304>", [_DESCRIPTOR]),
    _second_font(_SYMBOLIC % (128, 131), b"<80818283>", [_DESCRIPTOR]),
    _second_font(_TYPE0, b"<0001000200030004>", _CID_FONT),
    _second_font(_TYPE0, b"<0080008100820083>", _CID_FONT),
])
def test_glyph_numbers_with_no_text_map_are_refused_in_either_font_shape(document):
    with pytest.raises(PdfImportError, match="unread_content"):
        extract_pdf_text(document)


def test_the_same_font_shape_with_readable_codes_still_imports():
    document = _second_font(_SYMBOLIC % (65, 68), b"<41424344>", [_DESCRIPTOR])
    assert "ABCD" in extract_pdf_text(document)["text"]
