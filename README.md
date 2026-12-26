<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/banner-dark.svg">
  <img alt="EDWall · Hub — Local project catalog, exchange map and verified receipts" src="docs/images/banner-light.svg" width="100%">
</picture>

<p><strong>Coordinate every module. Track every revision. Never lose a receipt.</strong></p>

<p>
  <a href="#why-edwall-hub">Why Hub?</a> ·
  <a href="#ecosystem">Ecosystem</a> ·
  <a href="#quickstart"><strong>Quickstart</strong></a> ·
  <a href="#walkthrough">Walkthrough</a> ·
  <a href="#screenshots">Screenshots</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#russian">Русский</a>
</p>

<p>
  <a href="https://github.com/Kivian-hub/EDWall-Hub/actions/workflows/ci.yml"><img alt="Hub CI" src="https://github.com/Kivian-hub/EDWall-Hub/actions/workflows/ci.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="Apache-2.0 License" src="https://img.shields.io/badge/license-Apache--2.0-124f43"></a>
  <img alt="Python stdlib" src="https://img.shields.io/badge/runtime-Python%20stdlib%20%7C%20Single%20HTML-3776ab">
  <img alt="Offline-first" src="https://img.shields.io/badge/network-offline--first-a14021">
  <img alt="Status" src="https://img.shields.io/badge/status-private%20pre--release-a14021">
</p>

</div>

> **Publication status:** Private pre-release / training-structural candidate. All linked `EDWall-*` repositories on GitHub remain private for now. All fixtures and demonstrations use synthetic training data only.

**EDWall Hub** is the local coordination catalog and exchange-control workbench for the **EDWall** engineering data management suite (EPC / industrial assets). It launches modules, displays pinned revisions and data-flow receipts (**E25–E30**), and verifies customer deliveries without ever forcing modules to depend on a central server or internet connection.

> **Key guarantee:** If the Hub is offline, `Standard`, `Audit`, `3D`, and `Handover` keep working independently. When the Hub returns, it reconciles receipts without ever silently switching an active revision.

---

<a id="why-edwall-hub"></a>

## Quickstart

### Portable suite with installed applications

Choose the **Portable Suite ZIP** to launch the four packaged applications. Extract it to a fresh directory. Open **EDWall.html** and use **Open application** in the catalog or project index. Return to the original Hub tab to keep the project, exact search and selected route. Launch links come from the verified build. A project file cannot set their targets.

**Save context** writes a local `edwall.hub.launch/1` JSON reference with the project, site, revision, selected operation and, for an index result, its exact tag, document, attribute, record revision and evidence locator. Treat the file as project data. Applications have separate workspaces. Opening an application from Hub leaves its workspace unchanged. The transfer register and **Open demo** links use synthetic training data.

**Audit → Handover · Review register**. Open the full Audit application. On **Reconciliation**, select source and assignment files and choose **Calculate**. Select **Send to Handover** and leave Audit open. Handover opens in a new tab or window, checks the register and automatically returns a receipt to Audit. Check the row count. Review discrepancies and any reviewer note in Handover. E16 and customer approval remain separate decisions. Hub never handles the packet or receipt.

To return a comment, keep both windows open. Select a row in Handover, enter a comment and choose **Send comment to Audit**. One comment of up to 1,000 characters can be sent per direct transfer. Check the row ID and text in Audit. For a file exchange or a missing confirmation, use **Save comment** in Handover to keep a local JSON copy.

Keep the Suite folders intact. For separate releases put **Handover.html** beside **Audit-Portable.html**. If the browser blocks the window or the files are separate, choose **Save packet** in Audit, then **Open Audit packet** in Handover. Choose **Save receipt** for a local copy. Keep these project files private. Use verified releases from trusted sources. A digest checks content integrity only.

**Standard → 3D · File exchange**. Export the Standard 1.1.0 profile as CSV or XLSX. Select the export in 3D, check the preview and apply the revision there. Hub only checks format compatibility.

To rebuild offline, put the local module ZIPs listed in [portable-releases.json](src/portable/portable-releases.json) in one folder. The builder accepts an optional subfolder for each application by name. It verifies pinned SHA-256 digests before reading any ZIP contents. No downloads or installations are performed.

```powershell
$env:PYTHONPATH = "src"
python -B -m portable.suite --inputs .local/inputs --output .local/Hub-Suite.zip
```

Choose a fresh output path. Include both Audit and Handover for direct register delivery. Add `--modules Standard Audit` to include only those two installed apps. Each module retains its own files, license and notices under `Apps/`. The suite includes `applications.json` with the archive identities and `FILES.sha256` with the unpacked file digests. Hub's repository inventory covers the builder and pins. Packaged applications have their own release inventories.

