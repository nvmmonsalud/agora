"""Private stdin/JSON PDF worker; resource limits precede parser imports."""

import hashlib
import io
import json
import logging
import os
import re
import resource
import signal
import sys
import warnings

# The refusal type must be the same object the parent catches. `agora.pdf` does not import the
# parser (pypdf is imported inside _extract), so this cannot load pypdf before the limits are set.
from agora.pdf import PdfImportError, is_unreviewable

_MEMORY_BYTES = 256 * 1024 * 1024
_CPU_SECONDS = 3

_MAX_OBJECTS = 100_000


def _check_memory(*_args):
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if sys.platform != "darwin":
        peak *= 1024  # Linux reports KiB; macOS reports bytes.
    if peak > _MEMORY_BYTES:
        # Avoid allocating an exception or serializing JSON under memory pressure.
        os._exit(1)


def _set_limits():
    address_space = _MEMORY_BYTES
    if sys.platform == "darwin":
        # Darwin refuses an AS limit below its existing reserved VM mappings.
        # Measure that baseline using MACH_TASK_BASIC_INFO (12 natural_t words).
        import ctypes

        kernel = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
        kernel.task_info.argtypes = [
            ctypes.c_uint, ctypes.c_int, ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_uint),
        ]
        info = (ctypes.c_uint32 * 12)()
        count = ctypes.c_uint(12)
        if kernel.task_info(kernel.mach_task_self(), 20, info, ctypes.byref(count)) != 0:
            raise RuntimeError("memory_limit_unavailable")
        address_space += ctypes.c_uint64.from_buffer(info).value
    resource.setrlimit(resource.RLIMIT_AS, (address_space, address_space))
    resource.setrlimit(resource.RLIMIT_CPU, (_CPU_SECONDS, _CPU_SECONDS))
    # Core dumps would violate the in-memory-only contract.
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    # AS alone is insufficient on Darwin because allocations can use reserved VM.
    # Check peak RSS during work and again before emitting any successful result.
    signal.signal(signal.SIGALRM, _check_memory)
    signal.setitimer(signal.ITIMER_REAL, 0.01, 0.01)
    _check_memory()


def _is_visible(text):
    """A page counts as having text only if some character is printable and not a space.

    `str.strip()` was not enough: a glyph mapped to U+200B, U+FEFF, U+00AD or U+2060 survived
    it, so a page of invisible format characters was accepted as readable content. `isprintable`
    is false for the format categories, which is the property wanted here.
    """
    return any(character.isprintable() and not character.isspace() for character in text)


# A character code no reader could turn into a character. An embedded subset font with no
# /ToUnicode map gives these: the page draws the clause and every extractor returns its glyph
# numbers, which are control codes. They used to be stripped, so the clause vanished from an
# import that both readers agreed on. Tab, line feed and carriage return are layout.
_UNREADABLE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")

# A body line a reader or a model would take for this importer's own "[page N]" marker.
_MARKER_LIKE = re.compile(r"\s*\[\s*page\s+[0-9]+\s*\]", re.IGNORECASE)


def _page_text_lines(text):
    # U+2028/U+2029 are line breaks a textarea does not show as one; make them ordinary.
    text = re.sub("\r\n|[\r\u2028\u2029]", "\n", text)
    text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]", "", text)
    # Code 0xAD in a PDF's WinAnsi font is drawn as a hyphen and decoded as U+00AD, which the
    # filter below would drop as a format character: "-5,000" became "5,000".
    text = text.replace("\u00ad", "-")
    # What the reader reviews must be exactly what a model is sent: the trade is that joiners
    # used by Persian, Indic scripts and emoji sequences are dropped along with the hidden ones.
    text = "".join(character for character in text if not is_unreviewable(character))
    lines = []
    for line in text.split("\n"):
        line = line.rstrip()
        if _MARKER_LIKE.fullmatch(line):
            # Page attribution is carried by marker lines alone. A document that printed its
            # own could move text to another page or invent pages; keep the text, visibly
            # escaped, so the only unescaped markers are the ones written below.
            line = line.replace("[", "\\[", 1)
        if line or (lines and lines[-1]):
            lines.append(line)
    if lines and not lines[-1]:
        lines.pop()
    return lines


_TEXT_SHOWING = frozenset({b"Tj", b"TJ", b"'", b'"'})

