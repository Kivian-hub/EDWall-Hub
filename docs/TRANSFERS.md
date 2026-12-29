# Transfer a register between applications

[Get the Portable Suite](../README.md)

1. In Standard, choose a published revision and select **EDWall-3D** in Export. Check the inventory and send it. Review the preview in 3D before clicking **Apply**.
2. Import the model and its tagged elements in the receiving 3D tab. Choose **Send register to Audit**. The preview includes permitted model records, even for hidden objects. Documents, their links, and table-only values stay in 3D. Start a document review by opening the original in Audit. To see related documents, import the Audit register in the matching 3D project and choose **Documents from Audit** beside a tag.
3. Check the totals in Audit. Choose **Send to Handover** and compare the row count with the receipt. Keep both tabs open to discuss individual rows. Save the packet and history before leaving.
4. In Handover, choose **Send register to Hub**. Search the new catalog by exact tag. The original Hub tab keeps its own project and search.

The catalog contains identifiers, scope, time and a checksum for the Audit packet. When the source supplies document references, choose **View record and sources**. Check the project, site, position, instance and revision. Open the original in Audit or follow the revision in Standard if available. In a new Hub tab, select the Apps folder again before launching Standard. If the original tab is closed, save the reference and load it in the application with the original project and document. Costs and comments stay in the review. Reloading the receiving tab clears the catalog. Send it again to resume.

**Return to tab** works for tabs opened from Hub. For a tab opened by another application, switch to it in the browser. **Open new tab** starts a new session. If new windows are blocked, use **Save packet** in Audit and **Open Audit packet** in Handover.

## Review a folder of PDF files

1. Open **PDF tag check** in a local project. Load a Standard publication. Use **Choose folder** in Edge or Chrome and grant read access. The first check includes subfolders. You can also select several PDF files.
2. Choose a check interval of 1 to 1440 minutes and **Start schedule**. Keep the project and tab open. A sleeping browser may delay the next check. New files and changed revisions are checked. Old results survive removal of the file. Use **Check now** for an immediate check.
3. Inspect exact and similar spellings separately. **Show in PDF** highlights the match. Pages without text use local OCR. Verify spelling and unsupported class masks manually. In Audit, mark each page as reviewed, save PDF or Excel and mark the document as checked. Use the separate approved register for Handover. After reopening a report, select the matching original PDF if prompted.
4. Save the report for Audit. It includes the source name, text excerpts and review history. Send it only to authorized reviewers. Add reviewed findings to **Document links** or exchange the register as a separate file. The original PDF stays with you. Save the local project journal before closing. In a server tab export the report and register to keep a copy.

OCR reads Cyrillic and Latin together. It outputs Latin tag codes, for example Р-101 becomes P-101. Check the source excerpt and the highlighted area, especially when the designation uses other Cyrillic characters. Selectable PDF text and published Standard rules keep their original spelling.

## Русский

Из 3D в Audit поступают только теги и атрибуты из самой модели с учётом прав доступа. Документы, связи и значения из таблиц остаются в 3D. Для нормоконтроля загрузите оригинал в Audit. Чтобы увидеть связанные документы, откройте в том же проекте 3D **Связи с документами**, загрузите реестр из Audit, раскройте найденные на чертеже теги и нажмите **Документы из Audit** рядом с нужным тегом.

Нажмите **Ctrl+K** или **Command+K** и введите тег. В примере попробуйте `M-102`. Переключитесь со схемы на таблицу, чтобы сравнить ревизии и проверить квитанцию. При передаче реестра из Handover откроется отдельная вкладка Hub. В ней можно искать теги, а суммы и обсуждение останутся в сверке.

Если у позиции есть ссылки, выберите **Показать карточку и источники**. Сверьте проект, площадку, позицию, экземпляр и редакцию. Перейдите в Audit или к указанной редакции Standard. В новой вкладке Hub перед запуском Standard снова выберите папку Apps. Если прежняя вкладка закрыта, сохраните ссылку и загрузите её в приложении с исходным проектом и документом.

### Как проверить папку с PDF

1. Откройте **Теги в PDF** в локальном проекте и загрузите публикацию Standard. В Edge или Chrome нажмите **Выбрать папку** и разрешите чтение. Первая проверка включает вложенные папки. Можно выбрать и несколько отдельных PDF.
2. Укажите интервал от 1 до 1440 минут и нажмите **Включить расписание**. Оставьте проект и вкладку открытыми. Если браузер приостановит вкладку, проверка может задержаться. Программа проверяет новые и изменённые файлы. При удалении файла прежние результаты сохраняются. Для внеочередной проверки нажмите **Проверить сейчас**.
3. Просмотрите точные и похожие написания. Нажмите **Показать в PDF**, чтобы увидеть подсветку. На страницах без текста работает локальное распознавание. Сверьте подсветку и проверьте неподдерживаемые маски вручную. В Audit отметьте просмотренные страницы, скачайте PDF или Excel и нажмите «Проверен». Для Handover используйте отдельный реестр подтверждённых связей. После повторного открытия отчёта выберите исходный PDF, если приложение его запросит.
4. Сохраните отчёт для Audit. В нём есть имя файла, выдержки из документа и история замечаний. Передавайте его только участникам проверки с правом доступа. Добавьте результаты в **Связи с документами** или передайте реестр отдельным файлом. Сам PDF останется у вас. Перед закрытием локального проекта сохраните журнал. В серверной вкладке сохраните копии отчёта и реестра через выгрузку.

OCR читает кириллицу и латиницу вместе и выводит теги латиницей. Например, в обозначении «Р-101» кириллическая «Р» становится латинской «P». Сверяйте результат с исходным фрагментом и подсветкой, особенно если в обозначении есть другие кириллические буквы. Написание в текстовом слое PDF и правила Standard сохраняются.