### Small Portable ZIP and source checkout

1. Open [`portable/EDWall.html`](portable/EDWall.html) directly in **Chrome** or **Edge** (keep `portable/Standard.html` and `portable/Audit.html` beside it for companion links).
2. Click **Open project file** and choose [`fixtures/hub-project.json`](fixtures/hub-project.json).
3. Inspect the catalog, exchange map, receipts, search, EN/RU toggle, and **Atlas Light** / Dark themes — **zero network requests**.

The Portable project picker accepts UTF-8 Hub catalog JSON up to **32 MiB**, **100,000 records** and **1,000 routes**. Text fields allow up to 240 characters. It rejects invalid UTF-8, excessive nesting and excessive element counts. Rejected imports preserve the current project, filter and selected route.

Each search result shows the exact document, its record revision and the evidence locator. The record revision can differ from the project revision.

For a round trip, enter `M-102`, select E12 and follow **Open demo · Audit** in the project index. **Return to Hub** restores project EPC-042 / C04, operation OP-042-008 and the exact filter. Identifiers are case sensitive and limited to 240 characters. Imported project files stay in memory. Reopen the matching file after a reload or return to the original tab.

Expand **Standard → 3D · Check export compatibility** under the catalog in either edition. Contracts matrix 0.1.0 recommends Standard 1.1.0 for CSV and XLSX. The 3D receiver does not accept Synapse 2.0.0. The check gives export guidance only. It does not transfer a package or activate a revision.

To rebuild the Portable HTML files from `src/portable/`:

```powershell
$env:PYTHONPATH = "src"
python -B -m portable.build
```

### Server (local loopback, stdlib only)

Default port is **`8768`**. `add-user` prompts interactively for a **12–256 character** password.

```powershell
$env:PYTHONPATH = "src"
python -B -m server add-user coordinator coordinator
python -B -m server serve --port 8768
```

Optional Server CLI flags (all paths must reside under `Hub/.local/`):

- `--database <path>` — SQLite workspace database (default `.local/server/hub.sqlite3`)
- `--ct3-demo` — enable [Hub training 0.2.0](docs/TRAINING.md) with the bundled E29 publication and two simulated recipients
- `--ct3-legacy` — require the original CT-3 0.1.0 kit at `.local/contracts/ct3-0.1.0` and its separate pin
- `--baseline-workspace <dir>` — enable baseline catalog and navigation
- `--ew02-ledger <path>` / `--ew02-live-url <url>` — enable EW-02 verification route (loopback HTTP only)
- `--ew04-status-ledger <path>` — enable EW-04 exchange-status training panel
- `--handover-registration <path>` — register synthetic loopback Handover receiver & delivery journal (`EDWALL_HANDOVER_SESSION`, `EDWALL_HANDOVER_READ_SESSION` env vars)

### E29 upgrade and recovery

Each E29 revision belongs to the exact project, baseline ID and revision. For example, North and South can both use BASE/R1. Different inputs for the same triple still conflict.

Before upgrading an existing database, stop Hub and back up the complete SQLite database, including any outstanding WAL state. Test the backup on a copy. On first startup the server transactionally retains the old table as `assembled_baselines_v1` and copies its rows under the project-specific key, preserving input JSON, digests and timestamps. An unrecognized key or a conflicting archive name stops migration. For a rollback stop the server, retain the upgraded database separately, restore the complete pre-upgrade backup and run the prior version. The archive holds only the original E29 rows. It cannot recover later changes.

### Verify locally

```powershell
$env:PYTHONPATH = "src"
python -B scripts/verify_training.py
python -B -m pytest -ra src/tests
python -B scripts/build_sbom.py --check
python -B scripts/secrets_scan.py --history
```

---

## Key Advantages / Why EDWall Hub?

- **Offline-first independence** — modules never block on a central server; Portable HTML runs from `file://` with zero network calls (`connect-src 'none'`).
- **Explicit receipt separation** — distinguishes staging, activation, dispatch, delivery, and customer acceptance (`E20` / `E21` / `E30`) so no state silently implies another.
- **No silent revision switching** — pinned revisions, SHA-256 digests, conflict detection (`409`), and immutable audit history prevent accidental drift.
- **Zero third-party runtime dependencies** — pure HTML/CSS/JS and Python 3.11+ standard library with strict CSP (`frame-ancestors 'none'`, `Referrer-Policy: no-referrer`) and **0 `.innerHTML =` calls**.
- **Accessible Atlas UI** — defaults to **Atlas Light** with **Dark** toggle, EN/RU localization, skip-links, keyboard-friendly dialogs with focus restoration, mobile 390px layout, and light `@media print` stylesheets.

---

<a id="ecosystem"></a>

