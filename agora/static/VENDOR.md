# Browser asset provenance

Agora serves its scripts and styles locally, without a CDN or a build step.
`vendor-manifest.json` records each official npm archive URL, registry SHA512
integrity, extracted path, exact version, license and asset SHA256. Archives
were verified against the registry integrity before extracting these files.
The bundled license files preserve upstream notices.

`package.json` and `package-lock.json` describe the same pinned packages for
`npm audit --package-lock-only --audit-level=low --prefix agora/static`.
The audit found zero known vulnerabilities on 2026-10-22; it does not prove
absence of vulnerabilities. To update, obtain official registry metadata,
verify archive integrity, replace assets and notices, update HTML/allowlist,
lockfile and checksums, then rerun offline and actual browser tests.
No install or package manager is needed to serve the checked-in assets.

The enforced CSP blocks inline scripts, event-handler attributes, external
assets/connections, framing, embedded objects, base tags and form submission.
Existing layout styles still require `style-src 'unsafe-inline'`; they are
not executable scripts. Model Markdown forbids style attributes, media/images,
forms and identifiers. Links require explicit HTTP(S) URLs without credentials
or control characters, or local fragment IDs. Uploaded image previews retain
local/data/blob image support independently of model Markdown.

Only names enumerated in `agora.browser.PUBLIC_ASSETS` are public. Metadata,
licenses, source maps and this document are never served by the static route.
