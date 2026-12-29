# EDWall Hub

[Русский](#русский) · [Help](SUPPORT.md) · [Releases](https://github.com/Kivian-hub/EDWall-Hub/releases/latest)

EDWall helps engineering teams take equipment data from the owner’s requirements through supplier review to delivery. **Hub is the project directory for that work.** Open the right application, find the document behind an equipment tag and check whether a colleague received the revision you sent.

The four applications also work independently. Each keeps its own engineering records. Hub brings together references, tasks and receipts, so you can follow a transfer without maintaining another copy of every equipment property.

**[Download Hub with all four applications (ZIP)](https://github.com/Kivian-hub/EDWall-Hub/releases/latest/download/EDWall-Portable.zip)**

**This is an early alpha version of the product, tested on synthetic data.** You can try it offline in Edge or Chrome. No installer, account or Python required.

## Quickstart

1. Extract the whole ZIP. Open `EDWall.html` and leave the `Apps` folder next to it.
2. Select **Connect Apps folder** and choose that `Apps` folder. When the counter reads **4 / 4**, you can open all four applications. If your browser offers **Check a folder copy** instead, select the folder again after any changes.
3. Use **Ctrl+K** to search the open register by equipment tag or document. Open a result to see the source, its revision and the application that holds the record.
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

The smaller [Hub-only ZIP](https://github.com/Kivian-hub/EDWall-Hub/releases/latest/download/EDWall-Hub-Portable.zip) includes sample pages for exploring the catalog. For a local server, [download Hub Server](https://github.com/Kivian-hub/EDWall-Hub/releases/latest/download/EDWall-Hub-Server.zip) and follow `START-HERE.txt` with Python 3.11 or later and SQLite. Back up the database before updating.

[Checksums](https://github.com/Kivian-hub/EDWall-Hub/releases/latest/download/SHA256SUMS.txt) · [Server guide](docs/SERVER.md) · [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md) · [License](LICENSE)

## Русский

EDWall помогает собрать сведения об оборудовании от разных участников проекта, проверить их по требованиям заказчика и подготовить к передаче в эксплуатацию. **Hub объединяет приложения и ведёт учёт передач.** Здесь можно найти оборудование и связанный документ, открыть нужный модуль и узнать, получил ли коллега конкретную редакцию файла.

Каждым приложением можно пользоваться отдельно. Характеристики оборудования остаются в исходных системах. Hub хранит ссылки, задания и квитанции, поэтому для отслеживания поставки не приходится вести ещё одну копию всех инженерных данных.

**[Скачать Hub и четыре приложения одним архивом](https://github.com/Kivian-hub/EDWall-Hub/releases/latest/download/EDWall-Portable.zip)**

**Ранняя альфа-версия продукта, протестированная на синтетических данных.** Для знакомства достаточно Edge или Chrome. Установка, регистрация и подключение к интернету после скачивания не нужны.

### Первый запуск

1. Распакуйте весь архив. Откройте `EDWall.html`, оставив рядом папку `Apps`. В списке **Language** выберите **RU**.
2. Нажмите **Подключить папку Apps** и укажите эту папку. Проверьте, что совпали **4 из 4** приложений. Если доступна только команда **Проверить копию папки**, после каждого изменения выбирайте папку заново.
3. Нажмите **Ctrl+K** и введите тег оборудования или номер документа из открытого реестра. В результатах видны источник, редакция и приложение, где ведётся запись.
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

В [малом архиве Hub](https://github.com/Kivian-hub/EDWall-Hub/releases/latest/download/EDWall-Hub-Portable.zip) вместо приложений открываются страницы с примерами. Для [сервера](https://github.com/Kivian-hub/EDWall-Hub/releases/latest/download/EDWall-Hub-Server.zip) нужны Python 3.11 или новее и SQLite. Инструкция находится в `START-HERE.txt`. Перед обновлением сделайте резервную копию базы.

[Стартовый экран](docs/images/hub-ru.png) · [Настройка сервера](docs/SERVER.md#раздельные-получатели-на-одном-компьютере) · [Контрольные суммы](https://github.com/Kivian-hub/EDWall-Hub/releases/latest/download/SHA256SUMS.txt) · [Помощь](SUPPORT.md)
