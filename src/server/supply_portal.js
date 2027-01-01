"use strict";
const $ = id => document.getElementById(id);
const site = document.body.dataset.site;
let me, busy = false, sequence = 0, snapshot;
const names = {selection:"Исходные записи", analytics:"Аналитика", snapshots:"Состояние на дату",
  positions:"Позиции", questions:"Запросы", obligations:"Обязательства", terms:"Условия",
  packages:"Пакеты", submission:"Передача", incoming:"Поступления", contractor:"Подрядчик",
  unverified:"Ожидают подтверждения", deviations:"Отклонения", result:"Результат", actions:"Действия",
  supplier:"Поставщик", equipment:"Оборудование", row:"Строка", eq:"Оборудование", tag:"Тег",
  due:"Срок", serial:"Серийный номер", checked:"Проверено", received:"Получено", accepted:"Принято",
  date:"Дата", model:"Модель", owner:"Ответственный", events:"Записи", open:"Открыто", late:"Просрочено",
  returnHistory:"История возвратов", contract:"Договор", code:"Код", items:"Строки", actor:"Сотрудник",
  project:"Проект", monthly:"По месяцам", releases:"Редакции", comments:"Замечания",
  responses:"Ответы", fulfilled:"Исполнено", confirmed:"Подтверждено", request:"Запрос", evidence:"Основание"};
