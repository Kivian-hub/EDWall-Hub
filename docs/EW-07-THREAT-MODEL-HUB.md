# EW-07 · Hub threat model (training-structural)

Status: 2026-12-25, Hub module-level input for the central EDWall threat model. This is a reviewable draft, **not a security certification**, not product acceptance and not a publication approval.

## Scope and assets

Hub consists of an offline Portable HTML and a local loopback Python Server. Assets: the synthetic workspace registry and its revision/journal, account database (teaching credentials), browser session cookie, optional pinned training ledgers under .local, portable user-selected local project data, and the integrity of the provider release record/SHA inventory. No production or customer data is in the repository.

## Trust boundaries

1. Browser (localhost origin) -> Python HTTP server on 127.0.0.1:8768. Requests cross an untrusted local process boundary; Host and Origin are checked to be the exact server origin.
2. Same-machine user/filesystem -> Server database and .local evidence. An attacker with the same OS account/filesystem access can read or alter local state; that is outside the application's cryptographic protection.
3. User-chosen local files -> JSON import/preview. Files are untrusted input.
4. External training evidence (EW-02/EW-04/CT-3/baselines) -> optional CLI flags. These files are not shipped in this repository and must be pinned/validated by their owners.
5. Source repository -> future GitHub publication. No remote is configured; preparation is local only.

## Threats, controls and residual risk

| Threat | Control in this candidate | Evidence / test | Residual risk |
|---|---|---|---|
| Local network or other host reaches Server | Server binds only 127.0.0.1; README/SECURITY state no TLS/SSO/LAN; workspace is synthetic | EW-05 collaboration and EW-07 CI docs | Same-host processes/users can connect; no TLS in training server |
| Cross-origin/CSRF write from a web page | Exact Origin/Host checks on mutations; HttpOnly SameSite=Strict session cookie | tests/test_server, tests/test_ew04_status, EW05 | No separate CSRF token beyond SameSite per RELEASE-RECORD; browser/same-site edge cases not audited here |
| Password guessing or credential theft | Local teaching accounts only; no remote authentication endpoint; cookies not printed; DB under ignored .local | secrets scan, local auth tests | No lockout/rate-limit or production SSO/TLS claim |
| Privilege escalation coordinator/reader | Server role checks on registry routes and optional routes; tests cover reader 403 and revoke | EW-05 collaboration evidence, tests | Coarse two-role model; no per-project ACL in Hub; local DB administrator can alter roles |
| Stale or concurrent write | Revision check and idempotency; conflict returns 409 | EW-05 collaboration; tests/test_server | Do not treat as signed audit log; same-user DB tampering out of scope |
| Malicious imported project/JSON or hostile exchange file | File picker + preview before apply; JSON parsing in the browser; test fixtures are synthetic | automated UI tests long-tag/empty/cancel/return | Parser fuzz campaign is not yet run for Hub; unbounded local input remains a local-only DoS risk |
| ZIP/path traversal | Base Hub runtime does not unpack archives from the network; CT-3 optional kit lives outside repository and pinned by its owner | no new file path handling in EW-07 | Optional external ledgers are out of this repo's validation boundary |
| Secret committed to future repo | .gitignore excludes .local/db/keys/env; offline high-confidence scanner on tracked files and full history; no remote | EW-07 secrets scan JSON/log, 0 findings | Heuristic scanner cannot prove absence of all secret formats |
| Supply-chain compromise | Runtime is Python stdlib + static HTML/CSS/JS; pytest pinned only for dev; workflow contents read-only | SBOM and offline vuln notes | Workflow action pins are major tags not commit SHAs; no online vulnerability feed; not audited |
| Accidental publication/deploy | No git remote exists; local branch main and local candidate tag only; CI has only read permissions and push/PR test triggers, no deploy/pages/release jobs | EW-07 git state and CI review | A future human push decision is required; this candidate itself cannot prevent explicit publication |
| Update/rollback corruption | Accepted EW-06 update/rollback evidence is retained outside repo; candidate does not rewrite release/ew06 | EW-06 evidence under local workspace | Training lineage only; no signed binaries or fresh production migration |

## Explicit residual risks / unassessed

- Local training cookie auth has no TLS, SSO, production session hardening, or separate CSRF token; localhost only.
- No formal penetration test, third-party audit, fuzzing campaign, or online vulnerability assessment has been completed for Hub. See EW-07 security evidence for the honest not-assessed statement.
- Optional external shared ledgers and other modules are separate trust domains and not validated by this repository.
- Phone, live screen-reader AT, and 200% zoom are not claimed by this candidate; they are separate EW-07 accessibility tasks.
- No production acceptance, publication or blanket "secure" claim is made.
