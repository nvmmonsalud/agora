# M1.1 — Local browser trust boundary and request/image guards

Status: M1.1 implemented, verified and ready for user review on
`fix/agora-m1-1-local-security`. Independent Standards and Spec reviews reconciled
below. Baseline `599c4e6`. No merge, push or deployment.

## What changed

- Pure-ASGI Host/Origin/Fetch Metadata and per-process capability boundary before
  parsing/admission; no CORS and no outgoing SSE buffering.
- Private reads require capability; writes require a header, never the ambient
  read cookie. Non-simple bootstrap supports same-origin UI and trusted local CLI.
- Browser adapter is embedded in the actual served UI, sends headers on every
  request, never sends capability to another origin, shares bootstrap across
  concurrent requests and retries a stale launch capability only once.
- Shared strict council/vote/upload schemas; JSON/content-type/duplicate-key and
  actual received-byte validation; fixed upper bounds instead of coercion.
- Pillow **12.3.0** pinned and installed. Common upload/direct-image validation:
  strict decoding, actual MIME, structure+pixel checks, dimensions/pixels/bytes,
  animation denial and safe re-encoding. Raw metadata and trailing content are
  discarded; upload reports exact normalized byte length.
- Initial foreground request denials now visibly fail and restore controls;
  existing stream-interruption recovery is intentionally deferred to M1.5.
- Public health no DB path, no-store/nosniff/frame/referrer headers, docs disabled.
  README and demo updated for the handshake and explicit local-only scope.

## Final verification

- Before changes: **93 tests passed**.
- Red regressions: six hostile Hosts returned 200 before the fix; browser adapter
  was absent; a rejected foreground request tried to read an SSE body.
- Current full suite: **237 passed**, one existing upstream anyio deprecation.
  Includes execution of the served JS request adapter and foreground rejection
  handling in Node; no full browser DOM smoke is claimed.
- Real Uvicorn/scratch-DB smoke: **22 HTTP checks passed**, three fake-provider
  deliberations, stale token denied after restart, actual chunked 8 MB write
  rejected, foreground/template streaming and async API/export compatible.
- **13 fake provider calls; 0 live provider calls; 0 Telegram sends.**
- Live `agora.db`/WAL/SHM hashes unchanged during smoke. Private servers stopped.
- **32 installed Python packages**, no advisories from OSV or PyPI.
- Scoped credential-pattern scan: **32 explicit source/docs/evidence files**, no
  matches. Gitleaks/entropy scanning was not available and is not claimed here.
- Final pytest stdout and JUnit XML are saved with the smoke/audit evidence;
  Python compilation, dependency compatibility and diff whitespace checks pass.
- Pillow install's automated threat-intelligence check initially timed out;
  subsequent explicit OSV+PyPI package audits completed successfully. This is an
  advisory check, not a guarantee against unknown vulnerabilities.

Reproduce from repository root:

```sh
./.venv/bin/python -m pytest -o addopts='' -q
./.venv/bin/python captures/m1-1-security-2026-10-04/smoke.py
uv pip check --python .venv/bin/python
git diff --check
```

Evidence: `captures/m1-1-security-2026-10-04/http-smoke.json` and
`python-audit.json`. Runtime capability values are never saved in captures.

## Compatibility and residuals

Stricter inputs intentionally reject old coercions (`"false"`, numeric strings,
null/array roots, unknown fields); missing questions now 422. Two old assertions
updated accordingly; all other existing assertions retained and use the real
bootstrap rather than bypassing middleware. Custom local ports need `AGORA_PORT`.
The launcher remains `python app.py`, bound to 127.0.0.1, single process.

This is NOT public/proxy/multi-user authentication. Local processes, same-origin
scripts (including the still-unhardened CDN assets), the app operator and the
operator's filesystem remain trusted. Do not publish behind a proxy/tunnel.
M1.1 covers S01, S03 and the request-validation/body bounds portion of S02;
concurrency/queue saturation and decoding deadlines remain M1.5.

Background UI dispatch/run states/partial export (M1.2), vote integrity (M1.3),
usage/budget correctness (M1.4), scheduler/full stream recovery (M1.5), assets/CSP
and opt-in privacy/notifications (M1.6) remain open. The full milestone is not done.

