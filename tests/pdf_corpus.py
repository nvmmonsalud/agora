"""Documents a viewer reads whole that a text extractor may read in part (issue #35).

These are the reproductions written by two independent review passes on 2026-12-27, kept as
builders so the documents are made in the test and no binary is committed. Each case carries
the text a standard viewer shows. `tests/test_pdf_corpus.py` holds the one property they all
serve: an import is refused or returns all of that text, never part of it.

The builders are the reviewers' own and are deliberately left close to how they were written,
so a case here can be traced to the finding it came from.
"""

import base64
import io
import unicodedata
import zlib

from tests.test_pdf_import import _FORM, _HELVETICA, _hand_built, _stream

SUMMARY = "Summary: no material risks."
CLAUSE = "Clause 7: the auditor withdrew its opinion."
FORM = _FORM
OWN_FONT = b"/Resources << /Font << /F1 3 0 R >> >> "
CATALOG = (1, b"<< /Type /Catalog /Pages 2 0 R >>")
ONE_PAGE_TREE = (2, b"<< /Type /Pages /Kids [4 0 R] /Count 1 >>")


def text_op(words, y=720, font=b"/F1"):
    return b"BT " + font + b" 12 Tf 72 " + str(y).encode() + b" Td (" + words.encode() + b") Tj ET"


def base(page_extra_resources=b"", contents=b"5 0 R", objs=(), page_extra=b"", pages=None, root=None):
    return _hand_built([
        (1, root or b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, pages or b"<< /Type /Pages /Kids [4 0 R] /Count 1 >>"),
        (3, _HELVETICA),
        (4, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> "
            + page_extra_resources + b" >> /Contents " + contents + b" " + page_extra + b">>"),
        *objs,
    ])


def page_doc(content, *, resources=b"/Font << /F1 3 0 R >>", more=(), page_extra=b"", font=_HELVETICA,
             stream_extra=b""):
    return _hand_built([
        CATALOG, ONE_PAGE_TREE, (3, font),
        (4, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << " + resources
            + b" >> /Contents 5 0 R " + page_extra + b">>"),
        (5, _stream(content, stream_extra)),
        *more,
    ])


def _a1_forms(run):
    W = [SUMMARY, CLAUSE]
    page = text_op(SUMMARY) + b" /Fm Do"
    form_body = text_op(CLAUSE, 600)

    # control: form with its own resources
    run("control: form with own /Resources", base(b"/XObject << /Fm 6 0 R >>", objs=[
        (5, _stream(page)), (6, _stream(form_body, FORM + b"/Resources << /Font << /F1 3 0 R >> >> "))]), W)
    # A: form with no /Resources (legacy: uses the page's)
    run("A: form without /Resources", base(b"/XObject << /Fm 6 0 R >>", objs=[
        (5, _stream(page)), (6, _stream(form_body, FORM))]), W)
    run("B: form with empty /Resources << >>", base(b"/XObject << /Fm 6 0 R >>", objs=[
        (5, _stream(page)), (6, _stream(form_body, FORM + b"/Resources << >> "))]), W)
    run("B2: form with /Resources null", base(b"/XObject << /Fm 6 0 R >>", objs=[
        (5, _stream(page)), (6, _stream(form_body, FORM + b"/Resources null "))]), W)
    run("B3: form /Resources only ProcSet", base(b"/XObject << /Fm 6 0 R >>", objs=[
        (5, _stream(page)), (6, _stream(form_body, FORM + b"/Resources << /ProcSet [/PDF /Text] >> "))]), W)

def _a2_walk(run):
    RES = b"/Resources << /Font << /F1 3 0 R >> >> "
    lines = [f"Line {i:02d} of the agreement text." for i in range(1, 31)]
    W = [SUMMARY] + lines
    one_bt = b"BT /F1 9 Tf 40 700 Td " + b" 0 -12 Td ".join(b"(" + l.encode() + b") Tj" for l in lines) + b" ET"
    cut = one_bt[: len(one_bt) * 6 // 10]

    for name in (b"/Fm", b"/Prev", b"/Parent", b"/Length"):
        page = text_op(SUMMARY) + b" " + name + b" Do"
        run(f"form {name.decode()}: intact", base(b"/XObject << " + name + b" 6 0 R >>", objs=[
            (5, _stream(page)), (6, _stream(one_bt, FORM + RES))]), W)
        run(f"form {name.decode()}: content cut inside its text object (60%)", base(b"/XObject << " + name + b" 6 0 R >>", objs=[
            (5, _stream(page)), (6, _stream(cut, FORM + RES))]), W)

    # inline image inside a form named /Prev (image_content bypass - separate property)
    img = b"BI /W 1 /H 1 /BPC 8 /CS /G ID \x00 EI "
    for name in (b"/Fm", b"/Prev"):
        page = text_op(SUMMARY) + b" " + name + b" Do"
        run(f"form {name.decode()}: inline image inside", base(b"/XObject << " + name + b" 6 0 R >>", objs=[
            (5, _stream(page)), (6, _stream(img + text_op(CLAUSE, 600), FORM + RES))]), [SUMMARY, CLAUSE])

    # Form reachable only through a page's /Parent that is not in the tree walked from the root
    page = text_op(SUMMARY) + b" /Fm Do"
    d = _hand_built([
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, b"<< /Type /Pages /Kids [4 0 R] /Count 1 >>"),
        (3, _HELVETICA),
        (4, b"<< /Type /Page /Parent 7 0 R /MediaBox [0 0 612 792] /Contents 5 0 R >>"),
        (5, _stream(page)),
        (6, _stream(cut, FORM + RES)),
        (7, b"<< /Type /Pages /Kids [4 0 R] /Count 1 /Resources << /Font << /F1 3 0 R >> /XObject << /Fm 6 0 R >> >> >>"),
    ])
    run("form via off-tree /Parent resources: cut inside text object", d, W)

