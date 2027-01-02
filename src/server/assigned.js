"use strict";
const get = id => document.getElementById(id);
const node = (tag, text) => {
  const n = document.createElement(tag);
  if (text !== undefined) n.textContent = text;
  return n;
};
const user = get("account").textContent, role = get("account").dataset.role;
const params = new URLSearchParams(location.search || history.state?.hub);
const direct = new URLSearchParams(location.hash.slice(1));
const language = get("language");
language.value = (params.get("lang") || localStorage.getItem("hub.lang")) === "ru" ? "ru" : "en";
const t = (en, ru) => language.value === "ru" ? ru : en;
const preferences = workspaceAppearance(params, saveAppearance);
function saveAppearance() {
  params.set("lang",language.value);
  params.set("theme",preferences.mode);
  const url = new URL(location.href);
  if (url.search) url.search=params.toString();
  history.replaceState({...history.state,hub:params.toString(),scheme:preferences.mode},"",url);
}
const sessionKey = "hub.selection." + user;
let riskRefs = new Set(), riskLinks = {};
let catalog, generation, project, serial = 0, stopped = false;
function button(label, handler) {
  const control = node("button", label);
  control.onclick = () => run(handler);
  return control;
}
function clear() {
  serial++;
  window.onbeforeprint=null;
  for (const id of ["records","tools","pending","project","heading","notice"]) get(id).replaceChildren();
}
function accessNotice() {
  get("notice").textContent = t("Access unavailable. Ask the project manager to check approval and activation, then sign in again.",
    "Нет доступа. Попросите менеджера проверить согласование и применение заявки, затем войдите снова.");
}
function end() {
  stopped = true;
  project = null;
  generation = null;
  riskRefs.clear();
  riskLinks = {};
  for (const name of Object.keys(sessionStorage)) {
    if (name === sessionKey || name.startsWith(sessionKey+".")) sessionStorage.removeItem(name);
  }
  clear();
  catalog = null;
  get("project").hidden = get("pick").hidden = true;
  accessNotice();
  get("logout").focus();
}
async function run(work) {
  try { await work(); }
  catch (error) {
    const messages = new Map([
      ["pdf_unavailable",t("PDF unavailable. Use Print or contact your administrator.","PDF недоступен. Используйте печать или обратитесь к администратору.")],
      ["MODULE_DISABLED",t("Contract control is paused. No changes were made.","Контроль контрактов отключён. Изменения не сохранены.")],
      ["stale_availability",t("This request is out of date. Refresh the module state.","Заявка устарела. Обновите статус модуля.")],
      ["supply_revision",t("Check the last decision. A return requires a new revision and an updated file.",
        "Проверьте последнее решение. После возврата нужны новая редакция и исправленный файл.")],
      ["supply_pdf",t("Select a PDF of up to 8 MiB.","Выберите PDF до 8 МиБ.")],
    ]);
    if (!stopped) get("notice").textContent = messages.get(error?.message) ||
      t("Check access, revision and input.", "Проверьте доступ, редакцию и ввод.");
  }
}
async function post(body) {
  if (stopped) throw Error();
  const headers = {"Content-Type":"application/json","X-Hub-Account":user,"X-Hub-Role":role};
  if (role === "R10" && body.action === "supplyReply") headers["X-Hub-Upload"] = "passport";
  const response = await fetch("/api/assigned", {method:"POST", cache:"no-store",
    headers,
    body:JSON.stringify(body)});
  if (stopped) throw Error();
  if (!response.ok) throw Error((await response.json()).error);
  return ["epcFile","sourceFile","supplyFile","riskPDF"].includes(body.action) ? response.blob() : response.json();
}
const ask = (action, data={}) => post({project,generation,action,...data});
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

