# PDF import: threat model and acceptance criteria

Status: **scoping document with the work now implemented.** PR #34 remains a draft, but its P1s
are closed and a fourth review found no security-mechanism defect — two false-refusal P2s and three
unsupported claims, all corrected in `77a9985` and the commit that follows it. This line previously
said "two unfixed P1s", which was true when written and false within the hour.

## Why this is deferred rather than patched

Two adversarial passes were run. The first found resource amplification (a 10,345-byte file
reaching 349 MB RSS) and silent partial-document success; both were fixed. The second found two
more P1s that are structural rather than incidental:

1. **Escaped names defeat the codec guard.** The JBIG2 refusal searched raw bytes for
   `JBIG2Decode`. PDF names are hex-escapeable, so `/#4A#42#49#47#32Decode` is the same name and
   reopens the external-decoder path. A guard a document can re-spell is not a guard.
2. **Parser recovery still permits silent partial extraction.** `strict=True` narrows the shapes
   that survive; it does not close the class. A document can yield some pages and no error, which
   is the "half a record reported as whole" failure the contract exists to prevent.

## Threat model

Assumptions, stated so they can be argued with:

| Question | Answer |
|---|---|
| Who supplies the PDF? | The operator, or a counterparty whose documents the operator is reviewing |
| Is the operator hostile? | No |
| Is the document hostile? | **Possibly yes** — that is the Agora use case: evidence review of third-party documents |
| Trust boundary | The PDF crosses into the process that holds the operator's sessions and sources |
| What is at risk | Availability of the operator's machine; confidentiality of local files; integrity of the evidence a run cites |

The confidentiality and integrity risks are why "it runs in a worker with a memory limit" is not
sufficient: the failures of interest are **a decoder writing to disk** and **a document claiming
text it does not contain**, neither of which a memory ceiling addresses.

Explicitly out of scope: a hostile PDF exploiting a memory-safety bug in a C extension. The
answer to that class is not input validation, it is not shipping a C parser.

## Acceptance criteria for the scoped fix

1. **No external decoder, ever.** The enforcement is the **disabled capability**, not a name list:
   `jbig2dec_binary=None` makes the parser raise instead of spawning, and a fresh-process test with
   a recording stub on PATH proves the decoder refuses. Filter-name policing was implemented and
   withdrawn: four passes reached a decoder-shaped bypass through a new spelling each time
   (`/Filter`, a chain, a double chain, the abbreviated `/F` key), and object-stream filters are
   decoded by pypdf before any walk can see them. A name list enumerates a syntax that is richer
   than the list. Image **XObject dictionaries** are refused on `/Subtype /Image` or on
   `/Width`+`/Height` without a subtype. **Inline images are not detected:** a scan for the `BI`
   operator refused ordinary text containing those letters and still missed an inline image inside
   a Form XObject, so it was removed rather than refined. Inline images are a rendering concern,
   not a codec-execution path, and the decoder binary is disabled regardless.
2. **No writes.** Extraction performs no file creation. Two mechanisms, and the honest split
   between them: the **decoder boundary** (`jbig2dec_binary=None`) is what makes an external write
   impossible, and a test proves the decoder refuses without spawning a stub on PATH; the
   **filesystem trap** is a weaker observation — it compares the directory before and after, so a
   write created and removed inside the run is invisible to it. An earlier version of this
   criterion said the property was "verified by running with a filesystem trap rather than by
   inspection", which over-credited the trap.
3. **Completeness is checked where it is observable: per page.** The byte-level structure checker
   was **withdrawn**. It paired object/terminator tokens over a masked copy of the file, and eight
   passes produced both failure directions from it: a `stream` substring inside a font name masked a
   missing terminator (bypass), a font named `BitstreamVeraSans-Roman` refused a valid document
   (false refusal), and the balanced-counts file was accepted until tokens were paired in sequence.
   A syntax I parse myself, to police a parser that implements the same syntax more completely,
   cannot win. **Not checked at all now:** trailing bytes after `%%EOF`, object/terminator balance,
   xref offset accuracy. A file broken in those ways is refused only if the parser refuses it or a
   page comes back empty.

