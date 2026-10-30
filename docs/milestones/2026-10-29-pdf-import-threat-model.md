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

1. **No external decoder, ever.** Refuse a document whose *decoded* filter names include JBIG2 or
   any codec requiring an external program, resolved through the parsed object graph, not a byte
   search. Accept image-free documents whose streams use a single Flate filter. Other single filters
   (ASCIIHex, ASCII85, RunLength, LZW) pass the allowlist but carry no completeness check, and any
   filter chain is refused.
2. **No writes.** Extraction performs no file creation. Two mechanisms, and the honest split
   between them: the **decoder boundary** (`jbig2dec_binary=None`) is what makes an external write
   impossible, and a test proves the decoder refuses without spawning a stub on PATH; the
   **filesystem trap** is a weaker observation — it compares the directory before and after, so a
   write created and removed inside the run is invisible to it. An earlier version of this
   criterion said the property was "verified by running with a filesystem trap rather than by
   inspection", which over-credited the trap.
3. **Structural validation independent of the parser.** Object and terminator tokens are paired in
   sequence (over the file with comments, strings and stream bodies masked) and EOF/startxref
   presence is checked from the raw bytes. **This does not mean a lenient parser cannot report
   success on an incomplete file:** a name containing the substring `stream` masked a missing
   `endobj` until the token boundary was added, and an object whose terminator was removed could
   still pass when the counts happened to balance. The check rejects the two shapes that were
   constructed; it is not a proof of completeness. **Not checked:** xref offset
   accuracy. "Declared pages == pages extracted" compares the parser's /Count against the pages
   the parser yielded — that catches truncation, which is the failure that occurred, but it is
   parser-derived rather than byte-derived, and the earlier wording overstated it.
4. **A page cannot be silently half-read.** Every declared page must yield a defined text object;
   any exception, `None`, or skipped page refuses the whole document. Count alone is not content:
   the parser's deflate recovery returns partial bytes for a truncated stream **without raising**,
   so the worker strict-decompresses the deflate layer before extraction and refuses
   `stream_corrupt`. History, stated correctly: the **fifth** pass found that a truncated stream
   extracted as an empty page while the document was reported successful (the fourth pass had found
   no mechanism defect, only false refusals and overclaims). A bit-flip is *not* the silent case -
   the parser raises on it by itself - so the fixture for this criterion is truncation, and an
   earlier version of this paragraph attributed that distinction to the wrong pass. The **sixth**
   pass then showed the fix only covered a lone Flate filter: `[/ASCIIHexDecode /FlateDecode]` and
   its relatives skipped the check entirely.
   **The seventh pass then found the third relocation of the same defect:** only the first Flate in
   a chain was verified, so `[/FlateDecode /FlateDecode]` with the inner layer truncated read as an
   empty page again. At that point the shape of the fix was the problem, not its coverage. The
   filter decoders were deleted and the boundary narrowed: **one Flate layer is accepted, and every
   filter chain is refused** as `unsupported_filter_chain`. A valid document using a chain is
   refused rather than partially read. That is a deliberate trade in the safe direction, not a
   coverage claim. **Limitation (eighth pass):** the refusal applies to streams the object walk
   reaches. Streams inside an object stream or an xref stream are decoded by pypdf during reader
   construction, before the walk, and their filter chains are neither allowlisted nor
   integrity-checked. The decoder boundary still prevents an external program from running.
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
7. **A third adversarial pass** that repeats the escaped-name, truncation, bomb and forged-reply
   attacks, and passes.

## What "done" looks like

A document that cannot be fully and safely read is refused with a specific reason; the failure
mode "some text, reported as success" does not exist; and the whole module is smaller, because
refusing image-bearing PDFs removes more code than it adds.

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

**Still true and still not closed:** the byte check does not validate xref offsets; a document
whose offsets are mildly wrong is refused only if the parser refuses it. The supported class is
image-free, non-encrypted documents with in-process filters; anything outside it refuses.
