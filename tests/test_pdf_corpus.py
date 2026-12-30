"""One property over every document two independent reviews wrote to break it (issue #35).

An import is refused, or it returns all of the text a viewer shows. It never returns part.
"""

import pytest

from agora.pdf import PdfImportError, extract_pdf_text
from tests.pdf_corpus import cases

CASES = cases()

# These must import, with every line a viewer shows. Refusing one of them is a regression too.
READ_WHOLE = frozenset({
    'review 1, forms: control: form with own /Resources',
    'review 1, object walk: form /Fm: intact',
    'review 1, object walk: form /Prev: intact',
    'review 1, object walk: form /Parent: intact',
    'review 1, object walk: form /Length: intact',
    'review 1, decode parameters: control: [Flate ASCIIHex], no DecodeParms',
    'review 1, decode parameters: control: [ASCIIHex Flate], no DecodeParms',
    'review 1, decode parameters: control: Flate, DecodeParms <<>>',
    'review 1, decode parameters: Flate /DecodeParms [null]',
    'review 1, decode parameters: Flate /DecodeParms [<< >>]',
    'review 1, decode parameters: Flate /DecodeParms << >>',
    'review 1, decode parameters: Flate /DecodeParms null',
    'review 1, page tree: control: 3 pages',
    'review 1, page tree: E: page 2 has no /Type; Count 3, no filler',
    'review 1, shapes: plain, two BT/ET objects',
    'review 1, shapes: flate',
    'review 1, shapes: flate + trailing CR LF',
    'review 1, shapes: flate, /DecodeParms null',
    'review 1, shapes: flate, /Predictor 1',
    'review 1, shapes: [ASCII85 Flate]',
    'review 1, shapes: q/Q wrapped, marked content',
    'review 1, shapes: text object spanning two content-array elements',
    'review 1, shapes: empty second content element',
    'review 1, shapes: two concatenated zlib streams',
    'review 1, writer: pypdf PdfWriter output, compress=False',
    'review 1, writer: pypdf PdfWriter output, compress=True',
    'review 2: control',
    'review 2: do_control',
    'review 2: annot_plain_link',
    'review 2: ocg_on',
    'review 2: ocg_off',
    'review 2: form_oc_off',
    'review 2: tu_control_identity',
    'review 2: diff_agl_names_lowcodes',
    'review 2: diff_uniXXXX_lowcodes',
    'review 2: diff_uXXXX_lowcodes',
    'review 2: diff_uniXXXX_c1codes',
    'review 2: diff_uniXXXX_printable',
    'review 2: diff_digit_drop',
    'review 2: diff_digit_drop_zero',
    'review 2: winansi_c1_punct',
    'review 2: macroman_hi',
    'review 2: pdfdoc_enc_std_hi',
    'review 2: winansi_AD_minus',
    'review 2: type0_identity_tounicode',
    'review 2: type0_identity_no_tounicode',
    'review 2: type0_named_cmap_enc',
    'review 2: render_mode_3',
    'review 2: render_mode_7',
    'review 2: font_empty_dict',
    'review 2: font_no_subtype',
    'review 2: font_enc_int',
    'review 2: font_truetype_symbolic',
    'review 2: font_mmtype1',
    'review 2: font_symbol',
    'review 2: font_zapf',
})

# Two cases left these lists on 2026-12-29, when text that reads as control codes became a
# refusal: `tu_all_control` was a gap here, and `std_enc_c1` (undefined codes of the standard
# encoding, which a viewer draws as nothing) was read whole. Both are refused now.
#
# Outside the property, by the plan of 2026-12-29: the page draws the clause and the font's
# /ToUnicode map says something else, so every text extractor reads what the map says. Listed
# so that each stays a known, asserted gap and cannot become a silent one.
TEXT_LAYER_GAPS = frozenset({
    'review 2: tu_all_space',
    'review 2: tu_all_zwsp_Cf',
    'review 2: tu_all_nonchar',
    'review 2: tu_all_softhyphen',
    'review 2: tu_digit_swap',
})


def _outcome(document, shown):
    try:
        text = extract_pdf_text(document)["text"]
    except PdfImportError:
        return "refused"
    return "whole" if all(line in text for line in shown) else "part"


def test_the_corpus_is_the_one_the_lists_describe():
    labels = {label for label, _, _ in CASES}
    assert len(CASES) == 166
    assert READ_WHOLE <= labels and TEXT_LAYER_GAPS <= labels and not READ_WHOLE & TEXT_LAYER_GAPS


@pytest.mark.parametrize("label, document, shown", CASES, ids=[label for label, _, _ in CASES])
def test_a_document_is_refused_or_read_whole_never_in_part(label, document, shown):
    outcome = _outcome(document, shown)
    if label in READ_WHOLE:
        assert outcome == "whole"
    elif label in TEXT_LAYER_GAPS:
        assert outcome == "part", "this gap has closed or changed: move the case out of the list"
    else:
        assert outcome == "refused"
