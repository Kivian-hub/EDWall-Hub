// Only localized labels, validated numbers and timestamps may appear in a support file.
const supportLabels = {
  en: {
    recent:"Latest activity reference",
    title:"My activity and support", close:"Close", back:"Back to activity", save:"Save support note",
    preview:"Support note preview", loading:"Checking access…", search:"Find a reference or operation",
    empty:"No matching entries.", error:"Activity unavailable. Refresh the catalog and check your access.",
    hint:"Up to 200 recent entries for this account and role. Select an entry to review it.",
    local:"Only the text below will be saved on this device. Nothing is sent automatically.",
    reference:"Reference", operation:"Operation", time:"Time", action:"Action", result:"Result",
    actions:{
      registry:"Change training catalog", send:"Send package", retry:"Retry sending",
      activation:"Check application of package", decisions:"Check customer responses",
      receipts:"Read receipts", deliveries:"Read handover sets", load:"Read task preferences",
      preferences:"Save task preferences", transfers:"Read transfers", transfer:"Update transfer",
      refresh:"Refresh project versions", catalog:"Read project versions", search:"Search records",
      source:"Open source", review:"Check active revision", intake:"Register publication",
      stage:"Prepare training transfer", preview:"Preview training transfer", activate:"Apply training revision",
      cancel:"Cancel training transfer", assemble:"Assemble baseline", inventory:"Read publications",
      reviews:"Read revision receipts", history:"Read exchange history"
    },
    reasons:{
      saved:"The change was saved.", staged:"Package received. Application still needs confirmation.",
      prepared:"The training transfer was prepared.", applied:"The revision was applied.",
      cancelled:"The transfer was cancelled.", registered:"The publication was registered.",
      assembled:"The baseline was assembled.", verified:"The receipt matches the active revision.",
      repeat:"The previous receipt was returned. The operation was not applied again.",
      access:"Your role does not allow this action. Check access with the coordinator.",
      receiver:"The recipient denied access. Check permissions with the recipient.",
      conflict:"The records disagree. Check the original and its history before continuing.",
      changed:"The revision has changed. Refresh the catalog before trying again.",
      unavailable:"A response is missing. Check the latest receipts before retrying.",
      missing:"The requested entry is unavailable. Check the selected version.",
      invalid:"The request could not be processed. Check the selected data."
    }
  },
  ru: {
    recent:"Номер последней записи в журнале",
    title:"Мои действия и поддержка", close:"Закрыть", back:"К журналу", save:"Сохранить обращение",
    preview:"Предпросмотр обращения", loading:"Проверяем доступ…", search:"Найти по номеру обращения или операции",
    empty:"Подходящих записей нет.", error:"Журнал недоступен. Обновите каталог и проверьте права.",
    hint:"До 200 последних записей для вашей учётной записи и роли. Выберите запись для просмотра.",
    local:"На устройстве сохранится только текст ниже. Автоматической отправки нет.",
    reference:"Номер обращения", operation:"Номер операции", time:"Время", action:"Действие", result:"Результат",
    actions:{
      registry:"Изменение учебного каталога", send:"Отправка пакета", retry:"Повторная отправка",
      activation:"Проверка применения пакета", decisions:"Проверка ответов заказчика",
      receipts:"Чтение квитанций", deliveries:"Чтение выдач", load:"Чтение настроек списка действий",
      preferences:"Сохранение настроек списка действий", transfers:"Чтение передач", transfer:"Изменение передачи",
      refresh:"Обновление версий проекта", catalog:"Чтение версий проекта", search:"Поиск записей",
      source:"Открытие источника", review:"Проверка действующей редакции", intake:"Регистрация публикации",
      stage:"Подготовка учебной передачи", preview:"Предпросмотр учебной передачи", activate:"Применение учебной редакции",
      cancel:"Отмена учебной передачи", assemble:"Сборка среза", inventory:"Чтение публикаций",
      reviews:"Чтение квитанций о редакциях", history:"Чтение истории обмена"
    },
    reasons:{
      saved:"Изменение сохранено.", staged:"Пакет получен. Применение нужно подтвердить отдельно.",
      prepared:"Учебная передача подготовлена.", applied:"Редакция применена.",
      cancelled:"Передача отменена.", registered:"Публикация зарегистрирована.",
      assembled:"Срез собран.", verified:"Квитанция соответствует действующей редакции.",
      repeat:"Возвращена прежняя квитанция. Повторного применения нет.",
      access:"Для этого действия недостаточно прав. Обратитесь к координатору.",
      receiver:"Получатель отказал в доступе. Уточните права у получателя.",
      conflict:"Записи расходятся. Сверьте оригинал и историю изменений.",
      changed:"Редакция изменилась. Обновите каталог перед повтором.",
      unavailable:"Получены не все ответы. Перед повтором сверьте последние квитанции.",
      missing:"Запись недоступна. Проверьте выбранную версию.",
      invalid:"Не удалось обработать запрос. Проверьте выбранные данные."
    }
  }
};
const supportLabel = key => supportLabels[language][key];
const supportDialog = element("dialog");
supportDialog.id = "support-history";
supportDialog.setAttribute("aria-labelledby","support-heading");
document.body.append(supportDialog);
let supportGeneration = 0;

