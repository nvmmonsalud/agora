"""The two defects the third independent pass confirmed, fixed as defects (issue #35).

`docs/reviews/2026-12-29-pdf-import-third-pass.md` is the record. These are not a fourth round
of rules against a review: the pass failed and stays failed.
"""

import base64
import hashlib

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
# subset whose character codes are 0x01 to 0x15 and which has no /ToUnicode map.
_SUBSET_FONT_NO_TEXT_MAP = base64.b64decode(
    "JVBERi0xLjQKMSAwIG9iago8PCAvVHlwZSAvQ2F0YWxvZyAvUGFnZXMgMiAwIFIgPj4KZW5kb2JqCjIgMCBvYmoKPDwgL1R5"
    "cGUgL1BhZ2VzIC9LaWRzIFs0IDAgUl0gL0NvdW50IDEgPj4KZW5kb2JqCjMgMCBvYmoKPDwgL1R5cGUgL0ZvbnQgL1N1YnR5"
    "cGUgL1R5cGUxIC9CYXNlRm9udCAvSGVsdmV0aWNhID4+CmVuZG9iago0IDAgb2JqCjw8IC9UeXBlIC9QYWdlIC9QYXJlbnQg"
    "MiAwIFIgL01lZGlhQm94IFswIDAgNjEyIDc5Ml0gL1Jlc291cmNlcyA8PCAvRm9udCA8PCAvRjEgMyAwIFIgL0YyIDYgMCBS"
    "ID4+ID4+IC9Db250ZW50cyA1IDAgUiA+PgplbmRvYmoKNSAwIG9iago8PCAvTGVuZ3RoIDE3NiA+PgpzdHJlYW0KQlQgL0Yx"
    "IDEyIFRmIDcyIDcyMCBUZCAoU3VtbWFyeTogbm8gbWF0ZXJpYWwgcmlza3MuKSBUaiBFVApCVCAvRjIgMTIgVGYgNzIgNjAw"
    "IFRkIDwwNTBCMDYxMjEwMDgwMTAzMDQwMTExMDkwODAxMDYxMjA3MEExMTBEMEYwMTEzMEExMTA5MDcwRjA4MTMwMTBBMTEx"
    "MDAxMEQwRTBBMEMwQTBEMEMwMj4gVGogRVQKZW5kc3RyZWFtCmVuZG9iago2IDAgb2JqCjw8IC9UeXBlIC9Gb250IC9TdWJ0"
    "eXBlIC9UcnVlVHlwZSAvQmFzZUZvbnQgL0FBQUFBQStEZWphVnVTYW5zIC9GaXJzdENoYXIgMSAvTGFzdENoYXIgMTkgL1dp"
    "ZHRocyBbMzE4IDMxOCA2MzYgMzM3IDY5OCA2MTMgNjM1IDYxNSA2MzQgMjc4IDI3OCA2MzQgNjEyIDYzNSA0MTEgNTIxIDM5"
    "MiA2MzQgODE4XSAvRm9udERlc2NyaXB0b3IgNyAwIFIgPj4KZW5kb2JqCjcgMCBvYmoKPDwgL1R5cGUgL0ZvbnREZXNjcmlw"
    "dG9yIC9Gb250TmFtZSAvQUFBQUFBK0RlamFWdVNhbnMgL0ZsYWdzIDQgL0ZvbnRCQm94IFstMTAyMSAtNDYzIDE3OTMgMTIz"
    "Ml0gL0l0YWxpY0FuZ2xlIDAgL0FzY2VudCA5MjggL0Rlc2NlbnQgLTIzNiAvQ2FwSGVpZ2h0IDcyOSAvU3RlbVYgODAgL0Zv"
    "bnRGaWxlMiA4IDAgUiA+PgplbmRvYmoKOCAwIG9iago8PCAvRmlsdGVyIC9GbGF0ZURlY29kZSAvTGVuZ3RoMSAxOTY4IC9M"
    "ZW5ndGggMTMxNyA+PgpzdHJlYW0KeNrlVf9PU1cUP/d9K6JWHn3FLTq1PLV+ZUtLAZ1ToibzW4xmhAyyIOVLJUyCBM10JXOQ"
    "+YWwxAUFv8S0xOBooDbBEVeINqLGYnBfCUbCFo1GOzOc1W1hCr3dua8VXfbD/oDd1/PePbf3nvM553PuvUAAQAfZwMFbxRX2"
    "nZashdk4UgNAkrfv2OsY3bW2CftfAIhQVmovMedt2gIgoQ4ZZTgw1a2rRb0P9bllFbv25MxJxL40gvqWHZXFdoClenSwAvWc"
    "CvuenUKtVIU6Wz8HhQDzDzAFuxLTOV4QJV3CpMTJU6bqpyXJyQb4fzUCw/jyAQUeINNqVIcHBihl4x4AoUwcBMyTwWQkKjF5"
    "+EuRuwOERqziYO7zWnGxZoGDME6/IqhoQRezIaOEBwaYJUGlmpfq6D3RLIbhdVSMaUSdA3ISmCwZmUb9hJIimh2huijQMEki"
    "UBdylD/6jJ6lH5MD5L0Dj8SiwW0FNEhv0SEaLNg2sG4dcZPtpIy439VQOKP3hKWCExJhHvpIlYxKitWS8Q7JlFUb+kidb0vP"
    "sJps6fPVVElnW0mslhQucNtbW3mi2+9fdeGQtz8yRri2Y4Xnc0oD+b+HOavDWVQ91LVwU6S23WHvPX3xUvK+hrS0drN5nPmr"
    "Qn/5kgJJMBP9yda4Gw5DQdNE8x7zxp/2+5d31vRHIdpf0xkJtjU2ejyNjW38ea7g2YinxE7WkgR81tqpsT8U6keJ29+H8Sgw"
    "g+XMNAsRv5IuqwV0mEeMRdg3fm7KN1+XB4uKv/+Q/kGDZOH4XaLzc2cOnezWcwX5gWB6um/REpJFEomBrKE/Xz3W5XMxVnqQ"
    "4xKMwcAiUGUNrRE7VlnLj1Dir6lp8nZ3r/5qd+81rjXyAedyuwKtkYOSEnGVljxmeejFtXvRhsa+wSpr7Pf6sQmFYy2S8lDj"
    "/+UsbQ7+LynPRiYwYJz/wmD8DwxCoY9BiGVqN1qYDNNfYR5zb7awTKmp7M1VH/V2NB3xeo+ESTL9LfyEPiYyfzt0/Xrol77g"
    "w1O0j47QR5i8ZZgjhWRpNdVDc4VWtKxxPG8CFNrjsKBIDKvmjVR3dy/vdN6AaPSGs5PLQo7bmHgiPimxvcROL9C/8LlgJ7++"
    "oBji0fMb0IOMikbnK6FP5zfMXr/kVBta7tlvSJvJdyXL/YHIOQzcUSyK2vrK6D0+iOvN8X2l4ZlNZhGjIiFEs00rG8zFm2ie"
    "7QBLCt+w2ZNfX190dNXVM6O38q/scFyz131e2pHdcfzOt44uYZVvwYKcnOz1Jv2iE/WnzqtqwGbL27pxy7xpc5vqXN5Z8XMj"
    "ExP0VHTFeDMZTbKS8jYxsn2GO8Eqk4+Ik+7fWH3x4uDpgwdFF718ONJSv/mk+0eu8DBZGTs5fMjc+xr3CtYFll2MuYnNNJ/4"
    "GPtn/f41nbt7+8h3pIf7MmJ3uwOtnHOsxesoDvMeDU0u3gI2oZCd7AbrDMJ+RJ1M1Fz/g/tDD+776fDQk6dDQuF4M1/OZKyF"
    "bx4vB+0+4Ar8DM62aSv+hNkJWnh3nv+w7MV39Ob4Jn3epJ9QTUDMJB4/6CroGwB6Onrz+VZ9Xnz8ZVMEZrpBk2FxOni4cxAW"
    "m6FaCIFTVKBKGIEqMRl6uGXQy4T1hfs4pkAPvwH7i6GSVyETx31SA4vwH+01lNUoDhS8A1nFkuMo7HDCO5XDce5TlMtYYVi9"
    "/CcoAdxrOE/A+1a4xu5YDbXC58BiKMPccVjpJzBKEIxcCn6FvwENaunsCmVuZHN0cmVhbQplbmRvYmoKeHJlZgowIDkKMDAw"
    "MDAwMDAwMCA2NTUzNSBmIAowMDAwMDAwMDA5IDAwMDAwIG4gCjAwMDAwMDAwNTggMDAwMDAgbiAKMDAwMDAwMDExNSAwMDAw"
    "MCBuIAowMDAwMDAwMTg1IDAwMDAwIG4gCjAwMDAwMDAzMjEgMDAwMDAgbiAKMDAwMDAwMDU0OCAwMDAwMCBuIAowMDAwMDAw"
    "NzYzIDAwMDAwIG4gCjAwMDAwMDA5NjAgMDAwMDAgbiAKdHJhaWxlcgo8PCAvU2l6ZSA5IC9Sb290IDEgMCBSID4+CnN0YXJ0"
    "eHJlZgoyMzY0CiUlRU9GCg=="
)


def test_the_reviewers_subset_font_document_is_refused():
    """Both readers returned control codes, both were stripped, and the clause was gone."""
    assert hashlib.sha256(_SUBSET_FONT_NO_TEXT_MAP).hexdigest() == (
        "9acd77b4ca0dc3b6e6c6e96a18aa680024ca0b495aca7c3fd2e30549b4e37916")
    with pytest.raises(PdfImportError, match="unread_content"):
        extract_pdf_text(_SUBSET_FONT_NO_TEXT_MAP)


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
