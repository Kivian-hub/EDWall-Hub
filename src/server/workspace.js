const serverText = {
  en: {
    assignmentDenied: "Document access is unavailable. Check your assignment with the coordinator, then refresh the catalog.",
    checking: "Checking access…", reference: "Operation reference",
    title: "Training pages", coordinator: "Coordinator", reader: "Reader", engineer: "Engineer", logout: "Sign out",
    revision: "Registry revision", enable: "Show example", disable: "Hide example", saving: "Awaiting server confirmation…",
    confirmed: "Confirmed operation", refresh: "Refresh catalog", retry: "Retry operation",
    unknown: "Response unavailable. Retry the same operation to recover its receipt.",
    conflict: "The registry changed. Review the refreshed catalog before submitting again.",
    rejected: "The server rejected the operation.", unavailable: "The workspace could not be refreshed."
  },
  ru: {
    assignmentDenied: "Документы недоступны. Уточните назначение у координатора и обновите каталог.",
    checking: "Проверка прав…", reference: "Номер операции",
    title: "Учебные страницы", coordinator: "Координатор", reader: "Читатель", engineer: "Инженер", logout: "Выйти",
    revision: "Ревизия каталога", enable: "Показать пример", disable: "Скрыть пример", saving: "Ожидается подтверждение сервера…",
    confirmed: "Операция подтверждена", refresh: "Обновить каталог", retry: "Повторить операцию",
    unknown: "Ответ недоступен. Повторите ту же операцию, чтобы получить квитанцию.",
    conflict: "Каталог изменился. Проверьте обновлённый состав и повторите действие.",
    rejected: "Сервер отклонил операцию.", unavailable: "Не удалось обновить рабочую область."
  }
};
const panel = byId("server-panel");
const identity = profile.server;
// A server-owned projection, separate from local project examples.
let hubData, hubDialog, hubBusy=false,activeProject="";
function peerStatus(value){
  const health=document.getElementById("project-health");
  if(!health)return;
  const tr=(en,ru)=>language==="ru"?ru:en;
  health.replaceChildren();
  for(const [module,info] of Object.entries(value.peers||{})){
    const state=info.conflict?tr("Revision conflict","Конфликт версий"):
      Date.now()-Date.parse(info.last)>30000?tr("No recent contact","Давно нет связи"):tr("Online","На связи");
    const text=Object.entries(info.received).map(([from,v])=>from+" · "+v).join(", ");
    health.append(element("p",module+" · "+state+" · "+new Date(info.last).toLocaleString()+" · "+tr("Received","Получено")+" "+(text||"—")));
  }
  const ledger=element("details");
  ledger.append(element("summary",tr("Acknowledgements","Подтверждения получения")));
  for(const [to,from,seq,at] of value.receipts||[])ledger.append(element("p",from+" → "+to+" · "+seq+" · "+new Date(at).toLocaleString()));
  health.append(ledger);
}
const shared=document.createElement("section");
shared.id="shared-project";
shared.className="panel block";
shared.hidden=true;
panel.after(shared);

function resetShared() {
  activeProject="";
  hubDialog?.destroy();
  hubDialog=hubData=null;
  shared.hidden=true;
  shared.replaceChildren();
}

