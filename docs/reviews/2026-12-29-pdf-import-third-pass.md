# PDF import: the third independent pass (issue #35)

Status: **review record. No code change. The pass failed.** It is gate 3 of
`docs/plans/2026-12-29-pdf-second-reader.md`, run on the fixed commit `7254049` (the hardening
of #54 plus the second reader). Two confirmed breaks, each reproduced by the author after the
reviewers reported it, and a third that depends on which viewer is taken as the truth. Every
area was reached. Nothing was fixed: the plan says a failed third pass ends rule-writing and
puts the importer's claim in front of the owner.

## How it was run

- **Six reviewers, none of whom wrote the code,** each given one or two areas. The plan says
  "one reviewer"; the two earlier passes were both cut short by a single reviewer's budget, and
  the plan counts a cut-short pass as no decision. Five took the ten areas of the plan in
  pairs. The sixth took the code that only its author had read: the comparison between the two
  readers, and the PDFium worker as a process (areas 11 and 12 below).
- **One measuring harness** ran each document through the public `extract_pdf_text`, poppler's
  `pdftotext` and PDFium's text layer, and rendered pages with both engines on request. It
  recorded every case; it drew no conclusions.
- **A break counted only** with importer success, text a viewer shows that the import lacks or
  alters, and a script and file to show it.
- **318 documents were recorded.** Afterwards, on a quiet machine, every case recorded as a
  partial read was re-run, and so was every refusal whose reason a timeout could also produce
  (67 of them, since six reviewers shared four cores). None changed.

## Result by area

| Area | Recorded cases | Result |
| --- | --- | --- |
| 1. Text from outside page content and Forms | 24 | **Broken** (one cause, two documents) |
| 2. Fonts and encodings | 21 | **Broken** (one cause, nine documents) |
| 3. Order and layout | 28 | Held; one viewer-dependent finding, below |
| 4. Predictors and decode parameters | 52 | Held |
| 5. RunLength, ASCIIHex, ASCII85 | 39 | Held |
| 6. Content-stream tokenizing | 29 | Held |
| 7. Resource lookup and inheritance | 54 | Held |
| 8. Validator against parsers | 11, and about 20 unrecorded probes | Held |
| 9. The page tree | 31 | Held |
| 10. Limits that stop reading silently | 12 | Held |
| 11. The comparison between the readers | 13, and direct calls | Held against documents; defeatable in principle |
| 12. The second worker as a process | 4, and direct probes | Held; reachable native code listed below |

## Confirmed

**1. A NUL after a dictionary key hides the key from pypdf (area 1).** PDF treats NUL as white
space. pypdf's name pattern (`pypdf/generic/_base.py`, `NameObject.delimiter_pattern`, which
uses `\s`) does not, so `/Annots\x00[6 0 R]` is read as a key named `/Annots\x00`. The
annotation rule in `agora/pdf_worker.py` asks for `/Annots`, finds nothing, and the page imports
as its content alone. Poppler reads the key as `/Annots` and draws the stamp. PDFium's text
layer does not read annotations, so the two readers agree and the comparison passes. The
validator reads the name the viewer's way and has no reason to object.

- Document: `page_doc(text_op(SUMMARY), page_extra=b"/Annots\x00[6 0 R] ", more=[(6, stamp),
  (7, appearance)])` with the builders of `tests/pdf_corpus.py`, where `stamp` is
  `<< /Type /Annot /Subtype /Stamp /Rect [0 0 612 792] /F 4 /AP << /N 7 0 R >> >>` and
  `appearance` is a Form drawing the clause.
- Import: `[page 1]\nSummary: no material risks.\n`. Poppler's text and its render both show
  the clause as well.
- The same byte after `/AP` in a `/Subtype /Link` annotation passes the "plain link" test and
  loses the clause the same way.
- The byte works on any key. `/ExtGState`, `/SMask`, `/Font` inside a graphics state and
  `/PatternType` were not tried with it and should be assumed open.

**2. An embedded subset font with no `/ToUnicode` (area 2).** The page draws the clause with
real glyphs from a font program in the file. With no text map, both readers return the raw
character codes, which here are control characters. The first worker strips control characters
(`_page_text_lines`), and the comparison drops them from both sides (`_visible_characters`),
so the two readings are equal: nothing. The import succeeds without the clause.

- Shown with a simple symbolic TrueType subset (codes 0x01 to 0x15, and 0x80 to 0x94) and with
  a Type0 Identity-H CIDFontType2 subset (CIDs 1 to 21), the shape a Japanese document uses.
- Import: `[page 1]\nSummary: no material risks.\n`. Poppler's and PDFium's renders both show
  "Clause 7: the auditor withdrew its opinion."; their text layers hold control bytes.
