# EDWall · Hub

EDWall Hub — локальный координационный каталог и учебное рабочее место для маршрутов обмена EDWall. Portable работает из одного HTML-файла; Server даёт локальный вход, роли и журнал ревизий.

> **Статус:** training-structural, локальный кандидат подготовки к GitHub (EW-07). Не опубликован, не является product acceptance или production-релизом. Runtime-содержимое соответствует принятому учебному EW-06 пакету; новые изменения EW-07 относятся к упаковке репозитория, документации и проверкам.

## Состав репозитория

- `portable/` — автономные HTML: `EDWall.html`, `Standard.html`, `Audit.html` (компаньоны — демонстрационные точки входа, не полные приложения).
- `src/` — исходники Server/Portable и тесты.
- `fixtures/` — синтетические данные без рабочих данных: `hub-project.json`, `hub-publications.json`, `workspace.json`, а также учебный EW-04 ledger для тестов.
- `release/ew06/` — неизменённый принятый учебный выпуск `EDWall-Hub-0.3.0-ew06.1` (архив, RELEASE-RECORD, инструкции, SHA-опись). Это исторический снимок, а не текущая ветка CI.
- `legacy/impact-1.2/`, `LEGACY-MAP.json` — замороженные исторические импортированные материалы; инструкции внутри них не выполнять.
- `.github/workflows/ci.yml`, `scripts/secrets_scan.py`, `requirements-dev.txt` — проверки репозитория.
- `.local/` — локальные evidence/стенды, в Git не входят.

## Portable без установки

1. Откройте `portable/EDWall.html` напрямую в Chrome или Edge. Для переходов держите рядом `portable/Standard.html` и `portable/Audit.html`.
2. **Open project file** → `fixtures/hub-project.json`: синтетический демонстрационный проект; предпросмотр предшествует добавлению.
3. Каталог, паспорт, карта/журнал обмена и поиск работают из одного HTML. Состояние живёт до закрытия вкладки; сетевых запросов Portable не делает.
4. Телефон физически не проверялся и исключён пользователем из объёма; проверены desktop Chrome/Edge, 390 px эмуляция и заявленные стенды.

## Server (локально)

Нужен Python 3.11+; runtime использует только стандартную библиотеку. Для тестов нужен pytest. Из корня репозитория:

```powershell
cd src
python -B -m server add-user coordinator coordinator
python -B -m server add-user reader reader
python -B -m server serve --port 8768
```

Пароли вводятся скрыто дважды. Затем откройте http://127.0.0.1:8768/ и войдите. Сервер слушает только loopback `127.0.0.1`; база создаётся в `.local/server/hub.sqlite3`. Остановка — Ctrl+C; после перезапуска войдите снова.

Роли: coordinator может менять каталог; reader просматривает доступное. Сессии локальные, cookie HttpOnly/SameSite=Strict. Это учебный локальный вход, без SSO/TLS/LAN.

## Проверки

В рабочем дереве (Python 3.14.7, pytest 9.1.1):

```powershell
python -B -m pytest -ra src/tests
python -B scripts/secrets_scan.py --history
```

В чистом клоне навигационные unit-тесты используют временные каталоги и выполняются без CT-3. Интеграционные тесты с EW-02, CT-3 и E26 пропускаются, когда соответствующий вход отсутствует. Для их прогона добавьте закреплённые комплекты в изолированную копию. Штатная проверка CT-3 сверяет его `SHA256SUMS`. Тесты EW-04 используют отслеживаемый `fixtures/ew04-exchange-status-ledger.json`. Сохраняйте итог pytest с причинами пропусков.

## Границы и безопасность

Для зарегистрированной отправки в Handover запустите Hub с `--handover-registration` и файлом под `.local/`. Поля файла: `schema` со значением `hub-handover-registration/1`, `origin` с адресом `http://127.0.0.1:<port>`, `projectId`, `scope` и `policySha256` из Handover. Передайте сессионный токен отдельной учётной записи Handover с правом `receive-stage` через `EDWALL_HANDOVER_SESSION`. Храните токен вне регистрации и журналов.

Координатор отправляет POST на `/api/handover/dispatch` с полями `projectId`, `baselineId`, `baselineRevision`, `baselineSha256`, `purpose`, `reference`, `transferId`, `requestId`, `envelope`, `parents`. Hub сверяет сохранённый E29, затем проверяет дескриптор получателя и передаёт пакет по зарегистрированному адресу. Ответ содержит техническую квитанцию staging. Активацию выполняет отдельная роль в Handover. При потере ответа повторите отправку с тем же ID передачи.

На странице Server координатор видит технические квитанции зарегистрированного маршрута. Hub сохраняет их в своей SQLite с исходным E29, хешами пакета и политики, учётной записью получателя и временем. Повтор сохраняет одну запись передачи. Тот же идентификатор под другим E29 или с изменённой квитанцией требует разбирательства и возвращает конфликт. Для автоматизации доступен GET `/api/handover/receipts`. Поле `nextBefore` используется как параметр `before` для более ранних записей. Отчётность по активации и решениям о приёмке ведётся отдельными потоками.

- Только training-structural: productAcceptance=false, publication=false; реальная продуктовая приёмка и публикация не заявляются.
- Server — только loopback, SQLite; нет TLS, LAN, SSO, внешних сервисов. Portable хранит состояние в памяти вкладки.
- Учебные панели CT-3, EW-02, EW-04, baseline требуют отдельных закреплённых входов под `.local` и в репозиторий/архив не входят.
- Вложения/фоновые задания/иные Server-only возможности реализованы только в объёме, описанном в `release/ew06/.../FEATURES-LIMITS.md`; Portable-компаньоны их не содержат.
- Не коммитить `.local`, секреты, закрытые ключи, токены и рабочие данные. Сканер — `scripts/secrets_scan.py`; политика — `SECURITY.md`.
- Известные ограничения и остаточные ATLAS-пробелы перечислены в `CHANGELOG.md`, `RELEASE-NOTES-EW07.md` и (при наличии) `docs/EW-07-*`.
- Проверено на Windows 11 build 26300 x64, Chrome 159.0.8154.113, Edge 159.0.4402.78, Python 3.14.7; чистая Windows — через Windows Sandbox Edge; WSL Chromium — отдельно. Другие платформы не заявлены.

## Лицензия

MIT — см. [LICENSE](LICENSE), [NOTICE](NOTICE). История изменений — [CHANGELOG.md](CHANGELOG.md).
