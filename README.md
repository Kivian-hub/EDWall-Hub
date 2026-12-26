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

## 0.3.5 · Working with this update

Check open operations under the project title. Switch between the diagram and paged transfer register, keeping the same operation. Use More to download a launch reference. The transfer guide is expandable. Return to an existing tab when available. Opening a new tab starts a separate session. The appearance selector offers automatic, light and dark modes.

## Quickstart

### Portable suite with installed applications

Choose the **Portable Suite ZIP**, verify its checksum and extract it into a fresh local directory. Open **EDWall.html** in Edge or Chrome. **Direct transfers** shows each installed pair. Choose a step to see the sender and the action to take. From a matching Hub route use **View transfer instructions**.

1. **Standard → 3D**. Open Standard. In **Export**, select a revision, EDWall-3D and schema 1.1.0. Choose **Check inventory**, then **Send to 3D**. Review the published data in the new 3D tab before selecting **Apply**. Its receipt confirms that the preview was prepared.
2. **3D → Audit**. In the same 3D tab, load the model and import its tagged elements. Choose **Send register to Audit**. Audit reconciles the received register automatically and returns a receipt. Each tag counts once. Optionally load a costs CSV in Audit with `work_id`, `cost` and `currency`. Match each work ID to the exact tag.
3. **Audit → Handover**. Check the reconciliation and choose **Send to Handover**. Verify the number of rows in the receipt. Review issues in the new Handover tab. E16 and customer approval remain separate decisions.
4. **Discuss rows**. Keep both Audit and Handover open. Choose a row, write a comment and send it. Reply from either window as often as needed. You can return to the same row or choose another. Use **Save history** before changing the input data or closing a tab. Reopen a matching history with **Open history**.
5. **Handover → Hub**. Choose **Send register to Hub**. A separate Hub tab checks the catalog SHA-256, count and identifiers and confirms receipt. Search by exact tag. The compact catalog carries the register IDs, scope, timestamp and Audit packet digest. It excludes costs and discussion. The receiver accepts up to 100,000 unique identifiers of 1–240 characters within 32 MiB. The catalog lasts for this tab session. Send it again after a reload.

No local service or intermediate file selection is required between applications. Each transfer starts when you choose to send. Continue in the tab that receives the data. **Open new tab** starts a separate session. **Return to tab** requests focus for the last tab opened from Hub for that application. Your browser may require manual tab switching. Hub cannot focus a tab opened by another module. Keep the original Hub tab open to retain the selected project, route and search.

Hub passes the interface, language and current theme when launching an application. Sender and recipient exchange data directly. Hub does not read the receiving tab's content or store the conversation. **Save context** writes a local `edwall.hub.launch/1` reference containing project and record details. Keep this file and saved histories private. Use verified releases from trusted sources. The **Open demo** links and bundled demo register remain training examples.

Keep the Suite directory structure intact. Outside the Suite place the matching released HTML files together in one folder with their required files. Standard can open `EDWall-3D.html`, 3D can open `Audit-Portable.html`, Audit can open `Handover.html` and Handover can open `EDWall.html`. If the browser blocks new windows, existing file exchange tools remain available. Standard 1.1.0 CSV and XLSX can be imported in 3D. In Audit choose **Save packet**, then **Open Audit packet** in Handover for a separate file transfer.

To rebuild offline, put the local module ZIPs listed in [portable-releases.json](src/portable/portable-releases.json) in one folder. The builder accepts an optional subfolder for each application by name. It verifies pinned SHA-256 digests before reading any ZIP contents. No downloads or installations are performed.

```powershell
$env:PYTHONPATH = "src"
python -B -m portable.suite --inputs .local/inputs --output .local/Hub-Suite.zip
```

Choose a fresh output path. Include all four releases for the full workflow. Add `--modules Audit Handover` for the review pair only. Each module retains its own files, license and notices under `Apps/`. The suite includes `applications.json` with the archive identities and `FILES.sha256` with the unpacked file digests. Hub's repository inventory covers the builder and pins. Packaged applications have their own release inventories.

### Small Portable ZIP and source checkout

1. Open [`portable/EDWall.html`](portable/EDWall.html) directly in **Chrome** or **Edge** (keep `portable/Standard.html` and `portable/Audit.html` beside it for companion links).
2. Click **Open project file** and choose [`fixtures/hub-project.json`](fixtures/hub-project.json).
3. Inspect the catalog, exchange map, receipts, search, EN/RU toggle, and both Atlas and EIMS in light or dark mode — **zero network requests**.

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
- **Accessible workspaces** — Atlas and EIMS support light, dark and system settings, English and Russian labels, keyboard focus and reduced motion.

---

<a id="ecosystem"></a>

## EDWall Ecosystem (7 Repositories)

