# Contributing to EDWall Hub

This repository is a local training-structural candidate. Do not claim product acceptance or publication in contributions.

## Ground rules

- Use synthetic data only; never commit .local evidence, working data, credentials, tokens, private keys or machine-specific paths.
- Keep the runtime stdlib-only for Python and plain HTML/CSS/JS for Portable unless a separate proposal justifies a dependency and license update.
- Do not add network, telemetry, publish or deploy actions without explicit maintainer approval.
- Keep accessibility and honest limitations: do not claim WCAG/AT certification without recorded evidence.

## Local checks

From the repository root (Windows PowerShell tested; adapt paths on other systems):

    python -B -m pytest -ra src/tests
    node scripts/test_portable_receipts.cjs
    python -B scripts/build_sbom.py --check
    python -B scripts/secrets_scan.py --history

A clean checkout includes the [pinned synthetic training kit](docs/TRAINING.md). Run the full suite without a sibling repository or local rehearsal data. Report actual counts. CI runs the same core tests on push/pull request with read-only permissions; hosted CI is not a publication channel.

## Pull requests

Use the PR template, keep scope focused, include commands/exit/results and docs updates. Do not force-push or rewrite accepted release artifacts/tags (EW-06/EW-07 evidence and release/ew06/ are read-only history). New work goes into new local commits/tags. No GitHub Release/push is authorized by this repository candidate.

## Licensing

Contributions are accepted under the Apache License, Version 2.0 in LICENSE. Do not add third-party code without recording its license/source in docs SBOM and NOTICE.
