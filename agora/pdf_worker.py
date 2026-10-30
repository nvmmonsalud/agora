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
from agora.pdf import PdfImportError

_MEMORY_BYTES = 256 * 1024 * 1024
_CPU_SECONDS = 3

# An ALLOWLIST, not a denylist. A denylist of dangerous codecs is the same mistake as a denylist
# of model names: JBIG2Decode can be written /#4A#42#49#47#32Decode, and the next external codec
# has a name nobody listed. Anything not decoded in-process by the parser refuses.
_INTERNAL_FILTERS = frozenset({
    "/FlateDecode", "/Fl", "/ASCIIHexDecode", "/AHx", "/ASCII85Decode", "/A85",
    "/LZWDecode", "/LZW", "/RunLengthDecode", "/RL",
})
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


def _page_text_lines(text):
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]", "", text)
    lines = []
    for line in text.split("\n"):
        line = line.rstrip()
        if line or (lines and lines[-1]):
            lines.append(line)
    if lines and not lines[-1]:
        lines.pop()
    return lines


_LINE_ENDINGS = re.compile(rb"\r\n?")
_OBJ_HEAD = re.compile(rb"[ \t]*\d+[ \t]+\d+[ \t]+obj\b")
_END_OBJ = re.compile(rb"[ \t]*endobj\b")


def _skeleton(data):
    """Mask comments, strings and stream bodies, leaving only file-level structure.

    Counting bytes was wrong in every direction review tried: an `endobj` inside a string or a
    `%` comment could balance a terminator that was missing, an object header inside a string was
    counted, and a multi-line string could hide the objects after it. One pass that understands
    the three contexts is the only way to count what the file actually declares.
    """
    out = bytearray()
    index = 0
    size = len(data)
    while index < size:
        byte = data[index:index + 1]
        if byte == b"%":
            end = data.find(b"\n", index)
            index = size if end < 0 else end
            continue
        if byte == b"(":
            depth = 1
            index += 1
            while index < size and depth:
                char = data[index:index + 1]
                if char == b"\\":
                    index += 2
                    continue
                if char == b"(":
                    depth += 1
                elif char == b")":
                    depth -= 1
                index += 1
            continue
        if byte == b"<" and data[index:index + 2] == b"<<":
            out += b"<<"
            index += 2
            continue
        if byte == b">" and data[index:index + 2] == b">":
            out += b">>"
            index += 2
            continue
        if data[index:index + 6] == b"stream":
            after = index + 6
            if data[after:after + 2] == b"\r\n":
                after += 2
            elif data[after:after + 1] in (b"\n", b"\r"):
                after += 1
            end = data.find(b"endstream", after)
            index = size if end < 0 else end + len(b"endstream")
            continue
        out += byte
        index += 1
    return bytes(out)


_STRUCTURE_TOKEN = re.compile(
    rb"(?m)^[ \t]*(?P<open>\d+[ \t]+\d+[ \t]+obj)\b|(?P<close>endobj)\b"
)


def _check_structure(data):
    """Validate the file from its bytes, so a lenient parser cannot call a broken file whole.

    Tokens are paired in order, not counted. Equal counts accept a file whose first object was
    never terminated as long as some stray `endobj` appears later, and the parser reads it
    happily; only sequencing rejects that. `obj` is anchored to a line start because it is the
    only form a real header takes, while `endobj` is matched anywhere, since `>> endobj` on one
    line is common and refusing it was a false refusal.
    """
    if not data.rstrip().endswith(b"%%EOF"):
        raise PdfImportError("structure_invalid")
    if b"startxref" not in data:
        raise PdfImportError("structure_invalid")
    normalised = _LINE_ENDINGS.sub(b"\n", data)
    skeleton = _skeleton(normalised)
    open_object = False
    objects = 0
    for token in _STRUCTURE_TOKEN.finditer(skeleton):
        if token.group("open") is not None:
            if open_object:
                raise PdfImportError("structure_invalid")
            open_object = True
            objects += 1
        else:
            if not open_object:
                raise PdfImportError("structure_invalid")
            open_object = False
    if open_object or objects == 0:
        raise PdfImportError("structure_invalid")


def _ascii_hex(data):
    cleaned = re.sub(rb"[^0-9A-Fa-f]", b"", data.split(b">")[0])
    if len(cleaned) % 2:
        cleaned += b"0"
    return bytes.fromhex(cleaned.decode("ascii"))


def _ascii85(data):
    import base64

    body = data.strip()
    if body.startswith(b"<~"):
        body = body[2:]
    body = body.split(b"~>")[0]
    return base64.a85decode(body, adobe=False)


def _run_length(data):
    out = bytearray()
    index = 0
    while index < len(data):
        length = data[index]
        index += 1
        if length == 128:
            break
        if length < 128:
            out += data[index:index + length + 1]
            index += length + 1
        else:
            out += data[index:index + 1] * (257 - length)
            index += 1
    return bytes(out)