4. **A page cannot be silently half-read - in its empty form.** Every declared page must yield
   at least one character that is printable and not a space; a page that yields nothing of that
   kind refuses the whole document (`blank_page`). This
   replaces every filter-level check, because per-page emptiness is how the failure has always
   surfaced: a truncated Flate stream decoded to nothing and the document was reported successful.
   The property is now independent of spelling - a chain, an alias, an object stream, a predictor -
   since none of them change what the page reads as. **The trade is explicit:** a genuinely blank
   page refuses its document. **The limitation is explicit too:** this detects a page that reads as
   *empty*, not one that yields *some* text from a partially decoded stream. Measured in the
   tenth pass: cuts leaving **1 of 30 lines** are accepted (4/126 Flate, 232/681 raw,
   16/254 ASCIIHex+Flate, 4/134 double-Flate, 7/153 predictor), and a truncated Form XObject with
   one surviving line is accepted with the rest dropped. The emptiness test also counts a
   printable-but-blank glyph, such as a Hangul filler or an empty Braille cell, as text: it can
   tell invisible-but-unprintable from visible, not invisible-though-printable. Enumerating those
   code points is the same exercise that failed four times on filter names, so it is stated here
   instead.
   History: passes 5, 6, 7 and 8 each found the same silent truncation one spelling further in, and
   each previous fix added a decoder or a name to a list. Those decoders are deleted (the worker
   went from 378 lines at `7164e15` to 233 at `5cd4adc`) and the check moved to the one place the
   symptom is unambiguous.

5. **Bounded work, not just bounded bytes.** Already implemented: worker process, address-space
   and CPU ceilings, RSS watchdog, page cap. Keep, and add a wall-clock assertion per document.
6. **Claims must match the mechanism.** (Implemented as the output digest, with the boundary
   stated: the digest proves the worker's reply is internally consistent and that the parent
   recomputes the same bytes it will publish. It does **not** prove the text came from the
   document. A compromised worker is outside this threat model, and a reply that fabricates text
   with a matching digest is not detected by this check.) The current parent-side check recomputes the *input*
   digest; it proves the worker saw the bytes, not that the text came from them. Either add a
   digest of the extracted text computed inside the worker and cross-checked, or state plainly
   that a compromised worker is outside this threat model. Do not claim protection that does not
   exist.
7. **An adversarial pass that returns PASS.** Ten passes have run against this module and **all ten
   returned FAIL**. The ninth and tenth ran against the redesigned boundary. No pass has returned
   PASS, and this document does not claim one has; a passing pass is still outstanding work, not a
   formality.

## What "done" looks like

A document that cannot be fully and safely read is refused with a specific reason; the failure
mode "some text, reported as success" does not exist; and the whole module is smaller, because
refusing image-bearing PDFs removes more code than it adds.

*This was never shown to be true, and on 2027-01-02 the owner replaced it with a narrower claim.
It is kept here as written. See "The claim, narrowed" at the end of this document.*

## Considered and rejected

- **Fixing the two P1s inside the M6 milestone.** The milestone's artifact is a portable evidence
  bundle; that shipped and is verified. Parser hardening has no natural stopping point, and
  finishing it under milestone pressure is how the third and fourth findings arrive in production.
- **Deleting PR #34.** The findings are real, the fixed parts are sound, and the module is wanted;
  it needs a proper scope, not a funeral.
- **Sandboxing with an OS-level jail.** Worth revisiting, but it does not fix criteria 3, 4 or 6,
  which are correctness problems, not isolation problems.


---

## Third review (2026-10-30): what it found, and what closed it

The first two passes are closed in `d15f51f`. A third pass against that commit found one P1 and
three P2s, all reproduced here rather than taken on trust:

- **[P1] XRef streams and object streams are decoded before the allowlist walk runs.** pypdf
  decodes them during reader construction, so a `/Filter` on an xref stream or an `/ObjStm` was
  never inspected. With a `jbig2dec` on PATH, the worker **executed it** and wrote
  `TMPDIR/tmpXXXX/image.jbig2` — the exact failure this threat model exists to prevent, in a
  vector the object walk cannot reach. Closed at the mechanism, not the walk:
  `overwrite_configuration(jbig2dec_binary=None)` makes the decoder raise instead of spawning, so
  no filter form can cause external execution regardless of what the walk misses. A test asserts
  the boundary is installed and that the decoder refuses.
