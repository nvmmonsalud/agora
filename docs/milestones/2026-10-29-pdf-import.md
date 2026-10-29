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

## Resource bounds (added after review)

The byte cap bounds the input, not the work the input can demand. A 10 KiB PDF can contain a
compressed stream that decompresses to hundreds of megabytes, which is what happened: extraction
peaked at **349 MB RSS** before the refusal fired. Bounding bytes and calling it bound work was a
claim the code did not support.

1. **Extraction runs in a separate worker process** with a memory ceiling and a wall-clock
   deadline, so a decompression bomb is killed rather than merely refused afterwards. The parent
   refuses with a stable reason; it never inherits the damage.
2. **Pages are capped** before extraction begins, so a document that declares a million pages is
   refused without walking them.
3. **Malformed structure is refused**, not tolerated: the parser runs in strict mode, because a
   file missing `endobj` that still yields "most" of its text is a truncated document reported as
   a complete one.
4. **A page that cannot be read refuses the document.** Partial success is the failure mode this
   whole contract exists to prevent: half a document silently becomes the whole record.
5. **A missing text layer is a refusal** (unchanged), and **JBIG2 is refused before parsing**:
   that codec can invoke an external decoder and write temporary files, which violates the
   no-writes, no-decoding-off-the-machine rule.
6. **Parser diagnostics are silenced.** A parser warning must never carry document content or
   internal detail into a log or an error message.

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

## Open findings — not shipped

Two independent adversarial passes were run against this module. The first found a resource
amplification (a 10 KiB file reaching 349 MB RSS) and partial-document success; both were fixed
in `914527a`. The second found four more, and they are the reason this module is not merged:

1. **Escaped names defeat the JBIG2 guard (P1).** The refusal is a raw substring search for
   `JBIG2Decode`, but PDF names may be hex-escaped, so `/#4A#42#49#47#32Decode` is the same name
   and bypasses it. A guard that a document can spell differently is not a guard. The fix is to
   resolve filter names through the parsed object graph and refuse on the decoded value, and to
   refuse image XObjects rather than trusting that text extraction never touches them.
2. **Parser recovery still allows silent partial extraction (P1).** `strict=True` narrows the
   shapes that survive but does not close the class; a document can still yield some pages and no
   error. The only trustworthy test is structural: every declared page must yield a text object,
   and the file's object/terminator structure must be verified independently of the parser.
3. **`strict=True` does not enforce `endobj` (P2).** Structure has to be checked directly.
4. **The parent's reply validation is weaker than claimed (P2).** It recomputes the *input*
   digest, which proves the worker saw these bytes, not that the text came from them. The commit
   message claiming a compromised worker cannot smuggle a result through overstates it; that
   protection is not available in this design and the sentence must go.

Status: **deferred, PR #34 left unmerged.** PDF import is the widest attack surface in M6 and it
is not on the critical path for the evidence bundle, which is the artifact M6 exists to prove.
Building it to the standard the rest of this codebase holds means name resolution through the
object graph, an independent structural validator, and another adversarial pass; that is a scoped
piece of work, not the last hour of a milestone.