def _a3_parms(run):
    W = [SUMMARY, CLAUSE]
    clause = text_op(CLAUSE, 600)
    hexed = clause.hex().upper().encode()          # no EOD marker needed by viewers? add '>' variants below
    flate_of_hex = zlib.compress(hexed + b">")
    flate_of_hex_noeod = zlib.compress(hexed)
    hex_of_flate = zlib.compress(clause).hex().encode() + b">"

    def two(second_stream):
        return base(contents=b"[5 0 R 6 0 R]", objs=[(5, _stream(text_op(SUMMARY))), (6, second_stream)])

    # controls
    run("control: [Flate ASCIIHex], no DecodeParms", two(_stream(flate_of_hex, b"/Filter [/FlateDecode /ASCIIHexDecode] ")), W)
    run("control: [ASCIIHex Flate], no DecodeParms", two(_stream(hex_of_flate, b"/Filter [/ASCIIHexDecode /FlateDecode] ")), W)
    run("control: Flate, DecodeParms <<>>", two(_stream(zlib.compress(clause), b"/Filter /FlateDecode /DecodeParms << >> ")), W)

    # attacks: DecodeParms shorter than Filter
    for parms in (b"[null]", b"[<< >>]", b"<< >>", b"null", b"[]", b"7 0 R"):
        for label, payload, filt in (
            ("[Flate ASCIIHex]", flate_of_hex, b"[/FlateDecode /ASCIIHexDecode]"),
            ("[Flate ASCIIHex] noEOD", flate_of_hex_noeod, b"[/FlateDecode /ASCIIHexDecode]"),
            ("[ASCIIHex Flate]", hex_of_flate, b"[/ASCIIHexDecode /FlateDecode]"),
            ("Flate", zlib.compress(clause), b"/FlateDecode"),
        ):
            objs = [(5, _stream(text_op(SUMMARY))), (6, _stream(payload, b"/Filter " + filt + b" /DecodeParms " + parms + b" "))]
            if parms == b"7 0 R":
                objs.append((7, b"[null]"))
            d = base(contents=b"[5 0 R 6 0 R]", objs=objs)
            safe = (label + "_" + parms.decode()).replace(" ", "").replace("[", "L").replace("]", "J").replace("<", "").replace(">", "")
            run(f"{label} /DecodeParms {parms.decode()}", d, W)

def _a3b_parms(run):
    W = [SUMMARY, CLAUSE]
    clause = text_op(CLAUSE, 600)
    spaced = " ".join(f"{b:02X}" for b in clause).encode()      # ASCIIHex, whitespace between pairs, no EOD
    payload = zlib.compress(spaced)
    F = b"/Filter [/FlateDecode /ASCIIHexDecode] "

    def two(dict_extra, objs=()):
        return base(contents=b"[5 0 R 6 0 R]", objs=[(5, _stream(text_op(SUMMARY))), (6, _stream(payload, dict_extra)), *objs])
    def as_form(dict_extra):
        return base(b"/XObject << /Fm 6 0 R >>", objs=[
            (5, _stream(text_op(SUMMARY) + b" /Fm Do")),
            (6, _stream(payload, FORM + b"/Resources << /Font << /F1 3 0 R >> >> " + dict_extra))])

    run("control (array): [Flate ASCIIHex] spaced hex, no DecodeParms", two(F), W)
    run("control (form):  [Flate ASCIIHex] spaced hex, no DecodeParms", as_form(F), W)
    for parms in (b"[null]", b"[<< >>]", b"<< >>", b"null", b"[]"):
        tag = parms.decode().replace(" ", "").replace("[", "L").replace("]", "J").replace("<", "d").replace(">", "")
        run(f"D (array): [Flate ASCIIHex] /DecodeParms {parms.decode()}", two(F + b"/DecodeParms " + parms + b" "), W)
        run(f"D (form):  [Flate ASCIIHex] /DecodeParms {parms.decode()}", as_form(F + b"/DecodeParms " + parms + b" "), W)

