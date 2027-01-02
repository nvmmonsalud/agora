# A second reader for PDF import (issue #35)

Status: **steps 1 and 2 are built**, in the change that carries this plan; the owner chose
PDFium on 2026-12-29. Step 3, the complete independent pass, was run the same day on commit
`7254049` and **failed**: `docs/reviews/2026-12-29-pdf-import-third-pass.md`. The issue is
still open, and "If the third pass fails" below is now the owner's decision to take. The two
confirmed defects were fixed afterwards as plain bug fixes, which that section did not foresee
and the owner chose. On 2027-01-02 the owner took the exit: the claim is narrowed in the last
section of `docs/milestones/2026-10-29-pdf-import-threat-model.md` and the issue closes
against it. What follows is the plan as written before the work, against `main` at
`39a8dcd`, after the hardening in #54. It scopes the idea recorded at the
end of `docs/milestones/2026-10-29-pdf-import-threat-model.md`: read each document with a
second, independent parser and refuse when the two disagree.

## What was measured first

The idea was measured before it was scoped, and the result changes it. Two candidate readers
were run over 201 files: the two independent reviewers' reproductions (118), the damage
matrix from `tests/test_pdf_import.py` (74) and nine documents printed to PDF by Chromium.
The comparison was the visible characters of the document as a multiset, after NFKC, so
spacing and reading order do not count as disagreement. "Before" is the importer at
`d417c09`, with none of #54's rules.

| What the importer got wrong before #54 | Cases | PDFium disagrees | pdfminer.six disagrees |
| --- | --- | --- | --- |
| Damaged stream, partly read | 29 | 1 | 1 |
| Crafted document, first review | 15 | 15 | 6 |
| Crafted document, second review | 23 | 13 | 7 |

- **A second reader does not catch a damaged stream.** PDFium, pdfminer.six and poppler all
  salvage the same prefix of a cut or corrupted stream that pypdf does. The strict decoding
  added in #54 is the only thing that closes the finding the issue was opened for.
- **It catches the crafted documents where two parsers read the same bytes differently:**
  surplus operands, an operator followed by NUL, a Form without resources, unpaired
  `/DecodeParms`, a skipped page-tree node, a font set through `gs`. That is 28 of 38, with
  no rule written for any of them.
- **It misses text drawn outside page content.** The ten PDFium missed are seven
  annotations, two soft masks and one `/ToUnicode` map onto noncharacters. PDFium's text
  layer reads page content only, as pypdf's does.
- **It found things #54 did not.** Eight documents the current importer accepts would be
  refused: two import as runs of U+FFFD, two import text the page hides (font size zero, a
  zero text matrix), one has an empty `/ToUnicode` map, two have broken width tables, and
  one is an Adobe-Japan1 CID font with Identity-H where the importer returns `'FFEVF 64%`
  and PDFium reads `Fee due: 10,000 USD`. The last is a silent wrong read on `main` today.
- **Ordinary documents agree.** All seven Chromium documents under the size limit pass with
  both readers, including Japanese text, two columns, a table, a link and two pages. The
  other two (an eight-paragraph page at 17.3 KiB, a styled page at 26 KiB) are over the
  16 KiB limit before any reader runs; that limit is a separate product question.
- **Cost.** PDFium read each file in about 80 ms under the worker's own limits (256 MB
  address space, 3 s CPU, empty environment). `pypdfium2` is one wheel with an 8.5 MB
  native library, BSD-3-Clause and Apache-2.0. `pdfminer.six` is pure Python and MIT, pulls
  in `cryptography`, and catches fewer than half as many.

So the earlier recommendation, that a second reader is the way to close the issue, was
wrong as stated. It is a net behind the rules, not a replacement for them, and it does not
make "what done looks like" true on its own.

## What it would be

- A second worker process, started by the parent only after the validator and the pypdf
  worker have both accepted the document. Same shape as the first: empty environment, the
  same limits and deadline, bytes in on stdin, one JSON reply.
- It returns the text of each page as PDFium reads it. The parent compares it with the
  pypdf text page by page: equal page counts, and equal multisets of visible characters
  after NFKC. Any difference is refused as `readers_disagree`; a second reader that fails
  or times out is refused as `second_reader_failed`.
- The text shown to the operator, the page markers and the line numbers stay pypdf's.
  Nothing an import returns today changes; some imports that succeed today are refused.
- Every rule from #54 stays. The measurement shows which ones the second reader does not
  cover: strict decoding, annotations, soft masks.

## What it costs