const errors = {ACCESS_DENIED:"Нет доступа к этому действию", MODULE_DISABLED:"Работа с поставками отключена",
  PROJECT_MISMATCH:"Другой проект или источник", DIGEST_MISMATCH:"Изменился состав или содержимое файлов",
  INVALID_REQUEST:"Проверьте введённые данные", SCOPE_MISMATCH:"Идентификатор не совпадает",
  STATE_CONFLICT:"Состояние изменилось. Обновите задания", FILE_UNAVAILABLE:"Проверьте доступность файла"};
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
  for (const h of headings) header.append(el("th",names[h] || h,{scope:"col"}));
  const body = t.createTBody();
  for (const values of records) {
    const row = body.insertRow();
    for (const value of values) {
      const cell = row.insertCell();
      if (value instanceof Node) cell.append(value);
      else if (value && typeof value === "object") {
        const more = el("details");
        more.append(el("summary", "Открыть"), el("pre",JSON.stringify(value,null,2)));
        cell.append(more);
      } else cell.textContent = typeof value === "boolean" ? (value ? "Да" : "Нет") : value ?? "—";
    }
  }
  wrapper.append(t);
  return wrapper;
}
function describe(root, object) {
  const general = [], children = [];
  for (const [key, value] of Object.entries(object || {})) {
    if (value && typeof value === "object") children.push([key,value]);
    else general.push([names[key] || key,value]);
  }
  if (general.length) root.append(table(["Поле","Значение"],general));
  for (const [key,values] of children) {
    const title = names[key] || key;
    if (!Array.isArray(values)) {
      if (Object.keys(values).length) {
        root.append(el("h3",title));
        describe(root,values);
      }
    } else {
      root.append(el("h3",title+" · "+values.length));
      if (!values.length) continue;
      if (values.every(x=>x && typeof x==="object" && !Array.isArray(x))) {
        const cols = [...new Set(values.flatMap(x=>Object.keys(x)))];
        root.append(table(cols,values.map(x=>cols.map(c=>x[c]))));
      } else root.append(table([title],values.map(v=>[v])));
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
  state("Выполняется действие…");
  $("status").dataset.action = "";
  try {
    await run();
    state(title+" · Готово");
  } catch (error) {
    if (me) await verify();
    state(errors[error.message] || "Не удалось выполнить действие",error.message);
  } finally {
    busy = false;
    $("status").dataset.action = id;
    $("status").dataset.seq = String(++sequence);
  }
}
function keys(accounts) {
  const box = $("keys");
  if (!accounts || !Object.keys(accounts).length) return;
  box.hidden = false;
  box.replaceChildren(el("h2","Передайте данные каждому сотруднику отдельно. После закрытия их нельзя открыть повторно."),
    table(["Сотрудник","Одноразовая выдача пароля"],Object.entries(accounts)),button("forget","Закрыть",()=>{
      box.hidden=true; box.replaceChildren();
    }));
}
function signIn() {
  me=null;
  snapshot=null;
  for (const id of ["who","keys","desk","gate","results"]) $(id).replaceChildren();
  $("leave").hidden=$("keys").hidden=true;
  if (document.body.dataset.enroll==="yes") {
    const a=block($("gate"),"Регистрация проекта · Согласованные запросы Handover");
    a.append(field("Код регистрации",input("code","","password")),field("Архив запросов",input("requests","","file")),
      button("enroll","Зарегистрировать",async()=>{
        const result=await call("enroll",{code:$("code").value,file:await readFile("requests")});
        document.body.dataset.enroll="no";
        signIn();
        keys(result.accounts);
      },true));
    return;
  }
  const a=block($("gate"),"Вход в работу с поставками");
  a.append(field("Сотрудник",input("name")),field("Пароль",input("password","","password")),
    button("login","Войти",async()=>{
      const password=$("password").value;
      $("password").value="";
      me=await call("login",{name:$("name").value,password});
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
      state("Сеанс завершён. Войдите снова","ACCESS_DENIED");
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
  area.append(field("Выбрать все",all));
  return {boxes,selected:()=>items.filter((_,i)=>boxes[i].checked)};
}
function show(title,data) {
  $("results").replaceChildren();
  const view=block($("results"),title);
  view.id="view";
  view.append(button("saveResult","Сохранить результат",()=>save(me.actor+"-result.json",data)));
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
  const area = block(root,me.manager ? "Полномочия сотрудников" : "Согласованные назначения");
  const g=group(area,"staff",s.roster.map(x=>x.name));
  const cmd=(action,title)=>button(action,title,()=>execute(title,action,{people:g.selected(),
    epochs:Object.fromEntries(s.roster.map(x=>[x.name,x.epoch]))}));
  if (me.manager) area.append(cmd("grant","Согласовать доступ"),cmd("revoke","Согласовать отзыв"));
  else {
    area.append(cmd("apply","Применить назначения"));
    if (s.pending) area.append(button("applyAvailability",s.pending.enabled ? "Включить модуль" : "Отключить модуль",
      ()=>execute("Доступность","applyAvailability")));
  }
  area.append(table(["Выбор","Сотрудник","Область","Задания","Доступ","Версия","Ожидает"],
    s.roster.map((x,i)=>[g.boxes[i],x.name,x.scope,x.tasks,x.active,x.epoch,x.request])));
  if (!me.enabled) return;
  const owner=block(root,"Решения владельца по ключам оборудования");
  if (s.owner) {
    describe(owner,s.owner);
    if (me.admin && !s.owner.operator)
      owner.append(button("applyOwner","Применить решение",()=>execute("Назначение","applyOwner",{digest:s.owner.sha256})));
  } else if (me.manager) owner.append(field("Архив решений",input("review","","file")),
    field("Контрольная сумма SHA-256",input("digest")),button("approveOwner","Согласовать архив",async()=>
      execute("Архив","approveOwner",{digest:$("digest").value,file:await readFile("review")})));
}

function mail(root,q) {
  for(const [kind,records,title] of [["issue",q.issued.filter(x=>!x.event),"Замечания к передаче"],
    ["receive",q.available,"Входящие замечания"]]) {
    if (!records.length) continue;
    const a=block(root,title+" · "+records.length),g=group(a,kind,records.map(x=>x.key));
    if (kind==="issue" && !q.report) a.append(" Сначала проверьте исходные записи и сохраните проверку.");
    else a.append(button(kind,kind==="issue" ? "Передать выбранные" : "Принять и открыть",
      ()=>execute(title,kind,{keys:g.selected()}),true));
    a.append(table(["Выбор","Номер",kind==="issue" ? "Адресат" : "Отправитель","Содержание"],
      records.map((x,i)=>[g.boxes[i],x.key,x.sender||x.recipient,x.record])));
  }
  for (const [items,title] of [[q.received,"Принято"],[q.issued.filter(x=>x.event),"Передано"]]) {
    if (!items.length) continue;
    const a=block(root,title+" · "+items.length);
    a.append(table(["Номер","Корреспондент","Прочитано","Основание","Квитанция"],
      items.map(x=>[x.key,x.sender||x.recipient,x.read??true,x.record,x.event])));
  }
}
function reports(root,q) {
  if(q.panel==="inbox") return;
  const a=block(root,"Проверка источников · "+q.panel);
  a.append(field("Проект",input("project",site)),field("Область",input("panel",q.panel)),
           field("Номер оборудования",input("equipment")));
  for(const [action,title] of Object.entries({open:"Открыть",search:"Найти",inspect:"Сохранить проверку",
    export:"Выгрузить данные",...(q.report?{reopen:"Повторно открыть проверку"}:{})})) {
    a.append(button(action,title,async()=>{
      const report=await call(action,{project:$("project").value,panel:$("panel").value,equipment:$("equipment").value});
      if(action==="export")save(me.actor+"-report.json",report);
      if(action==="inspect")await refresh();
      show(title,report);
    },action==="inspect"));
  }
}
function corrections(root,q,role) {
  if(role==="R09" && !q.owner) {
    const a=block(root,"Заключение по замечаниям EAM");
    a.append(field("Архив владельца",input("review","","file")),button("receiveOwner","Принять решения",
      async()=>execute("Решения","receiveOwner",{file:await readFile("review")})));
  }
  if(["R09","R10"].includes(role)) {
    const stages=[["submit","R10","Передать паспорт 00"],["return","R09","Вернуть паспорт с замечанием"],
      ["correct","R10","Передать исправление 01"],["check","R09","Проверить редакцию 01"]];
    const next=stages[q.archive.length];
    const a=block(root,"Паспорт через автономный канал · "+q.archive.length+" / 4");
    if (next && next[1]===role) a.append(button("history-"+next[0],next[2],()=>execute(next[2],"history",{step:next[0]})));
  }
  if (["R09","R11"].includes(role)) {
    const a=block(root,"Ведомость подрядчика · "+q.contractor.length+" / 2");
    const step=role==="R11" ? "submit":"recheck";
    if(q.contractor.length===(step==="submit"?0:1))
      a.append(field("Подрядчик",input("contractor","A")),button("contract-"+step,step==="submit"?"Выпустить исправление":"Сверить исправление",
        ()=>execute("Ведомость","contractor",{step,contractor:$("contractor").value})));
  }
  const titles={request:"Запросить новую редакцию",vendor:"Выпустить исправленные паспорта",
    site:"Передать результаты замеров",engineering:"Сверить документы с замерами",
    asset:"Подтвердить ключи оборудования",recheck:"Повторно проверить поставку",terms:"Проверить обязательства"};
  for (const [step,title] of Object.entries(titles)) {
    const rows=q.positions.filter(x=>x.actions.includes(step));
    if (!rows.length) continue;
    const a=block(root,title+" · "+rows.length);
    const g=group(a,step,rows.map(x=>x.row));
    if(step==="asset") a.append(button("assetKeys","Загрузить ключи владельца",async()=>{
      const keys=await call("assetKeys");
      rows.forEach(x=>{ $("key-"+x.row).value=keys[x.row]; });
    }));
    a.append(button("stage-"+step,title,()=>{
      const ids=g.selected(),fields={rows:ids,step};
      if(step==="asset") fields.asset=Object.fromEntries(ids.map(id=>[id,$("key-"+id).value]));
      return execute(title,"revision",fields);
    },true));
    a.append(table(["Выбор","Строка","Тег","Оборудование","Серия","Основания",step==="asset"?"Ключ":"Файлы"],
      rows.map((x,i)=>{
        const files=el("div");
        for (const bundle of Object.values(x.files || {})) {
          for(const name of Object.keys(bundle)) {
            files.append(button("doc-"+x.row+"-"+files.childElementCount,name.split("/").pop(),
              ()=>execute("Документ","document",{row:x.row,name},false)));
          }
        }
        return [g.boxes[i],x.row,x.tag,x.equipment,x.serial||x.contract,x.measurements||x.obligations||x.steps,
          step==="asset" ? input("key-"+x.row) : files];
      })));
  }
  if (q.positions.length) {
    const a=block(root,"Журнал исправлений · "+q.positions.length);
    a.append(table(["Строка","Тег","Этапы","Текущие действия"],q.positions.map(x=>
      [x.row,x.tag,x.steps,x.actions.map(s=>titles[s]).join(", ")])));
  }
  if(role==="R09" && q.owner){
    const a=block(root,"Подготовка к нормоконтролю");
    if (!q.operations) a.append(button("operations","Передать эксплуатационные документы",()=>execute("Документы","operations")));
    else if (!q.assembled) a.append(button("assemble","Подготовить комплект для Audit",()=>execute("Комплект","assemble")));
    else a.append(button("audit","Скачать комплект для Audit",()=>execute("Комплект","audit",{},false)));
  }
  if(q.outgoing.length || q.incoming.length) {
    const a=block(root,"Передача результата следующему сотруднику");
    if(q.outgoing.length) a.append(button("result","Проверить результат",()=>execute("Итоги","result",{},false)));
    for(const recipient of q.outgoing)
      a.append(button("to-"+recipient,"Передать "+recipient,()=>execute("Передача","transfer",{recipient})));
    for(const sender of q.incoming)
      a.append(button("from-"+sender,"Прочитать от "+sender,()=>execute("Приём","readResult",{sender})));
  }
}
async function refresh() {
  const root=$("desk"), role=me.actor.slice(site.length+1);
  const nav=el("nav");
  $("results").replaceChildren();
  root.replaceChildren(nav);
  snapshot=null;
  nav.append(button("refresh","Обновить задания",async()=>{me=await call("identity");await refresh();}));
  if(role==="R05") nav.append(button("availability",me.enabled ? "Запросить отключение" : "Запросить включение",
    ()=>execute("Доступность","availability",{enabled:!me.enabled})));
  if(!me.enabled) nav.append(el("strong","Модуль отключён"));
  if(me.admin || me.manager) {
    snapshot=await call("roster");
    management(root,snapshot);
  } else if(me.enabled) {
    snapshot=await call("queue");
    reports(root,snapshot);
    mail(root,snapshot);
    if(role==="R15") nav.append(button("cases","Выгрузить замечания EAM",()=>execute("Замечания","cases",{},false)));
    corrections(root,snapshot,role);
  }
  if(snapshot) nav.append(button("saveQueue","Сохранить журнал",()=>save(me.actor+"-journal.json",snapshot)));
}
$("leave").onclick=()=>perform("leave","Выход",async()=>{await call("logout");signIn();});
$("theme").onclick=()=>document.documentElement.classList.toggle("dark");
signIn();
setInterval(()=>{if(me&&!busy)verify();},2500);
