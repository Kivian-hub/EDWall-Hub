# Update and rollback check — Hub release

Release `EDWall-Hub-0.3.0-ew06.1` · 25.12.2026 · training-structural. Full evidence: `Hub/.local/checks/ew06-hub-release/update-rollback-result.json` (outside this archive).

## Tested pair

- Previous pair: EW-05 delivered Hub zips — `Hub-Portable-ui-devices.zip` sha256 `b9a6ce35…` and `Hub-Server-ui-devices.zip` sha256 `24f3b6bf…`; assembled portable+src+fixtures in a clean install.
- New package: `EDWall-Hub-0.3.0-ew06.1.zip` (`sha256` in `SHA256SUMS`/build result).
- Baseline data: local SQLite Server database after one registry operation — workspace revision 1, modules [Standard, Audit, 3D].

## Sequence and result

1. Started Server from the previous EW-05 install; logged in as coordinator; created baseline state (rev 1) and stopped it. Baseline program-tree hash, DB SHA-256 and workspace-state SHA-256 are recorded in the external result JSON.
2. Overlaid the new EW-06 release over the install. Started the new Server: it read the previous state unchanged (rev 1, same state SHA-256). Accepted one new post-update registry case → rev 2; the after-update state SHA-256 is recorded in the external result JSON.
3. Rolled back to the previous pair: restored old program files and old SQLite bytes. Server started, logged in; workspace state equals baseline (rev 1). Program-tree hash equals baseline, DB SHA-256 equals baseline; new `VERSION.json` absent.
4. Checks: programRestored=true, dbRestored=true, stateRestored=true, updateAcceptedNewCase=true, consistentPair=true. allPass=true.

The previous EW-05 delivery already contains the same runtime code bytes as this EW-06 package; this is a packaging/metadata revision (new identity, docs, SHA inventory) rather than a product behaviour change. The rollback restored both program and data, not only files. Exact hashes for each step are in Hub/.local/checks/ew06-hub-release/update-rollback-result.json.

Reproduce from Hub repository: `python -X utf8 -B .local/checks/ew06-hub-release/update_rollback_probe.py`. The probe reads the previous EW-05 zips read-only and works under `Hub/.local/checks/ew06-hub-release/update-rollback/`.