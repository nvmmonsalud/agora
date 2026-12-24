"""Independent raw-PDF structural validation, using synthetic byte fixtures."""

import importlib
import re

import pytest


def validate(data):
    return importlib.import_module("agora.pdf_structure").validate_pdf_structure(data)


def pdf(objects):
    output = bytearray(b"%PDF-1.4\n%synthetic\n")
    offsets = {}
    for number, body in objects:
        offsets[number] = len(output)
        output += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(output)
    size = max(offsets) + 1
    free = [number for number in range(1, size) if number not in offsets]
    free_next = {number: free[index + 1] if index + 1 < len(free) else 0
                 for index, number in enumerate(free)}
    output += f"xref\n0 {size}\n".encode() + f"{free[0] if free else 0:010d} 65535 f \n".encode()
    for number in range(1, size):
        output += (f"{offsets[number]:010d} 00000 n \n".encode() if number in offsets
                   else f"{free_next[number]:010d} 00000 f \n".encode())
    output += f"trailer\n<< /Size {size} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(output)


def simple(extra=b""):
    return pdf([(1, b"<< /Type /Catalog /Pages 2 0 R " + extra + b" >>"),
                (2, b"<< /Type /Pages /Kids [] /Count 0 >>")])


def test_valid_nested_values_comments_and_escaped_strings_are_accepted():
    data = simple(b"/Title (escaped \\(paren\\) with \\\\ and \\053) "
                  b"/A [true false null -1 3.2 <00af> << /A#20B (hi) >>] % comment\n")
    assert validate(data) is None


def test_binary_stream_can_contain_fake_objects_and_endmarkers():
    raw = b"\x00\xff\n7 0 obj << /Fake true >> endobj\nendstream\n%%EOF\n"
    body = b"<< /Length " + str(len(raw)).encode() + b" >>\nstream\n" + raw + b"\nendstream"
    assert validate(pdf([(1, b"<< /Type /Catalog /Pages 2 0 R >>"),
                         (2, b"<< /Type /Pages /Kids [] /Count 0 >>"), (3, body)])) is None


@pytest.mark.parametrize("bad", [b">X", b"> "])
def test_dictionary_closing_delimiter_is_exact(bad):
    with pytest.raises(ValueError):
        validate(simple().replace(b">>", bad, 1))


def test_duplicate_dictionary_keys_after_name_decoding_are_refused():
    with pytest.raises(ValueError):
        validate(simple(b"/Title (a) /T#69tle (b)"))


def test_missing_endobj_is_refused():
    with pytest.raises(ValueError):
        validate(simple().replace(b"endobj", b"      ", 1))


def test_trailing_non_whitespace_is_refused():
    with pytest.raises(ValueError):
        validate(simple() + b"junk")


@pytest.mark.parametrize("delta", [-1, 1, 2])
def test_stream_length_must_be_exact(delta):
    raw = b"binary\x00data"
    body = b"<< /Length " + str(len(raw) + delta).encode() + b" >>\nstream\n" + raw + b"\nendstream"
    with pytest.raises(ValueError):
        validate(pdf([(1, b"<< /Type /Catalog /Pages 2 0 R >>"),
                      (2, b"<< /Type /Pages /Kids [] /Count 0 >>"), (3, body)]))


def test_unindexed_object_is_refused():
    data = simple()
    xref = data.index(b"xref\n")
    # Keep startxref consistent; only the extra object is invalid.
    added = b"8 0 obj << /X 1 >> endobj\n"
    data = data[:xref] + added + data[xref:]
    data = re.sub(rb"startxref\n\d+", b"startxref\n" + str(xref + len(added)).encode(), data)
    with pytest.raises(ValueError):
        validate(data)


def test_referenced_wrong_xref_offset_is_refused():
    data = simple()
    offset = data.index(b"1 0 obj")
    data = data.replace(f"{offset:010d} 00000 n".encode(), f"{offset+1:010d} 00000 n".encode(), 1)
    with pytest.raises(ValueError):
        validate(data)


def test_bad_xref_entry_inside_stream_cannot_claim_nested_object():
    raw = b"q 7 0 obj << /Fake true >> endobj Q"
    body = b"<< /Length " + str(len(raw)).encode() + b" >>\nstream\n" + raw + b"\nendstream"
    data = pdf([(1, b"<< /Type /Catalog /Pages 2 0 R >>"),
                (2, b"<< /Type /Pages /Kids [] /Count 0 >>"), (3, body), (7, b"(unused)")])
    fake = data.index(b"7 0 obj <<")
    real = data.index(b"7 0 obj\n(unused)")
    data = data.replace(f"{real:010d} 00000 n".encode(), f"{fake:010d} 00000 n".encode(), 1)
    with pytest.raises(ValueError):
        validate(data)


def test_indirect_stream_length_is_outside_subset():
    data = pdf([(1, b"<< /Type /Catalog /Pages 2 0 R >>"),
                (2, b"<< /Type /Pages /Kids [] /Count 0 >>"),
                (3, b"<< /Length 4 0 R >>\nstream\ndata\nendstream"), (4, b"4")])
    with pytest.raises(ValueError):
        validate(data)


def test_free_list_pointer_must_reference_a_free_object():
    data = simple().replace(b"0000000000 65535 f", b"0000000001 65535 f", 1)
    with pytest.raises(ValueError):
        validate(data)


def test_startxref_must_point_at_actual_table():
    data = re.sub(rb"startxref\n\d+", b"startxref\n1", simple())
    with pytest.raises(ValueError):
        validate(data)


def test_indirect_object_stream_type_is_refused():
    data = pdf([(1, b"<< /Type /Catalog /Pages 2 0 R >>"),
                (2, b"<< /Type /Pages /Kids [] /Count 0 >>"),
                (3, b"<< /Type 4 0 R /Length 0 >>\nstream\n\nendstream"),
                (4, b"/ObjStm")])
    with pytest.raises(ValueError):
        validate(data)


def test_trailer_root_must_be_a_catalog_dictionary():
    data = pdf([(1, b"<< /Type /Page >>")])
    with pytest.raises(ValueError):
        validate(data)


def test_null_byte_in_decoded_name_is_refused():
    with pytest.raises(ValueError):
        validate(simple(b"/A#00B (value)"))


def test_an_xref_entry_separated_by_a_tab_is_refused():
    """The parser reads entries at fixed width and treats a TAB as a broken table.

    It then rebuilt the table by scanning the file for "N G obj", which finds objects inside
    stream bodies and comments this validator never parsed: the validated document and the
    extracted one were different documents.
    """
    data = pdf([
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>"),
        (3, b"<< /Type /Page /Parent 2 0 R >>"),
    ])
    validate(data)
    entry = re.search(rb"[0-9]{10} 00000 n \n", data)
    for tabbed in (entry[0].replace(b" 00000", b"\t00000"), entry[0].replace(b" n", b"\tn"),
                   entry[0].replace(b"n \n", b"n\t\n")):
        with pytest.raises(Exception) as error:
            validate(data.replace(entry[0], tabbed, 1))
        assert "structure_invalid" in str(error.value)