function displayValue(key,value) {
  if (typeof value==="boolean") return value?t("Yes","Да"):t("No","Нет");
  if (key==="file" && typeof value==="string" && /^restore-tests\/[0-9a-f]{64}\/Config\.csv$/.test(value))
    return t("Restored settings","Восстановленные настройки")+" · Config.csv";
  if (key==="version") {
    if (value==="Build-A")return t("Original version","Исходная версия");
    if (value==="Build-B")return t("New version","Новая версия");
  }
  if (key==="source") return sourceLabel(value);
  if (key==="notice" && value==="yes") return t("Yes","Да");
  if (key==="sourceUnavailable") return value==="noPassport"?
    t("No passport in this revision","В этой редакции нет паспорта"):
    t("No authorized link in this revision","В этой редакции нет разрешённой связи");
  if (key==="object_type") {
    const kinds = {
      service:["Service","Служба"], document:["Document","Документ"], finding:["Finding","Замечание"],
      submission:["Submission","Выдача"], model:["Model","Модель"], publication:["Publication","Публикация"],
      property:["Property","Характеристика"], standard:["Standard","Стандарт"], dashboard:["Dashboard","Витрина"],
      supply:["Delivery","Поставка"], passport:["Passport","Паспорт"], installation:["Installation","Монтаж"],
      dossier:["Dossier","Комплект"], asset:["Asset","Актив"], obligation:["Obligation","Обязательство"],
      warehouse:["Warehouse","Склад"], works:["Works","Строительные работы"], inspection:["Inspection","Проверка"],
      documentControl:["Document control","Документ-контроль"], commission:["Commissioning","Пусконаладка"]
    };
    if (Object.hasOwn(kinds,value)) return t(...kinds[value]);
  }
  if (key==="registry") {
    const registers = {
      Tags:["Tags","Теги"],Equipment:["Equipment","Изделия"],
      TagProps:["Tag properties","Свойства тегов"],EqProps:["Equipment properties","Свойства изделий"],
      DocTag:["Documents and tags","Связи документов с тегами"],
      DocDoc:["Document links","Связи между документами"],TagTag:["Tag links","Связи между тегами"]
    };
    if (Object.hasOwn(registers,value)) return t(...registers[value]);
  }
  if (key==="service") {
    if(value==="Contracts")return t("Exchange validation (archive)","Проверка обмена (архив)");
    if(value==="Access")return t("Access management","Управление доступом");
    if(value==="Restore")return t("Recovery","Восстановление");
  }
  if (["role","recipientRole"].includes(key)) return employeeTitle(value);
  if (["owner","recipient","participant","author","reviewer"].includes(key)&&typeof value==="string") {
    const match=/^(?:([A-Z]+)-)?(R\d{2})(?:-([A-Z0-9-]+))?$/.exec(value);
    if (match && employeeTitle(match[2])!==match[2])
      return [employeeTitle(match[2]),match[1],match[3]].filter(Boolean).join(" · ");
  }
  if (key==="direction") {
    if(value==="modelOnly")return t("Only in the model","Только в модели");
    if(value==="registryOnly")return t("Only in the register","Только в реестре");
  }
  const states={active:["Active","Действует"],restored:["Restored","Восстановлено"],parsed:["File read","Файл прочитан"],matched:["Matched","Совпадает"],
    findings:["Findings","Есть замечания"],clear:["No findings","Без замечаний"],
    new:["New","Новое"],repeat:["Repeated","Повторное"],fulfilled:["Fulfilled","Исполнено"],
    review:["In review","На проверке"],approved:["Approved","Утверждено"],received:["Received","Получено"],
    rejected:["Rejected","Отклонено"],returned:["Returned","Возвращено"],
    draft:["Draft","Черновик"],verified:["Verified","Проверено"],issued:["Issued","Выдано"],
    pending:["Pending","Ожидает решения"],accepted:["Accepted","Принято"],submitted:["Submitted","Передано"],
    hold:["Needs correction","Требуется исправление"],ok:["Passed","Проверка пройдена"],
    closed:["Closed","Закрыто"],open:["Open","Открыто"]};
  if(["status","issueState","state","customerDecision","outcome"].includes(key) && Object.hasOwn(states,value))
    return t(...states[value]);
  const findings={DUPLICATE:["Repeated tag","Повтор обозначения"],MASK:["Invalid tag format","Неверный формат обозначения"],
    PBS:["Unknown project prefix","Неизвестный префикс объекта"],RANGE:["Number outside the issued range","Номер вне выделенного диапазона"],
    RECIPIENT:["Different recipient","Другой получатель"],DN:["Invalid nominal diameter","Недопустимый номинальный диаметр"],
    code:["Class code mismatch","Не совпадает код класса"],unit:["Unit mismatch","Не совпадает единица измерения"]};
  if (["newErrors","repeatedErrors","resolvedErrors","rule"].includes(key)&&typeof value==="string")
    return value.split(/, */).map(item=>Object.hasOwn(findings,item)?t(...findings[item]):item).join(", ");
  return value;
}
function labels() {
  document.documentElement.lang = language.value;
  get("account").textContent=user+" · "+employeeTitle(role);
  preferences.relabel();
  get("logout").textContent = t("Sign out","Выйти");
  get("banner").textContent = t("Server · Assigned records","Сервер · По назначению");
  get("skip").textContent = t("Skip to main content","Перейти к содержимому");
  get("pick").textContent = t("Project","Проект");
  language.setAttribute("aria-label", t("Language","Язык"));
}
function epcActions(){
  return {
    assignFollowUp:["Assign follow-up","Назначить контроль"],
    issueSheet:["Issue to contractor","Выдать подрядчику"],acknowledgeSheet:["Confirm applicability","Подтвердить применимость"],
    requestReview:["Register deviation","Зарегистрировать отклонение"],registerReply:["Register reply","Зарегистрировать ответ"],
    confirmReview:["Confirm technical review","Подтвердить техпроверку"],linkOrder:["Link order","Связать заказ"],
    recordShortage:["Record shortage","Зафиксировать недостачу"],registerClaim:["Register claim","Зарегистрировать претензию"],
    linkSupplement:["Link additional shipment","Связать допоставку"],linkInspection:["Link inspection","Связать акт контроля"],
    recordIssue:["Record release","Зарегистрировать выдачу"],linkInstallation:["Link installation","Связать монтаж"]
  };
}
function requestDetails(row,request) {
  const rights = {
    request:["Request information","Запросить сведения"],track:["Track","Отслеживать"],
    notify:["Send notice","Отправить уведомление"],reply:["Reply","Ответить"],
    ...epcActions(), read:["Read","Чтение"], attachment:["Attachments","Вложения"], card:["Open record","Открыть запись"],
    search:["Search","Поиск"],filter:["Filter","Фильтр"],link:["Links","Связи"],suggest:["Suggestions","Подсказки"],
    count:["Counts","Количество"],export:["Export","Выгрузка"],snapshot:["Snapshot","Снимок"],history:["History","История"],
    background:["Background tasks","Фоновые задачи"],cache:["Local cache","Локальная копия"],
    epcFile:["Source document","Исходный документ"],epcHistory:["Assignment history","История поручения"],
    exchangeExtract:["Exchange addressed extracts","Обмен адресными выписками"],
    diagnose:["Diagnostics","Диагностика"],distribute:["Assign","Назначать"],escalate:["Refer to manager","Передавать руководителю"],
    report:["Report","Отчёт"],chart:["Chart","Диаграмма"],view:["Saved view","Представление"],
    close_finding:["Close finding","Закрыть замечание"], technical_decision:["Technical decision","Техническое решение"],
    issue_range:["Issue range","Выдать диапазон"], publish_approved:["Publish approved revision","Опубликовать утверждённую редакцию"],
    record_actual:["Record measurement","Записать замер"],check_completeness:["Check completeness","Проверить комплектность"],
    screen_eam:["Review maintenance data","Проверить сведения ТОиР"]
  };
  const label = name => Object.hasOwn(rights,name) ? t(...rights[name]) : fieldLabel(name);
  const details=node("section");
  details.append(node("p",t("Role","Роль")+" · "+employeeTitle(request.role)));
  if(request.create?.length) details.append(node("p",t("Can create","Может создавать")+" · "+request.create.map(label).join(", ")));
  for (const report of request.reports||[]) {
    const filters=Object.entries(report.filters||{}).map(([k,v])=>fieldLabel(k)+" — "+displayValue(k,v));
    details.append(node("p",[label(report.kind),report.name,report.date,report.query,...filters,
      report.group && fieldLabel(report.group),...(report.measures||[]).map(fieldLabel)].filter(Boolean).join(" · ")));
  }
  const grants=node("details");
  grants.append(node("summary",t("Permissions by record","Права по записям")+" · "+(request.grants?.length||0)));
  grants.ontoggle=()=>{
    if(!grants.open || grants.childElementCount>1)return;
    for (const grant of request.grants||[]) {
      const item=node("details");
      const scope=Object.entries(grant.scope).map(([k,v])=>fieldLabel(k)+" — "+displayValue(k,v));
      item.append(node("summary",scope.join(" · ")),
        node("p",t("Allowed actions","Разрешённые действия")+" · "+grant.actions.map(label).join(", ")),
        node("p",t("Available fields","Доступные поля")+" · "+grant.fields.map(fieldLabel).join(", ")));
      grants.append(item);
    }
  };
  details.append(grants,button(t("Download access request","Скачать заявку на доступ"),()=>{
    const link=node("a");
    link.download="access-request.json";
    link.href=URL.createObjectURL(new Blob([JSON.stringify(request,null,2)],{type:"application/json"}));
    link.click();
    setTimeout(()=>URL.revokeObjectURL(link.href),1000);
  }));
  row.append(details);
}
function pending() {
  const section = get("pending");
  section.replaceChildren();
  linkTools();
  for(const plan of catalog.plans || []) {
    const card=node("details");
    card.append(node("summary",plan.project+" · "+t("Project and PBS","Проект и структура PBS")),
      node("p",plan.modules.join(", ")+" · "+plan.count+" "+t("assignments","назначений")),
      node("p","PBS · "+plan.pbs),node("p",t("Access matrix","Матрица доступа")+" · "+plan.matrix));
    if(plan.opening) {
      const entry=plan.opening;
      card.append(node("p",[entry.at,entry.operator,entry.release,entry.exceptions,entry.id].join(" · ")));
    } else {
      const operator=node("select"),release=node("input"),exceptions=node("input");
      for(const name of plan.operators)operator.add(new Option(name,name));
      operator.setAttribute("aria-label",t("IT operator","Исполнитель ИТ"));
      release.placeholder=t("Release rules","Условия выпуска");
      exceptions.placeholder=t("Exceptions","Исключения");
      card.append(operator,release,exceptions,button(t("Create project","Создать проект"),async()=>{
        await post({action:"createProject",project:plan.project,generation,pbs:plan.pbs,matrix:plan.matrix,
          operator:operator.value,release:release.value,exceptions:exceptions.value});
        await openMenu();
      }));
    }
    section.append(card);
  }
  for (const status of catalog.technical || []) {
    const log=node("details");
    log.className="inset";
    if (status.opening) section.append(node("p",status.project+" · "+
      t("You are assigned to apply approved access requests. Project opening receipt ",
        "Вам поручено применить согласованные заявки на доступ. Номер открытия проекта ")+status.opening));
    log.append(node("summary",status.project+" · "+t("Access log","Журнал доступа")));
    log.append(node("p",t("Background requests","Фоновые запросы")+" · "+status.jobs));
    const actions={authorize:t("Approved","Согласовано"),apply:t("Applied","Применено"),revoke:t("Revoked","Отозвано"),restore:t("Reissue approved","Повторная выдача согласована")};
    for (const event of status.events) log.append(node("p",event.at+" · "+event.request+" · "+actions[event.action]));
    log.append(button(t("Refresh","Обновить"),openMenu));
    section.append(log);
  }
  for (const item of catalog.queue) {
    const row = node("details");
    row.className = "inset";
    row.append(node("summary", [item.project,item.request?.account,item.id.slice(0,12),
      item.state === "revoked" ? t("Revoked","Отозвано") : item.state === "pending" ? t("Pending","На рассмотрении") :
      item.state === "active" ? t("Active","Действует") : t("Approved","Утверждено")].filter(Boolean).join(" · ")));
    if (item.request) requestDetails(row,item.request);
    const reason = node("input");
    reason.placeholder = t("Reason","Основание");
    reason.setAttribute("aria-label",reason.placeholder);
    row.append(reason);
    function control(action,label) {
      row.append(button(label,async () => {
        await post({action,proposal:item.id,project:item.project,reason:reason.value});
        await openMenu();
      }));
    }
    if (role === "R17") control("apply",t("Apply","Применить"));
    else if (item.state === "revoked") control("restore",t("Approve restoration","Согласовать восстановление"));
    else {
      if (item.state === "pending") control("authorize",t("Approve access","Утвердить доступ"));
      control("revoke",t("Revoke","Отозвать"));
    }
    section.append(row);
  }
}
function epcTools(article,{ref,fields:f}) {
  const zone=node("div");
  zone.className="actions";
  const info=node("div");
  const actions=epcActions();
  const refresh=async()=>{
    const result=await ask("epcHistory",{ref});
    if(!article.isConnected) return;
    info.replaceChildren();
    for(const event of result.events){
      if(event.action==="assignFollowUp") {
        info.append(node("p",[event.source,event.manager,event.assignee,event.deadline,
          event.priority==="high"?t("High","Высокий"):t("Normal","Обычный"),event.resource,event.at].join(" · ")));
        continue;
      }
      info.append(node("p",sourceLabel(event.source)+" · "+employeeTitle(event.role)+" · "+t(...actions[event.action])+" · "+event.at));
    }
    const s=result.state;
    if(f.epcCase==="NCR-07") info.append(node("p",s.packagesReceived+" / "+f.places+" · "+
      (s.blocked?t("Release on hold","Выдача запрещена"):s.installed?t("Installed","Смонтировано"):
       s.issued?t("Released","Выдано"):t("Inspected","Контроль пройден"))));
    if(f.epcCase==="DEV-04") info.append(node("p",s.effectiveRevision+" · "+s.current+" · "+s.due+
      " · "+(s.pending?t("Review pending","Проверка не завершена"):t("Reviewed","Проверено"))));
    if(result.next==="assignFollowUp"){
      const prompt=(label,type="text")=>{
        const field=node("input");field.type=type;field.placeholder=label;
        field.setAttribute("aria-label",label);return field;
      };
      const who=prompt(t("Information manager account","Учётная запись менеджера по управлению данными"));
      const deadline=prompt(t("Review date","Контрольная дата"),"date");
      const resource=prompt(t("Resource","Ресурс"));
      const priority=node("select");priority.setAttribute("aria-label",t("Priority","Приоритет"));
      priority.add(new Option(t("High","Высокий"),"high"));priority.add(new Option(t("Normal","Обычный"),"normal"));
      info.append(who,deadline,priority,resource,button(t(...actions[result.next]),async()=>{
        await ask(result.next,{ref,assignee:who.value,deadline:deadline.value,priority:priority.value,
          resource:resource.value,pdfDigest:f.pdfDigest,binding:f.binding});
        await refresh();
      }));
      return;
    }
    if(result.next) info.append(button(t(...actions[result.next]),async()=>{
      const details=f.exchange==="08.02" ? {transmissionId:f.transmissionId} : {sheetRevision:f.sheetRevision,xMM:f.xMM};
      const payload=f.exchange ? {recipient:f.recipient,...details,pipe:f.pipe,pdfDigest:f.pdfDigest} : {step:result.events.length};
      await ask(result.next,{ref,binding:f.binding,...payload});await refresh();
    }));
  };
  zone.append(button(t("Download PDF","Скачать PDF")+" · "+f.revision,async()=>{
    const blob=await ask("epcFile",{ref,revision:f.revision,sha256:f.pdfDigest});
    const hash=await crypto.subtle.digest("SHA-256",await blob.arrayBuffer());
    const hex=Array.from(new Uint8Array(hash),n=>n.toString(16).padStart(2,"0")).join("");
    if(hex!==f.pdfDigest || !article.isConnected || stopped) throw Error();
    const link=node("a");link.href=URL.createObjectURL(blob);link.download=f.document;
    link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000);
  }));
  if(f.exchange || f.epcCase==="H001") article.append(node("p",t("Download and check the file first.","Сначала скачайте и проверьте файл.")));
  if(f.exchange || ["NCR-07","DEV-04","H001"].includes(f.epcCase)) zone.append(button(t("History and actions","История и действия"),refresh));
  article.append(zone,info);
}
async function openRecordSource(article,row) {
  if (!article.isConnected || stopped) return;
  const ticket=serial;
  const original = await ask("link",{ref:row.ref});
  if (ticket!==serial || stopped || !article.isConnected) return;
  const source = node("details");
  source.className="record-source";
  source.open=true;
  source.append(node("summary",t("Source reference","Исходная запись")+" · "+project));
  const fields=original.rows[0].fields;
  for (const [key,value] of Object.entries(fields)) {
    if(key==="geometry" || key==="sourceFiles" || key==="id" && fields.originalId) continue;
    source.append(node("p",fieldLabel(key)+" · "+displayValue(key,value)));
  }
  article.querySelector(".record-source")?.remove();
  article.append(source);
  source.querySelector("summary").focus();
}

