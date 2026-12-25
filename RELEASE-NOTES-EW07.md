# EW-07 release notes — Hub local GitHub candidate

Date: 2026-12-25. Candidate tag: `ew07-hub-0.3.0-candidate.1`. Status: **prepared locally, NOT published**.

## What this candidate is

Hub 0.3.0 (EW-06 releaseId `EDWall-Hub-0.3.0-ew06.1`) prepared for a possible later GitHub publication without any remote operation. The EW-06 accepted release payload under `release/ew06/` is preserved unchanged. The repository candidate adds licensing, repository docs, hardened ignore rules, a least-privilege CI workflow, offline secrets scan, and clean-checkout test guards.

## Verification evidence (outside tracked files)

Evidence is kept in the local EW-07 workspace under `.local/checks/ew07-gh-hub/` (not committed): workflow/CI review, clean-copy transcript, secrets scan JSON/log, pre-commit inventory, git state and hashes. No claim in this file substitutes for that evidence.

- Working tree pytest with local fixtures: 45 passed.
- Clean indexed copy without `.local` and without Contracts helper: 31 passed, 9 skipped, exit 0.
- Secrets scan: 0 unresolved findings (heuristic high-confidence patterns; not a commercial scanner).
- Local git branch main, local commit and annotated candidate tag; no remote; clean status after commit.

## Deliberate product limits (unchanged from EW-06)

- training-structural only; productAcceptance=false; publication=false.
- Server binds only loopback 127.0.0.1 with local SQLite; no TLS, SSO or LAN.
- Portable state is held in memory and not durable across a closed tab.
- Optional CT-3/EW-02/EW-04/baseline training panels require separate pinned `.local` ledgers and are not shipped in this repository candidate; clean checkout skips their external-fixture tests.
- Windows 11 x64, Chrome/Edge 159 and Python 3.14.7 were the tested desktop host; clean Windows used Edge in Windows Sandbox, WSL used Chromium. No physical phone, no live screen reader or 200% zoom claim in this candidate (tracked as EW-07 residual tasks).
- 3D/Standard/Audit/Handover/Contracts are separate projects and not bundled by this repository.

## Licence

MIT (see LICENSE and NOTICE). No publishing action was taken.