[Repository map and cross-module responsibilities](https://github.com/Kivian-hub/EDWall-System#edwall-ecosystem) · Access requires membership while private.

## Walkthrough

[Open the Hub 0.3.5 release](https://github.com/Kivian-hub/EDWall-Hub/releases/tag/v0.3.5) · [Download the complete offline Suite](https://github.com/Kivian-hub/EDWall-Hub/releases/download/v0.3.5/EDWall-Hub-0.3.5-Portable-Suite.zip)

**Atlas** uses document headings, precise identifiers and ruled sections. **EIMS** groups tools around the working data and uses a sidebar on wide displays. Choose a light or dark theme independently, or use **Auto** to follow the device. The selection is local when browser storage is available.

Choose a transfer step, inspect the project passport and search for M-102 with **Ctrl+K** or **Command+K**. The full Suite passes the interface, language and resolved theme to each newly launched application.

<details>
  <summary>Play the seven-screen walkthrough · 21 seconds</summary>

![Hub on synthetic data, Atlas and EIMS, search and language changes](docs/images/demo-walkthrough.gif)

</details>

## Screenshots

| Atlas | EIMS |
| --- | --- |
| ![Light Atlas](docs/images/hub-light.png) | ![Light EIMS](docs/images/hub-eims-light.png) |
| ![Dark Atlas](docs/images/hub-atlas-dark.png) | ![Dark EIMS](docs/images/hub-dark.png) |

[Search](docs/images/hub-search.png) · [Russian interface](docs/images/hub-ru.png) · [Phone layout](docs/images/hub-mobile.png) · [Exchange](docs/images/hub-exchange.png)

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
| Exchange scope | Hub training JSON files. The full Suite supports direct Standard → 3D → Audit → Handover → Hub delivery and repeated Audit ↔ Handover comments. | **Server-only:** SHA-256 verification, intake & receipts (**E25–E30**), baseline catalog, EW-02/EW-04 routes, Handover E20/E21/E30 delivery journal |
| Default theme | Atlas or EIMS · Auto, Light, Dark | Atlas or EIMS · Auto, Light, Dark |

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
- **Общий комплект Portable**. Проверьте контрольную сумму ZIP, распакуйте его целиком и откройте EDWall.html. Раздел «Прямой обмен» показывает доступные шаги. В карточке маршрута с подходящей парой выберите «Как передать данные».
- **Standard → 3D**. В «Экспорте» Standard выберите ревизию и EDWall-3D 1.1.0. Проверьте опись и нажмите «Передать в 3D». В открывшейся вкладке 3D проверьте предварительные данные и подтвердите применение. Квитанция на этом этапе означает готовность предварительного просмотра.
- **3D → Audit**. В этой же вкладке загрузите модель с тегами и импортируйте элементы. Нажмите «Передать реестр в Audit». Сверка и возврат квитанции выполняются автоматически. Для сверки стоимости можно дополнительно открыть CSV с полями `work_id,cost,currency`. Значения work_id должны совпадать с тегами.
- **Audit → Handover**. Проверьте результаты, нажмите «Передать в Handover» и сверьте число строк в квитанции. Статус E16 и решение заказчика не меняются.
- **Замечания**. Держите вкладки Audit и Handover открытыми. Выберите строку и отправьте замечание. Можно отвечать многократно с обеих сторон и менять строку. Перед сменой данных или закрытием вкладки сохраните историю. Для продолжения откройте историю подходящего реестра.
- Данные передаются между вкладками по команде пользователя без сервера и промежуточных файлов. Продолжайте во вкладке получателя. Новая вкладка из Хаба начинает отдельный сеанс. «Вернуться во вкладку» запрашивает фокус для последней вкладки приложения, открытой из Хаба. Во вкладки, открытые другими приложениями, переключайтесь в браузере. Хаб передаёт только язык и тему. Справочный JSON и история содержат данные проекта, храните их локально.
- Если используются отдельные выпуски, поместите файлы четырёх приложений рядом с их ресурсами. В общем комплекте сохраните исходную структуру папок. Если браузер блокирует новое окно, доступны прежние операции обмена файлами.
- Каталог Portable принимает JSON в UTF-8 размером до 32 МиБ. Максимум 100 000 записей, 1 000 маршрутов, 240 символов в текстовом поле. При отказе сохраняются активный проект, маршрут и фильтр. Результат поиска показывает документ, ревизию записи и адрес доказательства.
- **Быстрый старт Portable:** откройте [`portable/EDWall.html`](portable/EDWall.html) → **Open project file** → [`fixtures/hub-project.json`](fixtures/hub-project.json). Пересборка: `PYTHONPATH=src python -B -m portable.build`.
- При поиске `M-102` выберите E12, откройте демонстрационный Audit из указателя и вернитесь в Хаб. Операция OP-042-008, проект EPC-042 / C04 и фильтр сохраняются. Поиск точный, с учётом регистра, до 240 символов. После перезагрузки для внешнего проекта откройте тот же файл повторно.
- В каталоге откройте «Standard → 3D · Проверить совместимость экспорта». Для прямой передачи используется XLSX Standard 1.1.0. Вручную можно открыть CSV и XLSX этого профиля. Профиль Synapse 2.0.0 в 3D не поддерживается. Подсказка по матрице Contracts 0.1.0 не меняет файлы или ревизии.
- Идентификатор E29 включает проект, имя базы и ревизию. До обновления остановите сервер и сохраните полную резервную копию SQLite с журналом WAL. Проверьте миграцию на копии. При первом старте исходная таблица сохраняется как `assembled_baselines_v1`. При откате остановите сервер, отдельно сохраните новое состояние, восстановите полную резервную копию и запустите прежнюю версию.
- **Учебная передача** — `python -B -m server serve --ct3-demo` после создания координатора. Комплект Hub 0.2.0 и синтетические данные AU8/E26 включены. Исторический CT-3 0.1.0 проверяется отдельно через `python -B scripts/verify_training.py --historical`.
- **Проверка:** `PYTHONPATH=src python -B -m pytest -ra src/tests`, `python -B scripts/verify_training.py`, `python -B scripts/build_sbom.py --check`, `python -B scripts/secrets_scan.py --history`.
- Выберите Atlas или EIMS. Светлая и тёмная темы доступны в обоих интерфейсах. Режим «Авто» следует настройкам устройства. Для поиска нажмите Ctrl+K или ⌘K.
- **Лицензия:** [Apache License 2.0](LICENSE) · [NOTICE](NOTICE) · [SECURITY.md](SECURITY.md) · [CONTRIBUTING.md](CONTRIBUTING.md) · [CHANGELOG.md](CHANGELOG.md).
