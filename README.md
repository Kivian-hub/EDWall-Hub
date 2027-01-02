# EDWall Hub

### Найдите документ и проверьте передачу

Начните с тега оборудования или номера документа. Например, найдите двигатель M-102, сверьте редакцию и проверьте, получил ли коллега файл.

**[Скачать для Windows](https://github.com/Kivian-hub/EDWall-Hub/releases/download/v2027.01.02.2/EDWall-Hub-Server.zip) · [Запустить без установки](https://github.com/Kivian-hub/EDWall-Hub/releases/download/v2027.01.02.2/EDWall-Hub-Portable.zip) · [Все пять приложений](https://github.com/Kivian-hub/EDWall-Hub/releases/download/v2027.01.02.2/EDWall-Portable.zip) · [Другие версии](docs/DOWNLOADS.md) · [Первый запуск](docs/FIRST-STEPS.md#ru)**

[![Для M-102 показан документ PS-01-M102-DS, редакция C02, страница 4. Для STD-05 ещё нет квитанции от Audit. Применена STD-04.](docs/images/windows-practice-ru.png)](docs/FIRST-STEPS.md#ru)

Для M-102 показан документ PS-01-M102-DS, редакция C02, страница 4. Для STD-05 ещё нет квитанции от Audit. Применена STD-04.

В отдельном Hub есть примеры. Для запуска полных приложений выберите общий комплект.

### Find a document and follow its delivery

Start with an equipment tag or document number. Search for motor M-102, check the revision and see whether the recipient confirmed delivery.

**[Download for Windows](https://github.com/Kivian-hub/EDWall-Hub/releases/download/v2027.01.02.2/EDWall-Hub-Server.zip) · [Run without installing](https://github.com/Kivian-hub/EDWall-Hub/releases/download/v2027.01.02.2/EDWall-Hub-Portable.zip) · [All five applications](https://github.com/Kivian-hub/EDWall-Hub/releases/download/v2027.01.02.2/EDWall-Portable.zip) · [Other versions](docs/DOWNLOADS.md) · [First steps](docs/FIRST-STEPS.md#en)**

[![M-102 links to document PS-01-M102-DS, revision C02, page 4. STD-05 still awaits a receipt from Audit. STD-04 is in use.](docs/images/windows-practice-en.png)](docs/FIRST-STEPS.md#en)

M-102 links to document PS-01-M102-DS, revision C02, page 4. STD-05 still awaits a receipt from Audit. STD-04 is in use.

The small Hub download includes examples. Choose the suite to open all five applications.

**Инженеру** — [пример](docs/FIRST-STEPS.md#ru) и [файлы всех версий](docs/DOWNLOADS.md). **Администратору** — [настройка доступа](docs/SERVER.md). **Разработчику** — [сборка и проверки](CONTRIBUTING.md). Для запуска не нужны исходники, тесты или файлы автоматизации.

**Engineers** can use the [worked example](docs/FIRST-STEPS.md#en). **Administrators** manage [server access](docs/SERVER.md). **Developers** use [build and test instructions](CONTRIBUTING.md). Source files, tests and automation are optional for engineers.

[Linux v2027.01.02.1](https://github.com/Kivian-hub/EDWall-Hub/releases/tag/v2027.01.02.1)

[Русский](#русский) · [Help](SUPPORT.md) · [Releases](https://github.com/Kivian-hub/EDWall-Hub/releases/latest)

EDWall helps engineering teams take equipment data from the owner’s requirements through supplier review to delivery. **Hub is the project directory for that work.** Open the right application, find the document behind an equipment tag and check whether a colleague received the revision you sent.

The four applications also work independently. Each keeps its own engineering records. Hub brings together references, tasks and receipts, so you can follow a transfer without maintaining another copy of every equipment property.

**[Download Hub with all four applications (ZIP)](https://github.com/Kivian-hub/EDWall-Hub/releases/latest/download/EDWall-Portable.zip)**

**This is an early alpha version of the product, tested on synthetic data.** You can try it offline in Edge or Chrome. No installer, account or Python required.

## Quickstart

1. Extract the whole ZIP. Open `EDWall.html` and leave the `Apps` folder next to it.
2. Select **Connect Apps folder** and choose that `Apps` folder. When the counter reads **4 / 4**, you can open all four applications. If your browser offers **Check a folder copy** instead, select the folder again after any changes.
3. Select **Search** in Hub. Check that the project search field has focus before entering a tag or document number.
4. Open **Project files, tasks and snapshots** to start your own journal. Create a project, select the sending and receiving applications, add the file revision and assign a task.

![Pump station project with four applications available in Hub](docs/images/hub-light.png)

[See the search result](docs/images/hub-search.png) · [Transfer register](docs/images/hub-exchange.png) · [Walkthrough (GIF)](docs/images/demo-walkthrough.gif) · [Narrow screen](docs/images/hub-mobile.png)

## Pick a task

| I want to… | Open |
| --- | --- |
| Define the properties a supplier must provide | [Standard](https://github.com/Kivian-hub/EDWall-Standard) |
| Find a valve in a model and open the original spreadsheet | [3D](https://github.com/Kivian-hub/EDWall-3D) |
| Check equipment tag names and properties against the project standard | [Audit](https://github.com/Kivian-hub/EDWall-Audit) |
| Check an equipment passport before delivery | [Handover](https://github.com/Kivian-hub/EDWall-Handover) |

## Find tags on drawings

Open **PDF tag check** and load the published Excel or CSV ZIP from Standard. Add PDFs or choose a folder. Image-only pages use offline OCR. Open a finding to see its location. Audit can record missed tags and export PDF and Excel reports. Save the draft for Audit to review spelling, add a comment or propose a correction. Use **Document links** to find the revisions associated with a tag or the tags found in a document. [Folder checks and sharing](docs/TRANSFERS.md).

## Track a delivery

Save the journal and share it with the original file. Hub records the filename, size and checksum. The recipient can compare the copy with the original, return it for corrections or send back a receipt. Import the receipt to update that specific task. A snapshot preserves the status of each transfer at a milestone, even after replies arrive.

A receipt confirms which file was checked. The customer’s decision on its contents belongs in Handover. Portable saves the journal as JSON and relies on you to share the files. Use Server for accounts and a shared database.

[Project journal](docs/images/hub-journal-en.png) · [Follow a register through the four applications](docs/TRANSFERS.md)

The smaller [Hub-only ZIP](https://github.com/Kivian-hub/EDWall-Hub/releases/latest/download/EDWall-Hub-Portable.zip) includes sample pages for exploring the catalog. For a local server, [download Hub Server](https://github.com/Kivian-hub/EDWall-Hub/releases/download/v2027.01.02.1/EDWall-Hub-Server.zip) and follow [the first steps](docs/FIRST-STEPS.md) with Python 3.11 or later and SQLite. Back up the database before updating.

[Checksums](https://github.com/Kivian-hub/EDWall-Hub/releases/latest/download/SHA256SUMS.txt) · [Server guide](docs/SERVER.md) · [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md) · [License](LICENSE)

## Русский

EDWall помогает собрать сведения об оборудовании от разных участников проекта, проверить их по требованиям заказчика и подготовить к передаче в эксплуатацию. **Hub объединяет приложения и ведёт учёт передач.** Здесь можно найти оборудование и связанный документ, открыть нужный модуль и узнать, получил ли коллега конкретную редакцию файла.

Каждым приложением можно пользоваться отдельно. Характеристики оборудования остаются в исходных системах. Hub хранит ссылки, задания и квитанции, поэтому для отслеживания поставки не приходится вести ещё одну копию всех инженерных данных.

**[Скачать Hub и четыре приложения одним архивом](https://github.com/Kivian-hub/EDWall-Hub/releases/latest/download/EDWall-Portable.zip)**

**Ранняя альфа-версия продукта, протестированная на синтетических данных.** Для знакомства достаточно Edge или Chrome. Установка, регистрация и подключение к интернету после скачивания не нужны.

### Первый запуск

1. Распакуйте весь архив. Откройте `EDWall.html`, оставив рядом папку `Apps`. В списке **Language** выберите **RU**.
2. Нажмите **Подключить папку Apps** и укажите эту папку. Проверьте, что совпали **4 из 4** приложений. Если доступна только команда **Проверить копию папки**, после каждого изменения выбирайте папку заново.
3. Нажмите **Поиск** в Hub. Убедитесь, что курсор в поле указателя проекта, и введите тег оборудования или номер документа. В результатах видны источник, редакция и приложение, где ведётся запись.
4. Откройте **Файлы проекта, задания и срезы**. Создайте проект, выберите модули отправителя и получателя, укажите редакцию файла и назначьте ответственного.

![Поиск по реестру с указанием документа и страницы](docs/images/hub-ru-search.png)

### Как выбрать приложение

| Задача | Приложение |
| --- | --- |
| Определить, какие характеристики нужны от поставщиков и на какой стадии | [Standard](https://github.com/Kivian-hub/EDWall-Standard#russian) |
| Проверить имена тегов и характеристики оборудования по стандарту проекта и вернуть замечания | [Audit](https://github.com/Kivian-hub/EDWall-Audit#русский) |
| Сопоставить записи с объектами модели и открыть документацию | [3D](https://github.com/Kivian-hub/EDWall-3D/blob/main/README.ru.md) |
| Подготовить паспорта, проверить комплектность и собрать выдачу заказчику | [Handover](https://github.com/Kivian-hub/EDWall-Handover#русский) |

### Как найти теги на чертеже

Откройте **Теги в PDF** и загрузите публикацию Standard в Excel или в ZIP с таблицами CSV. Добавьте PDF или выберите папку. Для сканов работает локальное распознавание. Откройте находку, чтобы увидеть её на странице. В Audit можно обвести пропущенные теги и скачать PDF и Excel. Сохраните черновик для Audit. Там можно проверить имя тега, написать замечание или предложить исправление. В разделе **Связи с документами** по тегу можно найти редакции документов, а по документу — теги. [Проверка папок и обмен](docs/TRANSFERS.md).

### Как проследить за передачей

Сохраните журнал и передайте его вместе с исходным файлом. Hub записывает имя, размер и контрольную сумму файла. Получатель может сверить свою копию, вернуть её на исправление или прислать квитанцию. Загрузите квитанцию в журнал, чтобы обновить состояние именно этого задания. Срез позволяет сохранить состояние всех передач на выбранную дату.

Квитанция подтверждает сверку файла. Решение заказчика о содержании комплекта хранится в Handover. В Portable журнал сохраняется в JSON, а файлы вы передаёте самостоятельно. Для работы с учётными записями и общей базой используйте Server.

[Журнал проекта](docs/images/hub-journal-ru.png) · [Обзор работы (GIF)](docs/images/demo-walkthrough-ru.gif) · [Подробнее о передаче](docs/TRANSFERS.md#русский)

В [малом архиве Hub](https://github.com/Kivian-hub/EDWall-Hub/releases/latest/download/EDWall-Hub-Portable.zip) вместо приложений открываются страницы с примерами. Для [сервера](https://github.com/Kivian-hub/EDWall-Hub/releases/download/v2027.01.02.1/EDWall-Hub-Server.zip) нужны Python 3.11 или новее и SQLite. См. [первые шаги](docs/FIRST-STEPS.md). Перед обновлением сделайте резервную копию базы.

[Стартовый экран](docs/images/hub-ru.png) · [Настройка сервера](docs/SERVER.md#раздельные-получатели-на-одном-компьютере) · [Контрольные суммы](https://github.com/Kivian-hub/EDWall-Hub/releases/latest/download/SHA256SUMS.txt) · [Помощь](SUPPORT.md)

## Sharing a project

**With Hub.** On the same computer, configure one project per server and set the process variable `EDWALL_HUB_CONFIG` to that module's private connection file. Use the same project name throughout. Restart the server. Restoring the connection retries pending changes. Check the displayed connection status before using cached data.

**Without Hub, including Portable.** In Audit, review the PDF and mark it as checked. Choose **Excel** or **CSV** under **Register format**. Save confirmed links for Handover separately. In the receiving module, open **Document links**, load the register, check the project and confirm. Transfer the original file without editing or resaving it. Use the PDF or Excel review report for comments. Documents and links created in 3D stay there. Export model tags separately for Audit. Keep all files in storage authorized for the project.

## Обмен данными проекта

**С Hub.** На одном компьютере настройте один проект на каждый сервер. Задайте каждому процессу свою переменную `EDWALL_HUB_CONFIG` с путём к закрытому файлу подключения этого модуля. Название проекта должно совпадать. Перезапустите сервер. При восстановлении связи сервер повторит передачу. Перед работой с сохранёнными записями проверьте состояние подключения.

**Без Hub, в том числе в Portable.** В Audit завершите проверку PDF и нажмите «Проверен». В поле «Формат реестра» выберите **Excel** или **CSV**. Отдельно сохраните подтверждённые связи для Handover. В принимающем модуле откройте «Связи с документами», выберите файл, проверьте проект и подтвердите загрузку. Передавайте исходную выгрузку без правок и пересохранения. Для замечаний используйте отчёт в PDF или Excel. Документы и связи из 3D остаются в 3D. Теги модели для Audit можно сохранить отдельно. Храните файлы только в разрешённой папке проекта.

### Server setup / Настройка серверов

Run this once in the Hub server folder. Change the example names, port and folder. Use the 3D project ID from its address after /projects/ and the Standard project ID. Omit --model only for the default workspace. For an organization, supply the exact same --organization value to setup and Hub. The project name must also match the Handover delivery. Use the exact Audit scope. Keep these files outside the project downloads, web root and shared folders.

Выполните один раз в каталоге сервера Hub. Замените примеры на свои имена, порт и каталог. Возьмите идентификатор 3D из адреса после /projects/ и укажите идентификатор проекта Standard. Для основного рабочего пространства пропустите --model. Для организации укажите одно значение --organization при настройке и при запуске Hub. Название проекта должно совпадать с проектом поставки Handover. Укажите точную область Audit. Храните настройки вне каталогов загрузки, сайта и общих папок.

~~~powershell
$env:PYTHONPATH = (Resolve-Path .\src).Path
python -B -m server.project_hub D:\ProjectKeys\North --project "North" --scope Local --port 8768 --model north --standard north-rules
~~~

In separate server terminals, substitute Hub, Audit, 3D, Standard or Handover for the module folder. Start each server normally in that terminal. Grant the service account access only to its own directory. Keep that directory writable and back it up privately. Hub listens on the specified local port. It stores project history in its own database. Only the authorized servers exchange data on this computer. A module can run alone by restarting without this variable. Do not run two instances with the same configuration.

В отдельных окнах каждого сервера укажите его папку Hub, Audit, 3D, Standard или Handover. В том же окне запустите сервер штатной командой. Дайте служебной учётной записи доступ на чтение и запись только к своему каталогу. Защищайте и резервные копии. Запустите Hub на указанном локальном порту. История проекта хранится в базе Hub. Обмен идёт между серверами на этом компьютере. Для автономной работы перезапустите модуль без этой переменной. Не запускайте две копии с одним подключением.

~~~powershell
$env:EDWALL_HUB_CONFIG = 'D:\ProjectKeys\North\Audit\connection.json'
~~~

Standard supplies the published rules to Audit and 3D. The model supplies verified tag values for review in Audit. Audit shares document references and decisions. Handover accepts confirmed links only for the tags in its delivery and returns the delivery tag list. A new Standard revision does not change past reviews. For scheduled checks, configure the Audit PDF folder. A pinned rules file takes priority.

Standard передаёт опубликованные правила в Audit и 3D. Из модели в Audit поступают сверенные с ней теги для проверки. Audit передаёт ссылки на документы и решения. Handover получает подтверждённые связи по тегам своей поставки и передаёт список тегов поставки. Новая редакция правил не меняет старые проверки. Для проверок по расписанию укажите папку PDF в Audit. Явно заданный файл правил имеет приоритет.

## Project selection and revisions

Select a project to see its tag passports, source history and delivery acknowledgements. A coordinator can connect additional projects, grant readers access, assign each service its own address and make a private copy of the exchange history. A successful connection alone does not confirm delivery.

## Выбор проекта и ревизии

Выберите проект, чтобы посмотреть паспорта тегов и журнал получения данных. Координатор подключает другие проекты, предоставляет доступ читателям, назначает адреса служб и создаёт закрытые копии журнала обмена. Доставку подтверждает запись о получении версии.

## Project access and recovery

Open **Delivery and connections** as the coordinator. Create a separate connection for each project and give each service only its own connection file. Set **Project service address** to the start page of that project's service. Project names and addresses added here appear in the service selector. Limit this directory to names visible to all users of that installation. Each service authenticates access to its data separately. The original project is available to the existing readers. Grant readers access to additional projects individually.

Keep each private connection file in the folder of its own service. Local exchange uses loopback. Remote services require an HTTPS gateway with a certificate trusted on the client. Forward only POST requests to `/api/project-sync` on the loopback listener, with the original authorization header. Leave the host blank for local operation. Do not expose the browser administration interface. The receipts list shows the version saved by the module. Use a separate service data directory for each project.

**Back up Hub** copies the exchange log only. For a full cold backup, stop all five services. Prepare a private JSON object with the five keys `Hub`, `Standard`, `Audit`, `3D`, `Handover` and absolute paths of five separate project data directories, including original files. Use one project per set. Keep database side files, server credentials and any separate configuration files private. Store this backup under restricted access.

~~~text
python -B -m server.project_hub D:\Backups\North1 --project North --scope Local --backup D:\Private\Folders.json
python -B -m server.project_hub D:\Restored\North1 --project North --scope Local --restore D:\Backups\North1
~~~

Restore only from trusted media into an unused path. Check the project, original documents, latest decisions and receipt versions before directing services to the new directories. The restore command verifies the checksums before installing the copy.

## Доступ к проекту и восстановление

Войдите как координатор и откройте **Доставка и подключения**. Создайте подключение для каждого проекта. Выдайте каждой службе только её собственный файл. В поле **Адрес службы проекта** укажите начальную страницу службы для этого проекта. Названия и адреса в списке видны пользователям этой установки. Добавляйте только общедоступные для них названия. Доступ к данным каждого проекта проверяется отдельно. Исходный проект доступен действующим читателям. На дополнительные проекты предоставьте права каждому читателю.

У каждой службы должны быть свой закрытый файл подключения и отдельная папка данных проекта. Для работы на одном компьютере оставьте узел пустым. Для удалённых служб нужен шлюз HTTPS с доверенным сертификатом. Передавайте на локальный сервер только запросы POST к `/api/project-sync` с исходным заголовком авторизации. Оставьте интерфейс администрирования доступным локально. В подтверждениях получения видна версия, которую сохранил модуль.

**Создать копию Hub** сохраняет журнал обмена. Для полной копии остановите все пять служб. В закрытом файле JSON укажите пять ключей `Hub`, `Standard`, `Audit`, `3D`, `Handover` и абсолютные пути к отдельным папкам данных одного проекта, включая исходные файлы. Воспользуйтесь примером команд выше. Сохраните также отдельные файлы настроек и ограничьте доступ к копии. Восстанавливайте только доверенную копию в новую папку. Программа сверит контрольные суммы. Перед подключением служб проверьте проект, оригиналы документов, решения и последние подтверждения получения.

## Identifying projects and revisions

For offline exchange, give each project a unique, permanent code such as `[N-01] Station`. Use the same bracketed code in each module. The label after the space may change. Without a code, names must match exactly. Verify the source of older files before assigning a project. File contents alone cannot prove who created them.

When reviewing a PDF in Audit, enter the release order as a positive integer. Increase it for each revision of the same document, including revisions without tags. Keep the printed revision label. A numbered release takes precedence over an unnumbered one. Check any warning about ambiguous historical revisions against the original.

Update the servers together for resumable transfer. To back up a service with a separate private connection directory, set its entry in the folder list to an object with absolute directory paths in `data` and `connection`. For older copies without a versioned inventory, verify the source and add `--legacy --installation ID` to the restore command, replacing ID with the original installation identifier. Inspect the result in a new private directory before connecting any service. To prepare a copy of the history for an older Hub, stop Hub and use the backup command with `--export-history` and the absolute path of project.sqlite3 instead of `--backup` and the folder list. Use a new output file and supply --installation ID.

## Как различать проекты и редакции

Для обмена файлами задайте каждому проекту постоянный уникальный код, например `[N-01] Станция`. Во всех модулях используйте один и тот же код в скобках. Подпись после пробела можно менять. Если кода нет, названия должны совпадать полностью. Перед привязкой старых файлов к проекту проверьте их источник. По содержимому файла нельзя удостоверить авторство.

При проверке PDF в Audit укажите порядок выпуска целым положительным числом. Увеличивайте его для каждой следующей редакции документа, в том числе для редакций без тегов. Сохраните обозначение с документа. Выпуск с порядковым номером имеет приоритет перед выпуском без него. При предупреждении о неоднозначности старых редакций сверьтесь с оригиналами.

Для возобновляемой передачи обновите серверы вместе. Если закрытая папка подключения находится отдельно, вместо пути службы в списке папок резервной копии задайте объект с абсолютными путями папок `data` и `connection`. Для старых копий без версии описи проверьте источник и добавьте к команде восстановления `--legacy --installation ID`. Вместо ID подставьте идентификатор исходной установки. Проверьте результат в новой закрытой папке до запуска служб. Чтобы подготовить историю для прежней версии Hub, остановите Hub. В команде создания копии вместо `--backup` и списка папок укажите `--export-history` и абсолютный путь к project.sqlite3. Укажите новый файл результата и параметр --installation ID.