# Every operator a content stream may use, with the operands it takes. A viewer reads the
# operands nearest the operator and the parser reads the first ones, so with one to spare
# ("0 (clause) Tj", "/Empty /Body Do") the two read different text; and an operator the parser
# does not know - "Tj" followed by a NUL, which a viewer takes for white space - is skipped
# without a word. Exact operands and known operators only: n number, N name, s string, a array.
_OPERANDS = {
    **dict.fromkeys((b"q", b"Q", b"h", b"S", b"s", b"f", b"F", b"f*", b"B", b"B*", b"b", b"b*",
                     b"n", b"W", b"W*", b"BT", b"ET", b"T*", b"EMC", b"BX", b"EX"), ""),
    **dict.fromkeys((b"w", b"J", b"j", b"M", b"i", b"Tc", b"Tw", b"Tz", b"TL", b"Tr", b"Ts",
                     b"G", b"g"), "n"),
    **dict.fromkeys((b"m", b"l", b"Td", b"TD"), "nn"),
    **dict.fromkeys((b"RG", b"rg"), "nnn"),
    **dict.fromkeys((b"v", b"y", b"re", b"K", b"k"), "nnnn"),
    **dict.fromkeys((b"cm", b"c", b"Tm"), "nnnnnn"),
    **dict.fromkeys((b"ri", b"gs", b"CS", b"cs", b"sh", b"Do", b"MP", b"BMC"), "N"),
    b"d": "an", b"Tf": "Nn", b"Tj": "s", b"'": "s", b'"': "nns", b"TJ": "a",
}
_COLOUR = frozenset({b"SC", b"sc", b"SCN", b"scn"})
_MARKED = frozenset({b"DP", b"BDC"})


def _operands_fit(operator, operands):
    from pypdf.generic import (
        ArrayObject, ByteStringObject, DictionaryObject, FloatObject, NameObject, NumberObject,
        TextStringObject,
    )

    kinds = {"n": (NumberObject, FloatObject), "N": (NameObject,),
             "s": (TextStringObject, ByteStringObject), "a": (ArrayObject,)}
    if operator in _COLOUR:
        *components, last = operands or [None]
        named = operator in (b"SCN", b"scn") and isinstance(last, NameObject)
        numbers = components if named else list(operands)
        return (named or bool(numbers)) and len(numbers) <= 32 and all(
            isinstance(value, kinds["n"]) for value in numbers)
    if operator in _MARKED:
        return (len(operands) == 2 and isinstance(operands[0], NameObject)
                and isinstance(operands[1], (NameObject, DictionaryObject)))
    wanted = _OPERANDS.get(operator)
    if wanted is None or len(operands) != len(wanted):
        return False
    if not all(isinstance(value, kinds[kind]) for value, kind in zip(operands, wanted)):
        return False
    if operator == b"TJ":
        return all(isinstance(item, kinds["s"] + kinds["n"]) for item in operands[0])
    return True


def _inspect_annotations(node):
    """Refuse a page that carries anything drawn over it other than a plain link.

    A note, a stamp, a filled form field or a link with its own appearance is text the reader
    sees on the page. The parser reads page content only, so each was missing from an import
    that reported success.
    """
    from pypdf.generic import ArrayObject, DictionaryObject, NullObject

    annotations = _resolved(node.get("/Annots"))
    if annotations is None or isinstance(annotations, NullObject):
        return
    if not isinstance(annotations, ArrayObject):
        raise PdfImportError("structure_invalid")
    for annotation in annotations:
        annotation = _resolved(annotation)
        if (not isinstance(annotation, DictionaryObject) or "/AP" in annotation
                or _resolved(annotation.get("/Subtype")) != "/Link"):
            raise PdfImportError("unread_content")


def _inspect_graphics_states(node):
    """Refuse a graphics state that draws or re-fonts text behind the parser's back.

    The parser has no handler for `gs`. A viewer applies it: a state carrying /Font changed
    the font, so "1000" was shown where the parser read "9000", and one carrying a soft mask
    drew its Form's text through a fill.
    """
    from pypdf.generic import DictionaryObject

    states = _resolved(node.get("/ExtGState"))
    if not isinstance(states, DictionaryObject):
        return
    for name in states:
        state = _resolved(states.raw_get(name))
        if isinstance(state, DictionaryObject) and (
                "/Font" in state or isinstance(_resolved(state.get("/SMask")), DictionaryObject)):
            raise PdfImportError("unread_content")


def _resolved(value):
    """Follow indirect references to the object they name; `dict.get` does not."""
    for _ in range(8):
        if not hasattr(value, "idnum"):
            return value
        value = value.get_object()
    raise PdfImportError("structure_invalid")


