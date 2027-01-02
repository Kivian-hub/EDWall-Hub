# Hub Server · Operations and access

[Back to Hub](../README.md) · [Русский](#раздельные-получатели-на-одном-компьютере)

## Project addresses · Адреса служб проекта

The project list accepts local services on 127.0.0.1. For a remote service, the server administrator lists its HTTPS origin in `EDWALL_HUB_SERVICE_ORIGINS` before starting Hub. Separate addresses with commas and include nondefault ports. For example, use `https://audit.example.org,https://models.example.org:8443`. A coordinator can then save a service address with a path. Credentials, query parameters and fragments are excluded. Restart Hub after changing the list. A previously saved address stays in the coordinator’s settings and disappears from the service directory when its origin loses approval.

Локальные службы доступны по адресу 127.0.0.1. Для удалённых служб администратор перед запуском Hub перечисляет в `EDWALL_HUB_SERVICE_ORIGINS` разрешённые HTTPS-адреса через запятую. Укажите нестандартные порты, например `https://audit.example.org,https://models.example.org:8443`. Координатор может добавить путь к службе. Уберите данные входа, параметры запроса и фрагменты. После изменения списка перезапустите Hub. При отзыве разрешения прежний адрес останется в настройках координатора, но исчезнет из списка переходов.

## Assigned records · Назначенные записи

Use a fresh private copy. An old reader grant stays inactive until a coordinator explicitly grants the entire project. Use separate R01–R20, R23 or R24 accounts for limited access. This example uses one synthetic record. From the unpacked Server folder or the repository root, run the commands below with separate training passwords.

Работайте на закрытой копии. Прежний доступ reader остаётся неактивным до явного решения координатора о доступе ко всему проекту. Для ограниченной выдачи создайте отдельные учётные записи R01–R20, R23 или R24. В примере одна учебная запись. Из папки распакованного Server или корня проекта выполните команды с разными учебными паролями.

```powershell
$env:PYTHONPATH = "src"
python -B -m server --database .local/demo/hub.sqlite3 add-user owner R05
python -B -m server --database .local/demo/hub.sqlite3 add-user operator R17
python -B -m server --database .local/demo/hub.sqlite3 add-user supplier R10
python -B -m server --database .local/demo/hub.sqlite3 stage fixtures/assigned-example.json
python -B -m server --database .local/demo/hub.sqlite3 serve
```

Open the local address printed by Hub. As owner review the recipient, scope, fields and actions. Enter a reason and approve. Sign out. As operator apply the request, check the access log and sign out. As supplier press Ctrl+K and find EQ-000001, save a report, reopen it and export it. As owner in a second browser revoke the request. Further reads stop immediately. The open tab clears at the next check. Previously downloaded files remain with their recipients.

Откройте локальный адрес Hub. Под owner сверьте получателя, область, поля и действия, укажите основание и утвердите. Выйдите. Под operator примените заявку, проверьте журнал и выйдите. Под supplier нажмите Ctrl+K и найдите EQ-000001. Сохраните отчёт, откройте и выгрузите. Во втором браузере отзовите заявку под owner. Сервер сразу запрещает дальнейшее чтение. Вкладка очищается при следующей проверке. Уже скачанные файлы остаются у получателя.

### EPC 1.2 · Локальная учебная выдача

The training operator prepares a new folder from reviewed inputs with `python -B scripts/read_epc.py INPUT PINS.json PIN_SHA256 NEW_FOLDER`. The source root contains project folders, these librariescts and the two 3D comparison versions. Check the generated catalog and its checksum independently before staging. Use a private database and distinct accounts for each project, including the owner and operator. R21 and R22 exchange data through EPC. Portable has no named access or server revocation.

Названия учебных учётных записей берите из `proposals[].account` и `authorities`. Владелец проекта R05 утверждает, оператор R17 применяет. У каждого свой пароль. Проверьте получателей, документы и права до утверждения. В новом каталоге `files` содержит исходные PDF. Параметр `--sha256` берётся из проверенной описи. Пример для NPS после создания учётных записей из корня распакованной сборки в PowerShell

```powershell
$env:PYTHONPATH = "src"
python -B -m server --database .local/demo/hub.sqlite3 stage NEW_FOLDER/NPS/catalog.json --sha256 CATALOG_SHA256
python -B -m server --database .local/demo/hub.sqlite3 serve
```

Only a named contractor can acknowledge 08.02 or 09.09. Each participant first downloads the file on the assigned card, then opens History and actions. For 08.02 verify the transmission ID and pipe. For 09.09 verify the pipe, sheet revision and X coordinate. The PDF revision remains separate. An acknowledgement records receipt for training. Engineering decisions remain in the source process.

R18 регистрирует недостачу и выдачу после входного контроля. R20 просматривает свидетельство контроля. R09 указывает связь с уже оформленным актом. R12 передаёт границы лота, R23 направляет извещение, R19 подтверждает применимость после скачивания. R24 знакомится с указанным узлом. Для 08.02 сверяйте номер передачи и линию, для 09.09 также применимую редакцию листа и координату X. В карточке скачайте PDF и откройте «История и действия». Получателю после выдачи нужно обновить страницу. Уведомление и квитанция не дают прав на прочие записи. Статус approved в описи относится к разрешению на выдачу учебной карточки. Решение комиссии и состояние замечания остаются отдельными полями.

#### 11.07 · Контроль исполнения

R08 downloads the 11.07 notice, opens History and actions and assigns follow-up to an R05 account with access to the same project, item and file. Enter a priority, resource and review date. The original contract date, issue state and data owner remain unchanged. Repeating the same decision returns the existing entry. After revocation a historical entry remains in the private ledger.

Для H001 скачайте извещение 11.07, затем откройте «История и действия». Под R08 укажите именную запись R05 того же проекта, ресурс, приоритет и контрольную дату. Владелец данных R10, договорная дата и открытый статус сохраняются. Для закрытия требуется ответ владельца и повторная проверка. R05 видит запись на своей карточке только при действующих назначениях обеих сторон.

### Measures · Показатели

The optional `measures` list in a report specification selects one to four measures. Use `completeness` for filled / applicable, `validity` for valid / checked, and `unprovenRate` for unproven / links. Ratios are computed from summed source values per group. Missing denominators produce a blank value. Time axes use ISO dates.

В выборе показателей удерживайте Ctrl для добавления показателя. Для трендов укажите дату среза или события. Для состояния на одну дату добавьте точный отбор по дате среза. Одна позиция в разные даты образует несколько наблюдений. Сверяйте числитель и знаменатель по выбранным строкам. Пропущенная проверка остаётся без результата.

### Local catalog · Локальная опись

Only a trusted local operator stages pending requests. Give each account the exact fields and actions approved for each record. New content needs a new revision. The optional create list grants authorship by kind (report, view, chart). The reports list delivers approved selections when R17 applies the request. Each selection has name, kind, date (YYYY-MM-DD), query, filters and group. Date selection uses asOf when present. Use dated immutable rows for historical results.

Назначьте разрешённые поля и действия отдельно для каждой записи. Команда stage готовит заявки из проверенной описи. Изменения требуют новой редакции. Поле create разрешает создание отчётов, витрин или графиков. Поле reports задаёт выдачу при применении заявки. Для срезов нужны датированные записи с полем asOf. Текущая строка без даты не воспроизводит прежние значения.

Store approved PNG files as previews/<SHA-256>.png next to the catalog. Put the digest in modelPreview. Grant attachment, snapshot, export and link separately. R05 with a separate R08 distribution assignment can share with named recipients who already have access. Source links require the original installation and authentication. Authorized R17 operators see times, actions and queue size.

Для управленческой сводки поместите разрешённый PNG в previews/<SHA-256>.png рядом с описью. Сумму укажите в modelPreview. Права на вложение, снимок, экспорт и переход независимы. R05 с отдельным назначением R08 и действием distribute может передать отчёт указанным получателям в пределах их прав. Ссылка из отчёта требует исходную установку и вход. В техническом журнале R17 видны время, действие и размер очереди.

With openpyxl already installed, run `python -B scripts/read_supply.py <project-folder> NPS 01 catalog.json` to read the Supply 1.1 training workbook and Tags.csv. The resulting records carry no access rights. A local message requires an authorized recipient record with originRef and notice. The E26 receiver checks the pinned manifest, all parents and local visibility of each reference and both limitation lists.

При наличии openpyxl команда выше читает копии учебной книги и Tags.csv. Результат не содержит полномочий. Адресное сообщение требует разрешённой записи получателя с originRef и notice. Для E26 нужны закреплённая опись, все родители и местное разрешение на каждую ссылку и оба списка ограничений.

### Risk tasks · Эскалации

For an approved risk, R05 can escalate from an authorized Issues card that carries the same identifier (originalId) as the approved risk; the card shows the escalation control without granting R05 the risk register row. Alternatively, give both named R05 and R08 accounts separate dashboard grants with card and escalate and the id, status and risk fields. R05 sends the reason and deadline to the named manager. R08 records priority, resource, due date and justification. The task does not change the source. Revoking the issue or dashboard assignment removes access to the shared task.

Для утверждённого риска R05 может эскалировать его из разрешённой карточки замечания Issues с тем же обозначением (originalId), что и у утверждённого риска; карточка показывает действие эскалации без выдачи R05 строки реестра рисков. Либо выдайте R05 и R08 отдельные назначения на витрину с действиями card и escalate и полями id, status, risk. R05 указывает руководителя, основание и срок. R08 назначает приоритет, ресурс и дату, записывает обоснование. Исходные данные остаются прежними. Отзыв назначения замечания или витрины закрывает совместное поручение.

### Recovery · Восстановление

Stop Hub before copying all data and private connection folders. Check the manifest against a separately kept checksum. Restore into an empty location and compare documents, grants, jobs, decisions and messages. Single-project backups reject data with assignments for another project. Preserve the full installation separately for multiple projects. For rollback test the unchanged original copy under matching old binaries in isolation. The old version gives readers access to its primary project. Review access before reconnecting. Never open upgraded data with old code.

Остановите Hub и сохраните все данные и папки подключений. Сверьте опись с отдельно сохранённой суммой. Восстанавливайте в новую папку. Сверьте документы, права, очередь, решения и сообщения. Копия одного проекта отклоняет базу с назначениями другого проекта. Для нескольких проектов сохраняйте установку целиком. Для отката проверьте исходную версию с отдельной старой копией в изоляции. В старой версии reader видит весь основной проект. До подключения проверьте доступ. Не открывайте обновлённую базу старой программой.

## Local handover reconciliation

Keep the existing single-recipient registration for older receivers. To check
several recipients on one local receiver, use the registration schema
`hub-handover-registration/2` and add a `recipients` array of distinct account
names (1–16). Keep the registered project, scope, policy checksum, loopback
origin and separate staging and read sessions. The read account needs both
receipt and delivery read permissions. The coordinator can check all addresses
or retry only the unavailable one. Checking cannot issue or accept a set.

The journal keeps the last verified editions while a recipient is offline.
An earlier edition is historical evidence. Check the receipt, customer decision
and withdrawal separately. A conflict requires checking the original receiver
and its history before continuing. This exercise is limited to synthetic data.

## Separate local Handover servers

The training catalog only shows or hides examples. A coordinator can check
registered receivers in **Handover receipts**. A received package still needs
application by the receiver. The customer reviews the handover set separately.
**Retry sending** resumes one pending package at the named receiver.
The retry beside a customer response reads the delivery history only.

For the local exercise use separate account files, state directories and
loopback ports for each receiver. Start the receivers first. The operator
registers a project and scope in a private file under Hub/.local. Use
`hub-handover-registration/3` with `projectId`, `scope` and `servers`.
Each of the 2–16 server entries has a unique `recipient`, IPv4 loopback
`origin` and `policySha256`. Verify the policy checksum directly with
the receiver before registration. Do not reuse an origin for a different
receiver. Keep this local exercise on a trusted computer.

Pass the registration path with `--handover-registration`. Supply
`EDWALL_HANDOVER_SESSIONS` privately to the Hub process as a JSON object
keyed by recipient, with distinct `stage` and `read` session values.
Keep session values out of files, commands, logs and backups. Refresh them
at restart. The staging account only needs permission to stage packages.
The read account needs permission to read both receipts and delivery records.
Neither account needs authority to apply, issue or accept.

Include an explicit `recipients` array in a dispatch. Use the same transfer
identifier and content on retry. Activation checks and individual retries
require both `recipient` and `transferId`. On restart use the original
registration and Hub database. Changing the list of servers, their ports or
policies requires separate verified storage. Back up all services together
while stopped. Stop with Ctrl+C or let the launcher close standard input when
using `--stop-on-eof`. These steps are for synthetic data on one computer.

## Раздельные получатели на одном компьютере

В учебном каталоге можно показать или скрыть примеры. Для сверки с подключёнными
серверами откройте «Квитанции Handover». Кнопка «Повторить отправку» передаёт
только указанный пакет одному получателю. Повтор рядом с решением заказчика
запрашивает историю выдачи. Получение пакета, его применение и приёмка комплекта
заказчиком записываются отдельно.

Для каждого получателя нужны отдельные папки данных, порт, учётные записи
и проверенная политика. Сначала запустите получателей. После перезапуска
используйте прежнюю регистрацию, базу Hub и новые сеансы. При расхождении
сверьте исходный комплект и настройки с получателем. Перед резервным
копированием остановите все серверы. Проверка предназначена для учебных
данных на одном компьютере.

## Personal follow-up

Coordinators see actions for the registered handover project above the training
catalog. Check the project and scope shown on the list. Select **Overdue**, then
**Go to record** to inspect the exact document. **Back to actions** returns to
the filtered list. Save the filter and first column for this account. This
preference contains no records, notes or attachments. Refresh the receiver to
check for new decisions. Opening a task does not change a decision.

In portable project files, optional alternative designations in the record's
`aliases` list are search hints. The original identifier remains unchanged.
To check installed applications, choose the supplied Apps folder again after
replacing files. The check covers only the selected files.

## Мои действия

У координатора над учебным каталогом показан список действий по выдаче.
Сверьте проект и область в самом списке. Выберите «Просрочено», затем
«К записи». Откроется нужный документ. Кнопка «К списку действий» вернёт
вас к выбранной строке. Фильтр и первый столбец можно сохранить для своей
учётной записи. Сведения о документах, замечания и файлы в настройки
не попадают. Для новых решений запросите сверку с получателем. Открытие
задачи не меняет решение.

В переносном проекте альтернативные обозначения помогают искать объекты.
Исходный идентификатор сохраняется. После замены файлов снова выберите
папку Apps из комплекта. Проверяются только выбранные файлы.

## My activity and support

On the local server, open **My activity and support** under **Training pages**.
Select a recent attempt to review its time, action and result. Find an attempt
by its reference, or use the operation number to see related retries. Receiving
a package still requires a separate application check. Check the individual
receipts if only some recipients responded.

The latest activity reference appears beside the support button. In the journal,
one operation number groups the attempts for a training transfer to one recipient,
a publication revision, a baseline assembly or an active receipt check. Each attempt
has a separate reference. If the request failed before the server could identify
the operation, only the reference is shown.

**Save support note** saves just the preview as a text file. Check it before
sharing it yourself. Your access is checked again before saving. A saved copy
remains on the device after sign-out. The local history keeps up to 200 entries
per account, role and receiver configuration. It covers failed actions, catalog
changes and package submissions. A storage outage can leave a gap in this
history. Use the original receipts to confirm delivery.

If a project file fails to open in Portable, select **Review support note**.
The reference identifies this local note only. There is no server history
for Portable. Choose **Cancel** to return without saving.

## Мои действия и поддержка

На локальном сервере в разделе «Учебные страницы» выберите «Мои действия
и поддержка». Откройте запись, чтобы узнать время, действие и результат.
По номеру обращения можно найти конкретную попытку, по номеру операции —
связанные повторы. Применение полученного пакета проверяется отдельно.
Если ответили не все получатели, сверьте квитанции каждого из них.

Рядом с кнопкой поддержки показан номер последней записи. В журнале общий
номер операции связывает попытки учебной передачи одному получателю,
регистрации одной редакции публикации, сборки среза или проверки квитанции.
У каждой попытки свой номер обращения. Если сервер не смог определить
операцию до отказа, показан только номер обращения.

Кнопка «Сохранить обращение» сохраняет только показанный текст. Перед тем
как самостоятельно передать файл, проверьте его. При сохранении права
проверяются заново. После выхода копия остаётся на устройстве. Для каждой
учётной записи, роли и настройки получателей журнал хранит до 200 последних
записей об отказах, изменениях каталога и отправках пакетов. При сбое
хранилища в журнале возможны пропуски. Для подтверждения доставки
сверяйте исходные квитанции.

Если в Portable не удалось открыть файл проекта, выберите «Просмотреть
обращение». Номер относится только к этой записи. Серверный журнал в Portable
не ведётся. Кнопка «Отмена» возвращает к проекту без сохранения.

## Replacements and assigned documents

On the local server, a coordinator can open **Edition history** and follow
**Replaces** or **Replaced by** within the same recipient's handover set.
Press Escape to return. Check the revision of each approval. A document may
retain a previous approval when its evidence is unchanged. Each new edition
requires its own customer response. Comments and file names retain their
original wording.

For separate training organizations use separate new databases, browser
profiles, service accounts and registrations. Set `--organization` before
the server command on first use and supply the exact same name on subsequent
commands. A named database cannot be opened under a different name. Existing
unnamed databases stay unnamed. The name helps prevent opening the wrong
workspace. Protect each directory with operating system permissions.

After registering the local receivers, an operator can use
`add-user NAME engineer --project PROJECT --scope SCOPE --recipient RECIPIENT`
with the exact names from that registration. Use `revoke-follow-up NAME`
to remove the assignment. This optional training role can see open documents
for one recipient and save personal list settings. It cannot see other
recipients, read customer decisions, dispatch packages or approve documents.
The receiver is checked again when opening a task. If it cannot confirm access,
refresh after checking the assignment with the coordinator.

## Замена комплекта и назначение инженера

На локальном сервере откройте «История редакции». Кнопки «Взамен редакции»
и «Заменено редакцией» ведут к связанному комплекту того же адресата. Для
возврата нажмите Escape. Если основание согласования документа сохранилось,
указана исходная редакция. Заказчик принимает решение по каждой новой выдаче
отдельно. Имена файлов и комментарии показаны на языке оригинала.

Для каждой учебной организации подготовьте отдельную новую базу, профиль
браузера, учётные записи служб и регистрацию получателей. При первом запуске
перед командой задайте имя организации параметром `--organization`. Повторяйте
его точно при следующих запусках. Старые базы без названия открываются как
прежде. Защитите папки средствами операционной системы.

После регистрации серверов оператор может создать учётную запись инженера
командой `add-user ИМЯ engineer --project ПРОЕКТ --scope ОБЛАСТЬ --recipient АДРЕСАТ`.
Значения должны совпасть с регистрацией. Команда `revoke-follow-up ИМЯ` снимает
назначение. В учебном режиме инженер видит только открытые документы одного
получателя и может сохранить вид списка. Отправка, согласование и просмотр
решений заказчика ему недоступны. Нажмите «К первой просроченной записи»,
чтобы открыть документ с повторной проверкой доступа. Для возврата к выбранной
строке нажмите Escape. При отказе уточните назначение у координатора и
обновите каталог.

## Local training projects on a PC

A catalog with startup set to true requires staged PBS records with a common sha256, module and description. An authorized R05 manager creates the project in Project and PBS before approving assignments. Check the module list and the digest of the pending proposal IDs. Specify an R17 operator, release rules and exceptions. Only the operator named at project opening applies each approved proposal. A separate authorized operator handles the named operator’s own request. Check the project opening receipt and match the request number with the access log. The technical view omits account names and approval notes. Revocation invalidates saved links. A new R05 approval and R17 application are required to restore access.

Для учебного проекта с признаком startup руководитель R05 проверяет в разделе «Проект и структура PBS» модули, сумму исходного файла и матрицу назначений. Выбирает исполнителя R17, задаёт условия выпуска и исключения, создаёт проект. Затем согласует отдельные назначения. Применять согласованные заявки может только назначенный при открытии администратор. Заявку самого администратора проводит другой уполномоченный администратор проекта. Сверьте номер открытия проекта и найдите номер заявки в журнале доступа. Технический журнал скрывает учётные записи и тексты согласований. После отзыва нужны повторное согласование и применение. Старые ссылки остаются недействительными.

For an E26 intake stage a separate R03 assignment with card, link and reconcile on an Audit / E26 record. Include manifest (SHA-256), inventoryScope and policySha256 in the granted fields. Next to the database put inbox/<manifest>/E26 and inbox/<manifest>/parents/<package>. In approved/<manifest>.json supply the independently approved project, scope, manifest and sections. Each section holds the allowed canonical SHA-256 values for its individual entries. Include all payload keys, inputs and manifestLimitations. Use UTF-8 with sorted keys, compact separators and literal Unicode for digests. Verify policySha256 over that JSON. After approval and activation, R03 selects Receive Audit inventory. Each import verifies the complete parents and current local permission. This records a receipt and does not grant rights, release a DS or change old views.

R03 принимает опись на карточке «Audit / E26» после отдельного назначения. Сверьте идентификатор проекта, область и сумму описи. Политика принадлежит принимающей стороне. Проверяйте ограничения описи отдельно от ограничений данных. При повторе заново проверяются родители. Квитанция подтверждает только приём описи. Решение заказчика оформляется отдельно.

For an isolated restore select the named ZIP on an R17 Restore card. The server reads only Config.csv and SHA256SUMS.txt, checks both pins, project and control row, and writes to a new directory. A repeat verifies the file again. A missing or damaged result is marked unavailable and requires a fresh isolated restore. Preserve the entire restore-tests tree with the database.

Для проверки копий R17 выбирает указанный ZIP и нажимает «Проверить и восстановить отдельно». В журнале сверяются проект, версия и контрольная строка. Переносите папку restore-tests вместе с базой. Если файл утрачен или повреждён, повторная проверка создаёт отдельный каталог и сохраняет историю.

## Named Handover status intake

For this training route put E20, E21, E30, handoff, received and technical JSON files and SHA256SUMS.txt in inbox/<digest of SHA256SUMS.txt> next to the database. Stage two separate Handover / Status grants with manifest, release, participant and revision. R13 uses check_completeness and must have the matching assigned Supply / Transfer rows. R14 uses read. Both need card. The server checks both decision pairs, receipt order and links, audience, item IDs, tags, equipment and model IDs. Only the pinned state is recorded. No source document is supplied.

R13 открывает «Статусы Handover» и нажимает «Принять статусы Handover». После отдельной активации получателю R14 доступно «Показать статусы Handover». Техническая квитанция, решение заказчика и приём в Hub имеют разные номера или даты. При отзыве исходного назначения чтение прекращается.

## Scope and reporting periods

A cumulative trend shows the most recent total and all historical points. A breakdown across dates shows the selected period in the total. Select a date to narrow both the chart and the export to the same pinned rows. Filtering does not add records or change a shared definition. Late arrivals are separate from missing replies or deliveries past their due date.

В динамике накопительных показателей итог берётся за последний срез. В других группировках у итога указан период. Выбор даты в поле «Срез» одновременно ограничивает группы, итог и выгрузку. Чтобы посмотреть и предыдущие отказы, выберите «Все срезы». Просроченные ответы и поставки разбиты по факту получения.

## Source PDFs

For local EPC import, scripts/prepare_sources.py takes a training project folder, its supply sheets as JSON and a new output directory. It requires pypdf, pypdfium2 and Pillow at preparation time only. Review the per-tag and per-delivery links.json and place authorized files and the corresponding sourceFiles JSON entries in the staging catalog and previews folder. Give card, link and attachment on one grant. Check the original and shared file hashes separately. Never grant the full multi-module schedule based on one tag.

У источника нажмите «Открыть PDF». Браузер сохранит файл для просмотра. В карточке видны редакция и номер листа. Контрольные суммы показывают исходный документ и разрешённую выдачу. Сводная ведомость ограничивается одной строкой, схема и паспорта выдаются отдельными листами. Роль R01 видит собственную ведомость 8101 целиком. Уже сохранённый файл остаётся у пользователя после отзыва права, повторное скачивание блокируется.

## Training workflow and the December handoff

On local desktop training projects use the assigned workspace. The approved operator stages a catalog with the three named duty references for Audit / Delivery. A card never grants access by itself. The project owner authorizes and a separate administrator applies each assignment. The inbox next to the database contains three manifest-addressed Audit folders, a manifest-addressed Handover status folder containing only SHA256SUMS.txt, monthly.json and events.json, and E10-profile.json under its own digest. The approved IFC digest is checked at staging and compared with the E10 snapshot. Keep local 3D documents and links out of the exchange.

Use POST /api/assigned with the signed-in session, project, current generation, the assigned ref and one action. R03 runs receiveAudit. R13 runs receiveMonth for the route addressed to Hub. R05 runs approveAudit and then publishAudit. These operations are local only. They prepare pending read-only proposals. The access owner authorizes those separately and R17 applies them. Open the new DEC views under the intended accounts. Audit approval and customer decisions remain distinct. The original views retain their dates. R09 and R10 see reconciled current numbers only for a matching assigned position and a current Handover receipt. Original document editions remain historical.

Apply the site module in Roles.xlsx with training_rules.assigned_site before constructing grants or loading geometry. An empty inspection exception report pins its authorized denominator. It exposes no hidden rows.

On an assigned escalation R05 can close a resourced risk and the recipient R08 can reopen it with evidence. Both operations retain the immutable source and deadline. The separate R17 training exercise compares measured builds, saves a technical snapshot of A, applies B to its local training configuration, records a measured failed exchange and restores the exact snapshot. Readback is verified at every step. Archive recovery tests are independent of that exercise.

## First-time supply setup / Первый запуск поставок

For synthetic training only. From the Hub server folder with openpyxl and pypdf available locally, run
`python -B scripts/setup_supply.py "PATH_TO_PROJECT" ".local/training.sqlite3"`.
Use the folder named for the project, with the original manifest, PBS, Supply workbook and tag register.
Open the displayed loopback address and enter the setup code within ten minutes. Only the operator
sees the initial credentials. Keep passwords separate and close the setup window. Existing databases
cannot be replaced. Start the server with that new database. R05 opens the project and reviews pending
requests, a different R17 applies them. The additional accounts ending in -Access or -Ops handle
assignments that cannot be self-approved. No business action is performed at installation.

Только для учебной базы. Запустите команду из папки сервера Hub. Укажите каталог объекта с исходной
описью, структурой, книгой поставок и реестром тегов. Нужны локальные библиотеки openpyxl и pypdf.
Откройте показанный локальный адрес, введите код установки в течение десяти минут. Передайте каждому
участнику только его пароль и закройте окно. Существующая база не заменяется. Запустите сервер с новой
базой. R05 создаёт проект и согласует заявки, R17 применяет их. Для своих заявок используйте
независимых сотрудников с окончаниями -Access и -Ops. Права на данные при установке не выдаются.

R10 attaches a PDF of up to 8 MiB to each passport response. Each party can download it with a checksum
check while authorized. A returned document requires a different file and a new revision. Acceptance
here records the response only. Audit retains the document review decision. A newer availability
request supersedes older pending requests. R17 must apply the current one.

R10 прикладывает к ответу PDF до 8 МиБ. Участники переписки могут скачать документ с проверкой
контрольной суммы в пределах своих прав. После возврата требуются исправленный файл и новая редакция.
В Hub фиксируется решение по ответу. Проверка документа остаётся в Audit. Новая заявка на изменение
доступности заменяет прежние ожидающие заявки. R17 применяет только действующую.

The initial register starts with R00. It excludes later checks and approvals recorded in the workbook.
The operator needs the original Passport_R00.pdf in each supplier folder. The wizard checks the inventory,
delivery, contract, tag and equipment before proposing access to a single sheet. After approval and activation,
procurement and the assigned supplier can choose **Download PDF** in the card. Missing sheets are identified
in the card. No access to a complete collection or a later revision is implied.
Procurement sees a separate count of PDF revisions received, returned and accepted
in Hub through the selected UTC date. Engineering replies do not count as passports.

В начальной выдаче R00 не учитываются более поздние проверки и приёмки из книги.
Оставьте исходный Passport_R00.pdf в папке каждого поставщика. Мастер сверит опись, строку поставки,
договор, тег и изделие. После согласования и применения прав специалист по закупкам и назначенный
поставщик могут нажать **Скачать PDF** в карточке. Выдаётся только соответствующий лист. Если его нет,
в карточке появится пояснение. Следующие редакции и весь сборник по этому праву не выдаются.
Для закупок отдельно показаны полученные, возвращённые и принятые в Hub
редакции PDF на конец выбранного дня по UTC. Ответы инженеров в число паспортов не входят.

### Local EPC training intake

Run `scripts/setup_supply.py SOURCE HUB/.local/NAME.sqlite3 --epc-sha256 PDF V1 V2`
with the SHA-256 digests reviewed by the operator for the 3D comparison PDF and the
two scan exports, in that order. Use a fresh file under this checkout's .local
directory. The source folder contains the original training manifest, EPC
registers, IFC files, tag register and Supply workbook. Install openpyxl in the
operator environment. Select all three exports in the local setup window.
The training reader supports the uncompressed ten-pair EDWall 3D comparison sheet.
The scan exports are used to verify pair identity and are not published.
The owner approves pending assignments and a distinct IT operator applies them.
R21 and R22 receive their extracts in Audit only. An EPC reference is not
authorization to install equipment or commission the plant.

### Embedded Contracts supply office

The optional `--supply-office` host needs pypdf and reportlab in the server environment. It checks these imports before enrolment. For dossier creation provide Arial, Liberation Sans or DejaVu Sans in regular and bold faces and an existing Node installation with the local spreadsheet runtime. The ordinary Hub workspace has no dependency on these libraries.

Для режима `--supply-office` в окружении сервера нужны библиотеки pypdf и reportlab, обычное и полужирное начертания Arial, Liberation Sans или DejaVu Sans для PDF и локальная среда Node для выгрузки книг. Перед регистрацией Hub проверяет импорт обеих библиотек Python.
