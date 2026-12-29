# Security policy

Hub security has not been certified for production.

[Threat model](docs/THREAT-MODEL.md) · [Source inventory](SBOM.json)

## Reporting and scope

- Send findings privately to the maintainer through the agreed EDWall channel. Keep secrets out of logs and issues. Public disclosure requires separate approval.
- Do not commit `.local`, credentials, private keys, tokens or working data. Run `python -B scripts/secrets_scan.py --history` before a future publication decision. The scan is a focused high-confidence indicator heuristic, not a guarantee.
- The local Server is loopback-only and has training-mode cookie authentication. It has no TLS/SSO/LAN support. Portable state lives in browser memory.
- Optional external ledgers/fixtures are outside this repository.

## Threat model

Current limitations include no TLS, no SSO, no CSRF token beyond SameSite, no production acceptance, no external fuzzing or vulnerability-feed verdict.

## Supported state

This policy covers the current build. Earlier versions and acceptance records remain read-only.

## Workstation evaluation

Use an IT-approved local folder, individual test accounts and synthetic records. Keep monitoring and endpoint protection enabled. When blocked, preserve the rejection time and redacted message for IT. Never request broad exclusions. Compare the exact file and SHA-256 with an independently approved release record before use. Windows application builds are unsigned.

Keep the hidden .local directory when backing up a stopped server. Review pending transfers after restore. A tag alone does not identify the approved file. Match the sender, project, recipient, revision and receipt. Save the full review at its source before closing a tab.

For recovery, keep an untouched backup. Restore a separate copy, verify the original version, a known record and access rights, then obtain approval before switching. Review downloaded reports, browser storage and remaining files with the data owner. Follow retention rules even after uninstall.

## Проверка на рабочем месте

Используйте согласованную с ИТ локальную папку и учебные данные. Проверьте имя файла, версию и SHA-256 по одобренному перечню. Программы EDWall для Windows без подписи. При блокировке сообщите в ИТ время и обезличенный текст ошибки. Не отключайте защиту или мониторинг. Храните резервную копию отдельно. Перед заменой проверьте восстановление на копии, контрольную запись и права. Согласуйте сроки хранения выгрузок, журналов и данных браузера с владельцем данных.