- **[P2] The caller's digest cross-check was unverified.** Deleting it left every test passing:
  the earlier mutation had removed the worker's *key*, which is a different change. A forged-reply
  test now drives it, and deleting the cross-check fails it.
- **[P2] `/Subtype 101 0 R` bypassed the image refusal.** Indirect values are now resolved.
- **[P2] The object counters were blind to stream bodies.** Text inside a stream could look like
  an object header, and an `endobj` inside a stream could balance one that was missing. Stream
  bodies are stripped before counting, with a test for the false-refusal case.

**What this review changed about the claims.** "No external decoder, ever" now means: no external
decoder can be *launched*, because the binary is disabled in the parser's configuration. It does
not mean every filter is visible to the walk — xref-stream and object-stream filters are not, and
the walk no longer claims to be the whole story.

**No longer true, because the byte check is gone.** The paragraph above describes a checker that
was removed after the eighth pass; there is no token pairing, no stream stripping and no xref-offset
opinion left in the module. A document whose offsets are mildly wrong is now refused only if the
parser refuses it or a page reads as empty. The supported class is image-free, non-encrypted
documents the parser can decode; a filter chain is no longer refused, it is simply decoded by the
parser like any other, and the completeness signal is the per-page emptiness check.

## Measured size of the redesign, because the first numbers were wrong

The commit that introduced the redesign said "427 to 233 lines" and "173 deleted". Measured with
`git show <rev>:agora/pdf_worker.py | wc -l`: `14c8915` 427, `7164e15` 378, `5cd4adc` 233. The
redesign's own numstat is 14 added and 159 deleted, net 145 lines - not 173, and the 427 line
count belonged to two commits earlier. `_INTERNAL_FILTERS` was also reported deleted in that commit
and was still present at lines 24-27; it is deleted now. A claim about the size of a change is as
checkable as a claim about behaviour, and this one was wrong in the same way the behavioural claims
kept being wrong.

## Adversarial review (2026-12-16): two claims that were false, and what closed them

An independent pass attacked the importer through the public `extract_pdf_text` only. The
resource and isolation guards held. Two evidence-integrity claims did not.

- **"Some text, reported as success" did exist on structurally valid documents.** The per-page
  emptiness check only sees a page that yields *nothing*. pypdf stops expanding Form XObjects
  after 5000 invocations, and skips a Form whose font it cannot decode, logging a warning each
  time and returning the text gathered so far. A 2.2 KB document returned its summary line and
  dropped the Form holding the body. The worker now records any pypdf warning raised between
  parser construction and the end of each page and refuses: `structure_invalid` before the first
  page, `page_extraction_failed` after. A warning is how this parser says it repaired or skipped
  something and carried on, which is exactly the outcome this importer exists to refuse. The
  trade is explicit: a document the parser can only read by repairing it is now refused.
- **The reviewed text was not the sent text.** Only C0/C1 controls were stripped, so Unicode tag
  characters, bidi overrides and zero-width characters mapped through `/ToUnicode` passed the
  reader's preview unseen and reached models verbatim. Format characters (category Cf) and
  noncharacters are now removed in the worker, U+2028/U+2029 become ordinary line breaks, and the
  parent refuses a reply that still carries any of them. The trade is explicit here too: zero-width
  joiners used by Persian, Indic scripts and emoji sequences are dropped with the hidden ones.
  Private-use and unassigned code points are kept, because they render visibly and because the
  unassigned category also holds ideographs newer than the interpreter's Unicode tables.

**Stale statements above, left as written.** `pdf_structure.py` returned in `ab19c8f`, so "the byte
check is gone" and "offsets are not checked" describe an intermediate state, and inline images are
now refused by `_inspect_content`. A side effect of the warning refusal is that the validator and
parser disagreement on a TAB inside an xref entry now refuses instead of extracting text from an
object the validator never parsed; the validator itself still accepts the TAB.

**Closed in a follow-up to that pass.**

