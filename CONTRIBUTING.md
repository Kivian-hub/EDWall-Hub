# Contributing to EDWall Hub

Use a sample project to show how the change affects the catalog or a transfer. Keep production approval and publication decisions separate.

## Ground rules

- Use synthetic data only; never commit .local evidence, working data, credentials, tokens, private keys or machine-specific paths.
- Keep the runtime stdlib-only for Python and plain HTML/CSS/JS for Portable unless a separate proposal justifies a dependency and license update.
- Do not add network, telemetry, publish or deploy actions without explicit maintainer approval.
- Describe which accessibility checks you ran and where coverage is incomplete.

## Local checks

From the repository root (Windows PowerShell tested; adapt paths on other systems):

    python -B scripts/build_sbom.py
    python -B -m pytest -ra src/tests
    node scripts/test_portable_projects.cjs
    node scripts/test_portable_receipts.cjs
    python -B scripts/build_sbom.py --check
    python -B scripts/secrets_scan.py --history

A clean checkout includes the [pinned synthetic training kit](docs/TRAINING.md). Run the full suite without a sibling repository or local rehearsal data. Report actual counts. CI runs the same core tests on push/pull request with read-only permissions; hosted CI is not a publication channel.

## Optional offline Suite check

After verifying and extracting the complete Portable Suite ZIP, run the following in the Hub checkout matching the release.

    node scripts/check_portable_suite.cjs ".local/EDWall-Portable"

This optional check uses a locally installed Node.js, playwright-core and Microsoft Edge. If needed set EDWALL_PLAYWRIGHT_CORE to the absolute path of the installed playwright-core package and EDWALL_BROWSER_CHANNEL to chrome for an installed Chrome. No download is performed. The check compares release pins and file hashes, launches Audit through Hub, sends two synthetic rows directly to Handover, checks both receipts and exchanges twelve comments in English and Russian sessions. It compares the history downloads, verifies Handover → Hub receipt and exact tag search in a new tab, and leaves the route for approved Audit data unchanged.

For an additional run through all four applications, use the following command.

    node scripts/check_portable_suite.cjs ".local/EDWall-Portable" --sample

This headless check substitutes a temporary in-memory directory for the native Standard folder picker. It exercises the real Standard sample generator, its R2 publication, the 3D preview and Apply action, a two-element IFC built into the test, direct register reconciliation, review receipts and two-way comments. All four transfers occur in the packaged applications. Use an independent desktop run for native folder permissions and persistence.

## Pull requests

Use the pull request template. Record commands, exit codes and results. Update the relevant guide. Keep earlier tags, acceptance records and archived builds unchanged. Use new local commits for changes. Do not force-push. Remote writes and releases require separate authorization.

## Licensing

Contributions are accepted under the Apache License, Version 2.0 in LICENSE. Do not add third-party code without recording its license/source in docs SBOM and NOTICE.
