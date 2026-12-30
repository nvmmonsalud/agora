"""Independent, fail-closed parser for a deliberately small PDF structural subset.

Accepts PDF 1.0-1.7, one classic xref table and trailer, ordinary indirect
objects, and streams with a direct nonnegative integer /Length. Object streams,
xref streams, encryption, hybrid/incremental updates and indirect stream
lengths are refused. It checks syntax and index coverage, not page-content
semantics, text fidelity, rendering, decoder safety or the truth of a document.
"""

import re
from dataclasses import dataclass

from agora.sources import MAX_SOURCE_BYTES


class PDFStructureError(ValueError):
    """The PDF is invalid or outside this validator's supported subset."""


@dataclass(frozen=True)
class _Reference:
    number: int
    generation: int


class _Name(bytes):
    pass


_WHITE = b"\x00\x09\x0a\x0c\x0d\x20"
_DELIMITERS = b"()<>[]{}/%"
_HEX = b"0123456789abcdefABCDEF"
_NUMBER = re.compile(rb"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")
_INTEGER = re.compile(rb"[0-9]+")
_MAX_DEPTH = 64
_MAX_TOKENS = 20000
_MAX_OBJECTS = 10000
_MAX_TOKEN_BYTES = 128


class _Parser:
    def __init__(self, data):
        self.data = data
        self.pos = 0
        self.tokens = 0
        self.references = []

    def fail(self):
        raise PDFStructureError("structure_invalid")

    def skip(self):
        while self.pos < len(self.data):
            char = self.data[self.pos]
            if char == 0:
                # NUL is white space in PDF and a viewer reads past it. pypdf does not: its
                # names end at `\s`, which leaves NUL inside, so "/Annots\x00[...]" was a key
                # the worker's rules never saw and a viewer drew. Between tokens it is refused.
                self.fail()
            if char in _WHITE:
                self.pos += 1
            elif char == 37:  # comment
                self.pos += 1
                while self.pos < len(self.data) and self.data[self.pos] not in (10, 13):
                    self.pos += 1
            else:
                return

    def boundary(self, pos):
        return pos >= len(self.data) or self.data[pos] in _WHITE + _DELIMITERS

    def keyword(self, word):
        self.skip()
        end = self.pos + len(word)
        if self.data[self.pos:end] != word or not self.boundary(end):
            self.fail()
        self.pos = end

    def integer(self):
        self.skip()
        match = _INTEGER.match(self.data, self.pos)
        if not match or match.end() - self.pos > 10 or not self.boundary(match.end()):
            self.fail()
        self.pos = match.end()
        return int(match.group())

    def name(self):
        if self.pos >= len(self.data) or self.data[self.pos] != 47:
            self.fail()
        self.pos += 1
        out = bytearray()
        while self.pos < len(self.data) and self.data[self.pos] not in _WHITE + _DELIMITERS:
            char = self.data[self.pos]
            self.pos += 1
            if char == 35:
                pair = self.data[self.pos:self.pos + 2]
                if len(pair) != 2 or any(ch not in _HEX for ch in pair):
                    self.fail()
                decoded = int(pair, 16)
                if decoded == 0:
                    self.fail()
                out.append(decoded)
                self.pos += 2
            else:
                out.append(char)
            if len(out) > _MAX_TOKEN_BYTES:
                self.fail()
        return _Name(out)

    def string(self):
        self.pos += 1
        level = 1
        while self.pos < len(self.data):
            char = self.data[self.pos]
            self.pos += 1
            if char == 92:
                if self.pos >= len(self.data):
                    self.fail()
                escaped = self.data[self.pos]
                self.pos += 1
                if escaped == 13 and self.pos < len(self.data) and self.data[self.pos] == 10:
                    self.pos += 1
                elif 48 <= escaped <= 55:
                    for _ in range(2):
                        if self.pos < len(self.data) and 48 <= self.data[self.pos] <= 55:
                            self.pos += 1
                        else:
                            break
            elif char == 40:
                level += 1
                if level > _MAX_DEPTH:
                    self.fail()
            elif char == 41:
                level -= 1
                if level == 0:
                    return b"string"
        self.fail()

    def value(self, depth=0):
        self.skip()
        self.tokens += 1
        if depth > _MAX_DEPTH or self.tokens > _MAX_TOKENS or self.pos >= len(self.data):
            self.fail()
        char = self.data[self.pos]
        if char == 47:
            return self.name()
        if char == 40:
            return self.string()
        if self.data[self.pos:self.pos + 2] == b"<<":
            self.pos += 2
            result = {}
            while True:
                self.skip()
                if self.data[self.pos:self.pos + 2] == b">>":
                    self.pos += 2
                    return result
                key = self.name()
                if key in result:
                    self.fail()
                result[key] = self.value(depth + 1)
        if char == 60:
            self.pos += 1
            while self.pos < len(self.data) and self.data[self.pos] != 62:
                if self.data[self.pos] not in _HEX + _WHITE:
                    self.fail()
                self.pos += 1
            if self.pos >= len(self.data):
                self.fail()
            self.pos += 1
            return b"hex"
        if char == 91:
            self.pos += 1
            result = []
            while True:
                self.skip()
                if self.pos >= len(self.data):
                    self.fail()
                if self.data[self.pos] == 93:
                    self.pos += 1
                    return result
                result.append(self.value(depth + 1))
        for word, value in ((b"true", True), (b"false", False), (b"null", None)):
            end = self.pos + len(word)
            if self.data[self.pos:end] == word and self.boundary(end):
                self.pos = end
                return value
        match = _NUMBER.match(self.data, self.pos)
        if not match or match.end() - self.pos > _MAX_TOKEN_BYTES or not self.boundary(match.end()):
            self.fail()
        raw = match.group()
        self.pos = match.end()
        if b"." in raw:
            return b"real"
        number = int(raw)
        after = self.pos
        if number >= 0:
            try:
                generation = self.integer()
                self.keyword(b"R")
                if generation > 65535:
                    self.fail()
                ref = _Reference(number, generation)
                self.references.append(ref)
                return ref
            except PDFStructureError:
                self.pos = after
        return number

    def object(self):
        self.skip()
        start = self.pos
        number = self.integer()
        generation = self.integer()
        if number < 1 or generation > 65535:
            self.fail()
        self.keyword(b"obj")
        body = self.value()
        self.skip()
        if self.data[self.pos:self.pos + 6] == b"stream" and self.boundary(self.pos + 6):
            if not isinstance(body, dict) or type(body.get(b"Length")) is not int or body[b"Length"] < 0:
                self.fail()
            self.keyword(b"stream")
            if self.data[self.pos:self.pos + 2] == b"\r\n":
                self.pos += 2
            elif self.data[self.pos:self.pos + 1] in (b"\r", b"\n"):
                self.pos += 1
            else:
                self.fail()
            length = body[b"Length"]
            if length > len(self.data) - self.pos:
                self.fail()
            self.pos += length
            if self.data[self.pos:self.pos + 2] == b"\r\n":
                self.pos += 2
            elif self.data[self.pos:self.pos + 1] in (b"\r", b"\n"):
                self.pos += 1
            else:
                self.fail()
            end = self.pos + len(b"endstream")
            if self.data[self.pos:end] != b"endstream" or not self.boundary(end):
                self.fail()
            self.pos = end
        self.keyword(b"endobj")
        return number, generation, start, body