function card(row) {
  const article = node("article"), list = node("dl");
  const shown=displayFields(row.fields);
  const code=shown.originalId || shown.id || shown.service || shown.category || employeeTitle(role);
  article.append(node("h2",[project,code].join(" / ")));
  for (const [key, value] of Object.entries(shown)) {
    if(key==="id" && shown.originalId) continue;
    if (key==="geometry" || key==="sourceFiles") continue;
    if (key==="sourceUnavailable") {
      list.append(node("dt",t("Source file","Файл источника")),node("dd",value==="noPassport"?
        t("No passport file available in this revision","В этой редакции нет доступного файла паспорта"):
        t("No authorized link in this revision","В этой редакции нет разрешённой связи")));
      continue;
    }
    if (row.fields.epcCase && /^(binding|evidence[0-9]+)$/.test(key)) continue;
    const label = node("dt",fieldLabel(key)), data = node("dd",displayValue(key,value));
    if (row.match === key) {label.className = "hit"; data.className = "hit";}
    if(key==="customerDecision" && value==="accepted") data.textContent=t("Accepted","Принято");
    if(key==="responseText" && !value) data.textContent=t("No text in the source journal","Текста в исходном журнале нет");
    list.append(label,data);
  }
  article.append(list);
  for(const file of JSON.parse(row.fields.sourceFiles || "[]")){
    const mode=file.mode==="row"?t("Row","Строка"):file.mode==="sheet"?t("Sheet","Лист"):t("Original","Оригинал");
    const label=[mode,file.name,"R"+file.revision,t("page ","стр. ")+file.page].join(" · ");
    const download=button(t("Download PDF","Скачать PDF")+" · "+label,async()=>{
      const source=await ask("sourceFile",{ref:row.ref,sha256:file.sha256});
      if(!article.isConnected || stopped)return;
      const bytes=await crypto.subtle.digest("SHA-256",await source.arrayBuffer());
      const digest=Array.from(new Uint8Array(bytes),b=>b.toString(16).padStart(2,"0")).join("");
      if(digest!==file.sha256 || !article.isConnected || stopped)throw Error();
      const url=URL.createObjectURL(source),link=node("a");
      link.href=url;
      link.download=file.mode==="original"?file.name:project+"-"+code+"-"+file.page+"-"+file.name;
      link.click();
      setTimeout(()=>URL.revokeObjectURL(url),30000);
    });
    download.dataset.source=file.sha256;
    const info=node("details");
    info.append(node("summary",t("File checksums","Контрольные суммы")+" · "+file.name),
      node("p",t("Original","Оригинал")+" · SHA-256 · "+file.original),
      node("p",t("Download","Выгрузка")+" · SHA-256 · "+file.sha256));
    article.append(download,info);
  }
  if (role !== "R17") article.append(button(t("Open source","Открыть источник"), () => openRecordSource(article,row)));
  if (role==="R03" && shown.source==="Audit / E26") {
    const result=node("p");
    function show(data) {
      result.textContent=data?[data.result.projectId,data.result.packageId,data.result.revision,
        data.result.sha256,data.at,data.id].join(" · "):t("No receipt","Квитанции нет");
    }
    article.append(button(t("Receive Audit inventory","Принять опись Audit"),async()=>{
      show(await ask("receiveInventory",{ref:row.ref}));
    }),button(t("Receipt","Квитанция"),async()=>show((await ask("inventoryReceipt",{ref:row.ref})).receipt)),result);
  }
  if (role==="R17" && shown.category==="Restore") {
    const input=node("input"),results=node("div");
    input.type="file";input.accept=".zip";input.setAttribute("aria-label",shown.archive);
    const history=async()=>{
      const {tests}=await ask("backupHistory",{ref:row.ref});
      results.replaceChildren(...tests.map(v=>node("p",[
        v.outcome==="restored"?t("Restored","Восстановлено"):v.outcome==="unavailable"?
          t("Missing or damaged file. Repeat the test.","Файл отсутствует или повреждён. Повторите проверку."):t("Rejected","Отклонено"),
        v.at,displayValue("version",v.version),v.control,displayValue("file",v.file),v.actual].filter(Boolean).join(" · "))));
    };
    const restore=button(t("Verify and restore in isolation","Проверить и восстановить отдельно"),async()=>{
      const file=input.files[0];
      if(!file || file.name!==shown.archive || file.size>10000)throw Error();
      const content=btoa(String.fromCharCode(...new Uint8Array(await file.arrayBuffer())));
      await ask("backupTest",{ref:row.ref,name:file.name,content});
      await history();
    });
    article.append(input,restore,button(t("Restore history","Журнал восстановления"),history),results);
  }
  if (row.fields.epcCase) epcTools(article,row);
  if (row.fields.caseId) decisionTools(article,row);
  if (row.fields.source==="DS / Delivery") deliveryTools(article,row);
  if (row.fields.risk===1 && riskRefs.has(row.ref)) riskTools(article,row.ref); else if (role==="R05" && riskLinks[row.ref]) riskTools(article,riskLinks[row.ref]);
  if (!row.fields.epcCase && row.fields.line && row.fields.sourceId && ["R09","R16"].includes(role)) {
    const form = node("details");
    const command = role === "R09" ? "request" : "notify";
    form.append(node("summary", role === "R09" ? t("Request information","Запросить сведения") :
      t("Send notice","Отправить уведомление")));
    const inputs = [t("Recipient login","Учётная запись получателя"), t("Due date","Срок"), t("Message","Сообщение")]
      .map((label, index) => {
        const line = node("label", label);
        line.className = "supply-field";
        const input = node(index === 2 ? "textarea" : "input");
        input.setAttribute("aria-label", label);
        if (index === 1) input.type = "date";
        else input.maxLength = 256;
        line.append(input);
        form.append(line);
        return input;
      });
    form.append(button(t("Send","Отправить"), async () => {
      const response = await ask(command,{ref:row.ref,to:inputs[0].value,due:inputs[1].value,note:inputs[2].value});
      get("notice").textContent = t("Sent","Отправлено")+" · "+response.id.slice(0,12);
    }));
    article.append(form);
  }
  return article;
}
function sourceLabel(value) {
  if (value==="Supply / Notice") return t("Supply notice","Уведомление о поставке");
  if (value==="E10 / Profile") return t("Authorized model data","Разрешённая выборка модели");
  if (value==="Audit / E26") return t("Verified Audit delivery","Проверенная поставка Audit");
  if (value==="History / Risks") return t("Risk register","Реестр рисков");
  const names={"Audit / Delivery":"Приём из Audit","Audit / DS":"Реестры выпущенных DS","E10 / Profile":"Разрешённая выборка модели",
    "Endpoint / CB":"Кабельные соединения","Endpoint / PI":"Соединения трубопроводов",
    "Audit / 8101":"Ответы и повторная проверка 8101","Audit / VA":"Арматура и документы",
    "Supply / Current":"Текущие паспорта","Issues":"Замечания","History / Snapshots":"Срезы качества","Quality":"Качество","Control checks":"Нарушения по правилам",
    "Approved issues":"Согласованная сводка замечаний","Approved quality":"Согласованная сводка качества",
    "DS quality":"Качество DS","Release summary":"Сводка выпуска","Comments":"Замечания к DS","Queries":"Запросы",
    "Supplier gaps":"Пробелы поставщика","Project indicators":"Показатели проекта","Site / Inspection":"Осмотры на площадке",
    "Supply / Deliveries":"Поставки","Supply / Obligations":"Обязательства","Supply / Transfer":"Комплекты передачи",
    "Technical reviews":"Технические решения","Review evidence":"Основания проверки","Release decisions":"Решения по выпуску",
    "Health":"Доступность","Service":"Служба","Restore":"Восстановление","Incident":"Инцидент","Access":"Доступ"};
  return language.value==="ru" && Object.hasOwn(names,value) ? names[value] : value;
}
function riskTools(article,ref) {
  const panel=node("details"), log=node("div");
  panel.append(node("summary",t("Escalations and resources","Эскалации и ресурсы")),log);
  article.append(panel);
  const input=(label,type="text")=>{
    const control=node("input");control.placeholder=label;control.type=type;
    control.setAttribute("aria-label",label);
    return control;
  };
  async function refresh(){
    const result=await ask("riskHistory",{ref});
    if(!panel.isConnected) return;
    log.replaceChildren();
    for(const task of result.tasks){
      log.append(node("p",[task.from,task.to,task.at,task.reason,task.due].join(" · ")));
      if(task.decided){
        const priority=task.priority==="high" ? t("High","Высокий") : t("Normal","Обычный");
        log.append(node("p",[t("Assigned","Назначено"),priority,task.resource,task.deadline,task.decision,task.decided].join(" · ")));
        for(const ev of task.changes){
          log.append(node("p",[ev.closed?t("Closed","Закрыт"):t("Reopened","Открыт повторно"),ev.date,ev.actor,ev.reason,ev.id].join(" · ")));
        }
        if(role===(task.closed?"R08":"R05")){
          const date=input(t("Action date","Дата действия"),"date"), basis=input(t("Decision basis","Основание решения"));
          date.value=new Date().toISOString().slice(0,10);
          log.append(date,basis,button(task.closed?t("Reopen risk","Открыть риск повторно"):t("Close risk","Закрыть риск"),async()=>{
            await ask(task.closed?"reopenRisk":"closeRisk",{ref,id:task.id,date:date.value,reason:basis.value,parent:task.changes.at(-1)?.id||task.id});
            await refresh();
          }));
        }
      } else {
        log.append(node("p",t("Awaiting a decision","Ожидает решения")));
        if(role==="R08") form(task.id);
      }
    }
    if(role==="R05") form();
    if(!log.children.length) log.append(node("p",t("No requests","Нет запросов")));
    log.append(button(t("Refresh","Обновить"),refresh));
  }
  function form(id){
    const target=input(id?t("Resource","Ресурс"):t("Manager account","Учётная запись руководителя"));
    const due=input(t("Due date","Срок"),"date"), reason=input(t("Reason","Основание"));
    const priority=node("select");priority.setAttribute("aria-label",t("Priority","Приоритет"));
    priority.add(new Option(t("Normal","Обычный"),"normal"));
    priority.add(new Option(t("High","Высокий"),"high"));
    if(id) log.append(priority);
    log.append(target,due,reason,button(id?t("Assign","Назначить"):t("Escalate","Передать руководителю"),async()=>{
      const fields=id?{id,resource:target.value,priority:priority.value}:{to:target.value};
      await ask(id?"allocate":"escalate",{ref,reason:reason.value,due:due.value,...fields});
      await refresh();
      panel.querySelector("summary").focus();
    }));
  }
  panel.ontoggle=()=>{if(panel.open)run(refresh);};
}
function fieldLabel(key) {
  const names = {
    desk:["Exchange journal","Журнал обменов"],
    DN:["Nominal diameter (DN)","Номинальный диаметр (DN)"],guid:["Model identifier (GUID)","Идентификатор модели (GUID)"],
    checkId:["Check number","Номер проверки"],propertyId:["Property code","Код свойства"],classId:["Class code","Код класса"],
    protocol:["Report checksum","Контрольная сумма протокола"],
    e02:["Issued number ranges","Выданные диапазоны номеров"],object_id:["Record number","Номер записи"],object_type:["Record type","Тип записи"],
    project:["Project","Проект"],organization:["Organization","Организация"],author:["Author","Автор"],reviewer:["Reviewer","Проверил"],delivery:["Delivery","Номер выдачи"],
    documentRevision:["Document revision","Редакция документа"],lineId:["Line","Строка"],previousTag:["Prior tag","Предыдущее обозначение"],
    newErrors:["New findings","Новые нарушения"],repeatedErrors:["Repeated findings","Повторные нарушения"],
    resolvedErrors:["Resolved findings","Устранённые нарушения"],submissionId:["Submission","Событие подачи"],reviewId:["Review","Событие проверки"],
    receivedId:["Receipt","Событие получения"],passportPage:["Design page in passport","Лист проекта по паспорту"],
    auditPage:["Verified design page","Лист проекта по Audit"],pageMismatch:["Page mismatch","Расхождение листов"],
    endpoint:["Endpoint","Конечная позиция"],connection:["Relationship","Вид связи"],customerDecision:["Customer decision","Решение заказчика"],customerEvent:["Decision ID","Номер решения"],
    destinations:["Recipients","Получатели"],release:["Release ID","Номер выпуска"],participant:["Participant","Участник"],
    registryPin:["Registry manifest","Опись реестров"],pinA:["Package A manifest","Опись пакета A"],pinB:["Package B manifest","Опись пакета B"],
    monthPin:["Handover manifest","Опись Handover"],modelPin:["Model data checksum","Контрольная сумма данных модели"],ifcPin:["IFC checksum","Контрольная сумма IFC"],
    xMM:["X coordinate, mm","Координата X, мм"],pdfDigest:["File SHA-256","SHA-256 файла"],
    epcCase:["EPC reference","Основание"],sheetRevision:["Sheet revision","Редакция листа"],
    needsDecision:["Awaiting a decision","Ожидает решения"],actionSet:["Measure assigned","Мера назначена"],
    responseText:["Reply text","Текст ответа"],pendingLate:["Overdue, still pending","Срок прошёл, не получено"],lateReceipt:["Received late","Получено с опозданием"],
    transmissionId:["Transmission ID","Номер передачи"],id:["Record code","Код записи"],equipment:["Equipment","Изделие"],status:["Status","Статус"],
    section:["Discipline","Раздел"],tag:["Tag","Тег"],document:["Document","Документ"],source:["Source","Источник"],
    order:["Order","Заказ"],page:["Page","Лист"],revision:["Revision","Редакция"],
    fragment:["Excerpt","Фрагмент"],issued:["Issued","Предъявлено"],asOf:["As of","Дата среза"],
    originalId:["Source record code","Код исходной записи"],age:["Age, days","Возраст, дни"],meanAge:["Mean age, days","Средний возраст, дни"],meanResponse:["Mean response, ms","Среднее время ответа, мс"],
    event:["Event","Событие"],caseId:["Case","Дело"],route:["Route","Маршрут"]};
  const fields = {
    archiveSha256:"SHA-256 архива",archive:"Архив",approval:"Разрешение",stand:"Стенд",expected:"Ожидаемая сумма",sourceResult:"Исходный результат",differences:"Число расхождений",changedFields:"Различия в полях",differs:"Есть различия",sheetReceived:"Лист получен",documentGap:"Нет подтверждения документа",geometry:"Геометрия IFC",rangeId:"Номер выдачи",used:"Используется",overlap:"Пересечение",neighbor:"Затронутая выдача",instances:"Позиций",start:"Начало",end:"Конец",manifest:"SHA-256 описи",previous:"Предыдущая версия",response:"Ответ на замечание",resource:"Ресурс",cutoff:"На дату",matched:"Сопоставлено",technicalDecision:"Техническое решение",description:"Описание",
    date:"Дата",state:"Состояние",area:"Область",origin:"Источник",group:"Группа",priority:"Приоритет",classId:"Класс",sourceChecksums:"SHA-256 источников",qualityBasis:"Основание проверки",exceptionsByField:"Отклонения по полям",
    answered:"Ответ получен",unanswered:"Без ответа",responseDate:"Дата ответа",missingDocuments:"Нет документов",
    missingAttributes:"Нет атрибутов",missingAttributesCount:"Пробелы в атрибутах",gapCount:"Всего пробелов",location:"Расположение",
    otherTag:"Связанная позиция",relationship:"Вид связи",decisionDate:"Дата решения",documentRevision:"Редакция документа",
    periodPackage:"Дата и пакет",sourceVersion:"Версия источника",reason:"Причина",registry:"Реестр",direction:"Направление",field:"Поле",
    count:"Записи",completeness:"Полнота",validity:"Валидность",linkedRate:"Доля с основанием",
    unprovenRate:"Связи без основания",cleanRate:"Без замечаний",receivedRate:"Доля полученных",reviewedRate:"Доля проверенных",
    acceptedRate:"Доля принятых",returnedRate:"Доля возвращённых",readyRate:"Доля готовых",confirmedRate:"Доля подтверждённых",
    fulfilledRate:"Доля исполненных",documentRate:"Доля с документами",meanAge:"Средний возраст, дни",useRate:"Доля используемых",
    meanResponse:"Среднее время ответа, мс",availability:"Доступность",syncRate:"Доля успешных обменов",backupRate:"Доля успешных копий",
    inspected:"Осмотрено",notInspected:"Без осмотра",planned:"План",issuedCount:"Предъявлено",newCount:"Новые",affected:"Затронуто",
    openAtCut:"Открыто на дату",closedAtCut:"Закрыто на дату",unknownDue:"Без срока",exceptions:"Исключения",failed:"Сбои",
    missingAssets:"Активы с пробелами",resolved:"Устранено",acceptedToDate:"Принято на дату",plannedToDate:"По плану на дату",
    transmissionId:"Номер передачи",recipient:"Получатель",exchange:"Обмен",sheet:"Лист или комплект",sheetRevision:"Применимая редакция",xMM:"Координата X, мм",pipe:"Линия",
    epcCase:"Основание",recipientRole:"Адресат",pdfDigest:"SHA-256 файла",binding:"Связь",offered:"Предложено",corrected:"Уточнено",
    required:"Требуется",currentIndex:"Действующий индекс",withdrawnIndex:"Отозванный индекс",places:"Грузовые места",
    inspection:"Входной контроль",shortage:"Недостача",cargo:"Основной груз",spare:"Допоставка",extent:"Границы",issueState:"Состояние",
    pairs:"Пары",initial:"Пересечения V1",remaining:"Пересечения V2",persistent:"Сохранились",cleared:"Устранены",introduced:"Новые",
    duePS:"Срок паспорта",dueOP:"Срок инструкции",dueEX:"Срок исполнительного листа",parameter:"Параметр",
    sourceId:"ID источника",module:"Модуль",discipline:"Раздел",contract:"Договор",line:"Строка",
    supplier:"Поставщик",package:"Пакет",request:"Заявка",received:"Получено",fulfilled:"Исполнено",
    recorded:"По реестру",reviewed:"Проверено",accepted:"Принято",editions:"Редакции",queries:"Запросы",
    due:"Срок",evidence:"Основание",effectiveFrom:"Действует с",ownerRequired:"Нужен владелец",
    format:"Формат",serial:"Заводской номер",currentSerial:"Текущий заводской номер по версии",term:"Условие",code:"Код",
    criterion:"Критерий",lateReceipt:"Получено поздно",lateCompletion:"Исполнено поздно",
    passportRevision:"Редакция паспорта",outstanding:"Без исполнения",missing:"Не хватает",
    sourceFiles:"Файлы источника",sourceUnavailable:"Файл источника",originRef:"Идентификатор связи",notice:"Уведомление",owner:"Ответственный",risk:"Риск",applicable:"Применимо",
    filled:"Заполнено",valid:"Верно",checked:"Проверено",section:"Раздел",system:"Система",
    originalId:"Исходный код",assetClass:"Класс изделия",confirmedCount:"Подтверждено",confirmed:"Подтверждено",
    deviations:"Отклонения",acceptedCount:"Принято",receivedCount:"Получено",reviewedCount:"Проверено",
    returnedCount:"Возвращено",fulfilledCount:"Исполнено",closedCount:"Закрыто",missingCount:"Пробелы",
    withSource:"С основанием",unproven:"Без основания",criticalOpen:"Открытые критические",openCount:"Открыто",
    corrections:"Исправлено",repeated:"Повторные",unconfirmed:"Без подтверждения",subsystem:"Подсистема",
    backupSuccess:"Успешные копии",syncSuccess:"Успешные обмены",category:"Категория",service:"Сервис",
    version:"Версия",month:"Месяц",sync:"Обмен",backup:"Копия",outcome:"Результат",incidents:"Инциденты",
    minutes:"Минуты",milliseconds:"Отклик, мс",downtime:"Простой, мин",links:"Связи",age:"Возраст, дни",
    tagCount:"Позиции",equipmentCount:"Изделия",properties:"Свойства",documents:"Документы",
    overdue:"Просрочено",ready:"Готово",issue:"Замечание",decision:"Решение",rule:"Правило"
  };
  const evidence=/^evidence(\d+)$/.exec(key);
  if(evidence)return t("Evidence","Основание")+" "+(Number(evidence[1])+1);
  const label=key.replaceAll("_"," ").replace(/([A-Z])/g," $1");
  const title=label.charAt(0).toUpperCase()+label.slice(1);
  return Object.hasOwn(names,key) ? t(...names[key]) : t(title,Object.hasOwn(fields,key)?fields[key]:title);
}
function trainingBuilds(){
  const panel=node("details"), log=node("div");
  const labels={compareBuilds:t("Compare and save the original version","Сравнить и сохранить исходную версию"),applyBuild:t("Apply new version","Применить новую версию"),
    recordFailure:t("Record failed exchange","Зафиксировать сбой обмена"),rollbackBuild:t("Restore original version","Восстановить исходную версию")};
  panel.append(node("summary",t("Practice a version change","Учебная смена версии")),log);
  get("tools").prepend(panel);
  const refresh=async()=>{
    const state=await ask("buildHistory");
    if(!panel.isConnected)return;
    log.replaceChildren(node("p",t("Training only. Live services are unaffected.","Только учебный стенд. Рабочие службы не изменяются.")),
      node("p",[t("Current version","Текущая версия"),displayValue("version",state.build),"SHA-256",state.verified].join(" · ")));
    for(const [name,v] of Object.entries(state.summary))log.append(node("p",[displayValue("version",name),t("Observations","Наблюдения")+" "+v.observations,
      t("Failed exchanges","Сбои обмена")+" "+v.failed,fieldLabel("downtime")+" "+v.downtime,fieldLabel("meanResponse")+" "+v.meanMs].join(" · ")));
    for(const ev of state.events)log.append(node("p",[ev.at,ev.actor,labels[ev.action],displayValue("version",ev.build),ev.reason,ev.failure?.exchange,ev.snapshotHash].filter(Boolean).join(" · ")));
    const reason=node("input"), exchange=node("select");
    reason.placeholder=t("Basis for action","Основание действия");reason.setAttribute("aria-label",reason.placeholder);
    if(state.next==="recordFailure"){
      exchange.setAttribute("aria-label",t("Failed exchange","Сбой обмена"));
      for(const v of state.failures)exchange.add(new Option(v,v));
      log.append(exchange);
    }
    log.append(reason,button(labels[state.next],async()=>{
      await ask(state.next,{source:state.source,parent:state.events.at(-1)?.id||state.source,reason:reason.value,
        ...(state.next==="recordFailure"?{exchange:exchange.value}:{})});
      await refresh();
    }));
  };
  panel.ontoggle=()=>{if(panel.open)run(refresh);};
}
function auditTools(row){
  const panel=node("details"), output=node("div"), ref=row.ref;
  panel.append(node("summary",t("Checked delivery","Проверенная выдача")+" · "+row.fields.asOf+" · "+row.fields.revision));
  const show=async action=>{
    if(action)await ask(action,{ref});
    const result=await ask(role==="R13"?"monthReceipt":"auditReceipt",{ref});
    const r=result.receipt, m=role==="R13"?result:result.monthly;
    output.replaceChildren();
    if(r)output.append(node("p",[t("Rechecked by Audit","Повторно проверено в Audit"),r.result.reviewed,r.actor,r.at,r.id].join(" · ")));
    if(m)for(const d of Object.values(m.decisions))output.append(node("p",[d.package,d.actor,t("Accepted","Принято"),d.at,d.id,
      t("Corrections","Исправлений")+" "+d.corrections].join(" · ")));
    if(result.approval)output.append(node("p",[t("Approved for reporting","Утверждено для отчётов"),result.approval.actor,result.approval.at,result.approval.id].join(" · ")));
    if(result.publication)output.append(node("p",[t("Sent for access approval","Передано на согласование доступа"),result.publication.reports,result.publication.id].join(" · ")));
  };
  if(role==="R03")panel.append(button(t("Check Audit delivery","Проверить выдачу Audit"),()=>show("receiveAudit")));
  if(role==="R13")panel.append(button(t("Receive customer decisions","Принять решения заказчика"),()=>show("receiveMonth")));
  if(role==="R05")panel.append(button(t("Approve for reporting","Утвердить для отчётов"),()=>show("approveAudit")),
    button(t("Issue reports for authorization","Выпустить отчёты на согласование"),()=>show("publishAudit")));
  panel.append(button(t("Show receipts","Показать квитанции"),()=>show()),output);
  get("tools").prepend(panel);
}
async function load() {
  const id = ++serial;
  window.onbeforeprint=null;
  project = get("project").value;
  get("records").replaceChildren();
  get("tools").replaceChildren();
  get("notice").textContent = "";
  get("heading").textContent = project || t("Access management","Управление доступом");
  if (!project) return;
  sessionStorage.setItem(sessionKey,project);
  const result = await ask(role === "R17" ? "diagnostics" : "resources");
  if (id !== serial) return;
  riskRefs=new Set(result.risks || []); riskLinks=Object.fromEntries((result.riskLinks || []).map(item => [item.row, item.risk]));
  if(result.rows.some(r=>(r.fields.desk||r.fields.event)==="EPC dispatch")){
    dispatchDesk(id);
    return;
  }
  await viewTools(id, result.rows, result.canSuggest);
  if(id===serial && role==="R17" && result.rows.some(r=>r.fields.event?.startsWith("Health {")))trainingBuilds();
  if(id===serial)for(const row of result.rows.filter(r=>r.fields.source==="Audit / Delivery"))auditTools(row);
  if(id===serial && ["R13","R14"].includes(role)) {
    for(const row of result.rows.filter(r=>r.fields.source==="Handover / Status")){
      const panel=node("details"),output=node("div");
      panel.append(node("summary",t("Handover status","Статусы Handover")+" · "+row.fields.release));
      const show=async action=>{
        const receipt=await ask(action,{ref:row.ref});
        const s=receipt.status;
        output.replaceChildren(node("p",[s.project,s.release,s.edition,s.rows+" "+t("deliveries","поставок")].join(" · ")),
          node("p",t("Technical receipt","Техническое получение")+" · "+s.delivery.recordedAt+" · "+s.delivery.status),
          node("p",t("Customer decision in Handover","Решение заказчика в Handover")+" · "+s.decision.recordedAt+" · "+s.decision.status),
          node("p",t("Hub receipt","Квитанция Hub")+" · "+receipt.at+" · "+receipt.id),
          node("p",t("Training only. No operating approval.","Учебная выдача. Разрешение на эксплуатацию не оформляется.")));
      };
      if(role==="R13")panel.append(button(t("Receive Handover status","Принять статусы Handover"),()=>show("receiveHandover")));
      panel.append(button(t("Show Handover status","Показать статусы Handover"),()=>show("handoverStatus")),output);
      get("tools").prepend(panel);
    }
  }
  if (id===serial && role !== "R17" && result.rows.some(r=>!r.fields.epcCase)) addSupplyTools();
}
async function openMenu() {
  clear();
  labels();
  try { catalog = await post({action:"menu"}); }
  catch { end(); return; }
  generation = catalog.generation;
  pending();
  const selector = get("project");
  selector.replaceChildren(...catalog.projects.map(v => new Option(v,v)));
  selector.hidden = get("pick").hidden = !catalog.projects.length;
  const previous = sessionStorage.getItem(sessionKey);
  if (direct.has("report")) {
    if (!catalog.projects.includes(params.get("project"))) return end();
    project = selector.value = params.get("project");
    selector.disabled = true;
    const record = await ask("viewSource",{id:direct.get("report"),ref:direct.get("ref")});
    if (stopped) return;
    get("heading").textContent = project;
    showRows(record.rows);
    const back = node("a",t("Return to reports","Вернуться к отчётам"));
    back.href="/?lang="+language.value;
    get("tools").append(back);
    return;
  }
  if (catalog.projects.includes(previous)) selector.value = previous;
  await load();
  if (direct.has("view")) await followView("/?project="+encodeURIComponent(params.get("project"))+location.hash,false);
}
get("project").onchange = () => run(load);
language.onchange = () => {
  localStorage.setItem("hub.lang", language.value);
  localStorage.setItem("hub-language", language.value);
  saveAppearance();
  labels();
  if (stopped) return accessNotice();
  if (direct.has("report")) run(openMenu);
  else { pending(); run(load); }
};
get("logout").onclick = async () => {
  end();
  await fetch("/api/logout",{method:"POST", headers:{"Content-Type":"application/json",
    "X-Hub-Account":user,"X-Hub-Role":role}, body:"{}"});
  location.replace("/?lang="+language.value);
};
window.addEventListener("pagehide", clear);
window.addEventListener("pageshow", e => { if (e.persisted) location.reload(); });
async function monitor() {
  if (stopped || !catalog) return;
  try {
    const current = await post({action:"menu"});
    if (generation !== current.generation || (project && !current.projects.includes(project))) return end();
    // A publisher can lose access without changing the recipient's generation.
    if (direct.has("report")) {
      await ask("viewSource",{id:direct.get("report"),ref:direct.get("ref")});
      return;
    }
    const previous = get("saved");
    if (previous?.options.length) {
      const before = Array.from(previous.options, option => option.value);
      const visible = new Set((await ask("views")).views.map(view => view.id));
      if (previous.isConnected && before.some(key => !visible.has(key))) {
        sessionStorage.removeItem(sessionKey+"."+JSON.stringify([project,generation]));
        await load();
      }
    }
  } catch { end(); }
}
setInterval(monitor, 3000);
window.addEventListener("focus", monitor);
run(openMenu);

