# EDWall Hub

[Русский](#русский) · [Help](SUPPORT.md) · [Releases](https://github.com/Kivian-hub/EDWall-Hub/releases/latest)

Which drawing goes with motor `M-102`? Has the next team received the latest revision? Hub lets you look up a piece of equipment, follow a transfer and open the application that holds the original record.

**[Download Hub with all four applications (ZIP)](https://github.com/Kivian-hub/EDWall-Hub/releases/latest/download/EDWall-Portable.zip)**

**This is an early alpha version of the product, tested on synthetic data.** You can try it offline in Edge or Chrome. No installer, account or Python required.

## Quickstart

1. Extract the whole ZIP. Open `EDWall.html` and leave the `Apps` folder next to it.
2. Select **Connect Apps folder** and choose that `Apps` folder. When the counter reads **4 / 4**, you can open all four applications. If your browser offers **Check a folder copy** instead, select the folder again after any changes.
3. In the pump station example, press **Ctrl+K** and type `M-102`. The result identifies an electric motor and points to page 4 of document `PS-01-M102-DS`, revision C02.
4. Open **Transfer register**. Standard has issued revision STD-05, but the last receipt from Audit is for STD-04. The team is still waiting for the new receipt.

![Pump station project with four applications available in Hub](docs/images/hub-light.png)

[See the search result](docs/images/hub-search.png) · [Transfer register](docs/images/hub-exchange.png) · [Walkthrough (GIF)](docs/images/demo-walkthrough.gif) · [Dark view](docs/images/hub-dark.png) · [Narrow screen](docs/images/hub-mobile.png)

## Pick a task

| I want to… | Open |
| --- | --- |
| Define the properties a supplier must provide | [Standard](https://github.com/Kivian-hub/EDWall-Standard) |
| Find a valve in a model and open the original spreadsheet | [3D](https://github.com/Kivian-hub/EDWall-3D) |
| Trace a disputed amount to the rows that produced it | [Audit](https://github.com/Kivian-hub/EDWall-Audit) |
| Check an equipment passport before delivery | [Handover](https://github.com/Kivian-hub/EDWall-Handover) |

Keep the application tabs open during a transfer. Save the packet and discussion before closing them. If the browser blocks a new tab, use **Save packet** in Audit and **Open Audit packet** in Handover. [Follow a register through all four applications](docs/TRANSFERS.md)

The smaller [Hub-only ZIP](https://github.com/Kivian-hub/EDWall-Hub/releases/latest/download/EDWall-Hub-Portable.zip) includes sample pages for exploring the catalog. For a local server, [download Hub Server](https://github.com/Kivian-hub/EDWall-Hub/releases/latest/download/EDWall-Hub-Server.zip) and follow `START-HERE.txt` with Python 3.11 or later and SQLite. Back up the database before updating.

[Checksums](https://github.com/Kivian-hub/EDWall-Hub/releases/latest/download/SHA256SUMS.txt) · [Server guide](docs/SERVER.md) · [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md) · [License](LICENSE)

## Русский

Какой документ относится к двигателю `M-102`? Получили ли коллеги новую редакцию? В Hub можно найти оборудование по обозначению, проверить историю передачи и открыть нужное приложение.

**[Скачать Hub и четыре приложения одним архивом](https://github.com/Kivian-hub/EDWall-Hub/releases/latest/download/EDWall-Portable.zip)**

**Ранняя альфа-версия продукта, протестированная на синтетических данных.** Для знакомства достаточно Edge или Chrome. Установка, регистрация и подключение к интернету после скачивания не нужны.

### Откройте пример насосной станции

1. Распакуйте весь архив. Откройте `EDWall.html`, оставив рядом папку `Apps`. В списке **Language** выберите **RU**.
2. Нажмите **Подключить папку Apps** и укажите эту папку. Проверьте, что совпали **4 из 4** приложений. Если доступна только команда **Проверить копию папки**, после каждого изменения выбирайте папку заново.
3. Нажмите **Ctrl+K** и найдите `M-102`. В результате появится электродвигатель и ссылка на страницу 4 документа `PS-01-M102-DS`, ревизия C02.
4. Откройте **Журнал передач**. Standard уже выпустил STD-05, а последняя квитанция от Audit относится к STD-04. Получение новой редакции пока не подтверждено.

![Результат поиска двигателя M-102 с номером документа и страницей](docs/images/hub-ru-search.png)

В [Standard](https://github.com/Kivian-hub/EDWall-Standard#russian) задают требования к оборудованию. В [3D](https://github.com/Kivian-hub/EDWall-3D/blob/main/README.ru.md) находят объект на модели. В [Audit](https://github.com/Kivian-hub/EDWall-Audit#русский) сверяют данные, а в [Handover](https://github.com/Kivian-hub/EDWall-Handover#русский) проверяют паспорта перед выдачей.

Оставьте вкладки открытыми на время обмена. Перед выходом сохраните пакет и обсуждение. Если браузер блокирует новую вкладку, сохраните пакет в Audit и выберите **Открыть пакет Audit** в Handover. [Подробнее о передаче](docs/TRANSFERS.md#русский)

В [малом архиве Hub](https://github.com/Kivian-hub/EDWall-Hub/releases/latest/download/EDWall-Hub-Portable.zip) вместо приложений открываются страницы с примерами. Для [сервера](https://github.com/Kivian-hub/EDWall-Hub/releases/latest/download/EDWall-Hub-Server.zip) нужны Python 3.11 или новее и SQLite. Инструкция находится в `START-HERE.txt`. Перед обновлением сделайте резервную копию базы.

[Стартовый экран](docs/images/hub-ru.png) · [Настройка сервера](docs/SERVER.md#раздельные-получатели-на-одном-компьютере) · [Контрольные суммы](https://github.com/Kivian-hub/EDWall-Hub/releases/latest/download/SHA256SUMS.txt) · [Помощь](SUPPORT.md)
