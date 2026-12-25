# EDWall Hub · release EDWall-Hub-0.3.0-ew06.1

This is a **training-structural** release package, not a publication or product acceptance.

## Contents

- `portable/EDWall.html`, `portable/Standard.html`, `portable/Audit.html` — standalone Portable; open directly in a browser, no install, no Python.
- `src/` — Server/Portable sources and tests; `fixtures/` — synthetic demonstration project and training publications.
- `RUN-INSTRUCTIONS.EN.md` / `RUN-INSTRUCTIONS.RU.md`, `FEATURES-LIMITS.md`, `UPDATE-ROLLBACK.md`, `RELEASE-NOTES.md`, `SHA256SUMS`, `verify_sha256.py`.

## Portable (no installation)

1. Extract the archive to a folder.
2. Open `portable/EDWall.html` in Chrome or Edge. Keep `portable/Standard.html` and `portable/Audit.html` beside it for demonstration context jumps.
3. Click **Open project file** and choose `fixtures/hub-project.json` — a synthetic demonstration project with no working data. The file is previewed first, then added to the catalogue.
4. Catalogue, passport, route map and journal work from one HTML. State lives only for the current tab session; reopen after closing the page.
5. Portable makes no network requests and needs no Python installation.

## Server (local)

Python 3.11+ is required (tested with Python 3.14.7); runtime uses the standard library, pytest is needed only for tests.

From the extracted archive root in PowerShell:

```powershell
cd src
python -B -m server add-user coordinator coordinator
python -B -m server add-user reader reader
python -B -m server serve --port 8768
```

`add-user` prompts for the password twice without echo. After `serve`, open http://127.0.0.1:8768/ and sign in. The server binds only `127.0.0.1`; the database is created at `.local/server/hub.sqlite3` inside the extracted root. Stop with Ctrl+C. Sign in again after a restart.

Optional developer tests from `src`: `python -B -m pytest -ra tests`. Requires pytest plus separately supplied dependencies: sibling `Contracts/src` (edwall_contracts) and local training ledger fixtures under `Hub/.local`; without them some tests skip or fail. Base Portable/Server runtime does not need them.

## Integrity check

From the extracted archive root:

```powershell
python -B verify_sha256.py
```

It verifies every listed file against `SHA256SUMS` and exits 0 only on full match. Manually compare `Get-FileHash -Algorithm SHA256` with `SHA256SUMS`.

## Limitations

- Working-data changes, production authentication, network/external services, and optional CT-3/EW-02/EW-04 training panels are not included in this autonomous archive; they require separate pinned inputs under `Hub/.local` (see `FEATURES-LIMITS.md`).
- Tested on Windows 11 build 26300 x64, Chrome 159.0.8154.113, Edge 159.0.4402.78; no other browser/OS is claimed.
- This is not the overall EW-06 release: system kit and independent acceptance are separate (EW06-SYS-KIT / EW06-ACCEPT).