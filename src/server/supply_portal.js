"use strict";
const $ = id => document.getElementById(id);
const site = document.body.dataset.site;
const params = new URLSearchParams(location.search);
const language = $("language");
let stored;
try { stored = localStorage.getItem("edwall.supply.language"); } catch {}
language.value = (params.get("lang") || stored) === "en" ? "en" : "ru";
document.documentElement.lang = language.value;
const tr = (en,ru) => language.value === "en" ? en : ru;
const preferences = workspaceAppearance(params,()=>{});
$("leave").textContent = tr("Sign out","Выйти");
$("heading").textContent = "EDWall Hub · " + tr("Supply","Поставки") + " · " + site;
document.title = $("heading").textContent;
$("disclaimer").textContent = tr("Training project. A separate approval is required for release.",
  "Учебный проект. Для выпуска требуется отдельное разрешение.");
language.onchange = () => {
  try { localStorage.setItem("edwall.supply.language",language.value); } catch {}
  params.set("lang",language.value);
  params.set("ui",$("interface").value);
  params.set("theme",preferences.mode);
  location.replace(location.pathname+"?"+params);
};
let me, busy = false, sequence = 0, snapshot;
const names = {
  sourceSha256:tr("Source checksum","Контрольная сумма источника"),
  originalSha256:tr("Original checksum","Контрольная сумма оригинала"),
  scopeSha256:tr("Scope checksum","Контрольная сумма области проверки"),
  manifestSha256:tr("Manifest checksum","Контрольная сумма описи"),
  reference:tr("Source reference","Ссылка на источник"),leaf:tr("Source page","Страница источника"),
  r13:tr("Handover coordinator’s submission","Передача координатора"),
  inspectKey:tr("Check identifier","Проверка идентификатора"),
  transmitCases:tr("Submit findings","Передача замечаний"),
  "CT01-02":tr("Terms and obligations","Условия и обязательства"),
  projectId:tr("Project ID","Номер проекта"), hubRequired:tr("Hub required","Требуется Hub"),
  packageId:tr("Package ID","Номер пакета"), recipientId:tr("Recipient account","Учётная запись получателя"),
  customerRelease:tr("Released to customer","Передано заказчику"), slot:tr("Delivery reference","Номер передачи"),
  vendorHistory:tr("Passport history","История паспорта"), fromEvent:tr("Previous event","Предыдущее событие"),
  hub:"Hub", openApproval:tr("Awaiting approval","Ожидает согласования"),
  dsIssued:tr("Data sheet issued","Опросный лист выдан"), dsHistory:tr("Data sheet history","История опросного листа"),
  officialDSApproval:tr("Data sheet approved","Опросный лист утверждён"),
  line:tr("Line number","Номер строки"), manifest:tr("Manifest checksum","Контрольная сумма описи"),
  "receive-owner-review":tr("Receive owner decisions","Получить решения владельца"),
  "supply-result":tr("Delivery review result","Результат проверки поставки"),
  "for-audit":tr("Ready for standards review","Для нормоконтроля"),
  review:tr("Review","Проверка"), correct:tr("Correct","Исправить"),
  "purchasing": tr("Procurement","Закупки"),
  "inbox": tr("Inbox","Входящие"),
  "installation-unconfirmed": tr("Installation not confirmed","Монтаж не подтверждён"),
  "missing-row": tr("Missing record","Нет записи"),
  "unknown-field": tr("Unrecognized field","Неизвестное поле"),
  "supply-case": tr("Delivery review","Проверка поставки"),
  "issued": tr("Issued","Выдано"),
  "applied": tr("Applied","Применено"),
  "refer": tr("Return for correction","Вернуть на исправление"),
  "recheck": tr("Repeat review","Повторная проверка"),
  "engineering": tr("Engineering review","Инженерная проверка"),
  "reviewed-for-audit": tr("Ready for standards review","Проверено для нормоконтроля"),
  "asset": tr("Asset","Актив"),
  "vendor": tr("Supplier","Поставщик"),
  "site": tr("Site","Площадка"),
  "ready-for-contract-review": tr("Ready for contract review","Готово к проверке обязательств"),
  "grant": tr("Grant access","Предоставить доступ"),
  "revoke": tr("Revoke access","Отозвать доступ"),
  "issue": tr("Issue","Выдача"),
  "return": tr("Return","Возврат"),
  "confirmed-training": tr("Confirmed in training project","Подтверждено в учебном проекте"),
  "submit": tr("Submit","Передать на проверку"),
  "authorize-grant": tr("Approve access","Согласовать доступ"),
  "authorize-revoke": tr("Approve revocation","Согласовать отзыв"),
  "new": tr("New","Новая запись"),
  "panel": tr("Scope","Область"),
  "report": tr("Report","Отчёт"),
  "key": tr("Identifier","Идентификатор"),
  "recipient": tr("Recipient","Получатель"),
  "record": tr("Record","Запись"),
  "id": tr("Number","Номер"),
  "objectId": tr("Object number","Номер объекта"),
  "package": tr("Package","Комплект"),
  "module": tr("Module","Модуль"),
  "kind": tr("Type","Вид"),
  "detectedBy": tr("Identified by","Выявил"),
  "assignedTo": tr("Assigned to","Исполнитель"),
  "reviewer": tr("Reviewer","Проверяющий"),
  "observed": tr("Observed","Фактическое значение"),
  "changes": tr("Changes","Изменения"),
  "active": tr("Active","Действует"),
  "seen": tr("Read","Прочитано"),
  "baseline": tr("Baseline","Исходные данные"),
  "expected": tr("Expected","Ожидаемое значение"),
  "before": tr("Before","До изменения"),
  "path": tr("Path","Путь"),
  "originalIssue": tr("Original finding","Исходное замечание"),
  "phase": tr("Phase","Этап"),
  "acceptance": tr("Acceptance","Приёмка"),
  "event": tr("Event","Событие"),
  "revision": tr("Revision","Редакция"),
  "status": tr("Status","Статус"),
  "generation": tr("Version","Версия"),
  "previous": tr("Previous","Предыдущее значение"),
  "current": tr("Current","Текущее значение"),
  "actorId": tr("Employee","Сотрудник"),
  "recordedAt": tr("Recorded at","Дата записи"),
  "read": tr("Read","Прочитано"),
  "globalId": tr("Model identifier","Идентификатор в модели"),
  "projectXYZ": tr("Design coordinates","Проектные координаты"),
  "measured": tr("Measured","Замер"),
  "inspection": tr("Inspection","Проверка"),
  "remedied": tr("Corrected","Исправлено"),
  "sheet": tr("Sheet","Лист"),
  "source": tr("Source","Источник"),
  "file": tr("File","Файл"),
  "page": tr("Page","Страница"),
  "tagLiteral": tr("Tag as recorded","Тег в источнике"),
  "eqLiteral": tr("Equipment as recorded","Изделие в источнике"),
  "serialLiteral": tr("Serial number as recorded","Заводской номер в источнике"),
  "modelLiteral": tr("Model as recorded","Модель в источнике"),
  "unexpected": tr("Unexpected","Непредвиденное"),
  "returns": tr("Returns","Возвраты"),
  "at": tr("Date and time","Дата и время"),
  "rowId": tr("Row number","Номер строки"),
  "action": tr("Action","Действие"),
  "inspect": tr("Review","Проверка"),
  "missing": tr("Missing","Отсутствует"),
  "period": tr("Period","Период"),
  "criticality": tr("Criticality","Критичность"),
  "digest": tr("Checksum","Контрольная сумма"),
  "actual": tr("Actual","Факт"),
  "wanted": tr("Required","Требуется"),
  "matches": tr("Matches","Совпадения"),
  "order": tr("Order","Заказ"),
  "check": tr("Check","Проверка"),
  "errors": tr("Errors","Ошибки"),
  "available": tr("Available","Доступно"),
  "sender": tr("Sender","Отправитель"),
  "archive": tr("Archive","Архив"),
  "outgoing": tr("Outgoing","Исходящие"),
  "operations": tr("Operations","Эксплуатация"),
  "assembled": tr("Assembled","Собрано"),
  "edition": tr("Edition","Редакция"),
  "input": tr("Source data","Исходные данные"),
  "training": tr("Training project","Учебный проект"),
  "version": tr("Version","Версия"),
  "daysLate": tr("Days overdue","Дней просрочки"),
  "asOf": tr("As of","На дату"),
  "contracts": tr("Contracts","Договоры"),
  "incomplete": tr("Incomplete","Некомплектно"),
  "dueDatesChanged": tr("Due dates changed","Изменены сроки"),
  "decisionRequested": tr("Decision requested","Запрошено решение"),
  "lateReceipt": tr("Late receipt","Задержка получения"),
  "lateCompletion": tr("Late completion","Задержка исполнения"),
  "passports": tr("Equipment passports","Паспорта"),
  "question": tr("Question","Вопрос"),
  "outline": tr("Overview","Сводка"),
  "reason": tr("Reason","Причина"),
  "subject": tr("Subject","Предмет"),
  "rows": tr("Rows","Строки"),
  "criteria": tr("Criteria","Критерии"),
  "eam": tr("Asset management","Управление активами"),
  "system": tr("System","Система"),
  "to": tr("To","Кому"),
  "referKey": tr("Return identifier","Вернуть идентификатор"),
  "reported": tr("Reported","Заявлено"),
  "base": tr("Basis","Основание"),
  "age": tr("Age in days","Дней с открытия"),
  "effective": tr("Effective date","Дата вступления в силу"),
  "format": tr("Format","Формат"),
  "criterion": tr("Criterion","Критерий"),
  "roster": tr("Employees","Сотрудники"),
  "name": tr("Name","Имя"),
  "scope": tr("Scope","Область"),
  "tasks": tr("Assignments","Задания"),
  "epoch": tr("Assignment version","Версия назначения"),
  "pending": tr("Pending","Ожидает"),
  "registration": tr("Registration","Регистрация"),
  "completed": tr("Completed","Выполнено"),
  "lateClosed": tr("Closed late","Закрыто с опозданием"),
  "lateOpen": tr("Open and overdue","Открыто с просрочкой"),
  "share": tr("Share","Доля"),
  "contractExceptions": tr("Contract exceptions","Исключения из договора"),
  "calendar": tr("Calendar","Календарь"),
  "sources": tr("Sources","Источники"),
  "counts": tr("Totals","Итоги"),
  "DocDoc": tr("Document links","Связи документов"),
  "DocTag": tr("Document tags","Теги в документах"),
  "EqProps": tr("Equipment properties","Свойства изделий"),
  "Equipment": tr("Equipment","Изделия"),
  "TagProps": tr("Tag properties","Свойства тегов"),
  "TagTag": tr("Tag links","Связи тегов"),
  "Tags": tr("Tags","Теги"),
  "decisionField": tr("Decision field","Поле решения"),
  "replacements": tr("Replacements","Замены"),
  "decision": tr("Decision","Решение"),
  "documents": tr("Documents","Документы"),
  "submitted": tr("Submitted","Передано"),
  "findings": tr("Findings","Замечания"),
  "details": tr("Details","Подробности"),
  "user": tr("User","Пользователь"),
  "fromUser": tr("From","От кого"),
  "policy": tr("Access policy","Условия доступа"),
  "account": tr("Account","Учётная запись"),
  "objects": tr("Objects","Объекты"),
  "role": tr("Role","Роль"),
  "mode": tr("Mode","Режим"),
  "approver": tr("Approved by","Согласовал"),
  "issuer": tr("Issued by","Выдал"),
  "files": tr("Files","Файлы"),
  "verifiedBy": tr("Verified by","Проверил"),
  "verifiedAt": tr("Verified at","Дата проверки"),
  "purpose": tr("Purpose","Назначение"),
  "steps": tr("Steps","Этапы"),
  "measurements": tr("Measurements","Замеры"),
  "discipline": tr("Discipline","Дисциплина"),
  "replyTo": tr("Reply to","В ответ на"),
  "issues": tr("Findings","Замечания"),
  "after": tr("After","После изменения"),
  "target": tr("Target","Цель"),
  "original": tr("Original","Оригинал"),
  "enabled": tr("Enabled","Включено"),
  "basis": tr("Evidence","Основание"),
  "sourcePages": tr("Source pages","Исходные листы"),
  "originalXYZ": tr("Original coordinates","Исходные координаты"),
  "confirmedXYZ": tr("Confirmed coordinates","Подтверждённые координаты"),
  "checks": tr("Checks","Проверки"),
  "resolution": tr("Resolution","Решение"),
  "caseId": tr("Request number","Номер обращения"),
  "fields": tr("Fields","Поля"),
  "prior": tr("Previous","Предыдущая запись"),
  "rejected": tr("Rejected","Отклонено"),
  "time": tr("Time","Время"),
  "waitingFor": tr("Awaiting","Ожидается"),
  "reviewedBy": tr("Reviewed by","Проверил"),
  "beforeEAM": tr("Before asset review","До проверки активов"),
  "projectChanged": tr("Project changed","Проект изменён"),
  "total": tr("Total","Всего"),
  "corrected": tr("Corrected","Исправлено"),
  "external": tr("External","Внешний"),
  "attachment": tr("Attachment","Вложение"),
  "originalDates": tr("Original dates","Исходные даты"),
  "operator": tr("Operator","Оператор"),
  "releaseAuthorized": tr("Issue authorized","Выпуск разрешён"),
  "supply": tr("Delivery","Поставка"),
  "stage": tr("Stage","Этап"),
  "cases": tr("Requests","Обращения"),
  "held": tr("On hold","Удержано"),
  "maintenance": tr("Maintenance","Обслуживание"),
  "issueAllowed": tr("Issue permitted","Выдача разрешена"),
  "productionApproval": tr("Production approval","Разрешение для рабочего проекта"),
  "sha256": tr("SHA-256","SHA-256"),
  selection:tr("Source records","Исходные записи"), analytics:tr("Analytics","Аналитика"), snapshots:tr("Status on date","Состояние на дату"),
  positions:tr("Positions","Позиции"), questions:tr("Requests","Запросы"), obligations:tr("Obligations","Обязательства"), terms:tr("Terms","Условия"),
  packages:tr("Packages","Пакеты"), submission:tr("Handover","Передача"), incoming:tr("Incoming deliveries","Поступления"), contractor:tr("Contractor","Подрядчик"),
  unverified:tr("Awaiting confirmation","Ожидают подтверждения"), deviations:tr("Deviations","Отклонения"), result:tr("Result","Результат"), actions:tr("Actions","Действия"),
  supplier:tr("Supplier","Поставщик"), equipment:tr("Equipment","Оборудование"), row:tr("Row","Строка"), eq:tr("Equipment","Оборудование"), tag:tr("Tag","Тег"),
  due:tr("Due date","Срок"), serial:tr("Serial number","Серийный номер"), checked:tr("Checked","Проверено"), received:tr("Received","Получено"), accepted:tr("Accepted","Принято"),
  date:tr("Date","Дата"), model:tr("Model","Модель"), owner:tr("Owner","Ответственный"), events:tr("Records","Записи"), open:tr("Open","Открыто"), late:tr("Overdue","Просрочено"),
  returnHistory:tr("Return history","История возвратов"), contract:tr("Contract","Договор"), code:tr("Code","Код"), items:tr("Rows","Строки"), actor:tr("Employee","Сотрудник"),
  project:tr("Project","Проект"), monthly:tr("By month","По месяцам"), releases:tr("Revisions","Редакции"), comments:tr("Findings","Замечания"),
  responses:tr("Responses","Ответы"), fulfilled:tr("Completed","Исполнено"), confirmed:tr("Confirmed","Подтверждено"), request:tr("Request","Запрос"), evidence:tr("Evidence","Основание")};