- *Page markers were forgeable.* Body text containing `[page 2]` on its own line was
  indistinguishable from the importer's marker, and the client discards `page_lines`, so a
  one-page document read as three. A body line that reads as a marker, in any case or spacing,
  is now kept with its bracket escaped (`\[page 2]`), and the parent refuses a reply whose count
  of unescaped marker lines differs from its page count.
- *The validator accepted a TAB inside an xref entry.* It now requires single spaces, so the
  disagreement with the parser is refused by the validator itself and no longer depends on the
  parser happening to warn.
- *Guards with no test of their own.* The rlimits (that `main` installs them first, and that
  they bind), the worker deadline, the worker's control-character strip, each part of the
  parent's reply check, the per-page limit and the reader's refusal to attempt decryption each
  have a test now. Every one was checked by removing its guard and watching that test fail.

**Still open.** The worker is resource-limited but is not a sandbox: it runs as the same user
with the same filesystem and network. Inline images inside Type 3 glyph procedures, tiling
patterns and appearance streams without `/Subtype /Form` are not inspected.

## Re-check (2026-12-26): a damaged stream is still partly read

Issue #35 was re-checked before closing it, and it stays open. One page of thirty text lines
was damaged in 81 ways and imported through the public `extract_pdf_text`. **Sixteen came
back with some of the lines and were reported as success**; 50 were refused and 15 were
complete.

- *Flate cut short between flush points:* 15, 18, 21 and 28 of 30 lines.
- *A single flipped bit in a Flate stream:* 23, 27 and 29 of 30 lines, and once none.
- *An uncompressed content stream cut inside its text object:* 8, 18 and 27 of 30 lines.

The parser's decompressor returns whatever it decoded when a stream simply ends, without an
error and without a warning, so neither the emptiness check nor the warning refusal added on
2026-12-16 sees it. "What done looks like" above is therefore still not true.

Two guards were tried in the worker and then removed again, as a measurement and not a fix:
replacing the parser's decompress function with one that requires the zlib stream to reach
its end, and requiring every content stream's `BT`/`ET` operators to balance. With both, none
of the 81 inputs was partly read (74 refused, 7 complete) and 108 of the 109 PDF cases
passed; the one failure expected the reason `blank_page` where the new refusal comes first.
This is recorded as a direction for separately scoped work with its own acceptance check, as
the issue asks. It is not implemented.

## Hardening (2026-12-27): what two independent passes found, and what is still not true

The two guards measured on 2026-12-26 are now implemented, and the work was then attacked
twice by reviewers who did not write it. **Both passes failed it.** Everything they confirmed
that has a structural rule is closed below; the property in "What done looks like" is still
not established, and issue #35 stays open.

**Damaged streams (the 2026-12-26 finding).** A matrix of 100 damaged inputs, kept as a
test, went from 21 partly read to none (91 refused, 9 read whole).

- Every Flate decode goes through a decompressor that must reach the zlib stream's verified
  end (`stream_incomplete`). It replaces the parser's own function for the length of an
  extraction, so there is no filter spelling to enumerate.
- A content stream's `BT`/`ET` operators must balance (`stream_incomplete`).
- LZW streams are refused (`unsupported_compression`). LZW has no checksum and the parser
  treats running out of data as the end marker: a cut stream came back as 5 of 30 lines.
- A refusal raised inside the parser is recorded and re-checked after construction and after
  each page, so a parser that swallows the exception still refuses.

**First independent pass: four crafted documents a viewer read whole.** Poppler showed the
clause in each; the importer reported success without it.

- A Form with no font resources of its own: a viewer falls back to the page's, the parser
  returns nothing. Content may now use only fonts and Forms in its own resources, and may
  show text only after selecting a font in the same stream.
- Two filters with one `/DecodeParms` entry: the parser pairs the lists and stops at the
  shorter. Filters and parameters must line up one to one.
- A Form filed under the key `/Prev`, `/Parent` or `/Length`: the object walk skipped those
  keys. It follows every key now.
- A page of an unexpected `/Type` plus a filler page so the total matched `/Count`. The page
  tree is walked independently: each node is a `/Page` or a `/Pages` with `/Kids`, names its
  lister as `/Parent`, appears once, and every `/Count` is true.

**Second independent pass: seven more.**

