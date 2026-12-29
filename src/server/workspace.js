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
let registryRevision = identity.revision;
let requestInFlight = false;
let pendingOperation = null;
let message = "";
let operationId = "";
let latestReference = "";
let accountGeneration = 0;
const st = (key) => serverText[language][key];

function clearAccountViews() {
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
