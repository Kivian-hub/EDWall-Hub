# Hub · Локальные проекты Windows / Windows local projects

## Администратору учебного проекта

Работайте в отдельной распакованной копии на локальном диске NTFS с правом записи. Для знакомства без подготовки проекта откройте Start.cmd в корне EDWall-Hub. Мастер рассчитан на учебные комплекты с описью. Он работает на этом ПК. Для сетевой работы с коллегами обратитесь к администратору своей организации.

1. Проверьте контрольную сумму описи по данным отправителя.
2. Откройте **New Supply.cmd** для реестра поставок или **New Exchange.cmd** для журнала обменов EPC.
3. Выберите исходную опись SHA256SUMS.txt в папке проекта.
4. В окне запуска выделите одноразовый код под английской подсказкой.
5. Скопируйте код.
6. Вставьте его в поле **Код установки** в открывшемся браузере. Для журнала обменов также введите проверенную сумму описи.
7. Сверьте название проекта и назначение окна.
8. Отметьте создание нового проекта.
9. Нажмите **Подготовить заявки**.
10. Передайте каждому участнику только его учётные данные по защищённому каналу.
11. Закройте страницу с паролями. Сервер откроет страницу входа в отдельной вкладке.

Менеджер по управлению данными проверяет и открывает проект. Утверждённые заявки применяет назначенный системный администратор. Не подтверждайте свою заявку. На одном ПК выделите каждому участнику отдельный профиль браузера. Передайте адрес из окна запуска. У каждого своя учётная запись.

**New Analytics.cmd** используйте только с полным комплектом проверенных результатов. После выбора исходной описи укажите index.json из папки проверок того же проекта. Для этой операции сверяется сумма index.json. Без результатов проверки начать аналитику по этому комплекту нельзя.

Для остановки нажмите Ctrl+C в окне запуска. После остановки сохраните резервную копию папки app/.local/Projects. Для продолжения откройте **Open Project.cmd** и выберите файл своего проекта в этой папке. При совпадении имён новый проект не создаётся. Для независимого повтора распакуйте комплект в другую папку. При ошибке проверьте имя проекта, опись, комплектность файлов и право записи.

## For the training project administrator

Extract the complete ZIP into a separate writable folder on a local NTFS disk. For a quick tour open Start.cmd in the EDWall-Hub folder. The project tools expect a training kit with an inventory. The server is local to this PC. Contact your organization’s administrator for network use.

1. Verify the inventory checksum with the sender.
2. Open **New Supply.cmd** for deliveries or **New Exchange.cmd** for the EPC exchange journal.
3. Choose SHA256SUMS.txt in the project folder.
4. Select the one-time code below the instructions in the launch window.
5. Copy the code.
6. Paste it into **Setup code** in the browser. For the exchange journal also enter the verified inventory checksum.
7. Check the project and purpose.
8. Confirm the new project.
9. Select **Prepare requests**.
10. Deliver each participant’s own credentials privately.
11. Close the password page. The server opens the login page in a separate tab.

The information manager checks and opens the project. The assigned system administrator applies approved requests. Never approve your own request. Give each participant a separate browser profile and the local address from the launch window. Each person signs in to their own account.

Use **New Analytics.cmd** only after receiving a complete reviewed package. After choosing the source inventory select index.json from the review folder for that same project. Verify the checksum of index.json for this operation. Analysis requires the review results.

To stop the server press Ctrl+C in the launch window. Back up app/.local/Projects after shutdown. To resume open **Open Project.cmd** and select the project file there. An existing project cannot be overwritten by setup. Extract a separate copy for a fresh run. If preparation fails, check the project name, inventory, missing files and folder permissions.
