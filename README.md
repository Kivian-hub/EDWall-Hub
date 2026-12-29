# EDWall Hub

**This is an early alpha version of the product, tested on synthetic data.**

[Workstation downloads](https://github.com/Kivian-hub/EDWall-Hub/releases/latest) · [IT review](SECURITY.md)

[Download the Portable Suite](https://github.com/Kivian-hub/EDWall-Hub/releases/latest/download/EDWall-Portable.zip) · [All downloads](https://github.com/Kivian-hub/EDWall-Hub/releases/latest) · [Русский](#русский)

Hub shows which revision each application sent, where it went and whether the recipient acknowledged it. Open a project to see pending operations under its name. Switch from the diagram to the register to see the same transfer in a list.

Back up your database before upgrading the server.

## Quickstart

Extract the whole Suite ZIP to a new folder. Keep `Apps` beside `EDWall.html`. Open `EDWall.html` in Edge or Chrome. Select **Connect Apps folder** and choose that adjacent folder. If unavailable, choose **Check a folder copy** and select it again after any changes. Hub can check only the selected files. A browser cannot confirm their absolute location. If a file is missing or differs, extract the complete kit to another folder. If browser policy blocks a new tab, use the file handoff. The smaller Portable ZIP contains sample pages for the other applications.

![Project and transfers in Hub](docs/images/hub-light.png)

To find an operation, press **Ctrl+K** or **Command+K** and enter an equipment tag. In the sample project try `M-102`. Check the record revision as well as the project revision. They can differ.

## Follow a register through the Suite

1. In Standard, choose a published revision and select **EDWall-3D** in Export. Check the inventory and send it. Review the preview in 3D before clicking **Apply**.
2. Import the model and its tagged elements in the receiving 3D tab. Choose **Send register to Audit**. Every tag goes through, including rows hidden by a filter.
3. Check the totals in Audit. Choose **Send to Handover** and compare the row count with the receipt. Keep both tabs open to discuss individual rows. Save the packet and history before leaving.
4. In Handover, choose **Send register to Hub**. Search the new catalog by exact tag. The original Hub tab keeps its own project and search.

The catalog contains identifiers, scope, time and a checksum for the Audit packet. When the source supplies document references, choose **View record and sources**. Check the project, site, position, instance and revision. Open the original in Audit or follow the revision in Standard if available. In a new Hub tab, select the Apps folder again before launching Standard. If the original tab is closed, save the reference and load it in the application with the original project and document. Costs and comments stay in the review. Reloading the receiving tab clears the catalog. Send it again to resume.

**Return to tab** works for tabs opened from Hub. For a tab opened by another application, switch to it in the browser. **Open new tab** starts a new session. If new windows are blocked, use **Save packet** in Audit and **Open Audit packet** in Handover.

[Transfer guide](docs/PORTABLE-SUITE.txt) · [Search](docs/images/hub-search.png) · [Compact layout](docs/images/hub-dark.png) · [Walkthrough](docs/images/demo-walkthrough.gif)

## Русский

**Ранняя альфа-версия продукта, протестированная на синтетических данных.**

[Файлы для рабочего места](https://github.com/Kivian-hub/EDWall-Hub/releases/latest) · [Проверка ИТ](SECURITY.md)

[Комплект с четырьмя приложениями](https://github.com/Kivian-hub/EDWall-Hub/releases/latest/download/EDWall-Portable.zip) открывается без установки. Распакуйте архив целиком, оставьте папку `Apps` рядом с `EDWall.html` и откройте этот файл в Edge или Chrome. В малом архиве вместо приложений открываются учебные страницы.

Нажмите **Ctrl+K** или **Command+K** и введите тег. В примере попробуйте `M-102`. Переключитесь со схемы на таблицу, чтобы сравнить ревизии и проверить квитанцию. При передаче реестра из Handover откроется отдельная вкладка Hub. В ней можно искать теги, а суммы и обсуждение останутся в сверке.

В комплекте нажмите **Подключить папку Apps** и выберите папку рядом с открытой страницей. Если этот способ недоступен, используйте **Проверить копию папки**. После изменений выберите её заново. Браузер позволяет проверить только выбранные файлы и скрывает полный путь. При отсутствии или подмене файла распакуйте весь комплект в новую папку.

Если у позиции есть ссылки, выберите **Показать карточку и источники**. Сверьте проект, площадку, позицию, экземпляр и редакцию. Перейдите в Audit или к указанной редакции Standard. В новой вкладке Hub перед запуском Standard снова выберите папку Apps. Если прежняя вкладка закрыта, сохраните ссылку и загрузите её в приложении с исходным проектом и документом.

Перед обновлением сервера сделайте резервную копию базы данных.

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