function deliveryTools(article,row) {
  const {ref,fields}=row;
  const panel=node("details"), log=node("div");
  panel.append(node("summary",t("Submission history","Передача пакета DS")),log);
  article.append(panel);
  const labels={
    submit:["Submit seven registers","Передать семь реестров"],
    check:["Check Audit evidence","Проверить основание Audit"],
    verify:["Record technical review","Записать техническую проверку"],
    release:["Authorize delivery","Разрешить выдачу"],
    deliver:["Present for review","Предъявить на проверку"],
    returned:["Return with a finding","Вернуть с замечанием"],
    accepted:["Record customer acceptance","Зафиксировать приёмку заказчиком"]
  };
  function upload(){
    const input=node("input");input.type="file";input.multiple=true;input.accept=".csv";
    input.setAttribute("aria-label",t("Seven CSV registers","Семь реестров CSV"));
    log.append(input,button(t(...labels.submit),async()=>{
      if(input.files.length!==7) throw Error();
      const files=Object.create(null);
      for(const f of input.files){
        if(!f.name.endsWith(".csv")) throw Error();
        const data=new Uint8Array(await f.arrayBuffer());
        let raw="";
        for(let i=0;i<data.length;i+=8192)raw+=String.fromCharCode(...data.subarray(i,i+8192));
        files[f.name.slice(0,-4)]=btoa(raw);
      }
      await ask("dsSubmit",{ref,files});
      await refresh();
    }));
  }
  async function refresh(){
    if(!panel.open) return;
    log.replaceChildren();
    let trail;
    try { trail=await ask("dsTrail",{ref}); }
    catch(e) {
      if(role!=="R11") throw e;
      upload();return;
    }
    if(!panel.isConnected)return;
    for(const event of trail.events)log.append(node("p",[event.at,employeeTitle(event.role),t(...labels[event.move]),event.basis,event.reason].filter(Boolean).join(" · ")));
    if(["R03","R11","R14"].includes(role))log.append(button(t("Get registers","Получить реестры"),async()=>{
      const data=await ask("dsRead",{ref});
      if(!panel.isConnected)return;
      for(const [name,bytes] of Object.entries(data.files)){
        const a=node("a",name+".csv");
        a.href="data:text/csv;base64,"+bytes;
        a.download=name+".csv";log.append(a,node("br"));
      }
    }));
    if(!trail.next)return;
    const receipt=trail.next==="receipt";
    const basis=node("input"),reason=node("input");
    basis.placeholder=t("Finding or receipt ID","Код замечания или квитанции");
    reason.placeholder=t("Reason","Основание");
    for(const item of [basis,reason])item.setAttribute("aria-label",item.placeholder);
    if(receipt)log.append(basis);
    log.append(reason);
    for(const move of receipt?["returned","accepted"]:[trail.next]){
      log.append(button(t(...labels[move]),async()=>{
        await ask("dsMove",{ref,manifest:fields.manifest,move,step:receipt?5:trail.events.length,
          basis:receipt?basis.value:move==="deliver"?trail.events.at(-1).id:fields.evidence,reason:reason.value});
        await refresh();
      }));
    }
  }
  panel.ontoggle=()=>run(refresh);
}
function decisionTools(article,row) {
  const panel = node("details");
  panel.append(node("summary",t("Decision history","История решений")));
  const log = node("div");
  panel.append(log);
  panel.ontoggle = () => run(async () => {
    if (!panel.open) return;
    const {events} = await ask("decisions",{ref:row.ref});
    log.replaceChildren(...events.map(entry=>node("p",[entry.at,employeeTitle(entry.role),entry.reason,entry.after].join(" · "))));
    const sequence = row.fields.route === "submission" ?
      [["prepare","Prepare","Подготовить"],["technical_decision","Review evidence","Проверить основание"],
       ["approve","Approve","Утвердить"],["accept","Accept","Принять"]] :
      [["edit","Submit","Предъявить"],["review","Review","Проверить"]];
    const command = sequence[events.length];
    if (!command) return;
    const reason = node("input");
    reason.placeholder = t("Reason","Основание"); reason.setAttribute("aria-label",reason.placeholder);
    log.append(reason,button(t(command[1],command[2]),async()=>{
      await ask(command[0],{ref:row.ref,reason:reason.value,step:events.length});
      panel.ontoggle();
    }));
  });
  article.append(panel);
}
// Only current, server-authorized rows can be opened. Never persist a card or its contents.
function studioQueue(rows, list, cardFor, report) {
  const host = node("section");
  host.className = "studio-assignments";
  host.setAttribute("aria-label",t("Assignment queue","Очередь поручений"));
  const queue = node("div"), inspector = node("div");
  queue.className = "studio-queue";
  inspector.className = "studio-inspector";
  inspector.hidden = true;
  host.append(queue,inspector);
  const current = serial;
  let previous;
  function close() {
    inspector.hidden = true;
    inspector.replaceChildren();
    previous?.setAttribute("aria-pressed","false");
    previous?.focus();
    previous = null;
  }
  inspector.onkeydown = e => { if (e.key === "Escape" && !document.querySelector("dialog[open]")) close(); };
  for (const row of rows) {
    const data = displayFields(row.fields);
    const open = node("button");
    open.type = "button";
    open.setAttribute("aria-pressed","false");
    open.append(node("strong",data.originalId || data.id || data.service || data.category || employeeTitle(role)),
      node("span",data.source ? sourceLabel(data.source) : data.event || project),
      node("span",[displayValue("owner",data.owner) || displayValue("recipient",data.recipient),data.due,data.revision].filter(Boolean).join(" · ")),
      node("span",displayValue("status",data.status || data.state) || employeeTitle(role)));
    function show() {
      if (current !== serial || stopped || !open.isConnected) return;
      if (previous === open) return cardFor(row);
      previous?.setAttribute("aria-pressed","false");
      previous = open;
      open.setAttribute("aria-pressed","true");
      const back = node("button",t("Back to queue","К очереди"));
      back.onclick = close;
      inspector.replaceChildren(back,cardFor(row));
      inspector.hidden = false;
      back.focus();
      return cardFor(row);
    }
    open.onclick = () => previous === open ? close() : show();
    if (report && role !== "R17") {
      const item=node("div");
      item.className="report-entry";
      const source=button(t("Open source","Открыть источник"),async()=>{
        const selected=show();
        if (selected) await openRecordSource(selected,row);
      });
      source.className="source-shortcut";
      source.setAttribute("aria-label",source.textContent+" · "+open.firstElementChild.textContent);
      item.append(open,source);
      queue.append(item);
    } else queue.append(open);
  }
  list.replaceChildren(host);
}
function showRows(rows,offset=0,report=false) {
  const list = get("records");
  const visible = rows.slice(offset,offset+24);
  const cards = new Map();
  function cardFor(row) {
    if(!cards.has(row)) cards.set(row,card(row));
    return cards.get(row);
  }
  if (visible.length) studioQueue(visible,list,cardFor,report);
  else list.replaceChildren();
  window.onbeforeprint = () => {
    if (!stopped && list.querySelector(".studio-assignments")) {
      const host = list.firstElementChild;
      const active = host.querySelector("article");
      list.replaceChildren(...visible.map(cardFor));
      window.onafterprint = () => {
        window.onafterprint = null;
        if (stopped || !list.contains(cards.values().next().value)) return;
        if (active) host.querySelector(".studio-inspector").append(active);
        list.replaceChildren(host);
      };
    }
  };
  const prior = get("pages");
  if (prior) prior.remove();
  const pager = node("div"); pager.id = "pages";
  get("notice").textContent = t("Records","Записей")+" · "+rows.length;
  for(const [target,en,ru] of [[offset-24,"Previous","Назад"],[offset+24,"Next","Далее"]]) {
    if(target>=0 && target<rows.length) pager.append(button(t(en,ru),()=>{
      showRows(rows,target,report);
      get("records").scrollIntoView({block:"start"});
    }));
  }
  get("tools").append(pager);
}
async function viewTools(id,rows,canSuggest) {
  const panel = get("tools");
  const bar = node("div"), form=node("div"), chart=node("div");
  bar.className = form.className = "actions"; chart.id = "chart";
  const key = sessionKey+"."+JSON.stringify([project,generation]);
  const control = (tag,code,label) => {
    const e=node(tag);e.id=code;e.setAttribute("aria-label",label);
    if (tag === "input") e.placeholder=label;
    return e;
  };
  const query=control("input","query",t("Exact equipment, tag or document","Точное изделие, тег или документ"));
  query.type="search";
  const epcOnly=rows.length && rows.every(r=>r.fields.epcCase);
  const title=control("input","view-title",t("Personal name","Личное название"));
  const kind=control("select","kind",t("Type","Тип"));
  for(const [value,en,ru] of [["report","Report","Отчёт"],["view","View","Витрина"],["chart","Chart","График"]])
    kind.add(new Option(t(en,ru),value));
  const visual=control("select","visual",t("Display","Отображение"));
  visual.add(new Option(t("Standard","Обычный вид"),"default"));
  visual.add(new Option(t("Heatmap","Тепловая карта"),"heatmap"));
  if(rows.some(row=>row.fields.geometry))visual.add(new Option(t("3D view","Вид 3D"),"spatial"));
  const measures=control("select","measures",t("Measures","Показатели"));
  measures.multiple=true;measures.size=3;
  const choices=["count","answered","unanswered","completeness","validity","linkedRate","unprovenRate","cleanRate","receivedRate",
    "reviewedRate","acceptedRate","returnedRate","readyRate","confirmedRate","fulfilledRate","documentRate",
    "meanAge","useRate","meanResponse","availability","syncRate","backupRate","incidents","syncSuccess",
    "backupSuccess","missingCount","openCount","closedCount","criticalOpen","overdue","needsDecision","actionSet","pendingLate","lateReceipt","lateCompletion",
    "outstanding","ready","deviations","notInspected","inspected","confirmedCount","corrections","unconfirmed",
    "receivedCount","reviewedCount","fulfilledCount","acceptedCount","planned","issuedCount","returnedCount","repeated","newCount","affected","openAtCut",
    "closedAtCut","unknownDue","exceptions","failed","missingAssets","resolved","acceptedToDate","plannedToDate"];
  for (const key of choices) measures.add(new Option(fieldLabel(key),key));
  const cutoff=control("input","as-of",t("As of","На дату"));
  cutoff.type="date"; cutoff.value=new Date().toISOString().slice(0,10);
  const group=control("select","group",t("Group by","Группировать по"));
  const fields = [...new Set(rows.flatMap(r=>Object.keys(r.fields)))].filter(k=>k!=="geometry").sort();
  if (role==="R17") fields.push("category","service","version","month","date","sync","backup","outcome","exchange");
  for (const field of fields) group.add(new Option(fieldLabel(field),field));
  if (fields.includes("status")) group.value="status";
  const constraints=node("div");
  constraints.id="filters";
  const conditions=[];
  let sequence=0;
  const filterFields=role==="R17" ? fields.filter(k=>k!=="event") : fields;
  const candidates=rows.map(({fields})=>displayFields(fields));
  const addFilter=button(t("Add filter","Добавить фильтр"),()=>appendFilter().focus());
  function updateChoices(){
    const used=new Set(conditions.map(c=>c.field.value));
    for (const {field} of conditions) {
      for (const option of field.options) {
        option.disabled=!!option.value && option.value!==field.value && used.has(option.value);
      }
    }
    addFilter.disabled=conditions.length>=filterFields.length;
  }
  function appendFilter(key="",initial=""){
    const suffix=conditions.length ? "-"+(++sequence) : "";
    const field=control("select","filter"+suffix,t("Filter","Фильтр"));
    field.add(new Option(t("All fields","Все поля"),""));
    for (const k of filterFields) field.add(new Option(fieldLabel(k),k));
    field.value=key;
    const value=control("input","filter-value"+suffix,t("Filter value","Значение фильтра"));
    const options=node("datalist");
    options.id="values"+suffix;
    value.setAttribute("list",options.id);
    const row=node("div");
    row.className="actions";
    const condition={field,value,row,options};
    const remove=button(t("Remove filter","Удалить фильтр"),()=>{
      const index=conditions.indexOf(condition);
      invalidateResults();
      conditions.splice(index,1);
      row.remove();
      if(!conditions.length) appendFilter();
      updateChoices();
      conditions[Math.min(index,conditions.length-1)].field.focus();
    });
    function suggestValues(){
      const choices=new Set();
      for(const item of candidates) if(Object.hasOwn(item,field.value)) choices.add(String(item[field.value]));
      options.replaceChildren(...[...choices].sort().map(v=>new Option(displayValue(field.value,v),v)));
      value.disabled=!field.value;
      value.setAttribute("aria-label",t("Filter value","Значение фильтра")+(field.value?" · "+fieldLabel(field.value):""));
    }
    field.onchange=()=>{value.value="";suggestValues();updateChoices();};
    value.value=initial;
    conditions.push(condition);
    row.append(field,value,options,remove);
    constraints.append(row);
    suggestValues();
    updateChoices();
    return field;
  }
  function selection(){
    const filters=Object.create(null);
    for (const {field,value} of conditions){
      const k=field.value;
      if (!k) continue;
      const match=candidates.find(r=>Object.hasOwn(r,k) && String(r[k])===value.value);
      // A legitimate zero-result filter may have no representative with that value.
      const sample=candidates.filter(r=>Object.hasOwn(r,k)).map(r=>r[k]);
      const numeric=sample.length && sample.every(v=>typeof v==="number") && value.value.trim()!=="" &&
        Number.isFinite(Number(value.value));
      filters[k]=match ? match[k] : numeric ? Number(value.value) : value.value;
    }
    return {query:query.value,filters};
  }
  restore({});
  const clearFilters=button(t("Clear filters","Сбросить фильтры"),async()=>{
    restore({});
    if(role!=="R17") await search();
  });
  const saved=control("select","saved",t("Saved views","Сохранённое"));
  saved.addEventListener("change",()=>{
    if(id!==serial)return;
    ++version;
    chart.replaceChildren();
    get("records").replaceChildren();
    get("pages")?.remove();
    window.onbeforeprint=null;
    get("notice").textContent=t("Open the selected report to see its filters and records.",
                                "Откройте выбранный отчёт, чтобы увидеть его фильтры и записи.");
  });
  const list=node("datalist");list.id="keys";query.setAttribute("list","keys");
  let version=0;
  function invalidateResults() {
    if (id!==serial || role==="R17") return;
    ++version;
    get("records").replaceChildren();
    window.onbeforeprint=null;
    get("pages")?.remove();
    chart.replaceChildren();
    get("notice").textContent=t("Run the search to show matching records.","Нажмите «Найти», чтобы показать записи.");
  }
  constraints.addEventListener("input",invalidateResults);
  async function search(){
    const ticket=++version;
    const data = await ask("search",selection());
    if (id!==serial || ticket!==version) return;
    sessionStorage.setItem(key,JSON.stringify(selection()));
    chart.replaceChildren();
    showRows(data.rows);
  }
  query.onkeydown=e=>{if(e.key==="Enter"){e.preventDefault();run(search);}};
  query.oninput=()=>run(async()=>{
    invalidateResults();
    const ticket=++version;
    if (!canSuggest || epcOnly || !query.value) {list.replaceChildren();return;}
    const result=await ask("suggest",{query:query.value});
    if(id===serial && ticket===version) list.replaceChildren(...result.suggestions.map(v=>new Option(v,v)));
  });
  const refresh=async()=>{
    const result=await ask("views");
    for(const option of kind.options) option.disabled=!result.create.includes(option.value);
    if (kind.selectedOptions[0]?.disabled && result.create.length) kind.value=result.create[0];
    form.querySelector("button").disabled = !result.create.length;
    saved.replaceChildren(...result.views.map(v=>new Option((v.issued?t("Issued","Выдано"):t("Personal","Личное"))+
      " · "+v.name+" · "+v.created.slice(0,10),v.id)));
  };
  function restore(spec) {
    query.value=spec.query || "";
    conditions.length=0;
    constraints.replaceChildren();
    for(const [key,val] of Object.entries(spec.filters || {})) appendFilter(key,val);
    if(!conditions.length) appendFilter();
  }
  function periodArgs(){
    const pick=chart.querySelector("#period-cut");
    return pick?.value && pick.dataset.report===saved.value ? {period:pick.value} : {};
  }
  async function open(period="") {
    const ticket=++version;
    const data=await ask("openView",{id:saved.value,...(period?{period}:{})});
    if(id!==serial || ticket!==version) return;
    const spec=data.spec;
    visual.value=spec.visual || "default";
    title.value=spec.name; group.value=spec.group; kind.value=spec.kind;cutoff.value=spec.date;
    for(const opt of measures.options) opt.selected=(spec.measures || []).includes(opt.value);
    restore(spec);
    chart.replaceChildren(node("h2",spec.name+" · "+spec.date),
      node("p",[t("Group by","Группировать по")+" · "+fieldLabel(spec.group),spec.query,
        ...Object.entries(spec.filters).map(([k,v])=>fieldLabel(k)+" · "+displayValue(k,v))].filter(Boolean).join(" / ")));
    if(data.checked && !data.rows.length)chart.append(node("p",t("Checked positions","Проверено позиций")+" · "+data.checked+
        " · "+t("Matching exceptions","Найдено исключений")+" · 0"));
    const savedLink=node("a",t("Report link","Ссылка на отчёт"));
    savedLink.href=reportLink(data.id);
    savedLink.rel="noopener noreferrer";savedLink.target="_blank";
    const tools=node("nav");tools.className="report-controls";
    tools.append(savedLink);chart.append(tools);
    if (data.periods) {
      const label=node("label",t("Observation date","Срез")+" ");
      const pick=control("select","period-cut",t("Observation date","Срез"));
      pick.dataset.report=data.id;
      pick.add(new Option(t("All observations","Все срезы")+" · "+data.periods[0]+" — "+data.periods.at(-1),""));
      for(const date of [...data.periods].reverse()) pick.add(new Option(date,date));
      pick.value=data.period || "";
      pick.onchange=()=>run(async()=>{
        const date=pick.value;
        pick.disabled=true;
        try{await open(date);get("period-cut")?.focus();}
        finally{pick.disabled=false;}
      });
      label.append(pick);tools.append(label);
    }
    if (spec.visual==="heatmap") chart.append(heatmap(data));
    if (spec.visual==="spatial") chart.append(spatialView(data));
    const names=spec.measures || ["count"];
    const maxima=names.map(k=>Math.max(1,...data.groups.map(g=>g.series ? g.series[k].value : g.count)));
    const format=(n,pct)=>n===null ? "—" : pct ? (100*n).toFixed(3).replace(/\.?0+$/,"")+"%" : String(+n.toFixed(2));
    for(const item of [data.overall,...data.groups]) {
      const total=item===data.overall;
      const caption=total?(item.asOf?t("Total as of ","Итого на ")+item.asOf:item.interval?t("Total over ","Итого за ")+item.interval.join(" — "):t("Total","Итого")):spec.group==="age" ?
        fieldLabel("age")+" · "+item.group : displayValue(spec.group,item.group);
      const line=node("div",caption);
      line.className=total?"report-total":"report-group";
      if(spec.kind==="chart" || item.series){
        names.forEach((k,i)=>{
          const m=item.series?.[k] || {value:item.count};
          const label=fieldLabel(k)+" "+format(m.value,m.percent)+(m.denominator?
            " ("+m.numerator+" / "+m.denominator+")":"");
          const part=node("span"," · "+label);
          if(!total && spec.kind==="chart" && !spec.visual && m.value!==null){
            const meter=node("meter");meter.min=0;meter.max=m.percent?1:maxima[i];meter.value=m.value;
            meter.dataset.measure=k;meter.setAttribute("aria-label",caption+" · "+label);part.append(meter);
          }
          line.append(part);
        });
      } else line.append(" · "+item.count);
      if (item.meanAge!=null && !names.includes("meanAge") && (total || spec.group!=="age")) {
        line.append(" · "+fieldLabel("meanAge")+" "+format(item.meanAge,false));
      }
      if(item.series && !total && names.length===1 && names[0]==="count" && spec.kind==="chart" &&
         !["asOf","periodPackage","revision","age","month","date","due","issued","decisionDate","responseDate"].includes(spec.group)){
        const cumulative=node("span"," · "+t("Cumulative","Накоплено")+" "+format(item.cumulative,true));
        cumulative.className="cumulative";line.append(cumulative);
      }
      if(item.series && "pendingLate" in item.totals) {
        for(const key of ["lateReceipt","pendingLate","overdue"]) {
          if(!names.includes(key)) line.append(" · "+fieldLabel(key)+" "+item.totals[key]);
        }
      }
      if(item.series) {
        if (!names.includes("count")) line.append(" · "+fieldLabel("count")+" "+item.count);
        chart.append(line);
        continue;
      }
      for(const [key,value] of Object.entries(item.totals)) {
        if(key!=="milliseconds") line.append(" · "+fieldLabel(key)+" "+value);
      }
      for(const [field,label] of [["completeness",t("Completeness","Полнота")],["validity",t("Validity","Валидность")]]){
        if(item[field]!==null)line.append(" · "+label+" "+(100*item[field]).toFixed(1)+"%");
      }
      for(const [key,ratio] of Object.entries(item.rates)) {
        line.append(" · "+fieldLabel(key)+" "+(100*ratio).toFixed(1)+"%");
      }
      if(item.availability!==null) line.append(" · "+t("Availability","Доступность")+" "+(100*item.availability).toFixed(2)+"%");
      if(item.meanResponse!==null) line.append(" · "+item.meanResponse.toFixed(1)+t(" ms"," мс"));
      if(!total && spec.kind==="chart" && names.length===1 && names[0]==="count" && !["asOf","periodPackage","revision","age","month","date","due"].includes(spec.group)) line.append(" · "+t("Cumulative","Накоплено")+" "+(100*item.cumulative).toFixed(1)+"%");
      chart.append(line);
    }
    if (data.rows.some(r=>r.fields.modelPreview) || (["R05","R08"].includes(role) && data.publisher &&
        data.rows.length && data.rows.every(r=>r.fields.source==="Audit / DS"))) {
      chart.append(button(t("Two-page report","Две страницы отчёта"),async()=>{
        const result=await ask("brief",{id:data.id});
        if(id===serial && ticket===version) brief(chart,result);
      }));
    }
    for(const entry of data.distribution || []) chart.append(node("p",entry.to+" · "+entry.at));
    showRows(data.rows,0,true);
  }
  if (role !== "R17") {
    bar.append(query,list,constraints,addFilter,clearFilters,button(t("Search","Найти"),search),button(t("Export results","Выгрузить выборку"),async()=>{
      const data=await ask("export",selection());
      if(id===serial)download(data,project+"-records");
    }));
    if(epcOnly) bar.lastElementChild.remove();
    const previous = sessionStorage.getItem(key);
    if(previous) restore(JSON.parse(previous));
  }
  if (role==="R17") bar.append(constraints,addFilter,clearFilters);
  const details=node("details");
  details.id="analytics";
  details.append(node("summary",t("Reports, views and charts","Отчёты, витрины и графики")),form);
  const opener=button(t("Open","Открыть"),open);opener.id="open-view";
  form.append(title,kind,visual,group,measures,cutoff,button(t("Save","Сохранить"),async()=>{
    const selected=[...measures.selectedOptions].map(o=>o.value);
    const result=await ask("saveView",{spec:{...selection(),...(visual.value!=="default"?{visual:visual.value}:{}),...(selected.length?{measures:selected}:{}),date:cutoff.value,name:title.value,kind:kind.value,group:group.value}});
    await refresh();saved.value=result.id;await open();
  }),saved,opener,button(t("Export","Выгрузить"),async()=>{
    const data=await ask("exportView",{id:saved.value,...periodArgs()});
    if(id===serial)download(data,project+"-"+data.spec.kind);
  }));
  for(const element of [title,kind,visual,group,measures,cutoff,saved]) {
    const label=node("label"),caption=node("span",element.getAttribute("aria-label"));
    label.className="report-field";
    label.htmlFor=element.id;
    element.before(label);label.append(caption,element);
  }
  sharingTools(form,control,saved,open);
  panel.append(bar,chart);
  showRows(rows);
  if(!epcOnly) await refresh();
  if(id===serial && (query.value || conditions.some(c=>c.field.value))) await search();
  if(!epcOnly && id===serial) {
    panel.insertBefore(details,chart);
    details.open=!!saved.options.length;
  }
}
document.addEventListener("keydown",e=>{
  if (!(e.ctrlKey||e.metaKey) || e.code!=="KeyK" || e.defaultPrevented) return;
  const target=get("query") || document.querySelector("#filters input:enabled") ||
    document.querySelector("#filters select:enabled");
  if (!target || target.closest("[hidden]")) return;
  e.preventDefault();
  target.focus();
  if (target instanceof HTMLInputElement) target.select();
});
