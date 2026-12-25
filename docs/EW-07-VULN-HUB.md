# EW-07 · Offline dependency vulnerability assessment — Hub

Date: 2026-12-25. Scope: Hub repository candidate (training-structural) only.

## Offline data/tool availability

No local offline vulnerability database or scanner (for example trivy, grype, osv-scanner or an offline advisory dataset) was found in the working environment. Commands were checked locally with Get-Command; no network request was made. Therefore **vulnerability assessment is NOT ASSESSED** — this is not a clean result.

## Components in scope

- Python 3.14.7 runtime standard library only for the shipped Server baseline. Python itself is supplied by the operator, not bundled in this repository.
- Portable is plain HTML/CSS/JS; no package-lock.json or bundled node_modules is tracked.
- pytest 9.1.1 is a development/test-only dependency (requirements-dev.txt) and is not redistributed.
- Optional external training modules/ledgers (edwall_contracts, CT-3 fixture, EW-02/EW-04 data) are outside this repository candidate and were not queried against any advisory data.

## Result and actions

- Findings from an offline vulnerability database: none claimed; database unavailable → not assessed.
- No external package index, advisory API or network lookup was used.
- Retain stdlib-only runtime, pinned dev test dependency and read-only CI permissions. Before a later publication decision, an authorized offline DB scan should be run; until then no "clean/no-vulnerabilities" claim is allowed.
- Related: docs/EW-07-SBOM-HUB.json (offline dependency/license inventory).