- Surplus operands (`0 (clause) Tj`, `/Empty /Body Do`): a viewer reads the operands nearest
  the operator, the parser the first. An operator followed by NUL is unknown to the parser
  and skipped. Content operators are now an allowlist with exact operands.
- Text in annotation appearances and form fields. A page may carry only plain links
  (`unread_content`).
- A soft mask whose Form draws text, a font set through `gs` (the viewer showed 1000 where
  the parser read 9000), a tiling pattern cell and a Type 3 glyph procedure are refused
  (`unread_content`).
- Byte 0xAD in a WinAnsi font is drawn as a hyphen and decoded as U+00AD, which the
  hidden-character strip added on 2026-12-16 removed: "-5,000" imported as "5,000". It is
  kept as a visible hyphen. This one needed no malice and was introduced by that strip.

Each rule has a test, and each test was checked by removing the rule and watching it fail.

**The trades.** These documents are now refused although a viewer reads them: any LZW
stream; a Flate stream without a valid checksum; a producer that leaves `BT` unclosed; a Form
that relies on the page's fonts; Type 3 fonts; tiling patterns; soft masks; any annotation
except a plain link, which includes comments, stamps and fillable form fields.

**Not closed, and why this is not "done".**

- *The text layer is trusted.* A `/ToUnicode` map can send a glyph to nothing, to a space or
  to a different digit. The page shows one thing and every text extractor reads another.
  No rule in this module can see that; only rendering the page can.
- *Checksum-less streams.* A flipped byte in an uncompressed, ASCIIHex, ASCII85 or
  RunLength stream that leaves it parseable is not detectable.
- *Untested ground.* The second pass was cut short. Text order and layout, predictors,
  ASCIIHex/ASCII85/RunLength edge cases, resource inheritance across several ancestors,
  validator-versus-parser disagreement on object streams and incremental updates, and
  silent limits inside the parser were not attacked. Comments, string escapes and `#` names
  in content were only partly attacked. An unbalanced `q` and an Adobe-Japan1 CID font are
  suspected and not reproduced.
- *The pattern.* Ten review passes on this module have each found a new way for the parser
  and a viewer to disagree. More rules of this kind narrow the gap and do not close it. The
  two ways to close it are a second, independent reading of each page that must agree with
  the first (a rendering engine's text, which also narrows the `/ToUnicode` case only if it
  is compared with the drawn glyphs), or a narrower claim: that an import is the document's
  text layer as one parser reads it, shown to the operator for review, and not a statement
  of what the page displays. That choice is the owner's.

## A second reader (2026-12-29)

`docs/plans/2026-12-29-pdf-second-reader.md` measured the idea at the end of the last section
and scoped it. Its first two steps are built. The third, a complete independent pass, was run
on this code and failed (`docs/reviews/2026-12-29-pdf-import-third-pass.md`): a NUL after a
dictionary key hides an annotation from pypdf, and a subset font with no `/ToUnicode` imports
as nothing. Both were then fixed as ordinary defects, at the owner's request and without a
further pass: a NUL between tokens is refused by the validator, and a page whose text reads
as control codes is refused as `unread_content`. The pass still failed, and issue #35 is open
until the owner decides what the importer claims.

**What was added.** After the validator and the pypdf worker accept a document, a second
worker reads the same bytes with PDFium and returns each page's text. The parent compares
the two page by page, as multisets of visible characters after NFKC, and refuses a difference
as `readers_disagree` and a second reader that fails as `second_reader_failed`. The text an
import returns is still pypdf's.

**What it is worth, measured in the tests.** Both reviewers' reproductions are now a
permanent corpus of 166 documents (`tests/pdf_corpus.py`), each labelled with the text a
viewer shows. With every rule of the first worker taken away, pypdf alone loses text in 67
of them.

- The second reader refuses 41 of those 67 with no rule written for any of them.
- It reads 20 exactly as pypdf does and cannot object: eight cut streams, a page-tree node
  both readers skip, seven annotations, two soft masks, a tiling pattern and a Type 3 glyph.
  A rule from #54 is the only thing refusing each, and a test says so for each.