def _inspect_content(stream, reader, resources):
    """Refuse content the parser would read differently from a viewer, or only in part.

    `resources` is the dictionary this stream's names are looked up in: a page's inherited
    one, or a Form's own. A viewer shown a Form with no resources falls back to the page's
    and draws its text. The parser returns nothing for that Form, without a warning, and for
    a font or Form it cannot find it carries on. So every font a stream selects and every
    Form it invokes must be in its own resources, and text may only follow a font selection
    made in the same stream; a document that relies on anything looser is refused.
    """
    from pypdf.generic import ArrayObject, ContentStream, DictionaryObject, StreamObject

    stream = stream.get_object()
    streams = stream if isinstance(stream, ArrayObject) else [stream]
    if any(not isinstance(item.get_object(), StreamObject) for item in streams):
        raise PdfImportError("structure_invalid")

    resources = _resolved(resources)

    def table(key):
        value = _resolved(resources.get(key)) if isinstance(resources, DictionaryObject) else None
        return value if isinstance(value, DictionaryObject) else {}

    fonts, xobjects = table("/Font"), table("/XObject")
    depth = 0
    font_selected = False
    for operands, operator in ContentStream(stream, reader).operations:
        if operator == b"INLINE IMAGE":
            raise PdfImportError("image_content")
        if not _operands_fit(operator, operands):
            raise PdfImportError("structure_invalid")
        if operator == b"Tf":
            if operands[0] not in fonts:
                raise PdfImportError("structure_invalid")
            font_selected = True
        elif operator in _TEXT_SHOWING:
            if not font_selected:
                raise PdfImportError("structure_invalid")
        elif operator == b"Do":
            if operands[0] not in xobjects:
                raise PdfImportError("structure_invalid")
        if operator == b"BT":
            depth += 1
        elif operator == b"ET":
            depth -= 1
            if depth < 0:
                raise PdfImportError("stream_incomplete")
    if depth:
        # Content that stops inside BT ... ET was cut off mid-text. The parser returns the
        # lines before the cut as if they were the page: 8 of 30 in the reproduction.
        raise PdfImportError("stream_incomplete")


def _inspect_objects(reader):
    """Refuse image-bearing documents and walk the graph for cycles.

    The walk used to also police filter names and verify deflate integrity. Both are gone: eight
    review passes found the same silent truncation through a new spelling each time - a lone
    Flate, Flate behind another filter, Flate behind Flate, the abbreviated /F key - because a
    byte-level parser written here cannot enumerate a syntax that rich. The completeness property
    is now checked where it is actually observable, per page, in `_extract`.
    """
    from pypdf.generic import ArrayObject, DictionaryObject, IndirectObject

    def resolve(value):
        references = set()
        while isinstance(value, IndirectObject):
            identity = (id(value.pdf), value.idnum, value.generation)
            if identity in references:
                raise PdfImportError("structure_invalid")
            references.add(identity)
            value = value.get_object()
        return value

    seen = set()
    seen_containers = set()
    stack = [reader.trailer, reader.root_object]
    visited = 0
    while stack:
        node = stack.pop()
        visited += 1
        if visited > _MAX_OBJECTS:
            raise PdfImportError("structure_invalid")
        if isinstance(node, IndirectObject):
            if node.idnum in seen:
                continue
            seen.add(node.idnum)
            node = node.get_object()
        if isinstance(node, (DictionaryObject, ArrayObject)):
            # Identity, not object number: `node[key]` resolves through __getitem__, so a
            # reference arrives here already dereferenced and never reaches `seen`.
            marker = id(node)
            if marker in seen_containers:
                continue
            seen_containers.add(marker)

        if isinstance(node, DictionaryObject):
            if "/XObject" in node:
                xobjects = resolve(node.raw_get("/XObject"))
                if not isinstance(xobjects, DictionaryObject):
                    raise PdfImportError("structure_invalid")
                for name in xobjects:
                    xobject = resolve(xobjects.raw_get(name))
                    if not isinstance(xobject, DictionaryObject):
                        raise PdfImportError("structure_invalid")
                    subtype = resolve(xobject.raw_get("/Subtype")) if "/Subtype" in xobject else None
                    if subtype is None:
                        if "/Width" in xobject and "/Height" in xobject:
                            raise PdfImportError("image_content")
                        raise PdfImportError("structure_invalid")
                    if subtype == "/Image":
                        raise PdfImportError("image_content")
                    if subtype != "/Form":
                        raise PdfImportError("structure_invalid")
            subtype = node.get("/Subtype")
            if hasattr(subtype, "get_object"):
                subtype = subtype.get_object()
            if subtype == "/Image":
                raise PdfImportError("image_content")
            if "/Annots" in node:
                _inspect_annotations(node)
            if "/ExtGState" in node:
                _inspect_graphics_states(node)
            if subtype == "/Type3" or _resolved(node.get("/PatternType")) == 1:
                # A Type 3 glyph and a tiling pattern cell are each a small content stream of
                # their own. Either can draw a sentence that the parser reads as one letter,
                # or as nothing.
                raise PdfImportError("unread_content")
            if subtype == "/Form":
                _inspect_content(node, reader, node.get("/Resources"))
            if node.get("/Type") == "/XObject" and subtype != "/Form":
                raise PdfImportError("structure_invalid")
            if subtype is None and "/Width" in node and "/Height" in node:
                # Image dictionaries are identified by /Subtype, but a document that omits it and
                # keeps the pixel dimensions is still an image; refusing on shape rather than on
                # the label is the same reason the filter list was an allowlist.
                raise PdfImportError("image_content")
            # Every key is followed. Skipping /Parent, /Length and /Prev saved a few visits
            # and hid whatever a document chose to file under those names: a Form called
            # /Prev was never inspected. The two `seen` sets already stop the walk going round.
            for key in node.keys():
                stack.append(node[key])
        elif isinstance(node, ArrayObject):
            stack.extend(node)