function renderShared() {
  if (!identity.sharedProject || !hubData) return;
  const tr=(en,ru)=>language==="ru"?ru:en;
  const {project,scope,sources,history}=hubData;
  const title=element("h2",tr("Shared project","Общий проект")+" · "+project+" · "+scope);
  const line=element("div",undefined,"search");
  const block=element("div",undefined,"search");
  const parts=[title,line,block];
  for(const source of ["Standard","3D","Audit","Handover"]){
    const info=sources[source];
    if(!info) {line.append(element("span",source+" · "+tr("Waiting for data","Ожидание данных")));continue;}
    const item=info.data;
    const value=source==="Audit"?EDWallLinks.rows(item).length:source==="3D"?item.records.length:
      source==="Handover"?item.revision+" · "+item.tags.length:item.revision;
    const label=element("span",source+" · "+value);
    label.title=new Date(info.at).toLocaleString();
    line.append(label);
  }
  if(Object.keys(sources).length) block.append(control(tr("Document links","Связи с документами"),()=>hubDialog.show()));
  if(sources["3D"] || sources.Handover) {
    const input=element("input");
    input.type="search";
    input.placeholder=tr("Find a tag","Найти тег");
    input.setAttribute("aria-label",input.placeholder);
    const output=element("div");
    function findTag(){
      output.replaceChildren();
      const key=input.value.trim();
      if(!key)return;
      const matches=(sources["3D"]?.data.records||[]).filter(r=>r.tag.includes(key)).slice(0,50);
      for(const row of matches)output.append(control([row.tag,row.name,row.class,row.storey].filter(Boolean).join(" · "),()=>hubDialog?.show(row.tag)));
      const tags=(sources.Handover?.data.tags||[]).filter(t=>t.includes(key)).slice(0,50);
      if(tags.length)output.append(element("p","Handover · "+tags.join(", ")));
      if(!matches.length&&!tags.length)output.append(element("p",tr("No matching tags","Совпадений нет")));
    }
    input.oninput=findTag;
    block.append(input);
    parts.push(output);
  }
  const log=element("details");
  log.append(element("summary",tr("Exchange history","История обмена")));
  for(const [source,version,at] of history)log.append(element("p",source+" · "+tr("Version ","Версия ")+version+" · "+new Date(at).toLocaleString()));
  const picker=element("select");
  for(const entry of hubData.catalog)picker.append(new Option(entry.project+" · "+entry.scope,entry.id));
  picker.value=hubData.id;
  picker.setAttribute("aria-label",tr("Project","Проект"));
  function switchTo(key){
    activeProject=key;
    hubDialog?.destroy();hubDialog=hubData=null;
    shared.replaceChildren();loadShared();
  }
  picker.onchange=()=>switchTo(picker.value);
  parts.unshift(picker);
  const network=element("details"),health=element("div");
  network.append(element("summary",tr("Delivery and connections","Доставка и подключения")),health);
  health.id="project-health";
  parts.push(network);
  if(identity.role==="coordinator"){
    const actions=element("div",undefined,"search"),notice=element("p");
    network.append(actions,notice);
    const input=(en,ru,value="")=>{
      const field=element("input");field.placeholder=tr(en,ru);field.setAttribute("aria-label",field.placeholder);
      field.value=value;return field;
    };
    async function manage(values){
      notice.textContent="";
      const id=hubData.id;
      try{
        const r=await api("shared-project",{...values,...(values.action==="create"?{}:{id})});
        if(!r.ok)throw Error();
        const reply=await r.json();
        if(hubData?.id!==id)return;
        if(values.action==="connection"){
          const a=element("a");a.download="connection.json";
          const url=URL.createObjectURL(new Blob([JSON.stringify(reply)],{type:"application/json"}));
          a.href=url;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
          notice.textContent=tr("Keep this private file with the selected service only.","Храните закрытый файл только у выбранной службы.");
        }else if(values.action==="backup"){
          notice.textContent=tr("Hub backup","Копия Hub")+" · "+reply.filename+" · SHA-256 "+reply.sha256;
        }else switchTo(reply.id);
      }catch{notice.textContent=values.action==="endpoint"
        ? tr("Use a local address or an HTTPS service approved by the administrator.",
             "Укажите локальный адрес или HTTPS-адрес службы, разрешённой администратором.")
        : tr("Check the project, user and connection settings.","Проверьте проект, пользователя и настройки подключения.");}
    }
    actions.append(control(tr("Back up Hub","Создать копию Hub"),()=>manage({action:"backup"})));
    if(hubData.readers){
      const user=input("Reader login","Логин читателя");
      actions.append(user,control(tr("Allow full project access","Открыть весь проект"),()=>manage({action:"grant",entireProject:true,user:user.value.trim()})));
      for(const account of hubData.readers)actions.append(control(tr("Revoke access","Отозвать доступ")+" · "+account,()=>manage({action:"revoke",user:account})));
    }
    if(hubData.readers&&!hubData.primary){
      const client=element("select");
      for(const m of ["Audit","Standard","3D","Handover"])client.append(new Option(m,m));
      actions.append(client,control(tr("Download private connection","Скачать закрытый файл подключения"),()=>manage({action:"connection",module:client.value})));
    }
    const module=element("select"),url=input("Project service address","Адрес службы проекта");
    for(const m of ["Audit","Handover","3D","Standard"])module.append(new Option(m,m));
    module.onchange=()=>{url.value=hubData.endpoints?.[module.value]||"";};module.onchange();
    const routes=element("div",undefined,"search");
    routes.append(module,url,control(tr("Save project address","Сохранить адрес проекта"),()=>manage({
      action:"endpoint",module:module.value,url:url.value.trim()})));
    network.append(element("p",tr("List this project in the selected service. Users sign in to each project separately.",
      "Показывать проект в выбранной службе. Доступ к каждому проекту проверяется отдельно.")),routes);
    const office=element("details"),fields=element("div",undefined,"search");
    office.append(element("summary",tr("Connect a project","Подключить проект")),fields);
    const project=input("Project name","Название проекта"),scope=input("Scope","Область"),
          model=input("3D workspace","Рабочая область 3D"),standard=input("Standard project key","Ключ проекта Standard"),
          host=input("HTTPS host for remote services","Узел HTTPS для удалённых служб"),port=input("HTTPS port","Порт HTTPS","443");
    fields.append(project,scope,model,standard,host,port,control(tr("Create project","Создать проект"),()=>manage({
      action:"create",project:project.value.trim(),scope:scope.value.trim(),model:model.value.trim(),
      standard:standard.value.trim(),host:host.value.trim(),port:Number(port.value)})));
    office.append(element("p",tr("Leave the host blank for local services. Remote services require an HTTPS gateway.",
      "Для локальных служб оставьте узел пустым. Для удалённых служб нужен шлюз HTTPS.")));
    network.append(office);
  }

  parts.push(log);
  shared.replaceChildren(...parts);
  shared.hidden=false;
}

