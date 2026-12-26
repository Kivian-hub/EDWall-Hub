# Changelog

## 0.3.5 · 2026-12-27

Check open operations under the project title. Switch between the diagram and paged transfer register, keeping the same operation. Use More to download a launch reference. The transfer guide is expandable. Return to an existing tab when available. Opening a new tab starts a separate session. The appearance selector offers automatic, light and dark modes.

## 0.3.4 · Atlas and EIMS

- Choose Atlas or EIMS independently of light, dark or automatic mode. Keep the current selection and search when switching.
- Use keyboard search, labeled mobile navigation and larger touch targets.
- Choose a transfer step, inspect the project passport and search for M-102 with **Ctrl+K** or **Command+K**. The full Suite passes the interface, language and resolved theme to each newly launched application.
- Refresh screenshots and the optional walkthrough using synthetic records.

## 0.3.3 · Direct Portable transfers and discussion

- The full Portable Suite now guides Standard → 3D → Audit → Handover between local tabs. Senders open the receiving application directly. No intermediate file handling or server is required.
- Audit and Handover support repeated comments on individual rows from either side. Save the matching history before switching inputs or closing the session.
- Handover can send a verified, searchable tag catalog to a separate Hub tab without changing the existing project. Hub can request focus for a tab it opened. The catalog includes direct launch instructions and preserves project, search and route selection. The offline builder checks all four transfer paths.
- Extended the optional offline Edge test with repeated replies and an end-to-end sample exercise.

## 0.3.2 · Portable review register and large catalogs

- Updated Portable Suite to Audit 0.1.0rc5 and Handover 0.6.2. The builder checks their relative entry points. Hub explains the direct register transfer, automatic receipt, one return comment per transfer and file fallback in English and Russian. Standard to 3D continues to use file exports.
- Portable imports UTF-8 Hub catalogs up to 32 MiB with 100,000 records and 1,000 routes. Results now include the document and record revision beside the evidence locator. Added early checks for malformed and oversized input and boundary tests for exact search.

## 0.3.1 · offline application launch and replay checks

- Added a separate Portable suite assembled from pinned local releases. The catalog and index open actual application HTML files. Saved context is a local JSON reference. Training links remain separately labelled.
- The small Portable ZIP still runs independently. Server registry and training transfers remain loopback demonstrations.
- Portable rejects invalid calendar timestamps and distinguishes a changed final receipt. Server rejects duplicate request fields and returns HTTP 409 when a replay changes inventory metadata under the same declared hash.

## Local follow-up · 2026-12-26

- Bundled Hub training 0.2.0 with pinned Contracts sources, a distinct E29 demonstration and synthetic AU8/E26 examples. The original CT-3 0.1.0 pin remains separate. The clean checkout exercises transfer recovery, source evidence and dependency verification.
- Extended directory alias checks to POSIX symbolic links and rejected ambiguous Windows assignments on POSIX hosts.

- Fixed companion return links, operation selection, filters up to 240 characters and keyboard navigation across both Hub editions. The server companion now returns to the authenticated root.
- Added offline Standard to 3D export guidance from Contracts matrix 0.1.0. Improved A4 transfer register layout and narrow navigation targets.
- Scoped E29 identities by project with transactional migration and retained original rows. See README for backup and recovery.

## [0.3.0 audit remediation (Stages 0–3, local)] — 2026-12-26

- Stage 0: Fixed SVG XML escaping (`&` → `&amp;`) in `docs/images/banner-light.svg` and `banner-dark.svg`. Restored `prepared` status label (`Prepared` / `Подготовлено`) in `src/server/registered-deliveries.js`. Fixed `.github/ISSUE_TEMPLATE/bug_report.yml` markdown field (`content:` → `value:`). Defaulted Portable and Server login pages to **Atlas Light** (`light`) while preserving Dark toggle and `theme=auto` support.
- Stages 2–3: Expanded `@media print` token resets and control hiding, added `:disabled` and distinct `.primary:hover` styles, `.layout { align-items: start; }`, token-based `dialog::backdrop`, 390px/430px mobile `.lane` and `.details` stacking with `>= 12px` edge labels, and touch target sizing in `hub.css`. Added panel padding (`ew02.js`, `ew04.js`, `navigation.js`) and back-to-results recovery in `navigation.js`. Added `aria-labelledby` on Server sections, fixed EW-04 heading hierarchy (`h3` → `h4`) and RU localization, added `<h2>` in `module-exchange.js`, localized `skip-link`/login labels/`<title>`, added `.skip-link` to `login.html`/`module.html`, switched `login.html` error notice to `role="alert"`, removed per-row `role="status"` and reused static status elements in `registered-receipts.js` / `registered-deliveries.js`, restored focus on dialog close in `hub-exchange.js`, added `crypto.getRandomValues()` UUID fallback (`safeRandomId`) for `file://`, wrapped `sessionStorage` in `try/catch`, and combined full CSP with `frame-ancestors 'none'` in HTTP headers (`src/server/__main__.py`). Rebuilt `portable/EDWall.html`, `portable/Audit.html`, and `portable/Standard.html`.
- Stage 1: Added minimal `pyproject.toml`, fixed MIT → Apache-2.0 documentation contradictions, updated `README.md` with private pre-release status, key advantages, 7-repo ecosystem table, Portable vs Server comparison (noting E25–E30/SHA-256 are Server-only), CLI flags, port `8768`, 12–256 char password prompt, and `python -B -m portable.build`. Added matrix CI (`windows-latest` + `ubuntu-latest`, Python `3.12`/`3.14`) and SVG XML validation in `.github/workflows/ci.yml`. Refreshed `docs/EW-08-SBOM-HUB.json`. Kept `.github/dependabot.yml` at `open-pull-requests-limit: 0`.
- Also reflects previously merged E25–E29 intake, registered deliveries journal, and Apache-2.0 repository licensing.

## [ew08-hub-0.3.0-candidate.2] — 2026-12-25

Reviewer F-02 claim correction (docs only). Correct clean-clone test-case accounting to **31 passed, 14 skipped of 45 test functions** (6 E26, 7 EW02, 1 CT3); a bare pytest run without edwall_contracts can print 31 passed, 9 skipped because its collection-level module skip covers the six E26 tests. Clarified EW-07 count wording in this changelog and EW-07 claims/release notes. No runtime/test behaviour change. Previous tag ew08-hub-0.3.0-candidate.1 preserved.

## [ew08-hub-0.3.0-candidate.1] — 2026-12-25

EW-08 local GitHub hardening candidate (not published). Added community files (CONTRIBUTING, CODE_OF_CONDUCT, SUPPORT, issue/PR templates, CODEOWNERS), EW-08 SBOM license/hash inventory, accessibility no-axe audit results summary, HTTP security/fuzz report, and draft GitHub Release materials. EW-06/EW-07 tags and evidence remain unchanged. See docs/EW-08-RELEASE-DRAFT.md and local evidence under .local/checks/ew08/. Automated a11y/security checks are best-effort and not a WCAG/security proof.

## [ew07-hub-0.3.0-candidate.1] — 2026-12-25

Local GitHub preparation candidate; **not published, not product acceptance**. Runtime code is unchanged from the accepted EW-06 training-structural package except test-only clean-checkout guards described below.

### Added
- `LICENSE` (Apache-2.0), `NOTICE`, `.gitattributes`, `.github/workflows/ci.yml`, `requirements-dev.txt`, `SECURITY.md`, `RELEASE-NOTES-EW07.md`.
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