def _inspect_page_tree(reader, page_limit):
    """Refuse a page tree the parser would walk differently from a viewer.

    The parser skips a /Kids entry whose /Type is neither /Page nor /Pages and says nothing.
    With one filler page added, the total still equalled /Count, so a three-page document
    imported as pages one and three plus the filler. Here every node must be a /Page or a
    /Pages with /Kids, must name the node that lists it as its /Parent, may appear once, and
    every /Count must equal the pages actually beneath it.
    """
    from pypdf.generic import ArrayObject, DictionaryObject, IndirectObject

    seen = set()

    def pages_under(reference, parent, depth):
        if depth > 32 or not isinstance(reference, IndirectObject) or reference.idnum in seen:
            raise PdfImportError("structure_invalid")
        seen.add(reference.idnum)
        node = reference.get_object()
        if not isinstance(node, DictionaryObject):
            raise PdfImportError("structure_invalid")
        if parent is not None:
            named = node.raw_get("/Parent") if "/Parent" in node else None
            if not isinstance(named, IndirectObject) or named.idnum != parent:
                raise PdfImportError("structure_invalid")
        kind = _resolved(node.get("/Type"))
        if kind is None:
            # The parser's own rule for a node without /Type, so both walks agree on it.
            kind = "/Pages" if "/Kids" in node else "/Page"
        if kind == "/Page":
            return 1
        kids = _resolved(node.get("/Kids"))
        if kind != "/Pages" or not isinstance(kids, ArrayObject):
            raise PdfImportError("structure_invalid")
        total = 0
        for kid in kids:
            total += pages_under(kid, reference.idnum, depth + 1)
            if total > page_limit:
                raise PdfImportError("too_many_pages")
        count = _resolved(node.get("/Count"))
        if type(count) is bool or not isinstance(count, int) or count != total:
            raise PdfImportError("page_count_mismatch")
        return total

    root = reader.root_object
    pages_under(root.raw_get("/Pages") if "/Pages" in root else None, None, 0)


def _strict_stream_decode(recorder, lenient):
    """Refuse a stream whose filters and their parameters do not line up one to one.

    The parser pairs /Filter with /DecodeParms positionally and stops at the shorter list. A
    stream with two filters and one parameter entry therefore had only its first filter
    applied, and the still-encoded bytes were read as content that draws nothing.
    """
    from pypdf.generic import ArrayObject

    def decode(stream):
        filters = _resolved(stream.get("/Filter"))
        count = len(filters) if isinstance(filters, ArrayObject) else (0 if filters is None else 1)
        if "/DecodeParms" in stream:
            parameters = _resolved(stream.get("/DecodeParms"))
            listed = len(parameters) if isinstance(parameters, ArrayObject) else 1
            if count and listed != count:
                recorder.refuse("structure_invalid")
        return lenient(stream)

    return decode