function closeSupport() {
  supportGeneration++;
  supportDialog.close();
  supportDialog.replaceChildren();
}
supportDialog.addEventListener("cancel", closeSupport);
window.addEventListener("pagehide", closeSupport);
document.addEventListener("visibilitychange", () => { if (document.hidden) closeSupport(); });

function supportTime(row) {
  return new Date(row.at).toLocaleString(language === "ru" ? "ru-RU" : "en-GB",{timeZone:"UTC"}) + " UTC";
}

function supportNote(row) {
  const validNumber = value => typeof value === "string" && /^[0-9]{16}$/.test(value);
  if (!validNumber(row.reference) || !validNumber(row.operation) ||
      !/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+00:00$/.test(row.at) ||
      !Object.hasOwn(supportLabel("actions"),row.action) || !Object.hasOwn(supportLabel("reasons"),row.reason))
    throw Error("Invalid activity");
  const fields = [["reference",row.reference]];
  // A role check can reject a request before the operation is read.
  if (row.operation !== row.reference) fields.push(["operation",row.operation]);
  fields.push(["time",supportTime(row)],["action",supportLabel("actions")[row.action]],
    ["result",supportLabel("reasons")[row.reason]]);
  return ["EDWall Hub 0.3.5", ...fields.map(([key,value]) => supportLabel(key) + " · " + value)].join("\n");
}

async function supportRequest(reference, callback) {
  const generation = ++supportGeneration;
  const content = byId("support-content");
  const state = element("p",supportLabel("loading"));
  state.setAttribute("role","status");
  content.replaceChildren(state);
  try {
    const response = await fetch("/api/support" + (reference ? "?reference=" + reference : ""), {
      cache:"no-store", headers:accountHeaders()
    });
    if (generation !== supportGeneration) return;
    if (response.status === 401) { closeSupport(); location.reload(); return; }
    if (response.status === 403) {
      clearAccountViews();
      message = "unavailable";
      renderServerPanel(true);
      return;
    }
    if (!response.ok) throw Error("Activity unavailable");
    const {entries} = await response.json();
    if (generation !== supportGeneration) return;
    if (reference && (entries.length !== 1 || entries[0].reference !== reference)) throw Error("Missing entry");
    for (const entry of entries) supportNote(entry);
    callback(content,entries);
  } catch {
    if (generation === supportGeneration) content.replaceChildren(element("p",supportLabel("error")));
  }
}

function supportPreview(reference, filter, reviewed) {
  supportRequest(reference,(content,[row]) => {
    const text = supportNote(row);
    if (reviewed !== undefined && text !== reviewed) throw Error("Entry changed");
    const back = control(supportLabel("back"),() => supportList(filter,reference));
    const save = control(supportLabel("save"),() => supportPreview(reference,filter,text),"primary");
    const note = element("pre",text);
    content.replaceChildren(element("h3",supportLabel("preview")),element("p",supportLabel("local")),note,back,save);
    if (reviewed === undefined) { back.focus(); return; }
    save.focus();
    const link = element("a");
    link.download = "EDWall-Hub-" + reference + ".txt";
    link.href = URL.createObjectURL(new Blob([text],{type:"text/plain;charset=utf-8"}));
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href),1000);
  });
}

function supportList(filter = "", previous = "") {
  supportRequest("",(content,entries) => {
    const label = element("label",supportLabel("search"));
    const input = element("input");
    input.type = "search";
    input.maxLength = 24;
    input.inputMode = "numeric";
    input.value = filter;
    label.append(input);
    const list = element("ol");
    content.replaceChildren(element("p",supportLabel("hint")),label,list);
    function populate() {
      list.replaceChildren();
      const query = input.value.replace(/\s/g,"");
      for (const row of entries) {
        if (!row.reference.includes(query) && !row.operation.includes(query)) continue;
        const button = control("",() => supportPreview(row.reference,input.value));
        const item = element("li");
        button.append(element("strong",supportLabel("actions")[row.action]), element("span",supportTime(row),"small"),
          element("span",supportLabel("reasons")[row.reason]),
          element("span",supportLabel("reference") + " · " + row.reference,"small"));
        item.append(button);
        list.append(item);
        if (row.reference === previous) button.focus();
      }
      if (!list.childElementCount) list.append(element("li",supportLabel("empty")));
    }
    input.addEventListener("input", populate);
    input.focus();
    populate();
  });
}

function openSupport() {
  const title = element("h2",supportLabel("title"));
  title.id = "support-heading";
  const head = element("div",undefined,"panel-head");
  head.append(title,control(supportLabel("close"),closeSupport));
  const content = element("div");
  content.id = "support-content";
  supportDialog.replaceChildren(head,content);
  supportDialog.showModal();
  supportList();
}
