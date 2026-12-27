# EDWall Hub

**Alpha build for testing.** This repository contains the source code and development releases. This version is not intended for production use. Use only approved synthetic data.

[Test distributions for workstations](https://github.com/Kivian-hub/EDWall-Hub-Test/releases/latest) · [IT review](SECURITY.md)

[Download the Portable Suite](https://github.com/Kivian-hub/EDWall-Hub/releases/download/v0.3.5/EDWall-Hub-0.3.5-Portable-Suite.zip) · [All files for 0.3.5](https://github.com/Kivian-hub/EDWall-Hub/releases/latest) · [Русский](#русский)

Hub shows which revision each application sent, where it went and whether the recipient acknowledged it. Open a project to see pending operations under its name. Switch from the diagram to the register to see the same transfer in a list.

Back up your database before upgrading the server.

## Quickstart

Extract the whole Suite ZIP to a new folder. Keep `Apps` beside `EDWall.html`. Open `EDWall.html` in Edge or Chrome. If browser policy blocks a new tab, use the file handoff. The smaller Portable ZIP contains sample pages for the other applications.

![Project and transfers in Hub](docs/images/hub-light.png)

To find an operation, press **Ctrl+K** or **Command+K** and enter an equipment tag. In the sample project try `M-102`. Check the record revision as well as the project revision. They can differ.

## Follow a register through the Suite

1. In Standard, choose a published revision and select **EDWall-3D** in Export. Check the inventory and send it. Review the preview in 3D before clicking **Apply**.
2. Import the model and its tagged elements in the receiving 3D tab. Choose **Send register to Audit**. Every tag goes through, including rows hidden by a filter.
3. Check the totals in Audit. Choose **Send to Handover** and compare the row count with the receipt. Keep both tabs open to discuss individual rows. Save the packet and history before leaving.
4. In Handover, choose **Send register to Hub**. Search the new catalog by exact tag. The original Hub tab keeps its own project and search.

The catalog contains identifiers, scope, time and a checksum for the Audit packet. Costs and comments stay in the review. Reloading the receiving tab clears the catalog. Send it again to resume.

**Return to tab** works for tabs opened from Hub. For a tab opened by another application, switch to it in the browser. **Open new tab** starts a new session. If new windows are blocked, use **Save packet** in Audit and **Open Audit packet** in Handover.

[Transfer guide](docs/PORTABLE-SUITE.txt) · [Search](docs/images/hub-search.png) · [Compact layout](docs/images/hub-dark.png) · [Walkthrough](docs/images/demo-walkthrough.gif)

## Русский

**Альфа-версия для тестирования.** Здесь опубликованы исходный код и сборки для разработчиков. Эта версия не предназначена для промышленной эксплуатации. Используйте только согласованные учебные данные.

[Дистрибутивы Test для рабочего места](https://github.com/Kivian-hub/EDWall-Hub-Test/releases/latest) · [Проверка ИТ](SECURITY.md)

[Комплект с четырьмя приложениями](https://github.com/Kivian-hub/EDWall-Hub/releases/download/v0.3.5/EDWall-Hub-0.3.5-Portable-Suite.zip) открывается без установки. Распакуйте архив целиком, оставьте папку `Apps` рядом с `EDWall.html` и откройте этот файл в Edge или Chrome. В малом архиве вместо приложений открываются учебные страницы.

Нажмите **Ctrl+K** или **Command+K** и введите тег. В примере попробуйте `M-102`. Переключитесь со схемы на таблицу, чтобы сравнить ревизии и проверить квитанцию. При передаче реестра из Handover откроется отдельная вкладка Hub. В ней можно искать теги, а суммы и обсуждение останутся в сверке.

Перед обновлением сервера сделайте резервную копию базы данных.
