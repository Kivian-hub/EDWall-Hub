# EW-08 Hub release draft (not published)

Status: **DRAFT / local only**. No git remote, no push, no GitHub Release, no publication. Reviewer/lead approval is required before any later publication action.

## Proposed release

- Tag candidate: ew08-hub-0.3.0-candidate.2 (new local annotated tag on the EW-08 F-02 correction commit; candidate.1 remains at 4ce440a as reviewed history; EW-06/EW-07 tags remain untouched).
- Title: EDWall Hub 0.3.0 — EW-08 local GitHub candidate.
- Base: accepted EW-06 training-structural release EDWall-Hub-0.3.0-ew06.1 (archive f2f8c663…); previous EW-07 candidate tag ew07-hub-0.3.0-candidate.1 at 3a67fcd.
- Content: existing Hub source/portable + EW-08 accessibility, fuzz/security evidence summaries, SBOM/license metadata, community files, release draft.

## Changes in this draft

- Added community readiness files (issue/PR templates, CODEOWNERS, CONTRIBUTING, CODE_OF_CONDUCT, SUPPORT).
- Added EW-08 no-axe accessibility ARIA/contrast UIA status and security/fuzz evidence outside tracked files.
- SBOM license/hashes inventory under docs/EW-08-SBOM-HUB.json; see also docs/EW-07-SBOM-HUB.json for the earlier draft.
- Threat model, claims and VULN not-assessed statements remain from EW-07; no unsupported secure/WCAG claim.

## Provenance / assets

- Repository candidate is a local git repo on main with no remote.
- Source tarball, its SHA256 and clean-clone verification are kept in local EW-08 evidence (not committed): see Hub/.local/checks/ew08/.
- Expected asset name: EDWall-Hub-0.3.0-ew08-source.tar.gz (source only, no .local, no secrets, no generated release claims).
- Verify downloaded/unpacked source against the recorded SHA256 before use. Do not upload this draft until explicitly authorized.

## Verification basis (training-structural)

- Working tree pytest: 45 passed in 6.17s before EW-08 documentation-only edits. Clean-clone test-case accounting for the 45 test functions: **31 passed, 14 skipped** (6 E26, 7 EW02, 1 CT3), exit 0. In a bare clone without the optional edwall_contracts helper available, pytest prints collected 39 items / 1 skipped and 31 passed, 9 skipped; that single collection-level skip represents the same 6 E26 tests. Use 31 passed / 14 skipped of 45 for test-case accounting; 9 is only the bare pytest summary line count, not a count of individual skipped tests.
- No-axe A11Y audit: 48 UI states, 208 automated checks, 0 failed; 704 accessible interactive AX nodes with names, 0 missing; 4,288 computed text contrast pairs evaluated, 0 below threshold; no duplicate IDs. This is a best-effort local audit, not WCAG certification and not live screen-reader validation.
- Fuzz/security: 17 deterministic HTTP cases PASS; 360 seeded fuzz iterations across JSON/body/path; 0 HTTP 5xx; localhost only. Not a proof of security.
- Full-history secrets scan/clean clone/tarball results: recorded in local EW-08 evidence. Heuristic scanner is not a guarantee.
- Known unresolved: no axe-core run, no live Narrator speech transcript, true browser-menu zoom not verified headlessly, vulnerability assessment not assessed (no offline DB), optional external ledgers absent in clean checkout, clean Windows Edge-only/WSL Chromium-only inherited limits.

## Safe install / uninstall (no system changes)

1. After a separately authorized publication: download source archive and verify its SHA256 against the draft evidence.
2. Extract to an empty directory. Portable: open portable/EDWall.html in Chrome/Edge. Server: Python 3.11+ from src per README.
3. Uninstall: stop the Server process and delete the extracted directory (plus any local .local data created under it). No installer, service, registry or network component is used.
