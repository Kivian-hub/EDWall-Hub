# EW-07 · Docs claims reconciliation — Hub

Date: 2026-12-25. This is the Hub input to EDWall's EW07-DOC-CLAIMS-01; final sign-off belongs to EDWall.

| Claim / document | What was checked | Result |
|---|---|---|
| README licence missing / no license | Root files before EW-07 | Fixed: Apache-2.0 LICENSE, NOTICE added; license stated in README/CHANGELOG. No other project license was copied. |
| README machine-local paths | Old README contained D:\\EDWall paths and links outside repository | Fixed: README rewritten self-contained with relative links only. Historical release/ew06 bytes preserved unchanged. |
| Git state "not Git" (general EDWall note) | Hub.git created locally on main | Hub now has local repo main candidate, no remote. This report speaks only for Hub; coordinator owns global statement. |
| Product acceptance / publication | README, CHANGELOG, release notes, SECURITY, RELEASE-RECORD preserved | Explicitly training-structural, productAcceptance=false, publication=false; candidate is not published. |
| Server scope | README/SECURITY vs accepted EW-06 release notes | States loopback only, local SQLite, training cookie auth, no TLS/SSO/LAN. |
| Test count claim (F-02 corrected) | Working tree 45 passed; clean copy 31 passed, 14 test functions skipped of 45 (6 E26, 7 EW02, 1 CT3); a bare pytest summary printed 9 skipped because the missing optional edwall_contracts module skip covers six E26 tests | Counts recorded with commands/evidence; optional external fixtures disclosed; 14 is the test-case accounting, 9 is only the bare summary skip-line count. |
| External links | README links: LICENSE, NOTICE, CHANGELOG exist; docs threat model/SBOM/vuln exist; old ../docs links removed | Checked by local script/report in EW-07 evidence. |
| "No network" claim | git remote -v empty; no push/fetch/publish executed; CI contents read-only, triggers only push/PR to main/tests, no deploy/pages/release job | Confirmed; hosted CI not run, local clean CI equivalent executed. |
| 3D/other module claims | Out of scope | Not edited; Hub makes no cross-module production claim. |
| Release notes mention "production candidate" | README/CHANGELOG/release notes wording reviewed | Wording is "local GitHub preparation candidate", training-structural; no product acceptance claim. |
| Phone/AT/200% zoom | Release notes and SECURITY | Not claimed; residual EW-07 tasks listed. |

Known stale historical documents under release/ew06/ or legacy/ are preserved as immutable evidence; this candidate does not retroactively rewrite them. The active root README, CHANGELOG, release notes and SECURITY are authoritative for this repository candidate.
