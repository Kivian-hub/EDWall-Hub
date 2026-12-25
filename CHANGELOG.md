# Changelog

## [ew08-hub-0.3.0-candidate.2] — 2026-12-25

Reviewer F-02 claim correction (docs only). Correct clean-clone test-case accounting to **31 passed, 14 skipped of 45 test functions** (6 E26, 7 EW02, 1 CT3); a bare pytest run without edwall_contracts can print 31 passed, 9 skipped because its collection-level module skip covers the six E26 tests. Clarified EW-07 count wording in this changelog and EW-07 claims/release notes. No runtime/test behaviour change. Previous tag ew08-hub-0.3.0-candidate.1 preserved.

## [ew08-hub-0.3.0-candidate.1] — 2026-12-25

EW-08 local GitHub hardening candidate (not published). Added community files (CONTRIBUTING, CODE_OF_CONDUCT, SUPPORT, issue/PR templates, CODEOWNERS), EW-08 SBOM license/hash inventory, accessibility no-axe audit results summary, HTTP security/fuzz report, and draft GitHub Release materials. EW-06/EW-07 tags and evidence remain unchanged. See docs/EW-08-RELEASE-DRAFT.md and local evidence under .local/checks/ew08/. Automated a11y/security checks are best-effort and not a WCAG/security proof.

## [ew07-hub-0.3.0-candidate.1] — 2026-12-25

Local GitHub preparation candidate; **not published, not product acceptance**. Runtime code is unchanged from the accepted EW-06 training-structural package except test-only clean-checkout guards described below.

### Added
- `LICENSE` (MIT), `NOTICE`, `.gitattributes`, `.github/workflows/ci.yml`, `requirements-dev.txt`, `SECURITY.md`, `RELEASE-NOTES-EW07.md`.
- `scripts/secrets_scan.py` — offline high-confidence secret-indicator scan for tracked files and git history.
- `fixtures/ew04-exchange-status-ledger.json` — tracked synthetic EW-04 training ledger for a clean-checkout EW-04 status test.
- P1 inputs under `docs/`: Hub threat model, SBOM-style inventory, offline vulnerability not-assessed note, claims reconciliation and accessibility residual status.
- Local repository candidate on branch `main` with a local candidate tag; no git remote is configured.

### Changed
- README rewritten as a self-contained repository README without machine-local absolute paths. Historical EW-06 material remains unchanged under `release/ew06/`.
- `.gitignore` hardened for local evidence, caches, database/runtime files, keys/env files and internal coordination notes.
- EW-04 status tests use the tracked synthetic ledger when `.local` is absent; E26 optional Contracts-helper tests skip cleanly when `edwall_contracts` is not present.
- EW-02/CT-3 optional tests still skip when their external accepted fixtures are absent. No product runtime behaviour changed.

### Verification (local, offline)
- Working tree: `python -B -m pytest -ra src/tests` → **45 passed**, exit 0.
- Clean copy (no `.local`, optional external fixtures/Contracts helper unavailable): **31 passed, 14 test functions skipped of 45** (6 E26, 7 EW02, 1 CT3), exit 0. A bare pytest summary printed 31 passed, 9 skipped because the missing edwall_contracts helper is a collection-level skip covering six E26 tests (F-02 clarification).
- Secrets indicator scan of tracked files and history: 0 findings (see EW-07 evidence outside the repository).
- No network, push, fetch or publication action was performed.

### Known limitations
- Training-structural only; `productAcceptance=false`, `publication=false`; this is not a production release.
- Server loopback only (no TLS/SSO/LAN); Portable state is in memory; optional CT-3/EW-02/EW-04/baseline panels require pinned `.local` inputs not present in a clean checkout.
- Full local test count relies on optional external fixtures owned by the broader EDWall workspace; clean checkout skips those tests.
- ATLAS residual items: 200% zoom/live screen-reader coverage is tracked separately in EW-07; clean Windows used Edge, WSL used Chromium. Physical phone excluded by the user.

## [0.3.0 / EDWall-Hub-0.3.0-ew06.1] — 2026-12-25

Accepted EW-06 training-structural Hub release package (archive f2f8c663…, record 873611f7…), preserved byte-identical under `release/ew06/`. Includes Portable/Server routing, demo exchange, local Server registry/concurrency and documented scope limits. See `release/ew06/EDWall-Hub-0.3.0-ew06.1/RELEASE-NOTES.md`.