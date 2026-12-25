# EW-08 Hub security / fuzz summary

Date: 2026-12-25. Scope: Hub only; localhost; no network.

## CSRF / traversal / malformed cases (17 deterministic checks, all PASS)

- Unauthenticated /api/workspace → 401; wrong password login → 401.
- Login 200 sets HttpOnly + SameSite=Strict cookie.
- Valid same-origin coordinator registry mutation → 200.
- Missing Origin → 403; foreign Origin → 403; wrong Host header → 400/403 rejection.
- Authenticated workspace still 200 after denials.
- Traversal/odd paths (/../server/__main__.py, percent-encoded dotdot, backslash encoding, /api/../../server/store.py, %00) did not return 200 and did not disclose source.
- Malformed JSON and JSON null → 4xx, not 500.

## Bounded deterministic fuzz

- Seed literal ew08-hub-20261225; SHA-256 1a5661c4342c2cd94bad9ee6cc4769309a860f6a589c770e342de8b89e9e2ece.
- 360 iterations: 240 malformed/random JSON body requests (login/registry with/without valid session) + 120 odd-path GETs.
- Status histogram: 400:240, 401:58, 404:52, 200:10. The 200s are permissive root-like path responses in path fuzz (not accepted mutations); server5xx=0, no findings.
- After fuzzing server still served login 200.

## Scope limits

- Hub has no XLSX or model binary parser (those are Standard/3D surfaces); ZIP import is not a base Hub Server operation; optional pinned CT-3/EW archives are outside repository. No cross-module fuzz claim.
- Not a security proof; only bounded deterministic campaign. Vulnerability DB assessment is not available offline (EW-07 VULN not assessed).
- Evidence: Hub/.local/checks/ew08/security-web-fuzz-result.json, security-fuzz.log, security-fuzz.exit; probe security_fuzz_probe.py.
