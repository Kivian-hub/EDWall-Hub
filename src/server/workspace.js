const serverText = {
  en: {
    title: "Local services", coordinator: "Coordinator", reader: "Reader", logout: "Sign out",
    revision: "Registry revision", enable: "Register", disable: "Remove", saving: "Awaiting server confirmation…",
    confirmed: "Confirmed operation", refresh: "Refresh catalog", retry: "Retry operation",
    unknown: "Response unavailable. Retry the same operation to recover its receipt.",
    conflict: "The registry changed. Review the refreshed catalog before submitting again.",
    rejected: "The server rejected the operation.", unavailable: "The workspace could not be refreshed."
  },
  ru: {
    title: "Локальные сервисы", coordinator: "Координатор", reader: "Читатель", logout: "Выйти",
    revision: "Ревизия каталога", enable: "Зарегистрировать", disable: "Удалить из каталога", saving: "Ожидается подтверждение сервера…",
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
const st = (key) => serverText[language][key];

async function api(path, body) {
  const response = await fetch("/api/" + path, body === undefined ? {} : {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)
  });
  if (response.status === 401) {
    location.replace("/");
    throw new Error("session expired");
  }
  return response;
}

async function refreshWorkspace() {
  const response = await api("workspace");
  if (!response.ok) throw new Error("workspace unavailable");
  const state = await response.json();
  if (!validate(state.project)) throw new Error("invalid workspace");
  for (const id of moduleIds) {
    if (state.modules.includes(id)) entries.set(id, id + ".html");
    else entries.delete(id);
  }
  active.data = state.project;
  identity.role = state.role;
  identity.transferEnabled = state.transferEnabled;
  identity.baselineEnabled = state.baselineEnabled;
  identity.navigationEnabled = state.navigationEnabled;
  identity.ew02Enabled = state.ew02Enabled;
  identity.ew04Enabled = state.ew04Enabled;
  identity.handoverReceiptsEnabled = state.handoverReceiptsEnabled;
  identity.handoverActivationEnabled = state.handoverActivationEnabled;
  registryRevision = state.revision;
  render();
  syncTransferMap();
  syncBaselineCatalog();
  syncEw02Route();
  syncEw04Route();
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
  header.append(element("h2", st("title")), element("span", identity.user + " · " + st(identity.role)));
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
  actions.append(refresh, control(st("logout"), async () => {
    try {
      if ((await api("logout", {})).ok) location.replace("/");
      else throw new Error("sign-out failed");
    } catch {
      message = "unavailable";
      renderServerPanel(true);
    }
  }));
  const notice = element("div", message ? st(message) + (message === "confirmed" ? " · " + operationId : "") : "", "search");
  notice.setAttribute("role", "status");
  notice.tabIndex = -1;
  panel.replaceChildren(header, actions, notice);
  if (focusStatus) notice.focus();
}

byId("open-file").hidden = true;
byId("projects").disabled = true;
panel.className = "panel server";
panel.hidden = false;
function readSessionPref(key) { try { return sessionStorage.getItem(key); } catch { return null; } }
function writeSessionPref(key, value) { try { sessionStorage.setItem(key, value); } catch {} }
if (!incoming.has("lang")) language = readSessionPref("hub-language") === "ru" ? "ru" : "en";
if (!incoming.has("theme")) theme = readSessionPref("hub-theme") ?? theme;
byId("language").value = language;
setTheme();
render();
renderServerPanel();
syncTransferMap();
syncBaselineCatalog();
refreshRegisteredReceipts();
loadRegisteredDeliveries();
byId("language").addEventListener("change", () => {
  writeSessionPref("hub-language", language);
  renderServerPanel();
  renderTransferMap();
  renderBaselineCatalog();
  renderBaselineNavigation();
  renderRegisteredReceipts();
  renderRegisteredDeliveries();
});
byId("theme").addEventListener("click", () => writeSessionPref("hub-theme", theme));
window.addEventListener("pageshow", (event) => { if (event.persisted) location.reload(); });
