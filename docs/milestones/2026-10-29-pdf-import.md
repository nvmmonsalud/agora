# M6 PDF import

Status: **frozen contract**. Written before implementation; `tests/test_pdf_import.py` defines the
seam and must pass unchanged.

## Why the refusals matter more than the extraction

Extracting text from a PDF is easy until it isn't. A scanned document, an encrypted file or a
file with a `.pdf` name and no PDF inside will all "succeed" at producing nothing, and a source
that is silently empty is worse than a rejected upload: the run proceeds, the council answers
without the evidence, and the citation report says the answer cited nothing — all of it true and
all of it useless.

So the importer refuses loudly instead.

## Surface

```
agora/pdf.py
  extract_pdf_text(data: bytes) -> dict
      {"text", "page_count", "sha256", "page_lines"}
```

`text` is what a source needs: line-oriented, deterministic, and page-addressable.

## Rules

1. **Magic bytes, not the file name.** Input must begin with `%PDF-`. A `.pdf` extension means
   nothing.
2. **Bounded before parsing.** Input larger than `MAX_SOURCE_BYTES` is refused before any parser
   sees it, so a hostile file cannot allocate its way through.
3. **Page markers are explicit.** Extracted text carries a `[page N]` line before each page's
   content, so a citation's line numbers (`L12-L14`) can be mapped back to a page by a reader
   without the PDF. `page_lines` records the first line index of each page.
4. **No text is a refusal, not an empty source.** A document with no extractable text raises
   `PdfImportError("no_visible_text")`. Scanned images are not OCR'd — this importer does not
   pretend vision it does not have.
5. **Encrypted documents are refused**, not decrypted. There is no password to ask for and this
   tool does not guess.
6. **Deterministic.** The same bytes produce byte-identical text, on any machine, in any order.
   Whitespace is normalised: trailing spaces stripped, runs of blank lines collapsed to one, a
   single trailing newline.
7. **No writes, no network, no credentials.** Parsing happens in memory. Nothing is cached to
   disk and nothing leaves the machine.
8. **It composes with the existing source boundary, without widening it.** `prepare_sources`
   accepts `.txt` and `.md` basenames only and rejects control characters other than newline and
   tab. So the extracted text enters as a **text source** — `name` keeps the original document
   name, `filename` describes what the content actually is — and the extractor must already
   produce control-character-free text. pypdf emits form feeds between pages, which the boundary
   would reject *after* a successful extraction; stripping them is the importer's job, not the
   boundary's. Nothing here loosens a security allowlist to make an import fit.

## Dependency

One addition: `pypdf` (pure Python, no system libraries, pinned in `requirements.txt`). Chosen
over PDFium/Poppler bindings because the app is loopback-only and must install with
`uv pip install -r requirements.txt` on a clean machine without a compiler toolchain.

## Not in scope

- OCR. A scanned PDF is refused with a reason, not guessed at.
- Password-protected PDFs.
- Layout reconstruction: columns, tables and footnotes come out as lines, in reading order as the
  PDF stores them. That is a real limitation and belongs in the UI copy, not in a silent promise.
- Page images, annotations or attachments.

## Acceptance

A text PDF imports, its pages are addressable in the extracted text, the extraction is
deterministic, and every unreadable file is refused with a specific reason rather than arriving
as an empty source.