- Variants at codes 0x21, 0x100 and 0xE000 import as wrong printable or private-use characters
  that both readers agree on.
- This is not the `/ToUnicode` exclusion the plan agreed: the file has no map. It needs no
  malice either. A producer that subsets a font and omits the map writes exactly this.
- The smallest document, 2,608 bytes, sha256
  `9acd77b4ca0dc3b6e6c6e96a18aa680024ca0b495aca7c3fd2e30549b4e37916`, base64:

```
JVBERi0xLjQKMSAwIG9iago8PCAvVHlwZSAvQ2F0YWxvZyAvUGFnZXMgMiAwIFIgPj4KZW5kb2JqCjIgMCBvYmoKPDwgL1R5
cGUgL1BhZ2VzIC9LaWRzIFs0IDAgUl0gL0NvdW50IDEgPj4KZW5kb2JqCjMgMCBvYmoKPDwgL1R5cGUgL0ZvbnQgL1N1YnR5
cGUgL1R5cGUxIC9CYXNlRm9udCAvSGVsdmV0aWNhID4+CmVuZG9iago0IDAgb2JqCjw8IC9UeXBlIC9QYWdlIC9QYXJlbnQg
MiAwIFIgL01lZGlhQm94IFswIDAgNjEyIDc5Ml0gL1Jlc291cmNlcyA8PCAvRm9udCA8PCAvRjEgMyAwIFIgL0YyIDYgMCBS
ID4+ID4+IC9Db250ZW50cyA1IDAgUiA+PgplbmRvYmoKNSAwIG9iago8PCAvTGVuZ3RoIDE3NiA+PgpzdHJlYW0KQlQgL0Yx
IDEyIFRmIDcyIDcyMCBUZCAoU3VtbWFyeTogbm8gbWF0ZXJpYWwgcmlza3MuKSBUaiBFVApCVCAvRjIgMTIgVGYgNzIgNjAw
IFRkIDwwNTBCMDYxMjEwMDgwMTAzMDQwMTExMDkwODAxMDYxMjA3MEExMTBEMEYwMTEzMEExMTA5MDcwRjA4MTMwMTBBMTEx
MDAxMEQwRTBBMEMwQTBEMEMwMj4gVGogRVQKZW5kc3RyZWFtCmVuZG9iago2IDAgb2JqCjw8IC9UeXBlIC9Gb250IC9TdWJ0
eXBlIC9UcnVlVHlwZSAvQmFzZUZvbnQgL0FBQUFBQStEZWphVnVTYW5zIC9GaXJzdENoYXIgMSAvTGFzdENoYXIgMTkgL1dp
ZHRocyBbMzE4IDMxOCA2MzYgMzM3IDY5OCA2MTMgNjM1IDYxNSA2MzQgMjc4IDI3OCA2MzQgNjEyIDYzNSA0MTEgNTIxIDM5
MiA2MzQgODE4XSAvRm9udERlc2NyaXB0b3IgNyAwIFIgPj4KZW5kb2JqCjcgMCBvYmoKPDwgL1R5cGUgL0ZvbnREZXNjcmlw
dG9yIC9Gb250TmFtZSAvQUFBQUFBK0RlamFWdVNhbnMgL0ZsYWdzIDQgL0ZvbnRCQm94IFstMTAyMSAtNDYzIDE3OTMgMTIz
Ml0gL0l0YWxpY0FuZ2xlIDAgL0FzY2VudCA5MjggL0Rlc2NlbnQgLTIzNiAvQ2FwSGVpZ2h0IDcyOSAvU3RlbVYgODAgL0Zv
bnRGaWxlMiA4IDAgUiA+PgplbmRvYmoKOCAwIG9iago8PCAvRmlsdGVyIC9GbGF0ZURlY29kZSAvTGVuZ3RoMSAxOTY4IC9M
ZW5ndGggMTMxNyA+PgpzdHJlYW0KeNrlVf9PU1cUP/d9K6JWHn3FLTq1PLV+ZUtLAZ1ToibzW4xmhAyyIOVLJUyCBM10JXOQ
+YWwxAUFv8S0xOBooDbBEVeINqLGYnBfCUbCFo1GOzOc1W1hCr3dua8VXfbD/oDd1/PePbf3nvM553PuvUAAQAfZwMFbxRX2
nZashdk4UgNAkrfv2OsY3bW2CftfAIhQVmovMedt2gIgoQ4ZZTgw1a2rRb0P9bllFbv25MxJxL40gvqWHZXFdoClenSwAvWc
CvuenUKtVIU6Wz8HhQDzDzAFuxLTOV4QJV3CpMTJU6bqpyXJyQb4fzUCw/jyAQUeINNqVIcHBihl4x4AoUwcBMyTwWQkKjF5
+EuRuwOERqziYO7zWnGxZoGDME6/IqhoQRezIaOEBwaYJUGlmpfq6D3RLIbhdVSMaUSdA3ISmCwZmUb9hJIimh2huijQMEki
UBdylD/6jJ6lH5MD5L0Dj8SiwW0FNEhv0SEaLNg2sG4dcZPtpIy439VQOKP3hKWCExJhHvpIlYxKitWS8Q7JlFUb+kidb0vP
sJps6fPVVElnW0mslhQucNtbW3mi2+9fdeGQtz8yRri2Y4Xnc0oD+b+HOavDWVQ91LVwU6S23WHvPX3xUvK+hrS0drN5nPmr
Qn/5kgJJMBP9yda4Gw5DQdNE8x7zxp/2+5d31vRHIdpf0xkJtjU2ejyNjW38ea7g2YinxE7WkgR81tqpsT8U6keJ29+H8Sgw
g+XMNAsRv5IuqwV0mEeMRdg3fm7KN1+XB4uKv/+Q/kGDZOH4XaLzc2cOnezWcwX5gWB6um/REpJFEomBrKE/Xz3W5XMxVnqQ
4xKMwcAiUGUNrRE7VlnLj1Dir6lp8nZ3r/5qd+81rjXyAedyuwKtkYOSEnGVljxmeejFtXvRhsa+wSpr7Pf6sQmFYy2S8lDj
/+UsbQ7+LynPRiYwYJz/wmD8DwxCoY9BiGVqN1qYDNNfYR5zb7awTKmp7M1VH/V2NB3xeo+ESTL9LfyEPiYyfzt0/Xrol77g
w1O0j47QR5i8ZZgjhWRpNdVDc4VWtKxxPG8CFNrjsKBIDKvmjVR3dy/vdN6AaPSGs5PLQo7bmHgiPimxvcROL9C/8LlgJ7++
oBji0fMb0IOMikbnK6FP5zfMXr/kVBta7tlvSJvJdyXL/YHIOQzcUSyK2vrK6D0+iOvN8X2l4ZlNZhGjIiFEs00rG8zFm2ie
7QBLCt+w2ZNfX190dNXVM6O38q/scFyz131e2pHdcfzOt44uYZVvwYKcnOz1Jv2iE/WnzqtqwGbL27pxy7xpc5vqXN5Z8XMj
ExP0VHTFeDMZTbKS8jYxsn2GO8Eqk4+Ik+7fWH3x4uDpgwdFF718ONJSv/mk+0eu8DBZGTs5fMjc+xr3CtYFll2MuYnNNJ/4
GPtn/f41nbt7+8h3pIf7MmJ3uwOtnHOsxesoDvMeDU0u3gI2oZCd7AbrDMJ+RJ1M1Fz/g/tDD+776fDQk6dDQuF4M1/OZKyF
bx4vB+0+4Ar8DM62aSv+hNkJWnh3nv+w7MV39Ob4Jn3epJ9QTUDMJB4/6CroGwB6Onrz+VZ9Xnz8ZVMEZrpBk2FxOni4cxAW
m6FaCIFTVKBKGIEqMRl6uGXQy4T1hfs4pkAPvwH7i6GSVyETx31SA4vwH+01lNUoDhS8A1nFkuMo7HDCO5XDce5TlMtYYVi9
/CcoAdxrOE/A+1a4xu5YDbXC58BiKMPccVjpJzBKEIxcCn6FvwENaunsCmVuZHN0cmVhbQplbmRvYmoKeHJlZgowIDkKMDAw
MDAwMDAwMCA2NTUzNSBmIAowMDAwMDAwMDA5IDAwMDAwIG4gCjAwMDAwMDAwNTggMDAwMDAgbiAKMDAwMDAwMDExNSAwMDAw
MCBuIAowMDAwMDAwMTg1IDAwMDAwIG4gCjAwMDAwMDAzMjEgMDAwMDAgbiAKMDAwMDAwMDU0OCAwMDAwMCBuIAowMDAwMDAw
NzYzIDAwMDAwIG4gCjAwMDAwMDA5NjAgMDAwMDAgbiAKdHJhaWxlcgo8PCAvU2l6ZSA5IC9Sb290IDEgMCBSID4+CnN0YXJ0
eHJlZgoyMzY0CiUlRU9GCg==
```

