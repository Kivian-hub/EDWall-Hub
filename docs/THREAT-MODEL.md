# Hub security boundaries

Hub opens local project files, keeps a transfer journal and checks receipts. Protect the project, the journal, saved packets and backups together. A matching checksum confirms the file contents against an expected value. It cannot establish who sent the file.

| Situation | What Hub checks | What remains with the operator |
| --- | --- | --- |
| Opening an application | Hub compares the selected files with its inventory. | Use a trusted download and select the intended Apps folder. The browser hides the absolute path. Recheck a copy after changes. |
| Loading a project | Portable parses the selected file and offers a preview. | Check the project and revision before applying it. Keep copies private. |
| Using the local server | The server listens on IPv4 loopback and checks request origin and host on writes. | Other processes on this computer can still reach the local service. Use a separate account and protect the database with operating system permissions. |
| Signing in | The server uses local accounts, a session cookie and access checks. | Keep credentials private. Local sessions provide no corporate sign-in or TLS. |
| Retrying an operation | The journal records revisions and uses repeat-request checks. A conflict may return HTTP 409. | Read the latest record before retrying. Preserve an untouched backup. |
| Updating | The repository includes a [source inventory](../SBOM.json) and the release lists file hashes. | Verify the download, stop the server, back up the data and practise restoring it separately. |

See [security and backup guidance](../SECURITY.md) for reporting and recovery. The local example has no independent security certification.