class _SalvageRecorder(logging.Handler):
    """Notes that the parser repaired or skipped something and carried on.

    pypdf raises when it cannot continue and logs a warning when it can: past its Form XObject
    invocation budget, or after an error inside a Form, it drops the remaining text and returns
    what it has. The page then reads as complete, so the log record is the only evidence.
    """

    def __init__(self):
        super().__init__(level=logging.WARNING)
        self.fired = False
        # The reason a decoder below refused a stream. Recorded as well as raised, because
        # the parser catches exceptions in several places and carries on with what it has.
        self.refusal = None

    def emit(self, record):
        # The record may quote document content; keep the fact and nothing else.
        self.fired = True

    def refuse(self, reason):
        self.refusal = self.refusal or reason
        raise PdfImportError(reason)

    def reason(self, otherwise):
        return self.refusal or otherwise


def _strict_inflate(recorder):
    """A replacement for the parser's Flate decompressor that refuses an unfinished stream.

    pypdf decodes with a streaming decompressor and returns whatever came out when the input
    simply ends: no error, no warning. A stream cut between deflate blocks therefore read as
    15 of a page's 30 lines and was reported as success, and a flipped bit as 23 or 27.

    A zlib stream ends with a final block and a checksum of everything before it. Requiring
    that end to be reached proves the whole stream decoded and matched. Bytes after it are
    harmless and accepted, which is the trailing-byte quirk the parser's own fallback exists
    for. Every Flate decode in the parser goes through this one function, whatever the filter
    is called and wherever the stream sits, so there is no spelling to enumerate.
    """
    import zlib

    from pypdf import filters

    def inflate(data):
        decoder = zlib.decompressobj()
        try:
            output = decoder.decompress(data, filters.get_configuration().zlib_maximum_output_length)
        except zlib.error:
            output = None
        if output is None or not decoder.eof:
            recorder.refuse("stream_incomplete")
        return output

    return inflate


def _refuse_lzw(recorder):
    """LZW streams are refused: nothing in one says whether it is whole.

    The format has no checksum, and the parser's decoder treats running out of input exactly
    like the end-of-data code, so a stream cut at 30% decoded to 5 of a page's 30 lines with
    no error. Flate replaced LZW in PDF 1.2 and current producers do not write it; a document
    that still uses it is refused by name instead of being read on trust.
    """
    def decode(data, decode_parms=None, **kwargs):
        recorder.refuse("unsupported_compression")

    return decode


def _extract(data):
    """Extract with the parser's own salvage warnings treated as refusals."""
    parser_log = logging.getLogger("pypdf")
    recorder = _SalvageRecorder()
    level, disabled = parser_log.level, logging.root.manager.disable
    parser_log.addHandler(recorder)
    parser_log.setLevel(logging.WARNING)
    # A process-wide logging.disable() would hide the records from the recorder as well.
    logging.disable(logging.NOTSET)
    from pypdf import filters

    # If a parser upgrade renames either of these, fail here and not by silently decoding
    # the old way.
    lenient_inflate, lenient_lzw = filters.decompress, filters.LZWDecode.__dict__["decode"]
    lenient_decode = filters.decode_stream_data
    filters.decompress = _strict_inflate(recorder)
    filters.LZWDecode.decode = staticmethod(_refuse_lzw(recorder))
    filters.decode_stream_data = _strict_stream_decode(recorder, lenient_decode)
    try:
        return _extract_recorded(data, recorder)
    except PdfImportError:
        raise
    except Exception:
        if recorder.refusal:
            # The parser wrapped the refusal in an error of its own; keep the reason.
            raise PdfImportError(recorder.refusal) from None
        raise
    finally:
        filters.decompress = lenient_inflate
        filters.LZWDecode.decode = lenient_lzw
        filters.decode_stream_data = lenient_decode
        logging.disable(disabled)
        parser_log.setLevel(level)
        parser_log.removeHandler(recorder)


