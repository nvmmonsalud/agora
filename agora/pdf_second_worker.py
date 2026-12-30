"""A second, independent reading of a PDF the first worker has already accepted.

The first worker reads with pypdf. This one reads the same bytes with PDFium and returns the
text of each page, and the parent refuses the document when the two disagree. Two parsers
written apart rarely misread the same bytes the same way: of the 38 crafted documents two
review passes got past pypdf on 2026-12-27, PDFium read 28 differently. It is a net behind
the first worker's rules and not a replacement for them. Every reader salvages the same
prefix of a damaged stream, and PDFium reads page content only, as pypdf does.

PDFium is native code. It runs here and nowhere else: after the validator and the first
worker have accepted the bytes, in its own process, with an empty environment, the first
worker's memory and CPU limits and no permission to write a file.
"""

import hashlib
import json
import os
import resource
import signal
import sys

from agora.pdf_worker import _check_memory, _set_limits


def _read(data):
    import pypdfium2

    from agora.pdf import MAX_SOURCE_BYTES

    document = pypdfium2.PdfDocument(data)
    pages = []
    size = 0
    for index in range(len(document)):
        # Every character PDFium holds for the page, wherever it is placed.
        text = document[index].get_textpage().get_text_range()
        size += len(text)
        # The first reading is at most MAX_SOURCE_BYTES. One many times that is not the same text.
        if size > 4 * MAX_SOURCE_BYTES:
            raise ValueError("text size")
        pages.append(text)
    return pages


def _restrict():
    _set_limits()
    # Nothing here writes a file. Standard output is a pipe, which this does not limit.
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))


def main():
    try:
        _restrict()
        from agora.pdf import MAX_PDF_BYTES

        # The parent sends at most MAX_PDF_BYTES. Anything longer is read cut short, and PDFium
        # does not load a document whose end is missing.
        data = sys.stdin.buffer.read(MAX_PDF_BYTES + 1)
        result = {"pages": _read(data), "sha256": hashlib.sha256(data).hexdigest()}
        output = json.dumps(result, ensure_ascii=True, separators=(",", ":")).encode("ascii")
        _check_memory()
        signal.setitimer(signal.ITIMER_REAL, 0, 0)
        signal.signal(signal.SIGALRM, signal.SIG_IGN)
        sys.stdout.buffer.write(output + b"\n")
        sys.stdout.buffer.flush()
        os._exit(0)
    except BaseException:
        # No traceback, parser diagnostic or document content on failure.
        os._exit(1)


if __name__ == "__main__":
    main()
