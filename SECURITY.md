# Security policy

This is a local training-structural repository preparation candidate, not a production security certification.

## Reporting and scope

- Do not disclose secrets in issues or logs. Report suspected vulnerabilities to the local project maintainer through the existing EDWall owner process; no public disclosure is authorized by this candidate.
- Do not commit `.local`, credentials, private keys, tokens or working data. Run `python -B scripts/secrets_scan.py --history` before a future publication decision. The scan is a focused high-confidence indicator heuristic, not a guarantee.
- The local Server is loopback-only and has training-mode cookie authentication. It has no TLS/SSO/LAN support. Portable state lives in browser memory.
- Optional external ledgers/fixtures are outside this repository.

## Threat model

See `docs/EW-07-THREAT-MODEL-HUB.md` for assets, trust boundaries, mitigations and residual risks. Known residual gaps: no TLS, no SSO, no CSRF token beyond SameSite, no production acceptance, no external fuzzing or vulnerability-feed verdict.

## Supported state

Only the current repository candidate is in scope. Accepted EW-06 evidence and versions are preserved read-only under `release/ew06/`.
