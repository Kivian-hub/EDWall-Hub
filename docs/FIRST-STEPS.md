# EDWall Hub · Первый запуск / First steps

[Русский](#ru) · [English](#en) · [Все версии / All downloads](DOWNLOADS.md) · [Windows & Portable v2027.01.02.2](https://github.com/Kivian-hub/EDWall-Hub/releases/tag/v2027.01.02.2)

<a id="ru"></a>

## Найдите документ и проверьте передачу

Начните с тега оборудования или номера документа. Например, найдите двигатель M-102, сверьте редакцию и проверьте, получил ли коллега файл.

### Первая задача в Portable

1. Скачайте [архив Portable](https://github.com/Kivian-hub/EDWall-Hub/releases/download/v2027.01.02.2/EDWall-Hub-Portable.zip).
2. В Проводнике нажмите **Извлечь все**.
3. Выберите новую папку с правом записи.
4. Откройте `EDWall-Hub-Portable/EDWall.html` в Microsoft Edge.
5. Выберите русский язык.
6. Нажмите **Открыть учебный пример**.
7. Нажмите **Поиск** в Hub.
8. Убедитесь, что курсор стоит в поле **Точный тег, изделие, документ или атрибут**. Если выделена адресная строка Edge, нажмите Esc и выберите поле внутри проекта.
9. Введите `M-102`.
10. Нажмите **Enter**.
11. Сверьте документ и страницу в указателе.
12. Проверьте последнюю квитанцию в сведениях о маршруте Standard → Audit.

Для M-102 показан документ PS-01-M102-DS, редакция C02, страница 4. Для STD-05 ещё нет квитанции от Audit. Применена STD-04.

![Для M-102 показан документ PS-01-M102-DS, редакция C02, страница 4. Для STD-05 ещё нет квитанции от Audit. Применена STD-04.](images/windows-practice-ru.png)

В разделе **Файлы проекта, задания и срезы** сохраните журнал в JSON (файл с записями). Для продолжения откройте этот журнал. Исходные документы храните отдельно. Передайте коллеге разрешённый файл и соответствующую запись. Попросите проверить контрольную сумму и вернуть квитанцию.

### [Windows x64](https://github.com/Kivian-hub/EDWall-Hub/releases/download/v2027.01.02.2/EDWall-Hub-Server.zip)

1. Распакуйте весь архив сервера в папку с правом записи.
2. Откройте `EDWall-Hub/Start.cmd`.
3. Задайте отдельный учебный пароль длиной от 12 символов.
4. Повторите пароль.
5. Войдите как `reader`.
6. Оставьте окно запуска открытым. Откроется учебный проект для просмотра.
7. После работы нажмите **Ctrl+C** в окне запуска. Сохраните папку `app\.local\Training`.

### Как открыть исходную ячейку по тегу в Portable

В рабочем пространстве проекта под поиском нажмите **Открыть реестры CSV**. Выберите вместе `Tags.csv`, `Equipment.csv`, `Documents.csv` и `Links.csv` одной поставки. Для файлов нужен UTF-8, разделитель — точка с запятой. Общий размер до 32 МиБ.

1. Введите полный тег или номер изделия. Если совпадений несколько, сверьте проект, модуль и ID позиции.
2. Откройте карточку. Нажмите на значение, чтобы увидеть исходную строку, имя файла и адрес выбранной ячейки.
3. Раскройте **Связи**. При спорной ссылке сравните обе записи. Выберите **Связи с документами**, чтобы проверить привязки к листам. Для просмотра PDF из описи нужен сам файл.
4. Для сравнения откройте ещё один набор и переключайте срезы. Короткий код среза зависит от содержимого четырёх файлов.

Срез доступен до закрытия вкладки. Сохраните исходные файлы отдельно. Открытие среза не даёт права выдавать документы и не меняет серверный проект. Обмен файлами и квитанции доступны в разделе обмена.

### [Все пять приложений](https://github.com/Kivian-hub/EDWall-Hub/releases/download/v2027.01.02.2/EDWall-Portable.zip)

1. Распакуйте EDWall-Portable.zip в отдельную папку.
2. Откройте EDWall.html рядом с папкой Apps.
3. Нажмите **Подключить папку Apps**.
4. В окне выбора укажите соседнюю папку Apps. Проверьте, что найдены четыре приложения.
5. Откройте нужное приложение из Hub. Если доступна только **Проверить копию папки**, повторите проверку после каждого изменения.

Audit.html и Standard.html в корне открывают примеры. Не переименовывайте папки в Apps. У Audit имя папки rc8 сохранено для переходов из 3D. Само приложение в этом комплекте имеет версию rc10.

### Если что-то пошло не так

Если виден текст страницы, выберите **Открыть с помощью → Microsoft Edge**. Если файл не найден, распакуйте весь архив заново. Проверьте **Загрузки** через **Ctrl+J**. При отказе в доступе сообщите администратору проект и редакцию. Пароль или ключ не пересылайте.

### Совместная проверка и обновление

Portable работает без сети после скачивания. Для именного решения нужен доступ к серверу организации. Передайте разрешённый файл через согласованный канал. Получатель входит под своим именем, сверяет проект и редакцию, возвращает квитанцию и отдельное решение. Сохраните их вместе с исходной редакцией. Отзыв серверных прав не удаляет скачанные копии.

Перед обновлением закройте приложение. Скопируйте рабочие данные отдельно. Распакуйте новую версию в другую папку. Откройте копию и сверьте знакомый тег, редакцию и вложение. Сохраните прежнюю версию для возврата. Чтобы удалить Portable, удалите только папку программы после проверки копии.

[Администратору](SERVER.md) · [Разработчику](../CONTRIBUTING.md)

<a id="en"></a>

## Find a document and follow its delivery

Start with an equipment tag or document number. Search for motor M-102, check the revision and see whether the recipient confirmed delivery.

### First task in Portable

1. Download the [Portable ZIP](https://github.com/Kivian-hub/EDWall-Hub/releases/download/v2027.01.02.2/EDWall-Hub-Portable.zip).
2. In File Explorer, choose **Extract All**.
3. Choose a new writable folder.
4. Open `EDWall-Hub-Portable/EDWall.html` in Microsoft Edge.
5. Select **Open the training example**.
6. Select **Search** in Hub.
7. Check that **Exact tag, equipment, document or attribute** has focus. If Edge highlights the address bar, press Esc and click the field inside the project.
8. Type `M-102`.
9. Press **Enter**.
10. Check the document and page in the project index.
11. Check the latest receipt in the Standard → Audit route details.

M-102 links to document PS-01-M102-DS, revision C02, page 4. STD-05 still awaits a receipt from Audit. STD-04 is in use.

![M-102 links to document PS-01-M102-DS, revision C02, page 4. STD-05 still awaits a receipt from Audit. STD-04 is in use.](images/windows-practice-en.png)

In **Project files, tasks and snapshots**, save the journal as JSON (a file of records). Open that journal to resume. Store the documents separately. Send the permitted file and the matching transfer record. Ask the recipient to verify the checksum and return a receipt.

### [Windows x64](https://github.com/Kivian-hub/EDWall-Hub/releases/download/v2027.01.02.2/EDWall-Hub-Server.zip)

1. Extract the server ZIP to a writable folder.
2. Open `EDWall-Hub/Start.cmd`.
3. Choose a training password of at least 12 characters.
4. Repeat the password.
5. Sign in as `reader`.
6. Leave the launch window open. A read-only training workspace should open.
7. When finished, press **Ctrl+C** in that window. Keep the `app\.local\Training` folder.

### Open a source cell by tag in Portable

Under project search, select **Open CSV registers**. Choose `Tags.csv`, `Equipment.csv`, `Documents.csv` and `Links.csv` from one delivery. Use semicolon-separated UTF-8 files up to 32 MiB in total.

1. Enter a full tag or equipment number. If there are several matches, check the project, module and position ID.
2. Open the card. Select a value to see the source row, file and cell address.
3. Expand **Links**. Check both records for ambiguous links. Use **Document links** to inspect sheet references. You need the original PDF to view a listed file.
4. To compare deliveries, open another set and switch snapshots. The short snapshot ID depends on all four files.

The snapshot lasts until you close the tab. Keep a separate copy of the source files. Opening a snapshot gives no issue rights and leaves the server project unchanged. File transfers and receipts are in the exchange section.

### [All five applications](https://github.com/Kivian-hub/EDWall-Hub/releases/download/v2027.01.02.2/EDWall-Portable.zip)

1. Extract EDWall-Portable.zip to a separate folder.
2. Open EDWall.html beside Apps.
3. Select **Connect Apps folder**.
4. Choose the adjacent Apps folder. Check that all four applications appear.
5. Open an application from Hub. If only **Check a folder copy** is available, repeat the check after any changes.

Audit.html and Standard.html at the top level are examples. Keep the Apps folder names intact. The rc8 folder name preserves the link from 3D. The bundled Audit application is rc10.

### Troubleshooting

If the file opens as text, choose **Open with → Microsoft Edge**. For missing files extract the full ZIP again. Check **Downloads** with **Ctrl+J**. If access is denied, tell your administrator the project and revision. Keep passwords and keys private.

### Review and updates

Portable works offline after download. Named decisions require access to your organization’s server. Use the approved channel to send the permitted file. The recipient signs in, checks the project and revision, and returns a receipt and a separate decision. Keep both with the source revision. Revoking server access cannot recall downloaded copies.

Close the app before updating. Back up working data separately. Extract the new version to a different folder. Open a copy and check a known tag, revision and attachment. Keep the original version for recovery. To uninstall Portable, remove only the program folder after checking the backup.

[Administration](SERVER.md) · [Development](../CONTRIBUTING.md)

---

## Linux · v2027.01.02.1

**v2027.01.02.1 · Linux PC · Edge or Chrome · Training data only**

1. In the Linux Server folder run `PYTHONPATH="$PWD/src" python3 -B -m server serve` with Python 3.14. Open the printed address. For accounts see `PYTHONPATH="$PWD/src" python3 -m server add-user --help`. For Supply, install requirements-supply.txt and select an approved training project.
2. Check your project, assignment, recipient, revision and digest. After an interruption look for a receipt before resending. Reopen your personal report and verify its totals.
3. Standard sets requirements. Audit checks documents and assigns findings. 3D checks geometry and sends permitted model attributes to Audit. Handover reviews the accepted dossier. Hub records deliveries and supplier responses.
4. For the separate Portable Suite, keep Apps beside EDWall.html, connect the folder and verify all four apps. Keep linked tabs open and save the package and history before closing them.

Keep original files and work in a new folder. Before installing, compare each download with SHA256SUMS.txt from the same release. If your administrator has already started the server, open the supplied address in your browser. Use your own account. The exchange checks are included.

## Первые шаги

**v2027.01.02.1 · ПК с Linux · Edge или Chrome · Учебные данные**

1. Для локального сервера на Linux распакуйте архив в новую папку. Выполните `PYTHONPATH="$PWD/src" python3 -B -m server serve` с Python 3.14. Откройте показанный адрес. Для именованных пользователей смотрите `PYTHONPATH="$PWD/src" python3 -m server add-user --help`. Для поставок установите `python3 -m pip install -r requirements-supply.txt` в своей среде. Раздел Supply требует настроенный учебный проект.
2. Выберите свой проект и назначение. Сверьте отправителя, получателя, редакцию и контрольную сумму. Если связь прервалась, сначала проверьте историю и квитанцию. Сохраните личный отчёт, откройте его повторно и проверьте итог по строкам.
3. В Standard задают правила. В Audit сверяют данные с документами и выдают замечания. В 3D проверяют объекты модели и коллизии. Передавайте в Audit только разрешённые данные модели. В Handover проверяют комплектность принятой выдачи. В Hub отслеживают вручение и ответы по поставкам.
4. Если у вас отдельный комплект **EDWall-Portable.zip**, распакуйте его целиком. Оставьте Apps рядом с EDWall.html. Откройте EDWall.html, выберите RU, нажмите **Подключить папку Apps** и укажите Apps. Сверьте четыре приложения. Оставляйте связанные вкладки открытыми и сохраняйте пакет и историю до закрытия. В серверном архиве другой порядок запуска, описанный в первом пункте.

Сохраните оригиналы, работайте в новой папке. Если сервер уже развёрнут, откройте адрес от администратора и используйте свою учётную запись. Проверки обмена встроены. При самостоятельной установке скачайте файлы одного выпуска и проверьте их командой `sha256sum -c SHA256SUMS.txt`. Для полной проверки в каталоге должны быть все файлы из описи.

## Spatial Studio

Open a pending transfer to see its receipt. In the assigned workspace, open a row and press **Esc** to return to the queue. Changing the search clears the previous results. Press **Enter** to run the new search. Portable remembers your language when browser storage is available. A link can specify another language.

Откройте передачу, чтобы сверить квитанцию. В очереди поручений откройте строку и нажмите **Esc**, чтобы вернуться. При изменении запроса прежняя выборка исчезает. Нажмите **Enter** для нового поиска. Portable запоминает язык, если браузер разрешает локальное хранение. Параметр ссылки имеет приоритет.

## Releases · Выпуски

[Standard](https://github.com/Kivian-hub/EDWall-Standard/releases/tag/v2027.01.02.1) · [Audit](https://github.com/Kivian-hub/EDWall-Audit/releases/tag/v2027.01.02.1) · [3D](https://github.com/Kivian-hub/EDWall-3D/releases/tag/v2027.01.02.1) · [Handover](https://github.com/Kivian-hub/EDWall-Handover/releases/tag/v2027.01.02.1) · [Hub](https://github.com/Kivian-hub/EDWall-Hub/releases/tag/v2027.01.02.1)