def validate_pdf_structure(data):
    """Validate bounded raw structure; return None or raise PDFStructureError."""
    if not isinstance(data, bytes) or len(data) > MAX_SOURCE_BYTES:
        raise PDFStructureError("structure_invalid")
    header = re.match(rb"%PDF-1\.[0-7](?:\r\n|\r|\n)", data)
    if not header:
        raise PDFStructureError("structure_invalid")
    parser = _Parser(data)
    parser.pos = header.end()
    objects = {}
    while True:
        parser.skip()
        if data[parser.pos:parser.pos + 4] == b"xref" and parser.boundary(parser.pos + 4):
            xref_offset = parser.pos
            break
        if len(objects) >= _MAX_OBJECTS:
            parser.fail()
        number, generation, offset, body = parser.object()
        if number in objects:
            parser.fail()
        objects[number] = (generation, offset, body)
    for _, _, body in objects.values():
        if not isinstance(body, dict) or b"Type" not in body:
            continue
        object_type = body[b"Type"]
        if isinstance(object_type, _Reference):
            target = objects.get(object_type.number)
            if target is None or target[0] != object_type.generation:
                parser.fail()
            object_type = target[2]
        if not isinstance(object_type, _Name) or object_type in (_Name(b"ObjStm"), _Name(b"XRef")):
            parser.fail()
    parser.keyword(b"xref")
    entries = {}
    while True:
        parser.skip()
        if data[parser.pos:parser.pos + 7] == b"trailer" and parser.boundary(parser.pos + 7):
            break
        first = parser.integer()
        count = parser.integer()
        if count < 1 or first + count > _MAX_OBJECTS:
            parser.fail()
        for number in range(first, first + count):
            parser.skip()
            # Single spaces only. The parser reads entries at fixed width: with a TAB here it
            # abandoned the table and rebuilt it by scanning the whole file for "N G obj",
            # which finds objects inside stream bodies and comments that this validator skipped.
            line = re.match(rb"([0-9]{10}) ([0-9]{5}) ([nf]) ?(?:\r\n|\r|\n)", data[parser.pos:])
            if not line or number in entries:
                parser.fail()
            parser.pos += line.end()
            entries[number] = (int(line[1]), int(line[2]), line[3])
    parser.keyword(b"trailer")
    trailer = parser.value()
    if not isinstance(trailer, dict) or any(k in trailer for k in (b"Prev", b"XRefStm")):
        parser.fail()
    if b"Encrypt" in trailer:
        raise PDFStructureError("encrypted")
    size = trailer.get(b"Size")
    if type(size) is not int or not 1 <= size <= _MAX_OBJECTS or set(entries) != set(range(size)):
        parser.fail()
    if entries[0][1:] != (65535, b"f") or 0 in objects:
        parser.fail()
    free = {number for number, (_, _, state) in entries.items() if state == b"f"} - {0}
    seen_free = set()
    next_free = entries[0][0]
    while next_free:
        if next_free not in free or next_free in seen_free:
            parser.fail()
        seen_free.add(next_free)
        next_free = entries[next_free][0]
    if seen_free != free:
        parser.fail()
    for number, (offset, generation, state) in entries.items():
        if state == b"n":
            if number not in objects or objects[number][:2] != (generation, offset):
                parser.fail()
        elif number in objects:
            parser.fail()
    if set(objects) != {n for n, (_, _, state) in entries.items() if state == b"n"}:
        parser.fail()
    if not isinstance(trailer.get(b"Root"), _Reference):
        parser.fail()
    for reference in parser.references:
        if reference.number not in objects or objects[reference.number][0] != reference.generation:
            parser.fail()
    root = objects[trailer[b"Root"].number][2]
    if not isinstance(root, dict) or root.get(b"Type") != _Name(b"Catalog"):
        parser.fail()
    parser.skip()
    tail = re.fullmatch(rb"startxref[\x00\x09\x0a\x0c\x0d\x20]+([0-9]+)[\x00\x09\x0a\x0c\x0d\x20]+%%EOF[\x00\x09\x0a\x0c\x0d\x20]*", data[parser.pos:])
    if not tail or int(tail[1]) != xref_offset:
        parser.fail()