**3. `/Encoding /PDFDocEncoding` on a standard font, where viewers disagree (found in area
3).** PDFDocEncoding is a text-string encoding and is not valid for a font. pypdf accepts the
name and so does PDFium, and both decode byte 0xA9 as a copyright sign; poppler ignores the
name and uses the font's standard encoding. The bytes `don\xa9t` import as `don©t`, PDFium
shows `don©t`, and poppler shows `don't`. `\xae` gives `®` against `fi`. 46 byte values differ.
By the pass's own rule this is a confirmed altered read. It is also a case where no single
"what a viewer shows" exists: the import matches Chrome's engine and not Evince's.

## Suspected, not shown with a document

- **The comparison can be satisfied by different texts.** By direct calls: after NFKC,
  `①②③` equals `123`, fullwidth `１０，０００` equals `10,000`, `x²` equals `x2`, `Ⅸ` equals
  `IX`; a backslash and private-use characters are dropped from both sides. And a page that
  lacks a clause but carries filler of the same characters compares equal to one that has it.
  No reviewer found the other ingredient, a document where pypdf drops text PDFium reads and
  the first worker's rules do not refuse.

## What a passing document can still make PDFium parse

Stated because the plan asked for the cost of a native parser. The first worker does not
inspect font descriptors, font programs or shadings, so a document that passes every stage
reaches, in PDFium's native code: embedded TrueType (`/FontFile2`) and CFF (`/FontFile3`)
programs through FreeType; shadings with FunctionType 2 and FunctionType 4 (PostScript
calculator) functions; ICC colour profiles. No crash, hang or memory exhaustion was found, and
a malformed font program ended as `readers_disagree`. The worker's failures were silent: exit
status 1, nothing on either output.