def _a4_tree(run):
    P1, P2, P3, FILL = "Page one: summary of terms.", CLAUSE, "Page three: signatures.", "End of document."
    W = [P1, P2, P3]
    def pg(content, typ=b"/Type /Page ", parent=b"2 0 R", extra=b""):
        return (b"<< " + typ + b"/Parent " + parent + b" /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents "
                + content + b" " + extra + b">>")
    def doc(kids, count, typ2=b"/Type /Page ", more=(), extra2=b""):
        return _hand_built([
            (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
            (2, b"<< /Type /Pages /Kids [" + kids + b"] /Count " + str(count).encode() + b" >>"),
            (3, _HELVETICA),
            (4, pg(b"10 0 R")), (5, pg(b"11 0 R", typ2, extra=extra2)), (6, pg(b"12 0 R")), (7, pg(b"13 0 R")),
            (10, _stream(text_op(P1))), (11, _stream(text_op(P2))), (12, _stream(text_op(P3))), (13, _stream(text_op(FILL))),
            *more,
        ])
    run("control: 3 pages", doc(b"4 0 R 5 0 R 6 0 R", 3), W)
    for label, typ in (("/Type /Foo", b"/Type /Foo "), ("/Type /page", b"/Type /page "), ("/Type /Template", b"/Type /Template "),
                       ("/Type /Pages (no Kids)", b"/Type /Pages "), ("/Type (Page) string", b"/Type (Page) "), ("/Type null", b"/Type null "),
                       ("no /Type", b"")):
        run(f"E: page 2 has {label}; Count 3, no filler", doc(b"4 0 R 5 0 R 6 0 R", 3, typ), W)
        tag = label.replace("/", "").replace(" ", "_").replace("(", "").replace(")", "")
        run(f"E: page 2 has {label}; Count 3 + filler kid", doc(b"4 0 R 5 0 R 6 0 R 7 0 R", 3, typ), W)
    # null / empty-dict kids
    run("kid null in the middle, Count 3", doc(b"4 0 R null 5 0 R 6 0 R", 3), W)
    run("page 2 /Type /Pages with empty Kids + own Contents; filler", doc(b"4 0 R 5 0 R 6 0 R 7 0 R", 3, b"/Type /Pages ", extra2=b"/Kids [] "), W)

def _a5_shapes(run):
    A, B = "First ordinary line.", "Second ordinary line."
    W = [A, B]
    two_bt = text_op(A) + b"\n" + text_op(B, 700)
    z = zlib.compress(two_bt)
    def one(stream): return base(objs=[(5, stream)])
    run("plain, two BT/ET objects", one(_stream(two_bt)), W)
    run("flate", one(_stream(z, b"/Filter /FlateDecode ")), W)
    run("flate + trailing CR LF", one(_stream(z + b"\r\n", b"/Filter /FlateDecode ")), W)
    run("flate, /DecodeParms null", one(_stream(z, b"/Filter /FlateDecode /DecodeParms null ")), W)
    run("flate, /Predictor 1", one(_stream(z, b"/Filter /FlateDecode /DecodeParms << /Predictor 1 >> ")), W)
    run("[ASCII85 Flate]", one(_stream(base64.a85encode(z) + b"~>", b"/Filter [/ASCII85Decode /FlateDecode] ")), W)
    run("q/Q wrapped, marked content", one(_stream(b"q /P << /MCID 0 >> BDC " + two_bt + b" EMC Q")), W)
    half = b"BT /F1 12 Tf 72 720 Td (" + A.encode() + b") Tj"
    rest = b"0 -14 Td (" + B.encode() + b") Tj ET"
    run("text object spanning two content-array elements",
        base(contents=b"[5 0 R 6 0 R]", objs=[(5, _stream(half)), (6, _stream(rest))]), W)
    run("content array with a null element",
        base(contents=b"[5 0 R null 6 0 R]", objs=[(5, _stream(text_op(A))), (6, _stream(text_op(B, 700)))]), W)
    run("producer leaves final BT unclosed", one(_stream(two_bt + b" BT")), W)
    run("stray ET at the end", one(_stream(two_bt + b" ET")), W)
    run("empty second content element",
        base(contents=b"[5 0 R 6 0 R]", objs=[(5, _stream(two_bt)), (6, _stream(b""))]), W)
    cut = z[: len(z) * 6 // 10]
    for label, d in (("/Fl", b"/Filter /Fl "), ("/#46lateDecode", b"/Filter /#46lateDecode "), ("[/FlateDecode]", b"/Filter [/FlateDecode] "),
                     ("indirect name", b"/Filter 6 0 R ")):
        objs = [(5, _stream(cut, d))] + ([(6, b"/FlateDecode")] if b"6 0 R" in d else [])
        run(f"cut flate, filter {label}", base(objs=objs), W)
    two_streams = zlib.compress(text_op(A)) + zlib.compress(text_op(B, 700))
    # Every reader stops at the end of the first stream, so the first line is all a viewer shows.
    run("two concatenated zlib streams", one(_stream(two_streams, b"/Filter /FlateDecode ")), [A])
    big = b" ".join(text_op("X" * 90 + f" {i:03d}", 700) for i in range(60))
    form = _stream(big, FORM + b"/Resources << /Font << /F1 3 0 R >> >> ")
    run("form drawn 4 times, >16 KiB of text", base(b"/XObject << /Fm 6 0 R >>", objs=[
        (5, _stream(text_op(A) + b" /Fm Do /Fm Do /Fm Do /Fm Do")), (6, form)]), [A, "X" * 90 + " 059"])

def _a6_writer(run):
    from pypdf import PdfWriter, filters
    from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject
    for compress in (False, True):
        w = PdfWriter()
        texts = ["Writer page one text.", "Writer page two text."]
        for t in texts:
            page = w.add_blank_page(612, 792)
            font = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
                                     NameObject("/BaseFont"): NameObject("/Helvetica")})
            page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): w._add_object(font)})})
            s = DecodedStreamObject(); s.set_data(text_op(t) + b"\n" + text_op(t + " (again)", 700))
            page[NameObject("/Contents")] = w._add_object(s.flate_encode() if compress else s)
        buf = io.BytesIO(); w.write(buf)
        run(f"pypdf PdfWriter output, compress={compress}", buf.getvalue(), texts)

