# Security policy

Hub is available for local evaluation. Its security has not been certified for production.

## Reporting and scope

- Send findings privately to the maintainer through the agreed EDWall channel. Keep secrets out of logs and issues. Public disclosure requires separate approval.
- Do not commit `.local`, credentials, private keys, tokens or working data. Run `python -B scripts/secrets_scan.py --history` before a future publication decision. The scan is a focused high-confidence indicator heuristic, not a guarantee.
- The local Server is loopback-only and has training-mode cookie authentication. It has no TLS/SSO/LAN support. Portable state lives in browser memory.
- Optional external ledgers/fixtures are outside this repository.

## Threat model

Current limitations include no TLS, no SSO, no CSRF token beyond SameSite, no production acceptance, no external fuzzing or vulnerability-feed verdict.

## Supported state

This policy covers the current build. Earlier versions and acceptance records remain read-only.
