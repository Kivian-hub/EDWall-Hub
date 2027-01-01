# Offline Hub training 0.2.0

Hub ships one synthetic transfer example and the dependencies for its inventory tests. A clean Git checkout with Python and the development test runner is sufficient. The server listens on loopback. No account, session or database is supplied.

## Run the demonstration

From the Hub root in PowerShell, use a new local database. The first command that creates a coordinator prompts for a password. Choose a unique training password of 12–256 characters.

```powershell
$env:PYTHONPATH = "src"
python -B scripts/verify_training.py
python -B -m server --database .local/server/training.sqlite3 add-user trainer coordinator
python -B -m server --database .local/server/training.sqlite3 serve --ct3-demo
```

Open the loopback address printed by the server, sign in and open **Server exchange**. Confirm **HUB-TRAINING-02** and **hub-training-0.2.0** in the heading. Stage R1 for both recipients. Preview and apply R1 for each branch. Stage R2 and apply it to one branch. Refresh the journal to compare the two active revisions. Stop the server with Ctrl+C, repeat only the serve command and sign in again. Both branch states and their receipts should persist. The two recipients are simulated in the local SQLite store.

Without the flag, the transfer endpoint stays disabled. Reader accounts cannot execute coordinator operations. The baseline catalog uses the bundled validator but still needs its own synthetic rehearsal workspace under the local directory.

## Verify contents and behavior

```powershell
python -B scripts/verify_training.py
python -B -m pytest -ra src/tests
python -B scripts/build_sbom.py --check
```

The suite verifies recovery after a lost response and restart, idempotent replay, stale generations, cancellation, access limits and rejection of altered files and foreign imports. Windows uses real NTFS junctions for directory alias tests. POSIX uses directory symbolic links.

- [Kit inventory](../fixtures/hub-training-0.2.0/SHA256SUMS) lists 75 files. Its SHA-256 is `7e86b332c263853a384a1aeff79b36dc165c47d07f1501792390b6f4a32a9b4f`. Hub checks the inventory against its code pin, then checks files and membership before loading helpers. These checks depend on a trusted Hub checkout.
- [Provenance](../fixtures/hub-training-0.2.0/PROVENANCE.json) records Contracts revision `29bcff05d1b368df0672094b1342a603263f5036`. Its 48 required source and schema files, LICENSE and NOTICE retain the original bytes. Transfer protocol 0.1.0 and profile registry 0.1.6 use the Python standard library. With the local Git history available, run `python -B scripts/verify_training.py --contracts ../Contracts` to compare all 50 originals and the baseline example. The check requires no fetch.
- The baseline manifest uses a separate Hub project ID and the complete baseline payload from the Contracts draft example. R2 changes the revision of that synthetic publication. This separation keeps historical recipient state distinct.
- The fixtures include the sample source packages, the Standard publication with its original workbook and eight model source records. Each original manifest and attachment retains its digest. No validation logs, accounts or machine paths are required. The inventory test checks accepted profile, seven-package closure, result references and agreed value and link evidence.
- When updating, review the new upstream snapshot and synthetic inputs, assign a new kit version and project ID, regenerate the inventory, review the pin and refresh the SBOM. Keep prior provenance and historical pins distinct.

## Optional historical verification

Only use the original external exchange files for version 0.1.0 in `.local/contracts/ct3-0.1.0`. Run `python -B scripts/verify_training.py --historical` to check the published inventory SHA-256 `3305a8a3c7b6670fa995a3c342a726cc23baee83c31c6dca88a8b6267f324b35`, its sources and the complete baseline example. Use `serve --ct3-legacy` for that specific rehearsal in a separate process. Missing or incorrect materials stop that operation. The two flags are mutually exclusive. A successful run of Hub training 0.2.0 makes no claim about historical acceptance, real recipients or customer data.

## Named EPC exercise on a local desktop

Run from the Hub directory with the package on the Python path. Use a separate empty database for each training project. The source directory ends in NPS or KOT and contains the original SHA256SUMS.txt and 12_EPC. Keep the trusted digest separately.

    PYTHONPATH=src python -B scripts/setup_reports.py --dispatch /path/to/NPS .local/training-NPS.sqlite3
    PYTHONPATH=src python -B -m server --database .local/training-NPS.sqlite3 serve --port 0

Open the temporary loopback address printed by the first command. Enter the installation code and the trusted digest, review the project, then keep each issued credential with its named participant. Start the second command after the setup window closes. The owner reviews each proposed desk and the technical operator applies the approved grants. Each desk requires a separate exchangeExtract permission in addition to card or diagnose. A generic read, a report link or the same role in another project grants no correspondence rights.

The Exchange journal shows outgoing extracts and incoming extracts after dispatch. Verify the address, source hash and condition before sending or acknowledging. Check the resulting history after signing in again. Saving an extract checks the current account, version and event identifiers again. Revoking access invalidates access to the online desk. Already downloaded files remain in their recipients' custody. Receipt records document delivery only. Technical decisions, site inspections and authorizations remain in the responsible workflow. The R21 and R22 routes run in Audit. Cross-application dependencies are checked by the exercise coordinator.

For the separate analytics exercise omit --dispatch and supply the reviewed directory between the project directory and the database. It contains the signed input index, reviewed UI outputs and template definitions. Keep the two exercises in different workspaces.