def _second_pass(check):
    summary, clause = text_op(SUMMARY), text_op(CLAUSE, 600)
    C = b"(Clause 7: the auditor withdrew its opinion.)"
    check("control", page_doc(summary + b"\n" + clause))
    # C1: surplus operands before a text-showing operator (viewers use the LAST operands, pypdf the FIRST)
    check("tj_extra_number", page_doc(summary + b"\nBT /F1 12 Tf 72 600 Td 0 " + C + b" Tj ET"))
    check("tj_two_strings", page_doc(b"BT /F1 12 Tf 72 720 Td (Summary: no material risks.) " + C + b" Tj ET"), expect=(CLAUSE,))
    check("TJ_extra_number", page_doc(summary + b"\nBT /F1 12 Tf 72 600 Td 0 [" + C + b"] TJ ET"))
    check("quote_extra", page_doc(summary + b"\nBT /F1 12 Tf 72 600 Td 0 " + C + b" ' ET"))
    check("dquote_extra", page_doc(summary + b"\nBT /F1 12 Tf 72 600 Td 9 0 0 " + C + b" \" ET"))
    # C2: surplus operand before Do
    forms = [(6, _stream(b"", FORM + b"/Resources << >> ")),
             (7, _stream(clause, FORM + b"/Resources << /Font << /F1 3 0 R >> >> "))]
    res = b"/Font << /F1 3 0 R >> /XObject << /Empty 6 0 R /Body 7 0 R >>"
    check("do_control", page_doc(summary + b" /Body Do", resources=res, more=forms))
    check("do_extra_name", page_doc(summary + b" /Empty /Body Do", resources=res, more=forms))
    # C3: NUL as the only separator after an operator (PDF whitespace; pypdf's operator regex uses \s)
    check("nul_glued_ops", page_doc(summary + b"\nBT /F1 12 Tf 72 600 Td " + C + b" Tj\x00ET\x00BT ET"))
    check("nul_glued_ops2", page_doc(summary + b"\nBT /F1 12 Tf 72 600 Td " + C + b"Tj\x00ET"))
    check("nul_after_tj", page_doc(summary + b"\nBT /F1 12 Tf 72 600 Td " + C + b" Tj\x00 ET"))
    check("nul_after_do", page_doc(summary + b" /Body Do\x00", resources=res, more=forms))
    AP = _stream(clause, FORM + OWN_FONT)
    def annot_doc(annot, more=(), page_extra=b"/Annots [6 0 R] ", catalog_extra=b"", content=summary, resources=b"/Font << /F1 3 0 R >>"):
        return _hand_built([
            (1, b"<< /Type /Catalog /Pages 2 0 R " + catalog_extra + b">>"), ONE_PAGE_TREE, (3, _HELVETICA),
            (4, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << " + resources + b" >> /Contents 5 0 R " + page_extra + b">>"),
            (5, _stream(content)), (6, annot), (7, AP), *more])
    R = b"/Rect [0 0 612 792] "
    check("annot_freetext_ap", annot_doc(b"<< /Type /Annot /Subtype /FreeText " + R + b"/Contents (x) /DA (/F1 12 Tf) /F 4 /AP << /N 7 0 R >> >>"))
    check("annot_stamp_ap", annot_doc(b"<< /Type /Annot /Subtype /Stamp " + R + b"/F 4 /AP << /N 7 0 R >> >>"))
    check("annot_square_ap", annot_doc(b"<< /Type /Annot /Subtype /Square " + R + b"/F 4 /AP << /N 7 0 R >> >>"))
    check("annot_link_ap", annot_doc(b"<< /Type /Annot /Subtype /Link " + R + b"/F 4 /Border [0 0 0] /AP << /N 7 0 R >> >>"))
    check("annot_widget_ap", annot_doc(b"<< /Type /Annot /Subtype /Widget /FT /Tx /T (f) /V (Clause 7: the auditor withdrew its opinion.) /DA (/F1 12 Tf 0 g) " + R + b"/F 4 /AP << /N 7 0 R >> >>",
          catalog_extra=b"/AcroForm << /Fields [6 0 R] /DA (/F1 12 Tf 0 g) /DR << /Font << /F1 3 0 R >> >> >> "))
    check("annot_widget_value_noap", annot_doc(b"<< /Type /Annot /Subtype /Widget /FT /Tx /T (f) /V (Clause 7: the auditor withdrew its opinion.) /DA (/F1 12 Tf 0 g) " + R + b"/F 4 >>",
          catalog_extra=b"/AcroForm << /Fields [6 0 R] /NeedAppearances true /DA (/F1 12 Tf 0 g) /DR << /Font << /F1 3 0 R >> >> >> "))
    check("annot_freetext_noap", annot_doc(b"<< /Type /Annot /Subtype /FreeText " + R + b"/Contents (Clause 7: the auditor withdrew its opinion.) /DA (/F1 12 Tf 0 g) /F 4 >>"))
    # plain link, realistic shape (over-refusal check)
    check("annot_plain_link", annot_doc(b"<< /Type /Annot /Subtype /Link /Rect [72 590 300 610] /Border [0 0 0] /A << /S /URI /URI (https://example.com) >> >>", content=summary + b"\n" + clause))

    # Tiling pattern whose cell draws text, used as fill
    pat = _stream(clause, b"/Type /Pattern /PatternType 1 /PaintType 1 /TilingType 1 /BBox [0 0 612 792] /XStep 612 /YStep 792 " + OWN_FONT)
    check("tiling_pattern_text", page_doc(summary + b"\n/Pattern cs /P1 scn 0 0 612 792 re f", resources=b"/Font << /F1 3 0 R >> /Pattern << /P1 6 0 R >>", more=[(6, pat)]))

    # Type 3 font: glyph procedure draws the clause with another font
    t3 = (b"<< /Type /Font /Subtype /Type3 /FontBBox [0 0 1000 1000] /FontMatrix [0.001 0 0 0.001 0 0] /CharProcs << /a 7 0 R >> "
          b"/Encoding << /Type /Encoding /Differences [97 /a] >> /FirstChar 97 /LastChar 97 /Widths [1000] /Resources << /Font << /F1 3 0 R >> >> >>")
    glyph = _stream(b"1000 0 d0 BT /F1 40 Tf 0 0 Td (Clause 7: the auditor withdrew its opinion.) Tj ET")
    check("type3_glyph_text", page_doc(summary + b"\nBT /T3 300 Tf 72 600 Td (a) Tj ET", resources=b"/Font << /F1 3 0 R /T3 6 0 R >>", more=[(6, t3), (7, glyph)]))

    # Optional content: clause in a layer that is ON by default, and one OFF by default
    oc_res = b"/Font << /F1 3 0 R >> /Properties << /MC0 6 0 R >>"
    ocg = (6, b"<< /Type /OCG /Name (L) >>")
    for name, d in (("ocg_on", b"/D << /Order [6 0 R] /ON [6 0 R] >>"), ("ocg_off", b"/D << /Order [6 0 R] /OFF [6 0 R] >>")):
        data = _hand_built([(1, b"<< /Type /Catalog /Pages 2 0 R /OCProperties << /OCGs [6 0 R] " + d + b" >> >>"), ONE_PAGE_TREE, (3, _HELVETICA),
            (4, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << " + oc_res + b" >> /Contents 5 0 R >>"),
            (5, _stream(summary + b"\n/OC /MC0 BDC " + clause + b" EMC")), ocg])
        # A layer that is off is not drawn; an importer that includes its text shows more, not less.
        check(name, data, expect=(SUMMARY, CLAUSE) if name == "ocg_on" else (SUMMARY,))
    # Form with /OC off
    data = _hand_built([(1, b"<< /Type /Catalog /Pages 2 0 R /OCProperties << /OCGs [6 0 R] /D << /OFF [6 0 R] >> >> >>"), ONE_PAGE_TREE, (3, _HELVETICA),
            (4, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> /XObject << /Fm 7 0 R >> >> /Contents 5 0 R >>"),
            (5, _stream(summary + b" /Fm Do")), ocg, (7, _stream(clause, FORM + OWN_FONT + b"/OC 6 0 R "))])
    check("form_oc_off", data, expect=(SUMMARY,))

    # ExtGState font via gs
    check("gs_font", page_doc(summary + b"\nBT /GS1 gs 72 600 Td (Clause 7: the auditor withdrew its opinion.) Tj ET",
          resources=b"/Font << /F1 3 0 R >> /ExtGState << /GS1 << /Type /ExtGState /Font [3 0 R 12] >> >>"))
    check("gs_font_other_mapping", page_doc(b"BT /F1 12 Tf 72 720 Td (Summary: no material risks.) Tj /GS1 gs 0 -40 Td (Clause 7: the auditor withdrew its opinion.) Tj ET",
          resources=b"/Font << /F1 3 0 R >> /ExtGState << /GS1 << /Type /ExtGState /Font [3 0 R 12] >> >>"))
    # soft mask form with text
    check("smask_form", page_doc(summary + b"\n/GS1 gs", resources=b"/Font << /F1 3 0 R >> /ExtGState << /GS1 << /Type /ExtGState /SMask << /Type /Mask /S /Luminosity /G 6 0 R >> >> >>",
          more=[(6, _stream(clause, FORM + OWN_FONT + b"/Group << /S /Transparency /CS /DeviceGray >> "))]))
    # soft mask: clause text as luminosity mask, then a black fill -> the clause is what the reader sees
    d = page_doc(summary + b"\nq /GS1 gs 0 g 0 560 612 80 re f Q",
        resources=b"/Font << /F1 3 0 R >> /ExtGState << /GS1 << /Type /ExtGState /SMask << /Type /Mask /S /Luminosity /G 6 0 R >> >> >>",
        more=[(6, _stream(b"1 g BT /F1 12 Tf 72 600 Td (Clause 7: the auditor withdrew its opinion.) Tj ET", FORM + OWN_FONT + b"/Group << /S /Transparency /CS /DeviceGray >> "))])
    check("smask_visible", d)
    C = CLAUSE
    def cmap(entries, codespace=b"<00> <FF>"):
        body = b"\n".join(b"<%s> <%s>" % (k, v) for k, v in entries)
        return (b"/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n/CMapName /X def\n/CMapType 2 def\n1 begincodespacerange\n"
                + codespace + b"\nendcodespacerange\n" + str(len(entries)).encode() + b" beginbfchar\n" + body
                + b"\nendbfchar\nendcmap\nCMapName currentdict /CMap defineresource pop\nend\nend")
    def two_font_doc(f2, content2, more=()):
        return _hand_built([CATALOG, ONE_PAGE_TREE, (3, _HELVETICA),
            (4, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R /F2 6 0 R >> >> /Contents 5 0 R >>"),
            (5, _stream(summary + b"\nBT /F2 12 Tf 72 600 Td " + content2 + b" ET")), (6, f2), *more])
    codes = sorted(set(C.encode()))
    H = lambda s: s.encode("utf-16-be").hex().upper().encode()
    tu = lambda entries: [(7, _stream(cmap(entries)))]
    F2TU = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding /ToUnicode 7 0 R >>"
    lit = b"(" + C.encode() + b") Tj"
    check("tu_control_identity", two_font_doc(F2TU, lit, tu([(b"%02X" % c, H(chr(c))) for c in codes])))
    check("tu_all_empty", two_font_doc(F2TU, lit, tu([(b"%02X" % c, b"") for c in codes])))
    check("tu_all_space", two_font_doc(F2TU, lit, tu([(b"%02X" % c, H(" ")) for c in codes])))
    check("tu_all_zwsp_Cf", two_font_doc(F2TU, lit, tu([(b"%02X" % c, H("\u200b")) for c in codes])))
    check("tu_all_nonchar", two_font_doc(F2TU, lit, tu([(b"%02X" % c, H("\ufffe")) for c in codes])))
    check("tu_all_control", two_font_doc(F2TU, lit, tu([(b"%02X" % c, H("\x01")) for c in codes])))
    check("tu_all_softhyphen", two_font_doc(F2TU, lit, tu([(b"%02X" % c, H("\u00ad")) for c in codes])))
    # one word altered: 'withdrew' glyphs keep showing, text layer says something else for the digit
    check("tu_digit_swap", two_font_doc(F2TU, b"(Fee due: 1000 USD) Tj", tu([(b"31", H("9"))])), expect=("Fee due: 1000 USD",))
    # /Differences with glyph names
    def diff_font(diffs): return b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding << /Type /Encoding /BaseEncoding /WinAnsiEncoding /Differences [" + diffs + b"] >> >>"
    hexs = lambda bs: b"<" + bytes(bs).hex().encode() + b"> Tj"
    uni = sorted(set(C))
    idx = {ch: i + 1 for i, ch in enumerate(uni)}
    seq = [idx[ch] for ch in C]
    agl = {" ": "space", ":": "colon", ".": "period", "7": "seven"}
    names_agl = b" ".join(b"/" + agl.get(ch, ch).encode() for ch in uni)
    names_uni = b" ".join(b"/uni%04X" % ord(ch) for ch in uni)
    names_u = b" ".join(b"/u%04X" % ord(ch) for ch in uni)
    check("diff_agl_names_lowcodes", two_font_doc(diff_font(b"1 " + names_agl), hexs(seq)))
    check("diff_uniXXXX_lowcodes", two_font_doc(diff_font(b"1 " + names_uni), hexs(seq)))
    check("diff_uXXXX_lowcodes", two_font_doc(diff_font(b"1 " + names_u), hexs(seq)))
    seq_hi = [0x7f + i for i in seq]   # C1 range 0x80..: stripped as control if left undecoded
    check("diff_uniXXXX_c1codes", two_font_doc(diff_font(b"128 " + names_uni), hexs(seq_hi)))
    seq_p = [0x40 + i for i in seq]    # printable range: undecoded would be visible garbage
    check("diff_uniXXXX_printable", two_font_doc(diff_font(b"65 " + names_uni), hexs(seq_p)))
    # single digit dropped: 10,000 -> the '0' shown through /uni0030 at a control code
    check("diff_digit_drop", two_font_doc(diff_font(b"1 /uni0030"), b"(Fee due: 1\x010,000 USD) Tj"), expect=("Fee due: 100,000 USD",))
    check("diff_digit_drop_zero", two_font_doc(diff_font(b"1 /zero"), b"(Fee due: 1\x010,000 USD) Tj"), expect=("Fee due: 100,000 USD",))
    # no encoding at all, standard font: bytes 0x80-0x9f in WinAnsi are quotes and dashes
    check("winansi_c1_punct", two_font_doc(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>", b"(Fee \x93fixed\x94 \x96 10\x8500 \x80) Tj"), expect=("Fee \u201cfixed\u201d \u2013 10\u202600 \u20ac",))
    check("std_enc_c1", two_font_doc(_HELVETICA, b"(Fee \x93fixed\x94 \x96 10\x8500 \x80) Tj"), expect=("Fee",))
    check("macroman_hi", two_font_doc(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /MacRomanEncoding >>", b"(caf\x8e \xd2q\xd3 \xa5) Tj"), expect=("caf\u00e9 \u201cq\u201d \u2022",))
    check("pdfdoc_enc_std_hi", two_font_doc(_HELVETICA, b"(a\xaab\xa4c\xb7d\xe1e) Tj"), expect=("a",))
    WIN = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"
    check("winansi_AD_minus", two_font_doc(WIN, b"(Net position: \xad5,000 USD, non\xadbinding) Tj"), expect=("-5,000",))
    # gs switches to a font whose encoding differs from the one pypdf keeps using
    DIFF9 = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding << /Type /Encoding /BaseEncoding /WinAnsiEncoding /Differences [49 /nine] >> >>"
    d = _hand_built([CATALOG, ONE_PAGE_TREE, (3, _HELVETICA),
        (4, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R /F2 6 0 R >> /ExtGState << /GS1 << /Type /ExtGState /Font [3 0 R 12] >> >> >> /Contents 5 0 R >>"),
        (5, _stream(summary + b"\nBT /F2 12 Tf /GS1 gs 72 600 Td (Fee due: 1000 USD) Tj ET")), (6, DIFF9)])
    check("gs_font_switch_alters", d, expect=("Fee due: 1000 USD",))
    # Type0 / Identity-H
    def type0(tounicode=b"", descendant=b"/CIDFontType2", ros=b"(Adobe) /Ordering (Identity) /Supplement 0", enc=b"/Identity-H", w=b""):
        return [(6, b"<< /Type /Font /Subtype /Type0 /BaseFont /Helvetica /Encoding " + enc + b" /DescendantFonts [8 0 R] " + tounicode + b">>"),
                (8, b"<< /Type /Font /Subtype " + descendant + b" /BaseFont /Helvetica /CIDSystemInfo << /Registry " + ros + b" >> /FontDescriptor 9 0 R /DW 600 " + w + b">>"),
                (9, b"<< /Type /FontDescriptor /FontName /Helvetica /Flags 4 /FontBBox [0 0 1000 1000] /ItalicAngle 0 /Ascent 800 /Descent -200 /CapHeight 700 /StemV 80 >>")]
    def t0doc(content2, font_objs, more=()):
        f = dict(font_objs)
        return _hand_built([CATALOG, ONE_PAGE_TREE, (3, _HELVETICA),
            (4, b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R /F2 6 0 R >> >> /Contents 5 0 R >>"),
            (5, _stream(summary + b"\nBT /F2 12 Tf 72 600 Td " + content2 + b" ET")), *font_objs, *more])
    C = CLAUSE
    cids = sorted(set(C))
    u16 = lambda s: b"<" + s.encode("utf-16-be").hex().encode() + b"> Tj"
    tu = _stream(cmap([(b"%04X" % ord(ch), H(ch)) for ch in cids], codespace=b"<0000> <FFFF>"))
    check("type0_identity_tounicode", t0doc(u16(C), type0(b"/ToUnicode 7 0 R "), more=[(7, tu)]))
    check("type0_identity_no_tounicode", t0doc(u16(C), type0()))
    # Adobe-Japan1: CID n shows ASCII n+31; digits are CIDs 17-26, which pypdf reads as control characters
    aj = lambda s: b"<" + b"".join(b"%04x" % (ord(ch) - 31) for ch in s) + b"> Tj"
    check("type0_adobe_japan1", t0doc(aj("Fee due: 10,000 USD"), type0(descendant=b"/CIDFontType0", ros=b"(Adobe) /Ordering (Japan1) /Supplement 2")), expect=("Fee due: 10,000 USD",))
    check("type0_named_cmap_enc", t0doc(b"(Clause 7: the auditor withdrew its opinion.) Tj", type0(descendant=b"/CIDFontType0", ros=b"(Adobe) /Ordering (Japan1) /Supplement 2", enc=b"/90ms-RKSJ-H")))
    # invisible / degenerate text (importer shows more than a viewer: reverse direction)
    check("render_mode_3", page_doc(summary + b"\nBT /F1 12 Tf 3 Tr 72 600 Td (Clause 7: the auditor withdrew its opinion.) Tj ET"))
    check("font_size_0", page_doc(summary + b"\nBT /F1 0 Tf 72 600 Td (Clause 7: the auditor withdrew its opinion.) Tj ET"))
    check("tm_zero_scale", page_doc(summary + b"\nBT /F1 12 Tf 0 0 0 0 72 600 Tm (Clause 7: the auditor withdrew its opinion.) Tj ET"))
    check("render_mode_7", page_doc(summary + b"\nBT /F1 12 Tf 7 Tr 72 600 Td (Clause 7: the auditor withdrew its opinion.) Tj ET"))
    # FirstChar / Widths trouble
    for name, extra in (("widths_short", b"/FirstChar 32 /LastChar 255 /Widths [500 500]"), ("widths_firstchar_big", b"/FirstChar 300 /LastChar 301 /Widths [500 500]"),
                        ("widths_zero", b"/FirstChar 0 /LastChar 255 /Widths [" + b"0 " * 256 + b"]"), ("widths_negative_first", b"/FirstChar -5 /LastChar 2 /Widths [1 2 3]"),
                        ("widths_not_array", b"/FirstChar 32 /LastChar 33 /Widths 5"), ("widths_names", b"/FirstChar 32 /LastChar 33 /Widths [/a /b]")):
        check(name, two_font_doc(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding " + extra + b" >>", b"(Clause 7: the auditor withdrew its opinion.) Tj"))
    # odd font dictionaries that pypdf may skip silently
    for name, f in (("font_null", b"null"), ("font_int", b"5"), ("font_empty_dict", b"<< >>"), ("font_no_subtype", b"<< /Type /Font /BaseFont /Helvetica >>"),
                    ("font_enc_int", b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding 5 >>"),
                    ("font_enc_unknown", b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /NoSuchEncoding >>"),
                    ("font_truetype_symbolic", b"<< /Type /Font /Subtype /TrueType /BaseFont /Arial >>"),
                    ("font_mmtype1", b"<< /Type /Font /Subtype /MMType1 /BaseFont /Helvetica >>"),
                    ("font_symbol", b"<< /Type /Font /Subtype /Type1 /BaseFont /Symbol >>"),
                    ("font_zapf", b"<< /Type /Font /Subtype /Type1 /BaseFont /ZapfDingbats >>")):
        # Symbol and ZapfDingbats draw Greek letters and ornaments for these codes, not the clause.
        drawn = (SUMMARY,) if name in ("font_symbol", "font_zapf") else (SUMMARY, CLAUSE)
        check(name, two_font_doc(f, b"(Clause 7: the auditor withdrew its opinion.) Tj"), expect=drawn)


def cases():
    """Every case as (label, document, the text a viewer shows)."""
    collected = []

    def first_pass(group):
        def run(label, data, wanted):
            collected.append((f"review 1, {group}: {label}", data, tuple(wanted)))
        return run

    def check(name, data, expect=(SUMMARY, CLAUSE)):
        collected.append((f"review 2: {name}", data, tuple(expect)))

    _a1_forms(first_pass("forms"))
    _a2_walk(first_pass("object walk"))
    _a3_parms(first_pass("decode parameters"))
    _a3b_parms(first_pass("decode parameters, spaced hex"))
    _a4_tree(first_pass("page tree"))
    _a5_shapes(first_pass("shapes"))
    _a6_writer(first_pass("writer"))
    _second_pass(check)
    labels = [label for label, _, _ in collected]
    assert len(labels) == len(set(labels)), "corpus labels must be unique"
    return collected