const errors = {ACCESS_DENIED:tr("You do not have access to this action","Нет доступа к этому действию"), MODULE_DISABLED:tr("Supply management is disabled","Работа с поставками отключена"),
  PROJECT_MISMATCH:tr("The project or source does not match","Другой проект или источник"), DIGEST_MISMATCH:tr("The file contents or selection changed","Изменился состав или содержимое файлов"),
  INVALID_REQUEST:tr("Check your input","Проверьте введённые данные"), SCOPE_MISMATCH:tr("The identifier does not match","Идентификатор не совпадает"),
  STATE_CONFLICT:tr("The status changed. Refresh your assignments","Состояние изменилось. Обновите задания"), FILE_UNAVAILABLE:tr("Check that the file is available","Проверьте доступность файла")};
const term = key => Object.hasOwn(names,key) ? names[key] : key;
// Localize only controlled vocabulary. A tag, account or password may equal a status code.
const codedFields = new Set(["action","status","kind","purpose","stage","phase","panel","scope","state","step","decision","mode","operation","type"]);
// These columns come from the delivery workbook, using the 1900 date system.
// Keep raw values in the exchange and in every export.
const workbookDates = new Set(["Выдана","План передачи","Открыт","Срок ответа","Ответ","Закрыт"]);
function displayCell(field,value,record) {
  if (record && (Object.hasOwn(record,"План передачи") || Object.hasOwn(record,"Срок ответа")) &&
      workbookDates.has(field) && /^[1-9][0-9]{4}$/.test(String(value))) {
    const day = new Date(Date.UTC(1899,11,30) + Number(value)*86400000).toISOString().slice(0,10);
    return tr(day,day.split("-").reverse().join("."));
  }
  if (typeof value!=="string") return value;
  if (field==="row" && ["vendorHistory","contractor"].includes(value)) return term(value);
  if (field==="id" || field==="r13") {
    const receipt=/^(.+)-HO-(inspect|refer|inspectKey|referKey|transmitCases)-([a-f0-9]{12,14})(-v2)?$/.exec(value);
    if (receipt) return [receipt[1],term(receipt[2]),receipt[3]+(receipt[4]||"")].join(" · ");
  }
  if (["to","role","recipient","sender","actor"].includes(field) && /^R[0-9]{2}$/.test(value))return employeeTitle(value);
  return codedFields.has(field) ? term(value) : value;
}
const scopeName = key => key === "purchasing" || key === "inbox" || key === "CT01-02" ? term(key) : key;
const metadata = new Set(["protocolVersion","requestId","operationId","transferId","credential","trainingReplay"]);
function employeeTitle(code) {
    const titles = [
        ["Designer","Проектировщик"],
        ["Standards reviewer","Нормоконтролёр"],
        ["Information management specialist","Эксперт по управлению данными"],
        ["3D specialist","Эксперт по 3D"],
        ["Information manager","Менеджер по управлению данными"],
        ["Lead engineer","Ведущий инженер"],
        ["Reference data administrator","Администратор справочников"],
        ["Project manager","Руководитель проекта"],
        ["Procurement specialist","Специалист по закупкам"],
        ["Equipment supplier","Поставщик оборудования"],
        ["Design contractor","Проектный подрядчик"],
        ["Construction specialist","Специалист строительства"],
        ["Handover coordinator","Координатор передачи"],
        ["Customer representative","Представитель заказчика"],
        ["Asset owner","Владелец активов"],
        ["Contract manager","Менеджер договоров"],
        ["System administrator","Системный администратор"],
        ["Warehouse and logistics","Склад и логистика"],
        ["Construction contractor","Подрядчик по строительно-монтажным работам"],
        ["Construction inspector","Строительный контроль"],
        ["Design supervisor","Авторский надзор"],
        ["Commissioning lead","Руководитель пусконаладочных работ"],
        ["Document controller","Специалист по документообороту"],
        ["Technical client","Технический заказчик"]
    ];
    const title = /^R\d{2}$/.test(code) && titles[Number(code.slice(1))-1];
    return title ? title[Number(document.documentElement.lang==="ru")] : code;
}
function participant(account) {
  const match = /^(?:[A-Z]+-)?(R[0-9]{2})(?:-(.+))?$/.exec(account);
  if (!match) return account;
  return [employeeTitle(match[1]),match[2]].filter(Boolean).join(" · ");
}
function el(tag, value, props = {}) {
  const n = document.createElement(tag);
  if (value != null) n.textContent = value;
  return Object.assign(n,props);
}
function state(msg, code = "") {
  $("status").className = code ? "error" : "";
  $("status").dataset.code = code;
  $("status").textContent = msg;
}
function input(id, value = "", type = "text") {
  return el("input", null, {id,type,value,autocomplete:"off"});
}
function field(title, element) {
  const label = el("label", title);
  label.append(element);
  return label;
}
function block(root, title) {
  const area = el("section");
  area.append(el("h2", title));
  root.append(area);
  return area;
}
function table(headings, records) {
  const wrapper = el("div",null,{className:"scroll",tabIndex:0});
  const t = el("table"), header = t.createTHead().insertRow();
  for (const h of headings) header.append(el("th",term(h),{scope:"col"}));
  const body = t.createTBody();
  for (const values of records) {
    const row = body.insertRow();
    for (const value of values) {
      const cell = row.insertCell();
      if (value instanceof Node) cell.append(value);
      else if (value && typeof value === "object") {
        const more = el("details");
        more.append(el("summary", tr("Open","Открыть")));
        more.ontoggle = () => {
          if (more.open && more.children.length === 1) describe(more,value);
        };
        cell.append(more);
      } else cell.textContent = typeof value === "boolean" ? (value ? tr("Yes","Да") : tr("No","Нет")) : value ?? "—";
    }
  }
  wrapper.append(t);
  return wrapper;
}
function describe(root, object) {
  const general = [], children = [];
  for (const [key, value] of Object.entries(object || {})) {
    if (value && typeof value === "object") children.push([key,value]);
    else if (!metadata.has(key)) general.push([term(key),displayCell(key,value,object)]);
  }
  if (general.length) root.append(table([tr("Field","Поле"),tr("Value","Значение")],general));
  for (const [key,values] of children) {
    const title = term(key);
    if (!Array.isArray(values)) {
      if (Object.keys(values).length) {
        root.append(el("h3",title));
        describe(root,values);
      }
    } else {
      root.append(el("h3",title+" · "+values.length));
      if (!values.length) continue;
      if (values.every(x=>x && typeof x==="object" && !Array.isArray(x))) {
        const cols = [...new Set(values.flatMap(x=>Object.keys(x)))].filter(key=>!metadata.has(key));
        root.append(table(cols,values.map(x=>cols.map(c=>displayCell(c,x[c],x)))));
      } else root.append(table([title],values.map(v=>[displayCell(key,v)])));
    }
  }
}
function save(file,data) {
  const url = URL.createObjectURL(data instanceof Blob ? data :
    new Blob([JSON.stringify(data,null,2)],{type:"application/json"}));
  const a = el("a",null,{download:file,href:url});
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(()=>URL.revokeObjectURL(url),30000);
}
async function readFile(id) {
  const f = $(id).files[0];
  if (!f || f.size > 16*1024*1024) throw Error("INVALID_REQUEST");
  return new Promise((resolve,reject)=>{
    const r = new FileReader();
    r.onload = ()=>resolve(r.result.split(",")[1]);
    r.onerror = ()=>reject(Error("FILE_UNAVAILABLE"));
    r.readAsDataURL(f);
  });
}
async function call(action,fields = {}) {
  const response = await fetch("/supply-office",{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({project:site,action,...fields})});
  const value = await response.json();
  if (!response.ok) throw Error(value.error);
  return value;
}
function button(id, title, run, primary = false) {
  return el("button",title,{id,className:primary ? "primary" : "", onclick:()=>perform(id,title,run)});
}
async function perform(id,title,run) {
  if (busy) return;
  busy = true;
  state(tr("Working\u2026","Выполняется действие…"));
  $("status").dataset.action = "";
  try {
    await run();
    state(title+tr(" \u00b7 Done"," · Готово"));
  } catch (error) {
    if (me) await verify();
    state(errors[error.message] || tr("Unable to complete the action","Не удалось выполнить действие"),error.message);
  } finally {
    busy = false;
    $("status").dataset.action = id;
    $("status").dataset.seq = String(++sequence);
  }
}
function keys(accounts) {
  const box = $("keys");
  if (!accounts || !Object.keys(accounts).length) return;
  language.disabled=true;
  box.hidden = false;
  box.replaceChildren(el("h2",tr("Give each employee their own details. You cannot reopen these after closing this panel.","Передайте данные каждому сотруднику отдельно. После закрытия их нельзя открыть повторно.")),
    table([tr("Employee","Сотрудник"),tr("One-time password delivery","Одноразовая выдача пароля")],Object.entries(accounts)),button("forget",tr("Close","Закрыть"),()=>{
      box.hidden=true; box.replaceChildren(); language.disabled=!!me;
    }));
}
function signIn() {
  me=null;
  language.disabled=false;
  snapshot=null;
  for (const id of ["who","keys","desk","gate","results"]) $(id).replaceChildren();
  $("leave").hidden=$("keys").hidden=true;
  if (document.body.dataset.enroll==="yes") {
    const a=block($("gate"),tr("Project registration \u00b7 Approved Handover requests","Регистрация проекта · Согласованные запросы Handover"));
    a.append(field(tr("Registration code","Код регистрации"),input("code","","password")),field(tr("Request archive","Архив запросов"),input("requests","","file")),
      button("enroll",tr("Register","Зарегистрировать"),async()=>{
        const result=await call("enroll",{code:$("code").value,file:await readFile("requests")});
        document.body.dataset.enroll="no";
        signIn();
        keys(result.accounts);
      },true));
    return;
  }
  const a=block($("gate"),tr("Sign in to supply management","Вход в работу с поставками"));
  a.append(field(tr("Employee","Сотрудник"),input("name")),field(tr("Password","Пароль"),input("password","","password")),
    button("login",tr("Sign in","Войти"),async()=>{
      const password=$("password").value;
      $("password").value="";
      me=await call("login",{name:$("name").value,password});
      language.disabled=true;
      $("gate").replaceChildren();
      $("leave").hidden=false;
      $("who").textContent=me.actor;
      await refresh();
    },true));
}
async function verify() {
  const current=me;
  if (!current) return;
  try {
    const next=await call("identity");
    if (me!==current) return;
    if (next.actor!==current.actor) throw Error("ACCESS_DENIED");
    if (next.enabled!==current.enabled) {
      me=next;
      $("results").replaceChildren();
      await refresh();
    }
  } catch {
    if (current===me) {
      signIn();
      state(tr("Session ended. Sign in again","Сеанс завершён. Войдите снова"),"ACCESS_DENIED");
    }
  }
}
function group(area,kind,items) {
  const boxes=items.map((item,i)=>{
    const box=input(kind+i,"","checkbox");
    box.setAttribute("aria-label",item);
    return box;
  });
  const all=input("all-"+kind,"","checkbox");
  all.onchange=()=>boxes.forEach(b=>{ b.checked=all.checked; });
  boxes.forEach(b=>b.onchange=()=>{all.checked=boxes.every(x=>x.checked);});
  area.append(field(tr("Select all","Выбрать все"),all));
  function selectOnly(item) {
    boxes.forEach((box,i)=>{box.checked=items[i]===item;});
    all.checked=boxes.every(box=>box.checked);
  }
  return {boxes,selectOnly,selected:()=>items.filter((_,i)=>boxes[i].checked)};
}
function show(title,data) {
  $("results").replaceChildren();
  const view=block($("results"),title);
  view.id="view";
  view.append(button("saveResult",tr("Save result","Сохранить результат"),()=>save(me.actor+"-result.json",data)));
  describe(view,data);
  view.scrollIntoView({block:"start"});
}
async function execute(title,action,fields={},reload=true) {
  const data=await call(action,fields);
  if (reload) await refresh();
  if (data.content && data.file) {
    save(data.file,new Blob([Uint8Array.from(atob(data.content),c=>c.charCodeAt(0))]));
    show(title,{file:data.file,sha256:data.sha256});
  } else {
    const {accounts,...rest}=data;
    show(title,rest);
    keys(accounts);
    if (accounts && Object.keys(accounts).length) $("keys").scrollIntoView();
  }
}
function management(root,s) {
  const area = block(root,me.manager ? tr("Employee permissions","Полномочия сотрудников") : tr("Approved assignments","Согласованные назначения"));
  const g=group(area,"staff",s.roster.map(x=>x.name));
  const cmd=(action,title)=>button(action,title,()=>execute(title,action,{people:g.selected(),
    epochs:Object.fromEntries(s.roster.map(x=>[x.name,x.epoch]))}));
  if (me.manager) area.append(cmd("grant",tr("Approve access","Согласовать доступ")),cmd("revoke",tr("Approve revocation","Согласовать отзыв")));
  else {
    area.append(cmd("apply",tr("Apply assignments","Применить назначения")));
    if (s.pending) area.append(button("applyAvailability",s.pending.enabled ? tr("Enable module","Включить модуль") : tr("Disable module","Отключить модуль"),
      ()=>execute(tr("Availability","Доступность"),"applyAvailability")));
  }
  area.append(table([tr("Select","Выбор"),tr("Employee","Сотрудник"),tr("Scope","Область"),tr("Assignments","Задания"),tr("Access","Доступ"),tr("Version","Версия"),tr("Pending","Ожидает")],
    s.roster.map((x,i)=>[g.boxes[i],participant(x.name)+" · "+x.name,scopeName(x.scope),x.tasks,x.active,x.epoch,term(x.request)])));
  if (!me.enabled) return;
  const owner=block(root,tr("Owner decisions on equipment identifiers","Решения владельца по ключам оборудования"));
  if (s.owner) {
    describe(owner,s.owner);
    if (me.admin && !s.owner.operator)
      owner.append(button("applyOwner",tr("Apply decision","Применить решение"),()=>execute(tr("Assignment","Назначение"),"applyOwner",{digest:s.owner.sha256})));
  } else if (me.manager) owner.append(field(tr("Decision archive","Архив решений"),input("review","","file")),
    field(tr("SHA-256 checksum","Контрольная сумма SHA-256"),input("digest")),button("approveOwner",tr("Approve archive","Согласовать архив"),async()=>
      execute(tr("Archive","Архив"),"approveOwner",{digest:$("digest").value,file:await readFile("review")})));
}

