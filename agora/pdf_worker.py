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

_MEMORY_BYTES = 256 * 1024 * 1024
_CPU_SECONDS = 3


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


def _extract(data):
    from agora.pdf import MAX_PDF_BYTES, MAX_PDF_PAGES, PdfImportError
    from agora.sources import MAX_SOURCE_BYTES

    if len(data) > MAX_PDF_BYTES:
        raise PdfImportError("pdf_too_large")
    if not data.startswith(b"%PDF-"):
        raise PdfImportError("invalid_pdf")
    if b"jbig2decode" in data.lower():
        raise PdfImportError("jbig2")

    from pypdf import PdfReader

    class UnencryptedPdfReader(PdfReader):
        def _handle_encryption(self, password):
            # Refuse before pypdf attempts even empty-password decryption.
            raise PdfImportError("encrypted")

    reader = UnencryptedPdfReader(io.BytesIO(data), strict=True)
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
        text = page.extract_text()
        if text is None:
            raise PdfImportError("invalid_pdf")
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
    return {
        "text": "\n".join(lines) + "\n",
        "page_count": len(page_lines),
        "sha256": hashlib.sha256(data).hexdigest(),
        "page_lines": page_lines,
    }


def main():
    try:
        _set_limits()
        logging.disable(logging.CRITICAL)
        warnings.simplefilter("ignore")
        from agora.pdf import MAX_PDF_BYTES, PdfImportError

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