def _extract_recorded(data, recorder):
    from agora.pdf import MAX_PDF_BYTES, MAX_PDF_PAGES
    from agora.sources import MAX_SOURCE_BYTES

    if len(data) > MAX_PDF_BYTES:
        raise PdfImportError("pdf_too_large")
    if not data.startswith(b"%PDF-"):
        raise PdfImportError("invalid_pdf")

    from agora.pdf_structure import PDFStructureError, validate_pdf_structure

    try:
        validate_pdf_structure(data)
    except PDFStructureError as error:
        raise PdfImportError(str(error)) from None

    from pypdf import PdfReader, overwrite_configuration

    class UnencryptedPdfReader(PdfReader):
        def _handle_encryption(self, password):
            # Refuse before pypdf attempts even empty-password decryption.
            raise PdfImportError("encrypted")

    # Defence in depth. The object walk below is the intended guard, but pypdf decodes XRef
    # streams and object streams during construction - before any walk can run - and a filter
    # there reached a real jbig2dec binary and wrote a temp file. With the binary disabled,
    # pypdf raises instead of spawning, so no filter form can cause external execution.
    overwrite_configuration(jbig2dec_binary=None)
    reader = UnencryptedPdfReader(io.BytesIO(data), strict=True)
    # len(reader.pages) flattens the tree. Inspect /Count before any traversal.
    declared_count = reader.root_object["/Pages"]["/Count"]
    if not isinstance(declared_count, int) or declared_count < 0:
        raise PdfImportError("invalid_pdf")
    if declared_count > MAX_PDF_PAGES:
        raise PdfImportError("too_many_pages")
    _inspect_page_tree(reader, MAX_PDF_PAGES)
    _inspect_objects(reader)
    if recorder.fired or recorder.refusal:
        # The parser read a structure the validator accepted in some other, repaired way.
        raise PdfImportError(recorder.reason("structure_invalid"))

    lines = []
    page_lines = []
    text_bytes = 0
    has_visible_text = False
    for number, page in enumerate(reader.pages, start=1):
        if number > MAX_PDF_PAGES:
            raise PdfImportError("too_many_pages")
        if "/Contents" in page:
            _inspect_content(page["/Contents"], reader, page.get_inherited("/Resources"))
        try:
            text = page.extract_text()
        except Exception:
            raise PdfImportError(recorder.reason("page_extraction_failed")) from None
        if text is None or recorder.fired or recorder.refusal:
            # "Some text, reported as success" is the outcome this importer exists to prevent.
            raise PdfImportError(recorder.reason("page_extraction_failed"))
        if _UNREADABLE.search(text):
            raise PdfImportError("unread_content")
        # Bound the raw text too, before making normalized copies of it.
        if len(text.encode("utf-8")) > MAX_SOURCE_BYTES:
            raise PdfImportError("extracted_text_too_large")
        body = _page_text_lines(text)
        if not _is_visible(text):
            # A page that reads as empty is how silent partial extraction always surfaces: the
            # parser salvages whatever it can from a damaged stream and returns nothing, without
            # raising. Refusing here catches that regardless of filter name, chain, or alias.
            # The trade is explicit: a genuinely blank page refuses its document.
            raise PdfImportError("blank_page")
        has_visible_text = True
        page_lines.append(len(lines))
        page_text = [f"[page {number}]", *body]
        text_bytes += sum(len(line.encode("utf-8")) + 1 for line in page_text)
        if text_bytes > MAX_SOURCE_BYTES:
            raise PdfImportError("extracted_text_too_large")
        lines.extend(page_text)
    if not has_visible_text:
        raise PdfImportError("no_visible_text")
    if len(page_lines) != declared_count:
        # Declared 3, yielded 2. The old code returned success here and called it a 2-page file.
        raise PdfImportError("page_count_mismatch")
    text = "\n".join(lines) + "\n"
    return {
        "text": text,
        "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "page_count": len(page_lines),
        "sha256": hashlib.sha256(data).hexdigest(),
        "page_lines": page_lines,
    }


def main():
    try:
        _set_limits()
        logging.disable(logging.CRITICAL)
        warnings.simplefilter("ignore")
        from agora.pdf import MAX_PDF_BYTES

        data = sys.stdin.buffer.read(MAX_PDF_BYTES + 1)
        try:
            result = _extract(data)
        except PdfImportError as error:
            result = {"error": str(error)}
        output = json.dumps(result, ensure_ascii=True, separators=(",", ":")).encode("ascii")
        _check_memory()
        # The memory watchdog is a repeating SIGALRM. If it is still armed when the interpreter
        # finalises, its handler is gone and the default action kills a worker that already
        # succeeded, which the parent then reports as a refusal. Disarm, then leave immediately.
        signal.setitimer(signal.ITIMER_REAL, 0, 0)
        signal.signal(signal.SIGALRM, signal.SIG_IGN)
        sys.stdout.buffer.write(output + b"\n")
        sys.stdout.buffer.flush()
        os._exit(0)
    except (MemoryError, RecursionError):
        os._exit(1)
    except Exception:
        # No traceback, raw parser diagnostics, or document content on failure.
        os._exit(1)


if __name__ == "__main__":
    main()