function mail(root,q) {
  for(const [kind,records,title] of [["issue",q.issued.filter(x=>!x.event),tr("Findings to send","Замечания к передаче")],
    ["receive",q.available,tr("Incoming findings","Входящие замечания")]]) {
    if (!records.length) continue;
    const a=block(root,title+" · "+records.length),g=group(a,kind,records.map(x=>x.key));
    if (kind==="issue" && !q.report) a.append(tr(" Check the source records and save your review first."," Сначала проверьте исходные записи и сохраните проверку."));
    else a.append(button(kind,kind==="issue" ? tr("Send selected","Передать выбранные") : tr("Receive and open","Принять и открыть"),
      ()=>execute(title,kind,{keys:g.selected()}),true));
    a.append(table([tr("Select","Выбор"),tr("Number","Номер"),kind==="issue" ? tr("Recipient","Адресат") : tr("Sender","Отправитель"),tr("Contents","Содержание")],
      records.map((x,i)=>[g.boxes[i],x.key,participant(x.sender||x.recipient),x.record])));
  }
  for (const [items,title] of [[q.received,tr("Accepted","Принято")],[q.issued.filter(x=>x.event),tr("Sent","Передано")]]) {
    if (!items.length) continue;
    const a=block(root,title+" · "+items.length);
    a.append(table([tr("Number","Номер"),tr("Correspondent","Корреспондент"),tr("Read","Прочитано"),tr("Evidence","Основание"),tr("Receipt","Квитанция")],
      items.map(x=>[x.key,participant(x.sender||x.recipient),x.read??true,x.record,x.event])));
  }
}
function reports(root,q) {
  if(q.panel==="inbox") return;
  const a=block(root,tr("Verify sources \u00b7 ","Проверка источников · ")+scopeName(q.panel));
  a.append(field(tr("Project","Проект"),input("project",site)),field(tr("Scope","Область"),input("panel",scopeName(q.panel))),
           field(tr("Equipment number","Номер оборудования"),input("equipment")));
  for(const [action,title] of Object.entries({open:tr("Open","Открыть"),search:tr("Search","Найти"),inspect:tr("Save review","Сохранить проверку"),
    export:tr("Export records","Выгрузить данные"),...(q.report?{reopen:tr("Reopen review","Повторно открыть проверку")}:{})})) {
    a.append(button(action,title,async()=>{
      const report=await call(action,{project:$("project").value,panel:$("panel").value===scopeName(q.panel)?q.panel:$("panel").value,equipment:$("equipment").value});
      if(action==="export")save(me.actor+"-report.json",report);
      if(action==="inspect")await refresh();
      show(title,report);
    },action==="inspect"));
  }
}
function corrections(root,q,role) {
  if(role==="R09" && !q.owner) {
    const a=block(root,tr("Asset management findings","Заключение по замечаниям EAM"));
    a.append(field(tr("Owner archive","Архив владельца"),input("review","","file")),button("receiveOwner",tr("Accept decisions","Принять решения"),
      async()=>execute(tr("Decisions","Решения"),"receiveOwner",{file:await readFile("review")})));
  }
  if(["R09","R10"].includes(role)) {
    const stages=[["submit","R10",tr("Send passport 00","Передать паспорт 00")],["return","R09",tr("Return passport with a finding","Вернуть паспорт с замечанием")],
      ["correct","R10",tr("Send correction 01","Передать исправление 01")],["check","R09",tr("Check revision 01","Проверить редакцию 01")]];
    const next=stages[q.archive.length];
    const a=block(root,tr("Offline passport transfer \u00b7 ","Паспорт через автономный канал · ")+q.archive.length+" / 4");
    if (next && next[1]===role) a.append(button("history-"+next[0],next[2],()=>execute(next[2],"history",{step:next[0]})));
  }
  if (["R09","R11"].includes(role)) {
    const a=block(root,tr("Contractor register \u00b7 ","Ведомость подрядчика · ")+q.contractor.length+" / 2");
    const step=role==="R11" ? "submit":"recheck";
    if(q.contractor.length===(step==="submit"?0:1))
      a.append(field(tr("Contractor","Подрядчик"),input("contractor","A")),button("contract-"+step,step==="submit"?tr("Issue correction","Выпустить исправление"):tr("Check correction","Сверить исправление"),
        ()=>execute(tr("Register","Ведомость"),"contractor",{step,contractor:$("contractor").value})));
  }
  const titles={request:tr("Request a new revision","Запросить новую редакцию"),vendor:tr("Issue corrected passports","Выпустить исправленные паспорта"),
    site:tr("Send measurements","Передать результаты замеров"),engineering:tr("Check documents against measurements","Сверить документы с замерами"),
    asset:tr("Confirm equipment identifiers","Подтвердить ключи оборудования"),recheck:tr("Recheck delivery","Повторно проверить поставку"),terms:tr("Check obligations","Проверить обязательства")};
  for (const [step,title] of Object.entries(titles)) {
    const rows=q.positions.filter(x=>x.actions.includes(step));
    if (!rows.length) continue;
    const a=block(root,title+" · "+rows.length);
    const g=group(a,step,rows.map(x=>x.row));
    if(step==="engineering") {
      const position=input("review-row","");
      position.maxLength=160;
      position.oninput=()=>g.selectOnly(null);
      const choose=button("review-position",tr("Select for review","Выбрать для сверки"),async()=>{
        const row=position.value.trim();
        g.selectOnly(null);
        const confirmed=await call("reviewPosition",{row});
        if(!position.isConnected || position.value.trim()!==row || confirmed.row!==row)
          throw Error("STATE_CONFLICT");
        const index=rows.findIndex(entry=>entry.row===row);
        if(index<0)throw Error("STATE_CONFLICT");
        g.selectOnly(row);
        g.boxes[index].focus();
      });
      a.append(field(tr("Delivery row number","Номер строки поставки"),position),choose);
    }
    if(step==="asset") a.append(button("assetKeys",tr("Load owner identifiers","Загрузить ключи владельца"),async()=>{
      const keys=await call("assetKeys");
      rows.forEach(x=>{ $("key-"+x.row).value=keys[x.row]; });
    }));
    a.append(button("stage-"+step,title,()=>{
      const ids=g.selected(),fields={rows:ids,step};
      if(step==="asset") fields.asset=Object.fromEntries(ids.map(id=>[id,$("key-"+id).value]));
      return execute(title,"revision",fields);
    },true));
    a.append(table([tr("Select","Выбор"),tr("Row","Строка"),tr("Tag","Тег"),tr("Equipment","Оборудование"),tr("Series","Серия"),tr("Evidence","Основания"),step==="asset"?tr("Identifier","Ключ"):tr("Files","Файлы")],
      rows.map((x,i)=>{
        const files=el("div");
        for (const bundle of Object.values(x.files || {})) {
          for(const name of Object.keys(bundle)) {
            files.append(button("doc-"+x.row+"-"+files.childElementCount,name.split("/").pop(),
              ()=>execute(tr("Document","Документ"),"document",{row:x.row,name},false)));
          }
        }
        return [g.boxes[i],x.row,x.tag,x.equipment,x.serial||x.contract,x.measurements||x.obligations||x.steps,
          step==="asset" ? input("key-"+x.row) : files];
      })));
  }
  if (q.positions.length) {
    const a=block(root,tr("Correction log \u00b7 ","Журнал исправлений · ")+q.positions.length);
    a.append(table([tr("Row","Строка"),tr("Tag","Тег"),tr("Steps","Этапы"),tr("Available actions","Текущие действия")],q.positions.map(x=>
      [x.row,x.tag,x.steps,x.actions.map(s=>titles[s]).join(", ")])));
  }
  if(role==="R09" && q.owner){
    const a=block(root,tr("Prepare for standards review","Подготовка к нормоконтролю"));
    if (!q.operations) a.append(button("operations",tr("Send operating documents","Передать эксплуатационные документы"),()=>execute(tr("Documents","Документы"),"operations")));
    else if (!q.assembled) a.append(button("assemble",tr("Prepare package for Audit","Подготовить комплект для Audit"),()=>execute(tr("Package","Комплект"),"assemble")));
    else a.append(button("audit",tr("Download package for Audit","Скачать комплект для Audit"),()=>execute(tr("Package","Комплект"),"audit",{},false)));
  }
  if(q.outgoing.length || q.incoming.length) {
    const a=block(root,tr("Send results to the next employee","Передача результата следующему сотруднику"));
    if(q.outgoing.length) a.append(button("result",tr("Verify result","Проверить результат"),()=>execute(tr("Totals","Итоги"),"result",{},false)));
    for(const recipient of q.outgoing)
      a.append(button("to-"+recipient,tr("Send to","Передать")+" · "+participant(recipient),()=>execute(tr("Handover","Передача"),"transfer",{recipient})));
    for(const sender of q.incoming)
      a.append(button("from-"+sender,tr("Read from","Прочитать от")+" · "+participant(sender),()=>execute(tr("Receipt","Приём"),"readResult",{sender})));
  }
}
async function refresh() {
  const root=$("desk"), role=me.actor.slice(site.length+1);
  const nav=el("nav");
  $("results").replaceChildren();
  root.replaceChildren(nav);
  snapshot=null;
  nav.append(button("refresh",tr("Refresh assignments","Обновить задания"),async()=>{me=await call("identity");await refresh();}));
  if(role==="R05") nav.append(button("availability",me.enabled ? tr("Request deactivation","Запросить отключение") : tr("Request activation","Запросить включение"),
    ()=>execute(tr("Availability","Доступность"),"availability",{enabled:!me.enabled})));
  if(!me.enabled) nav.append(el("strong",tr("Module disabled","Модуль отключён")));
  if(me.admin || me.manager) {
    snapshot=await call("roster");
    management(root,snapshot);
  } else if(me.enabled) {
    snapshot=await call("queue");
    reports(root,snapshot);
    mail(root,snapshot);
    if(role==="R15") nav.append(button("cases",tr("Export asset management findings","Выгрузить замечания EAM"),()=>execute(tr("Findings","Замечания"),"cases",{},false)));
    corrections(root,snapshot,role);
  }
  if(snapshot) nav.append(button("saveQueue",tr("Save journal","Сохранить журнал"),()=>save(me.actor+"-journal.json",snapshot)));
}
$("leave").onclick=()=>perform("leave",tr("Sign out","Выход"),async()=>{await call("logout");signIn();});
document.addEventListener("keydown", event=>{
  if (!event.ctrlKey || event.altKey || event.shiftKey || event.metaKey || event.code!=="KeyK") return;
  const field = $("equipment") || $("name") || $("code");
  if (field) { event.preventDefault(); field.focus(); field.select(); }
});
signIn();
setInterval(()=>{if(me&&!busy)verify();},2500);
