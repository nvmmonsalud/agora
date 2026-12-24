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


# A body line a reader or a model would take for this importer's own "[page N]" marker.
_MARKER_LIKE = re.compile(r"\s*\[\s*page\s+[0-9]+\s*\]", re.IGNORECASE)


def _page_text_lines(text):
    # U+2028/U+2029 are line breaks a textarea does not show as one; make them ordinary.
    text = re.sub("\r\n|[\r\u2028\u2029]", "\n", text)
    text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]", "", text)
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


def _inspect_content(stream, reader):
    """Inspect parsed operators; strings and comments are not inline image operators."""
    from pypdf.generic import ArrayObject, ContentStream, StreamObject

    stream = stream.get_object()
    streams = stream if isinstance(stream, ArrayObject) else [stream]
    if any(not isinstance(item.get_object(), StreamObject) for item in streams):
        raise PdfImportError("structure_invalid")
    if any(operator == b"INLINE IMAGE" for _, operator in ContentStream(stream, reader).operations):
        raise PdfImportError("image_content")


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
            if subtype == "/Form":
                _inspect_content(node, reader)
            if node.get("/Type") == "/XObject" and subtype != "/Form":
                raise PdfImportError("structure_invalid")
            if subtype is None and "/Width" in node and "/Height" in node:
                # Image dictionaries are identified by /Subtype, but a document that omits it and
                # keeps the pixel dimensions is still an image; refusing on shape rather than on
                # the label is the same reason the filter list was an allowlist.
                raise PdfImportError("image_content")
            for key in node.keys():
                if key in ("/Parent", "/Length", "/Prev"):
                    continue
                stack.append(node[key])
        elif isinstance(node, ArrayObject):
            stack.extend(node)


class _SalvageRecorder(logging.Handler):
    """Notes that the parser repaired or skipped something and carried on.

    pypdf raises when it cannot continue and logs a warning when it can: past its Form XObject
    invocation budget, or after an error inside a Form, it drops the remaining text and returns
    what it has. The page then reads as complete, so the log record is the only evidence.
    """

    def __init__(self):
        super().__init__(level=logging.WARNING)
        self.fired = False

    def emit(self, record):
        # The record may quote document content; keep the fact and nothing else.
        self.fired = True


def _extract(data):
    """Extract with the parser's own salvage warnings treated as refusals."""
    parser_log = logging.getLogger("pypdf")
    recorder = _SalvageRecorder()
    level, disabled = parser_log.level, logging.root.manager.disable
    parser_log.addHandler(recorder)
    parser_log.setLevel(logging.WARNING)
    # A process-wide logging.disable() would hide the records from the recorder as well.
    logging.disable(logging.NOTSET)
    try:
        return _extract_recorded(data, recorder)
    finally:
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
    _inspect_objects(reader)
    # len(reader.pages) flattens the tree. Inspect /Count before any traversal.
    declared_count = reader.root_object["/Pages"]["/Count"]
    if not isinstance(declared_count, int) or declared_count < 0:
        raise PdfImportError("invalid_pdf")
    if declared_count > MAX_PDF_PAGES:
        raise PdfImportError("too_many_pages")
    if recorder.fired:
        # The parser read a structure the validator accepted in some other, repaired way.
        raise PdfImportError("structure_invalid")

    lines = []
    page_lines = []
    text_bytes = 0
    has_visible_text = False
    for number, page in enumerate(reader.pages, start=1):
        if number > MAX_PDF_PAGES:
            raise PdfImportError("too_many_pages")
        if "/Contents" in page:
            _inspect_content(page["/Contents"], reader)
        try:
            text = page.extract_text()
        except Exception:
            raise PdfImportError("page_extraction_failed") from None
        if text is None or recorder.fired:
            # "Some text, reported as success" is the outcome this importer exists to prevent.
            raise PdfImportError("page_extraction_failed")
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