async function loadShared() {
  if(hubBusy||!identity.sharedProject||!["reader","coordinator"].includes(identity.role))return;
  const generation=accountGeneration;
  hubBusy=true;
  try{
    const key=activeProject;
    const r=await api("shared-project?project="+encodeURIComponent(key)+"&since="+(hubData?.revision??""));
    if(!r.ok)throw Error();
    const value=await r.json();
    if(generation!==accountGeneration||key!==activeProject)return;
    if(!value.sources){peerStatus(value);return;}
    if(value.sources.Audit)EDWallLinks.validate(value.sources.Audit.data);
    const changed=hubData?.sources.Audit?.version!==value.sources.Audit?.version;
    hubData=value;
    hubDialog??=EDWallLinks.mount({module:"Hub",sources:()=>hubData.sources,get:()=>hubData?.sources.Audit?.data||EDWallLinks.empty(hubData.project),
      readOnly:true,connected:true,language:()=>language});
    if(changed)hubDialog.refresh();
    renderShared();peerStatus(value);
  } catch {
    if(generation===accountGeneration){
      resetShared();
      shared.hidden=false;
      shared.textContent=language==="ru"?"Данные проекта временно недоступны":"Project data temporarily unavailable";
    }
  } finally{hubBusy=false;}
}

let registryRevision = identity.revision;
let requestInFlight = false;
let pendingOperation = null;
let message = "";
let operationId = "";
let latestReference = "";
let accountGeneration = 0;
const st = (key) => serverText[language][key];

