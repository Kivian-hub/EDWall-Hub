<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/banner-dark.svg">
  <img alt="EDWall · Hub — Local project catalog, exchange map and verified receipts" src="docs/images/banner-light.svg" width="100%">
</picture>

<p><strong>Coordinate every module. Track every revision. Never lose a receipt.</strong></p>

<p>
  <a href="#quickstart"><strong>Quickstart</strong></a> ·
  <a href="#walkthrough">Walkthrough</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#screenshots">Screenshots</a> ·
  <a href="#russian">Русский</a>
</p>

<p>
  <a href="https://github.com/Kivian-hub/EDWall-Hub/actions/workflows/ci.yml"><img alt="Hub CI" src="https://github.com/Kivian-hub/EDWall-Hub/actions/workflows/ci.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="Apache-2.0 License" src="https://img.shields.io/badge/license-Apache--2.0-124f43"></a>
  <img alt="Python stdlib" src="https://img.shields.io/badge/runtime-Python%20stdlib%20%7C%20Single%20HTML-3776ab">
  <img alt="Offline-first" src="https://img.shields.io/badge/network-offline--first-a14021">
</p>

</div>

**EDWall Hub** is the local coordination catalog and exchange-control workbench for the **EDWall** engineering data management suite (EPC / industrial assets). It launches modules, displays pinned revisions and data-flow receipts (**E25–E30**), and verifies customer deliveries without ever forcing modules to depend on a central server or internet connection.

> **Key guarantee:** If the Hub is offline, `Standard`, `Audit`, `3D`, and `Handover` keep working independently. When the Hub returns, it reconciles receipts without ever silently switching an active revision.

---

## Walkthrough

![EDWall Hub walkthrough: project catalog, exchange map, Russian locale, dark Atlas theme and delivery details](docs/images/demo-walkthrough.gif)

---

## Screenshots

<table>
  <tr>
    <td width="50%" align="center">
      <img src="docs/images/hub-light.png" alt="EDWall Hub workspace in light Atlas theme" width="100%">
      <br><sub><b>Workspace (Light Atlas)</b> — project passport, modules &amp; pinned baseline</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/images/hub-dark.png" alt="EDWall Hub workspace in dark Atlas theme" width="100%">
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

## Architecture

```mermaid
flowchart LR
    ST["Standard\n(E01–E04)"] -->|"standard"| HUB["EDWall Hub\nCatalog · Baselines · Receipts"]
    AU["Audit\n(E02–E16)"] -->|"observations / E16"| HUB
    D3["3D\n(E03–E17)"] -->|"links / E17"| HUB
    HUB -->|"E29 dispatch"| HO["Handover\n(E20 · E21 · E30)"]
    HO -->|"staging, activation\n& delivery receipts"| HUB
```

| Edition | Runtime | Storage | Best for |
| --- | --- | --- | --- |
| **Portable** | Single self-contained HTML (`portable/EDWall.html`), zero install | In-browser tab state (no network calls) | Offline demos, direct file inspection & navigation |
| **Server** | Python 3.11+ standard library only | Local directory + SQLite audit journal | Named user accounts, RBAC, registered E29→E20/E21/E30 dispatch |

---

## Quickstart

### Portable (no installation)

1. Open [`portable/EDWall.html`](portable/EDWall.html) directly in **Chrome** or **Edge** (keep `portable/Standard.html` and `portable/Audit.html` beside it for companion links).
2. Click **Open project file** and choose [`fixtures/hub-project.json`](fixtures/hub-project.json).
3. Inspect the catalog, exchange map, receipts, search, EN/RU toggle, and light/dark **Atlas** themes — **zero network requests**.

### Server (local, stdlib only)

```powershell
cd src
python -B -m server add-user coordinator coordinator
python -B -m server serve --port 8080
```

### Verify locally

```powershell
python -B -m pytest -ra src/tests
python -B scripts/secrets_scan.py --history
```

---

## Key Features

- **Pinned exchange map (`E25–E30`)** — shows sender revision, accepted receiver revision, timestamps, SHA-256 digests, conflicts, and pending states.
- **Verified delivery journal** — displays Handover staging receipts, activation receipts, issued **E20** sets, **E21** customer decisions, customer comments, and separate **E30** delivery/acceptance statuses.
- **Atlas design system** — light & dark themes, EN/RU switching, keyboard navigation, skip-link, `prefers-reduced-motion`, and light print layout (`@media print`).
- **Zero third-party runtime dependencies** — pure HTML/CSS/JS + Python standard library; zero external CDNs; `0` `.innerHTML =` calls in Hub UI.

---

## Repository Layout

- `portable/` — standalone `EDWall.html` (+ companion entry points `Standard.html`, `Audit.html`)
- `src/` — Server/Portable source (`registered_dispatch.py`, `registered_receipts.py`, `registered-deliveries.js`, `intake.py`) and `src/tests/`
- `fixtures/` — synthetic training projects (`hub-project.json`, `hub-publications.json`, `workspace.json`, EW-04 ledger)
- `release/ew06/` — preserved historical EW-06 release snapshot
- `scripts/` — `secrets_scan.py`, `build_sbom.py`
- `.github/` — SHA-pinned read-only CI (`ci.yml`), `dependabot.yml`, `CODEOWNERS`, issue/PR templates

---

## Related Modules

`EDWall-Standard` · `EDWall-Audit` · `EDWall-3D` · `EDWall-Handover` · `EDWall-Contracts`

---

<a id="russian"></a>

## Русский

**EDWall · Hub** — локальный координационный каталог и рабочее место управления обменом между модулями СУИД **EDWall** (`Standard`, `Audit`, `3D`, `Handover`). Поставляется в двух редакциях — **Portable** (один автономный HTML без установки и сетевых запросов) и **Server** (только стандартная библиотека Python 3.11+, роли, журнал ревизий и маршруты **E29/E20/E21/E30**).

- **Независимость модулей:** при отключённом Хабе все модули продолжают работать; после возврата Хаб сверяет квитанции без автоматического переключения активной ревизии.
- **Быстрый старт Portable:** откройте [`portable/EDWall.html`](portable/EDWall.html) → **Open project file** → [`fixtures/hub-project.json`](fixtures/hub-project.json).
- **Проверка:** `python -B -m pytest -ra src/tests` (`66 passed`) и `python -B scripts/secrets_scan.py --history` (`0` находок).
- **Дизайн-система «Атлас»:** светлая и тёмная темы, EN/RU, клавиатурная навигация, `prefers-reduced-motion`, светлая печать (`@media print`).
- **Лицензия:** [Apache License 2.0](LICENSE) · [NOTICE](NOTICE) · [SECURITY.md](SECURITY.md) · [CONTRIBUTING.md](CONTRIBUTING.md) · [CHANGELOG.md](CHANGELOG.md).