- **A native parser on hostile input.** pypdf is pure Python; PDFium is C++. The worker is
  resource-limited and is not a sandbox: same user, same files, same network. Running
  PDFium only on documents that already passed (16 KiB, no images, no encryption, an
  allowlist of content operators) shrinks what it can be made to parse. It does not make a
  memory-safety bug in it harmless. This is attack surface bought with correctness.
- **A dependency the audit does not see into.** `pip-audit` checks `pypdfium2` the package.
  A PDFium advisory reaches this repository only when a new wheel is published and the pin
  is moved.
- **More refusals.** Zero-width glyphs, hidden text and fonts either reader cannot decode
  become refusals. None of the eight seen was an ordinary document, and nine Chromium
  documents are a small sample.
- **It cannot see reordering.** A multiset comparison passes text that both readers hold in
  a different order.

## Acceptance, written before the work

Three gates. The third is the only one that can close the issue.

1. **The second reader earns its place alone.** For each rule in #54 that the measurement
   says it covers (operands and unknown operators, Form resources, `/DecodeParms` pairing,
   page-tree node types, `gs` fonts), a test removes that rule and the document is still
   refused, as `readers_disagree`. A rule that is the only thing refusing its document is
   listed as such.
2. **Ordinary documents still import.** A committed set of generated documents (Chromium
   and `PdfWriter`, built in the test, never committed as binaries) all import with the
   same text as before. The owner also runs their own documents locally and reports only a
   count; private documents are not committed.
3. **A complete independent pass.** One reviewer that wrote none of the code, on a fixed
   diff, attacks all ten areas below and returns a row for each: tested and held, broken,
   or not reached. A claim counts only with a script, its output, and what poppler and a
   PDFium render show.
   - Pass: no confirmed partial or altered read, and no area "not reached".
   - A pass that is cut short is no decision. It is run again; it is not counted.
   - Fail: see "If the third pass fails".

The ten areas, as given to the second pass on 2026-12-27, which reached four of them:

1. Text a viewer shows from outside page content and Forms: annotations, form fields,
   layers, patterns, Type 3 glyphs, soft masks.
2. Fonts and encodings: `/ToUnicode`, `/Differences`, CID fonts, widths, invisible text.
3. Order and layout: displaced, rotated or overlapping text that changes what is read.
4. Predictors and other decode parameters on a single filter.
5. RunLength, ASCIIHex and ASCII85 edge cases, alone and in chains.
6. Content-stream tokenizing: comments, string escapes, hex strings, `#` names, NUL.
7. Resource lookup and inheritance across ancestors, shared and indirect resources.
8. Validator against parser: object and cross-reference streams, incremental updates,
   duplicate objects, `endstream` inside data.
9. The page tree: shared nodes, depth, indirect `/Kids`, odd `/Count` values.
10. Limits inside the parsers that stop reading without a warning.

Agreed outside the property, so that a pass means something: a `/ToUnicode` map that sends
a glyph to a different visible character; an edit that leaves the file internally
consistent; text in a different order.

## Order of work

1. **Corpus first.** Turn both reviewers' reproductions into labelled test builders, each
   with the text a viewer shows. No behaviour change. This is the regression net for
   everything after it and is worth having even if step 2 is never built.
2. **The second reader**, with gates 1 and 2, the two refusal reasons, the pinned
   dependency and a threat-model section recording the trade above.
3. **The third pass**, recorded under `docs/reviews/`. No code in that change.
4. **The owner's decision** on the issue, from that record.

## If the third pass fails

Eleven review passes will then have each found something. No twelfth round of rules: the
importer's claim is narrowed instead, to "the document's text layer as read by two parsers
that agree, shown for review", the issue is closed against that claim, and the threat model
says so. Deciding this now is what keeps the work from having no end.

## Decisions this needs from the owner

- Whether a native parser in the import path is acceptable at all. If not, skip step 2 and
  go from step 1 straight to step 3 on the current code.
- Whether the exclusions under "Acceptance" are acceptable as the edge of the property.
- Whether the exit in "If the third pass fails" is acceptable. On 2026-11-28 the owner
  ruled out relabelling failed reviews as a way to close this issue; this proposes it only
  after a complete pass has failed with both nets in place, and says so in advance.

## Found while measuring, not part of this plan

- The Adobe-Japan1 CID case above imports wrong characters on `main` now. The second
  reader would refuse it. Without the second reader it needs a rule of its own.
- An eight-paragraph page printed from Chromium is larger than the 16 KiB import limit.