function clearAccountViews() {
  resetShared();
  accountGeneration++;
  closeSupport();
  identity.user = "";
  identity.organization = null;
  identity.role = "checking";
  identity.handoverReceiptsEnabled = false;
  identity.handoverActivationEnabled = false;
  identity.assignmentsEnabled = false;
  assignmentScope = undefined;
  if (identity.transferEnabled || exchangeView) exchangeDenied();
  activationChecks.clear();
  registeredReceiptView = undefined;
  deliveryRows = [];
  deliveryStates = {};
  taskView = {version:1, filter:"all", first:"action"};
  taskMessage = "";
  identity.baselineEnabled = identity.navigationEnabled = false;
  identity.ew02Enabled = identity.ew04Enabled = false;
  baselineView = baselineDetail = undefined;
  baselineMessage = baselineDiagnostic = "";
  ew02Data = ew04Data = null;
  ew02Message = ew04Message = "";
  navState = undefined;
  pendingOperation = null;
  operationId = message = latestReference = "";
  renderRegisteredReceipts();
  renderRegisteredDeliveries();
  renderTasks();
  renderTransferMap();
  renderBaselineNavigation();
  renderBaselineCatalog();
  renderEw02();
  renderEw04();
  renderServerPanel();
}

function accountHeaders() {
  return {"X-Hub-Account":identity.user,"X-Hub-Role":identity.role,
          "X-Hub-Organization":encodeURIComponent(identity.organization || "")};
}

async function api(path, body) {
  const generation = accountGeneration;
  const headers = path !== "workspace" ? accountHeaders() : {};
  const response = await fetch("/api/" + path, body === undefined ? {headers} : {
    method: "POST", headers: {...headers,"Content-Type": "application/json"}, body: JSON.stringify(body)
  });
  if (generation !== accountGeneration) throw new Error("Account changed");
  const reference = response.headers.get("X-Hub-Reference");
  if (reference && /^[0-9]{16}$/.test(reference)) {
    latestReference = reference;
    showSupportReference();
  }
  if (response.status === 403) {
    // Role change in a live tab. Clear every projection, including the other panel.
    clearAccountViews();
    try {
      const updated = await api("workspace");
      if (!updated.ok) throw Error("Account unavailable");
      const state = await updated.json();
      identity.user = state.user;
      identity.role = state.role;
      identity.organization = state.organization;
    } catch { message = "unavailable"; }
    renderServerPanel();
  }
  if (response.status === 401) {
    closeSupport();
    location.reload();
    throw new Error("session expired");
  }
  return response;
}

async function refreshWorkspace() {
  const response = await api("workspace");
  if (!response.ok) throw new Error("workspace unavailable");
  const state = await response.json();
  if (!validate(state.project)) throw new Error("invalid workspace");
  const changed = identity.user !== state.user || identity.role !== state.role || identity.organization !== state.organization ||
                  identity.assignmentsEnabled !== state.assignmentsEnabled;
  if (changed) clearAccountViews();
  if (navState && registryRevision !== state.revision) {
    navState = undefined;
    renderBaselineNavigation();
  }
  for (const id of moduleIds) {
    if (state.modules.includes(id)) entries.set(id, id + ".html");
    else entries.delete(id);
  }
  active.data = state.project;
  identity.user = state.user;
  identity.role = state.role;
  identity.organization = state.organization;
  identity.transferEnabled = state.transferEnabled;
  identity.baselineEnabled = state.baselineEnabled;
  identity.navigationEnabled = state.navigationEnabled;
  identity.ew02Enabled = state.ew02Enabled;
  identity.ew04Enabled = state.ew04Enabled;
  identity.handoverReceiptsEnabled = state.handoverReceiptsEnabled;
  identity.handoverActivationEnabled = state.handoverActivationEnabled;
  identity.assignmentsEnabled = state.assignmentsEnabled;
  registryRevision = state.revision;
  render();
  syncTransferMap();
  syncBaselineCatalog();
  syncEw02Route();
  syncEw04Route();
  if (changed) loadTaskView();
  refreshRegisteredReceipts();
  loadRegisteredDeliveries();
}

async function sendRegistration() {
  requestInFlight = true;
  message = "saving";
  renderServerPanel();
  try {
    const response = await api("registry", pendingOperation);
    if (response.status === 409) {
      pendingOperation = null;
      message = "conflict";
      await refreshWorkspace();
    } else if (response.ok) {
      const receipt = await response.json();
      operationId = receipt.operation;
      await refreshWorkspace();
      pendingOperation = null;
      message = "confirmed";
    } else if (response.status < 500) {
      pendingOperation = null;
      message = "rejected";
    } else {
      message = "unknown";
    }
  } catch {
    message = pendingOperation ? "unknown" : "unavailable";
  } finally {
    requestInFlight = false;
    renderServerPanel(true);
  }
}