- The last 6 are `/ToUnicode` maps that say something other than what the page draws. Both
  readers believe the map. They import with text missing, and are listed in the corpus test
  as asserted gaps and not as passes.

It also refuses eight documents the first worker accepted: a Japanese CID font pypdf decoded
as `'FFEVF 64%` for `Fee due: 10,000 USD`, two fonts pypdf returned as U+FFFD, an empty
`/ToUnicode` map, text the page hides at size zero or under a zero matrix, and two fonts
with broken width tables.

**The trades.**

- *Native code on hostile input.* PDFium is C++. It runs only on bytes both earlier stages
  accepted, in its own process, with an empty environment, the first worker's memory and CPU
  limits, no core dump and no permission to write a file. The process is still not a
  sandbox: same user, same files, same network.
- *An advisory the audit cannot see.* `pip-audit` checks `pypdfium2` the package. A PDFium
  fix reaches this repository only when a new wheel is pinned.
- *Overprinted text is refused.* PDFium keeps one copy of text drawn twice in one place, the
  old way of faking bold, and pypdf keeps two. Nothing is lost by pypdf's reading, and the
  document is refused anyway. Comparing one way only, refusing when PDFium holds something
  pypdf lacks, would accept it; it would also accept hidden text and ask less of a forger.
  The stricter comparison was kept and the cost has a test.
- *Order is not compared.* Text both readers hold in a different order compares equal.

**Ordinary documents.** Four pages printed by Chromium import whole in the browser suite.
Nine were measured by hand, Japanese among them: all seven under the size limit imported.
That is a small sample of one producer.

## The claim, narrowed (2027-01-02)

Issue #35 is closed against the claim below, by the owner's decision. It is not closed because
the importer was shown to do what "What done looks like" says. Eleven independent passes have
each found a way to get a partial or altered read past it, the last on 2026-12-29 with two
readers and every rule in place. Criterion 7, an adversarial pass that returns PASS, was never
met and is withdrawn with the claim it served.

On 2026-11-28 the owner ruled out relabelling failed reviews as a way to close this issue. This
is that, and it is done with open eyes: the plan of 2026-12-29 fixed it in advance as the exit
if a complete third pass failed, the pass failed, and the owner chose the exit on 2027-01-02.

**What an import is.** The document's text layer, as pypdf and PDFium both read it, shown to
the operator for review before it is used.

**What is claimed, and tested.**

- The two readers agree on every page's visible characters, or the import is refused.
- A stream that is damaged, cut short or compressed without a checksum it can be held to is
  refused, not read in part.
- A document carrying something a viewer draws and neither reader reads, of the kinds listed
  in this document, is refused: images, annotations other than plain links, soft masks, tiling
  patterns, Type 3 fonts, a font set through a graphics state, text whose codes read as
  control codes.
- Nothing the operator cannot see in the preview reaches a model, and a document cannot
  forge the importer's page markers.

**What is not claimed.**

- That the text layer says what the page draws. A `/ToUnicode` map, a font with no map whose
  codes read as printable characters, and an encoding two viewers read differently each give
  text that both readers agree on and the page does not show. Only rendering the page and
  reading the picture could tell, and this importer does not do that.
- That the text comes out in reading order.
- That the list of things a viewer draws is complete.
- That any independent review has passed.

**What the operator is told.** The preview now says so where the text is reviewed: it is the
text stored in the PDF, a PDF can display one thing and store another, and it should be checked
against the document. Reviewing the extracted text was always the last check. It is now the
stated one.

**What counts as a defect from here on.** An import that succeeds although the two readers
disagree, a damaged stream read in part, or a listed kind of content imported: each breaks
this claim and is a bug to fix. A document whose text layer both readers agree on and which
differs from its page is a limit. It is recorded here and does not reopen the issue.

**Known limits at the time of writing.** The third finding of
`docs/reviews/2026-12-29-pdf-import-third-pass.md` (an invalid font encoding name that viewers
read two ways); fonts with no map whose codes read as printable or private-use characters;
the six `/ToUnicode` cases listed in `tests/test_pdf_corpus.py`; the comparison's blindness to
order and to characters NFKC folds together. The refusals that cost ordinary documents are
listed in that review and in the sections above; the largest is that cross-reference streams
are refused.