## EDWall Ecosystem (7 Repositories)

[Repository map and cross-module responsibilities](https://github.com/Kivian-hub/EDWall-System#edwall-ecosystem) · Access requires membership while private.

## Walkthrough

![EDWall Hub walkthrough: project catalog, exchange map, Russian locale, dark Atlas theme and delivery details](docs/images/demo-walkthrough.gif)

---

## Screenshots

<table>
  <tr>
    <td width="50%" align="center">
      <img src="docs/images/hub-light.png" alt="EDWall Hub workspace in Atlas Light theme" width="100%">
      <br><sub><b>Workspace (Atlas Light)</b> — project passport, modules &amp; pinned baseline</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/images/hub-dark.png" alt="EDWall Hub workspace in Dark Atlas theme" width="100%">
      <br><sub><b>Workspace (Dark Atlas)</b> — identical data, focus &amp; contrast parity</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/images/hub-exchange.png" alt="EDWall Hub exchange map and route status" width="100%">
      <br><sub><b>Exchange Map</b> — sender/receiver revisions, route states &amp; receipts</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/images/hub-ru.png" alt="EDWall Hub Russian localization" width="100%">
      <br><sub><b>Русский интерфейс</b> — independent EN/RU toggle &amp; theme state</sub>
    </td>
  </tr>
</table>

---

## Architecture & Edition Comparison

```mermaid
flowchart LR
    ST["Standard\n(E01–E04)"] -->|"standard"| HUB["EDWall Hub\nCatalog · Baselines · Receipts"]
    AU["Audit\n(E02–E16)"] -->|"observations / E16"| HUB
    D3["3D\n(E03–E17)"] -->|"links / E17"| HUB
    HUB -->|"E29 dispatch"| HO["Handover\n(E20 · E21 · E30)"]
    HO -->|"staging, activation\n& delivery receipts"| HUB
```

| Capability | Portable (`portable/EDWall.html`) | Server (`python -B -m server`) |
| --- | --- | --- |
| Runtime | Single self-contained HTML, zero install | Python 3.11+ standard library only |
| Storage | In-memory tab state (no network calls) | Local SQLite journal under `Hub/.local/` |
| Auth & RBAC | N/A (local read/demo exchange) | Named accounts, 12–256 char password, `SameSite=Strict` cookie |
| Exchange scope | Hub training JSON files. The full Suite also includes direct Audit → Handover register delivery and Standard → 3D file import. | **Server-only:** SHA-256 verification, intake & receipts (**E25–E30**), baseline catalog, EW-02/EW-04 routes, Handover E20/E21/E30 delivery journal |
| Default theme | **Atlas Light** (Dark toggle available) | **Atlas Light** (Dark toggle available) |

---

## Documentation & Security

- [Threat Model (EW-07)](docs/EW-07-THREAT-MODEL-HUB.md)
- [Claims Reconciliation (EW-07)](docs/EW-07-CLAIMS-HUB.md)
- [Accessibility Notes (EW-07)](docs/EW-07-A11Y-HUB.md) · [(EW-08)](docs/EW-08-A11Y-HUB.md)
- [Security / Fuzz Summary (EW-08)](docs/EW-08-SECURITY-FUZZ-HUB.md)
- [SBOM Inventory (EW-08)](docs/EW-08-SBOM-HUB.json) · [Release Draft (EW-08)](docs/EW-08-RELEASE-DRAFT.md)
- [`CHANGELOG.md`](CHANGELOG.md) · [`SECURITY.md`](SECURITY.md) · [`CONTRIBUTING.md`](CONTRIBUTING.md) · [`RELEASE-NOTES-EW07.md`](RELEASE-NOTES-EW07.md)

## Repository Layout

- `portable/` — rebuilt standalone `EDWall.html` (+ companion entry points `Standard.html`, `Audit.html`)
- `src/` — Server/Portable source (`registered_dispatch.py`, `registered_receipts.py`, `registered-deliveries.js`, `intake.py`, `build.py`) and `src/tests/`
- `fixtures/` — synthetic training projects (`hub-project.json`, `hub-publications.json`, `workspace.json`, EW-04 ledger, Hub training 0.2.0)
- `release/ew06/` — preserved historical EW-06 release snapshot
- `scripts/` — `secrets_scan.py`, `build_sbom.py`
- `.github/` — SHA-pinned read-only matrix CI (`ci.yml`), `dependabot.yml` (`open-pull-requests-limit: 0`), `CODEOWNERS` (`@Kivian-hub`), issue/PR templates

---

<a id="russian"></a>

## Русский

> **Статус:** приватный pre-release / учебно-структурный кандидат. Все связанные репозитории `EDWall-*` на GitHub сейчас остаются приватными.

**EDWall · Hub** — локальный координационный каталог и рабочее место управления обменом между модулями СУИД **EDWall** (`Standard`, `Audit`, `3D`, `Handover`). Поставляется в двух редакциях — **Portable** (один автономный HTML без установки и сетевых запросов) и **Server** (только стандартная библиотека Python 3.11+, порт `8768`, роли, пароль 12–256 символов, журнал ревизий, SHA-256 и маршруты **E25–E30**).

- **Независимость модулей:** при отключённом Хабе все модули продолжают работать; после возврата Хаб сверяет квитанции без автоматического переключения активной ревизии.
- **Общий комплект Portable** — распакуйте Portable Suite целиком и откройте EDWall.html. Настоящие приложения запускаются в отдельных вкладках. Для продолжения работы вернитесь во вкладку Хаба. Справочный JSON сохраняет контекст выбора. Файлы проекта открывайте в каждом приложении отдельно. Учебные страницы и квитанции доступны независимо.
- **Audit → Handover**. Откройте Audit из каталога. В разделе «Сверка источников» выберите исходный файл и файлы назначений. Нажмите «Рассчитать», затем «Передать в Handover». Оставьте Audit открытым. Handover получит реестр в новом окне и автоматически вернёт квитанцию в Audit. Сверьте число строк. Квитанция подтверждает получение. Решение заказчика и статус E16 остаются без изменений.
- Чтобы вернуть замечание, оставьте оба окна открытыми. В Handover выберите строку, введите текст и нажмите «Отправить замечание в Audit». На каждую прямую передачу можно отправить одно замечание до 1 000 символов. Сверьте строку и текст в Audit. При ручном обмене или отсутствии подтверждения используйте «Сохранить замечание».
- Для отдельных выпусков поместите Handover.html рядом с Audit-Portable.html. Если окно заблокировано или файлы в разных папках, нажмите «Сохранить пакет» в Audit и «Открыть пакет Audit» в Handover. При необходимости сохраните квитанцию. Используйте проверенные сборки и храните файлы с проектными данными локально.
- Каталог Portable принимает JSON в UTF-8 размером до 32 МиБ. Максимум 100 000 записей, 1 000 маршрутов, 240 символов в текстовом поле. При отказе сохраняются активный проект, маршрут и фильтр. Результат поиска показывает документ, ревизию записи и адрес доказательства.
- **Быстрый старт Portable:** откройте [`portable/EDWall.html`](portable/EDWall.html) → **Open project file** → [`fixtures/hub-project.json`](fixtures/hub-project.json). Пересборка: `PYTHONPATH=src python -B -m portable.build`.
- При поиске `M-102` выберите E12, откройте демонстрационный Audit из указателя и вернитесь в Хаб. Операция OP-042-008, проект EPC-042 / C04 и фильтр сохраняются. Поиск точный, с учётом регистра, до 240 символов. После перезагрузки для внешнего проекта откройте тот же файл повторно.
- В каталоге откройте «Standard → 3D · Проверить совместимость экспорта». Выгрузите CSV или XLSX с профилем Standard 1.1.0 и выберите файл в 3D. Проверьте данные перед применением. Профиль Synapse 2.0.0 в 3D не поддерживается. Подсказка по матрице Contracts 0.1.0 не меняет файлы или ревизии.
- Идентификатор E29 включает проект, имя базы и ревизию. До обновления остановите сервер и сохраните полную резервную копию SQLite с журналом WAL. Проверьте миграцию на копии. При первом старте исходная таблица сохраняется как `assembled_baselines_v1`. При откате остановите сервер, отдельно сохраните новое состояние, восстановите полную резервную копию и запустите прежнюю версию.
- **Учебная передача** — `python -B -m server serve --ct3-demo` после создания координатора. Комплект Hub 0.2.0 и синтетические данные AU8/E26 включены. Исторический CT-3 0.1.0 проверяется отдельно через `python -B scripts/verify_training.py --historical`.
- **Проверка:** `PYTHONPATH=src python -B -m pytest -ra src/tests`, `python -B scripts/verify_training.py`, `python -B scripts/build_sbom.py --check`, `python -B scripts/secrets_scan.py --history`.
- **Дизайн-система «Атлас»:** по умолчанию **Atlas Light**, переключение на тёмную тему, EN/RU, клавиатурная навигация, `skip-link`, `prefers-reduced-motion`, светлая печать (`@media print`).
- **Лицензия:** [Apache License 2.0](LICENSE) · [NOTICE](NOTICE) · [SECURITY.md](SECURITY.md) · [CONTRIBUTING.md](CONTRIBUTING.md) · [CHANGELOG.md](CHANGELOG.md).