function renderServerPanel(focusStatus = false) {
  const header = element("div", undefined, "panel-head");
  header.append(element("h2", st("title")), element("span", [identity.organization,identity.user,st(identity.role)].filter(Boolean).join(" · ")));
  const actions = element("div", undefined, "search");
  actions.append(element("span", st("revision") + " " + registryRevision, "mono"));
  if (identity.role === "coordinator") {
    for (const id of moduleIds) {
      const enabled = !entries.has(id);
      const button = control(st(enabled ? "enable" : "disable") + " · " + id, () => {
        pendingOperation = {operation: crypto.randomUUID(), module: id, enabled, revision: registryRevision};
        operationId = "";
        sendRegistration();
      });
      button.disabled = requestInFlight || Boolean(pendingOperation);
      actions.append(button);
    }
  }
  if (pendingOperation && !requestInFlight) actions.append(control(st("retry"), sendRegistration));
  const refresh = control(st("refresh"), async () => {
    requestInFlight = true;
    renderServerPanel();
    try {
      await refreshWorkspace();
      message = pendingOperation ? "unknown" : "";
    } catch {
      message = "unavailable";
    } finally {
      requestInFlight = false;
      renderServerPanel(true);
    }
  });
  refresh.disabled = requestInFlight;
  const support = control(supportLabel("title"), openSupport);
  support.id = "open-support";
  support.setAttribute("aria-haspopup", "dialog");
  support.disabled = !identity.user;
  actions.append(refresh, support, control(st("logout"), async () => {
    closeSupport();
    try {
      if ((await api("logout", {})).ok) location.replace("/");
      else throw new Error("sign-out failed");
    } catch {
      message = "unavailable";
      renderServerPanel(true);
    }
  }));
  const reference = element("span", "", "small");
  reference.id = "recent-reference";
  reference.setAttribute("role", "status");
  actions.append(reference);
  const restricted = identity.role === "engineer" && !identity.assignmentsEnabled;
  const notice = element("div", restricted ? st("assignmentDenied") : message ? st(message) : "", "search");
  if (message === "confirmed" && operationId) {
    const ref = element("details");
    ref.append(element("summary",st("reference")),element("code",operationId));
    notice.append(ref);
  }
  notice.setAttribute("role", "status");
  notice.tabIndex = -1;
  panel.replaceChildren(header, actions, notice);
  if(identity.sharedProject)renderShared();
  showSupportReference();
  if (focusStatus) notice.focus();
}

function showSupportReference() {
  const line = byId("recent-reference");
  if (!line) return;
  line.hidden = !latestReference;
  line.textContent = latestReference ? supportLabel("recent") + " · " + latestReference : "";
}

byId("open-file").hidden = true;
byId("projects").disabled = true;
panel.className = "panel server";
panel.hidden = false;
function readSessionPref(key) { try { return sessionStorage.getItem(key); } catch { return null; } }
function writeSessionPref(key, value) { try { sessionStorage.setItem(key, value); } catch {} }
if (!incoming.has("lang")) language = readSessionPref("hub-language") === "ru" ? "ru" : "en";
byId("language").value = language;
render();
renderServerPanel();
syncTransferMap();
syncBaselineCatalog();
loadTaskView();
refreshRegisteredReceipts();
loadRegisteredDeliveries();
byId("language").addEventListener("change", () => {
  closeSupport();
  writeSessionPref("hub-language", language);
  renderServerPanel();
  renderTransferMap();
  renderBaselineCatalog();
  renderBaselineNavigation();
  renderRegisteredReceipts();
  renderRegisteredDeliveries();
});
window.addEventListener("pageshow", (event) => { if (event.persisted) location.reload(); });

if(identity.sharedProject){
  loadShared();
  setInterval(()=>{if(!document.hidden)loadShared();},4000);
}