## Independent reviews and verified disposition

The two read-only reviewers inspected the pre-reconciliation working tree.
Their reports are static assessments, not proof of executed tests. Parent
reconciled against the actual code and reran the complete suite and real HTTP
smoke after changes. No remaining blocking finding was identified for M1.1's
trusted-local threat model; this does not clear the later milestone packages.

### Standards/security axis

The original report contained five compatibility observations, one documented
convention breach and six heuristic observations (12 observations total):

1. **Custom-port lockout:** intentional fail-closed policy. `AGORA_PORT=N` must
   accompany an external `uvicorn --port N` launcher; README now makes it explicit.
   Proxies/tunnels are unsupported, not an alternate deployment mode.
2. **Strict payload contracts:** intentional M1.1 changes, documented and tested.
   Missing questions/blank votes and old scalar coercions are schema failures.
3. **Redirect refusal:** intentional. Every shipped UI request uses a canonical
   path; following redirects with a capability is deliberately disallowed.
4. **Health no DB path:** intentional confidentiality fix; scripts requiring the
   old path field need updating.
5. **Image bytes/recompression:** intentional normalization, not a byte-preserving
   upload API; README states that JPEG/WebP may be recompressed.
6. **Inline UI convention:** fixed. Adapter moved into `app.py`'s inline string;
   superseded `agora/local_client.js` removed. Approved AGENTS.md update documents
   the Python security module; IDs/models and UI appearance remain unchanged.
7. **Repeated option unpack/data clump:** small pre-existing call-signature seam
   remains; a broad orchestrator refactor is not required for this guard package.
8. **Misnamed test helper:** fixed; callers now use `authorized_client` directly,
   not a function aliased as the `TestClient` class.
9. **AliasChoices suggestion:** not adopted: it would select one alias without
   detecting conflicting simultaneous values. Explicit conflict rejection stays.
10. **Redundant cache header:** removed; no-store is emitted once.
11. **Mixed image size/media vs schema errors:** intentional documented 413/415
    vs 422 distinction, exercised on upload and all three council endpoints.
    A structured HTTPException handler preserves unknown-template 400 payloads.
12. **Read-cookie localhost-port behavior:** documented. Cookies are not
    port-scoped; local processes are trusted. Foreign/null Origin and hostile
    Fetch Metadata are denied; writes never accept the ambient read cookie.

### Spec axis

The original report contained three partial-coverage/consolidation observations,
one provisional-limit deviation and four scope notes (8 observations total):

1. **Known templates:** fixed in the shared CouncilRequest model. All three
   entry paths now reject unknown IDs before calls/session writes with the
   existing structured 400 contract. A default-route unknown-template request
   was reproduced as accepted before this fix.
2. **No session writes:** the reviewer missed a test added after its snapshot;
   coverage is now stronger anyway. Every zero-model-call rejection check also
   asserts zero sessions through `/api/stats`. Explicit async rejection checks
   task/session/usage state; targeted unknown-template and length regressions
   independently assert unchanged session counts.
3. **Proposed separate schema/test files:** deliberately consolidated into
   `agora/security.py` and `tests/test_security.py`; all specified interfaces
   remain independently exercised, not replaced by source-string checks.
4. **Question limit:** corrected to the plan's suggested **10,000 characters**.
   New 10,001-character regressions failed on all three routes before the fix.
   Image limit remains a conservative 16 MP (below the provisional 20 MP), with
   5 MiB and 8,192 px dimension bounds, documented explicitly.
5. **Port setting:** small enabling change for exact authority checking and
   isolated real-server smoke, not a hosting-feature expansion.
6. **Docs endpoints disabled:** small defense-in-depth change; endpoint docs live
   in the README and canonical CLI guidance. No auth-capable Swagger UI is added.
7. **Health field removed early:** one confidentiality fix brought forward from
   M1.6; the remaining privacy/notification work is still open.
8. **Pillow dependency:** required for the plan's strict decoder; pinned, installed
   and checked against both completed advisory sources.

**Axis summary:** Standards/security: 12 reviewed observations, no unresolved
blocking issue in the scoped local model. Spec: 8 reviewed observations, no
unresolved M1.1 acceptance gap; M1.2–M1.6 remain unimplemented.
