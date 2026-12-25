# Release notes — EDWall-Hub-0.3.0-ew06.1

25.12.2026 · Hub working tree · training-structural.

## Identity

- Release: `EDWall-Hub-0.3.0-ew06.1`.
- Application version shown in runtime footer: `0.3.0`.
- Editions: Portable (standalone HTML, no install) and Server (local Python).
- Scope: EW-06 release package for Hub; not a publication, not product acceptance, not the overall EW-06 system release.

## What is in this package

- **`RELEASE-RECORD.json`** — canonical `ew06-release-record-1` release record (required fields from CT-1 formats `5); `VERSION.json` remains as an additional owner file.
- `portable/EDWall.html`, `portable/Standard.html`, `portable/Audit.html` copied byte-for-byte from the Hub delivered portable build.
- `src/` (server + portable sources + tests) and `fixtures/` copied from the Hub working tree; no `.local` results shipped.
- `demo-project/hub-project.json` is a synthetic demonstration project with no working data; its source is `fixtures/hub-project.json`.
- Release docs: `VERSION.json`, `VERSION.txt`, RU/EN run instructions, `FEATURES-LIMITS.md`, this file, `UPDATE-ROLLBACK.md`, `SHA256SUMS`, `verify_sha256.py`.

## Relation to the previous EW-05 delivery

The previous EW-05 UI delivery was two zips: `Hub-Portable-ui-devices.zip` (b9a6ce35…) and `Hub-Server-ui-devices.zip` (24f3b6bf…). This package republishes the same runtime source/portable bytes with a unified release identity and docs; it is an EW-06 packaging revision, not a new product behaviour change.

## Verification status

- `verify_sha256.py` on an independent archive extraction is recorded in `Hub/.local/checks/ew06-hub-release/`.
- Update→rollback and retention of the local Server data state are recorded in `UPDATE-ROLLBACK.md` and `UPDATE-ROLLBACK.json`.

## Limitations (short)

- training-structural only; no product acceptance/publication; no real working data.
- Optional CT-3 / EW-02 / EW-04 / baselines panels require pinned `Hub/.local` inputs and are not in this archive.
- Server loopback only; no network, TLS or external services. Portable session state is in memory.
- Tested Windows 11 26300 x64, Chrome 159.0.8154.113, Edge 159.0.4402.78, Python 3.14.7 only.