_PREFIX_DECODERS = {
    "/ASCIIHexDecode": _ascii_hex, "/AHx": _ascii_hex,
    "/ASCII85Decode": _ascii85, "/A85": _ascii85,
    "/RunLengthDecode": _run_length, "/RL": _run_length,
}

_CANONICAL = {
    "/Fl": "/FlateDecode", "/AHx": "/ASCIIHexDecode", "/A85": "/ASCII85Decode",
    "/RL": "/RunLengthDecode", "/LZW": "/LZWDecode",
}


def _verify_flate(node):
    """A corrupt deflate stream must refuse, not decode to whatever the parser can salvage.

    pypdf recovers partial data from a damaged stream without raising: a truncated stream yielded
    an empty page and a successful import. Strict zlib is the check the parser does not perform.

    Flate anywhere in the filter chain is checked, not just Flate alone. An earlier version
    required the filter list to be exactly one Flate name, so `[/ASCIIHexDecode /FlateDecode]`
    sailed past it and the same silent truncation returned - the bug simply moved to a different
    spelling. The filters before Flate are decoded here so the deflate layer can be tested; a
    chain whose prefix cannot be decoded (LZW) is refused rather than assumed intact.
    """
    from pypdf.generic import EncodedStreamObject

    if not isinstance(node, EncodedStreamObject):
        return
    filters = node.get("/Filter")
    if filters is None:
        return
    chain = [_CANONICAL.get(name, name) for name in _names_of(filters)]
    if "/FlateDecode" not in chain:
        return
    position = chain.index("/FlateDecode")
    raw = getattr(node, "_data", None)
    if not isinstance(raw, (bytes, bytearray)):
        return
    payload = bytes(raw)
    for name in chain[:position]:
        decoder = _PREFIX_DECODERS.get(name)
        if decoder is None:
            raise PdfImportError("stream_unverified")
        try:
            payload = decoder(payload)
        except Exception:
            raise PdfImportError("stream_corrupt") from None
    import zlib

    decompressor = zlib.decompressobj()
    try:
        decompressor.decompress(payload)
    except zlib.error:
        raise PdfImportError("stream_corrupt") from None
    if not decompressor.eof:
        raise PdfImportError("stream_corrupt")


def _names_of(value):
    if isinstance(value, list):
        return [str(item) for item in value]
    return [str(value)]


def _inspect_objects(reader):
    """Resolve filter names through the object graph; refuse images and non-local decoders.

    Iterative, with a visited set. A recursion depth limit was wrong twice: it counted the length
    of a linear /Next bookmark chain and the depth of a structure tree as if they were nesting,
    so an ordinary long report was refused as malformed. Cycles are broken by object number, and
    the only ceiling is on total objects visited, which is a resource bound rather than a
    structural judgement.
    """
    from pypdf.generic import ArrayObject, DictionaryObject, IndirectObject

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
            # reference arrives here already dereferenced and never reaches `seen`. Without this,
            # a dict-only cycle (/K <-> /P) walks until the budget refuses a valid document.
            marker = id(node)
            if marker in seen_containers:
                continue
            seen_containers.add(marker)

        if isinstance(node, DictionaryObject):
            subtype = node.get("/Subtype")
            if hasattr(subtype, "get_object"):
                subtype = subtype.get_object()
            if subtype == "/Image":
                raise PdfImportError("image_content")
            filters = node.get("/Filter")
            if filters is not None:
                for name in _names_of(filters):
                    if name not in _INTERNAL_FILTERS:
                        raise PdfImportError("external_decoder")
            _verify_flate(node)
            for key in node.keys():
                if key in ("/Parent", "/Length", "/Prev"):
                    continue
                stack.append(node[key])
        elif isinstance(node, ArrayObject):
            stack.extend(node)


def _extract(data):
    from agora.pdf import MAX_PDF_BYTES, MAX_PDF_PAGES
    from agora.sources import MAX_SOURCE_BYTES

    if len(data) > MAX_PDF_BYTES:
        raise PdfImportError("pdf_too_large")
    if not data.startswith(b"%PDF-"):
        raise PdfImportError("invalid_pdf")
    _check_structure(data)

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

    lines = []
    page_lines = []
    text_bytes = 0
    has_visible_text = False
    for number, page in enumerate(reader.pages, start=1):
        if number > MAX_PDF_PAGES:
            raise PdfImportError("too_many_pages")
        try:
            text = page.extract_text()
        except Exception:
            raise PdfImportError("page_extraction_failed") from None
        if text is None:
            raise PdfImportError("page_extraction_failed")
        # Bound the raw text too, before making normalized copies of it.
        if len(text.encode("utf-8")) > MAX_SOURCE_BYTES:
            raise PdfImportError("extracted_text_too_large")
        body = _page_text_lines(text)
        has_visible_text = has_visible_text or any(line.strip() for line in body)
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