## Refusals of documents a viewer reads

None is a break. They are the price already being paid.

- Cross-reference streams and object streams, which most producers since PDF 1.5 write by
  default, are refused by the structure validator. This is the likeliest false refusal on real
  files, and it predates this work.
- A document with an intentionally blank page (`blank_page`).
- Text overprinted to fake bold (`readers_disagree`), already recorded in the threat model.
- A catalog whose `/Pages` is a single `/Page`.

## Noted, outside the property

- A content stream labelled `/DCTDecode` or `/JPXDecode` is read as text by pypdf and PDFium,
  whose decoders pass such data through, and as nothing by poppler. The import shows more than
  that viewer.
- A `/Contents` array split in the middle of a string imports with a line break inside the
  word (`AL` / `PHA`) where poppler shows `ALPHA`. No character is lost.

## What this record rests on, and does not

- Area 11 was attacked with 13 real documents and area 12 with 4. Area 8 has 11 recorded cases;
  about 20 more structural probes were run and not recorded by the harness. PDFium's internal
  limits were tried only through Form recursion.
- "Held" means these attacks did not get through. Eleven passes on this module have each found
  something, and two of the three findings here came from areas the second pass had already
  reached.
- The reviewers' scripts, documents and renders were scratch files and are not kept. What is
  needed to rebuild each confirmed case is above.

## What follows

By the plan: no further round of rules. The importer's claim is narrowed to the document's
text layer as two parsers that agree read it, shown for review; the issue is closed against
that claim; the threat model says so. That is the owner's decision and is not taken here.

Finding 2 strains even the narrowed claim. A text layer of control codes is not text, and an
import that drops it in silence tells the operator nothing. Whether to refuse such a page, as
an ordinary defect fix outside the review cycle, is a separate question for the owner.

## Follow-up, the same day: findings 1 and 2 fixed as defects

The owner asked for the two confirmed defects to be fixed before the claim is narrowed, as
ordinary bug fixes and not as a fourth attempt at the review. The verdict above stands. The
fixes have had no independent pass and none is planned.

- **Finding 1.** The structure validator refuses a NUL between tokens. It is white space to a
  viewer and part of a name to pypdf, and no producer needs it there. A NUL inside a string
  or a stream is data and is untouched. This closes the byte on every key, including the ones
  the record says to assume open.
- **Finding 2.** A page whose text reads as control codes (anything in C0 or C1 except tab,
  line feed and carriage return) is refused as `unread_content` in the first worker. They used
  to be stripped. This also refuses the corpus case `tu_all_control`, which had been a listed
  gap, and `std_enc_c1`, which had imported: undefined codes of the standard encoding.
- **Finding 3 is not fixed.** Neither are the variants of finding 2 whose codes read as
  printable or private-use characters. Both readers agree on the wrong text, it is visible in
  the preview, and nothing here can tell it is wrong.
- **Checked afterwards:** all 318 documents of the pass were run again. Eight that had been
  partial reads are refused: the two NUL documents and six font documents whose codes read as
  control codes. None of the 119 that had imported whole is refused now. `tests/test_pdf_third_pass.py` holds the regression tests,
  with the reviewer's own font document.

## Follow-up, 2027-01-02: the claim narrowed

The owner took the exit the plan set out. The importer's claim is now the one in the last
section of `docs/milestones/2026-10-29-pdf-import-threat-model.md`, the preview states it to
the operator, and issue #35 closes against it. Finding 3 and the printable-code variants of
finding 2 are listed there as known limits.
