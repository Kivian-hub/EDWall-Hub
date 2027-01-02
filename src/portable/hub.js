const byId = (id) => document.getElementById(id);
const profile = JSON.parse(byId("profile").textContent);
const entries = new Map(profile.modules.filter((name) => moduleIds.has(name)).map((name) => [name, name + ".html"]));
// Only the trusted build profile can supply launch targets. Project JSON cannot.
const applications = new Map(Object.entries(profile.applications ?? {}));
const hasDemo = (module) => module.demoEntry && entries.has(module.id);
const appChecks = new Map();
let appSelection, checkingApps = false, otherFolder = false;
const blockedApp = id => checkingApps || appChecks.get(id) !== "correctApp";
const appNotice = id => checkingApps ? "verificationBusy" : appChecks.get(id) ?? "notChecked";
const hasEntry = module => applications.size ? applications.has(module.id) && !blockedApp(module.id) : hasDemo(module);

// File pages cannot read arbitrary paths. Request only the Apps directory.
// Prefer a live directory handle. A folder input supplies read-only snapshots.
async function appFileState(app, selection) {
  try {
    let file;
    if (selection.directory) {
      const parts = app.entry.split("/").slice(1);
      const name = parts.pop();
      let folder = selection.directory;
      for (const part of parts) folder = await folder.getDirectoryHandle(part);
      file = await (await folder.getFileHandle(name)).getFile();
    } else file = selection.files.get(app.entry);
    if (file === undefined) return "missingApp";
    if (!file || file.size !== app.bytes) return "wrongApp";
    const hash = await crypto.subtle.digest("SHA-256", await file.arrayBuffer());
    const value = Array.from(new Uint8Array(hash), n => n.toString(16).padStart(2, "0")).join("");
    return value === app.sha256 ? "correctApp" : "wrongApp";
  } catch (error) {
    return error.name === "NotFoundError" ? "missingApp" : "unreadableApp";
  }
}

function paintChecks(focus) {
  if (recovering) return;
  renderCatalog();
  // A source card keeps its original row, filter, buttons and active return port.
  if (!active.provenance) renderSearch();
  else {
    for (const button of document.querySelectorAll("#results [data-locate=Standard]")) {
      const note = button.parentElement.querySelector("[role=status]");
      if (note.dataset.files) note.textContent = blockedApp("Standard") ? tr(appNotice("Standard")) : "";
    }
  }
  if (focus) byId("apps-status").focus();
}

async function checkAppFiles(selection) {
  if (checkingApps) return;
  const changed = selection !== appSelection;
  if (changed) {
    otherFolder = false;
    checkingApps = true;
    appSelection = selection;
    paintChecks(false);
  }
  const results = new Map();
  for (const [id,app] of applications) {
    results.set(id,await appFileState(app,selection));
    if (appSelection !== selection) return;
  }
  checkingApps = false;
  const update = [...results].some(([id,state]) => appChecks.get(id) !== state);
  for (const [id,state] of results) appChecks.set(id,state);
  if (changed || update) paintChecks(changed);
}

async function confirmLaunch(id) {
  if (blockedApp(id)) return false;
  const selection = appSelection;
  const state = await appFileState(applications.get(id),selection);
  if (appSelection !== selection || checkingApps) return false;
  if (state === "correctApp") return !blockedApp(id);
  appChecks.set(id,state);
  paintChecks(true);
  return false;
}

if (applications.size && [...applications.values()].every(app => /^[0-9a-f]{64}$/.test(app.sha256) &&
    Number.isSafeInteger(app.bytes) && app.bytes >= 0)) {
  const input = byId("apps-files"), watch = byId("watch-apps");
  byId("verify-apps").hidden = false;
  watch.hidden = typeof window.showDirectoryPicker !== "function";
  watch.addEventListener("click", async () => {
    try {
      const directory = await window.showDirectoryPicker({mode:"read"});
      if (directory.name !== "Apps") {
        otherFolder = true;
        return paintChecks(true);
      }
      await checkAppFiles({directory});
    } catch (error) {
      if (error.name !== "AbortError") {
        byId("apps-status").textContent = tr("selectFiles");
        byId("choose-apps").focus();
      }
    }
  });
  byId("choose-apps").addEventListener("click", () => input.click());
  input.addEventListener("change", () => {
    const files = new Map();
    for (const file of input.files) {
      const path = file.webkitRelativePath;
      files.set(path, files.has(path) ? null : file);
    }
    input.value = "";
    if (!files.size) return;
    if (![...files.keys()].every(path => path.startsWith("Apps/"))) {
      otherFolder = true;
      return paintChecks(true);
    }
    checkAppFiles({files});
  });
  window.addEventListener("focus", () => {
    if (appSelection && !checkingApps) checkAppFiles(appSelection);
  });
}

function focusAppChoice() {
  byId(byId("watch-apps").hidden ? "choose-apps" : "watch-apps").focus();
}

function element(tag, value, className) {
  const item = document.createElement(tag);
  if (value !== undefined) item.textContent = value;
  if (className) item.className = className;
  return item;
}

function details(rows) {
  const list = element("dl", undefined, "details");
  for (const [key, value] of rows) {
    const row = element("div");
    row.append(element("dt", tr(key)), element("dd", value));
    list.append(row);
  }
  return list;
}

function control(label, action, className) {
  const button = element("button", label, className);
  button.type = "button";
  button.addEventListener("click", action);
  return button;
}

const fixture = JSON.parse(byId("fixture").textContent);
if (!validate(fixture)) throw new Error("Invalid bundled Hub project");
const catalog = [{data: fixture, filename: null, query: "", operation: fixture.routes[0]?.operation}];
let active = catalog[0];
let recovering = !profile.server && history.state?.temporaryRegister === true &&
  !location.hash.startsWith("#edwall-handover=");
let pendingFile;
let importRequest = 0;
let language = "en";
let theme = "auto";
const tr = (key) => strings[language][key];
const directed = (route) => route.from + " → " + route.to;
const routeStatus = (route) => tr(route.state === "unavailable" ? "unavailableRoute" : route.state);
const status = (route) => element("span", routeStatus(route), "status " + route.state);
const applied = (route) => route.applied ?? tr("unsent");

function contextParams() {
  const {id, revision} = active.data.project;
  const params = new URLSearchParams({project: id, revision, lang: language, theme, ui: document.documentElement.dataset.interface});
  if (active.query && active.query.length <= maxFieldLength) params.set("query", active.query);
  if (active.offset) params.set("start", active.offset);
  if (active.operation) params.set("operation", active.operation);
  return params;
}

// Keep both groups current without replacing a focused link or the current route button.
function syncLaunchContext() {
  if (location.hash.startsWith("#edwall-handover=")) return;
  if (!profile.server && (recovering || active !== catalog[0])) {
    // Persist no scope, digest, row IDs, query or file path, even in the URL.
    const marker = {temporaryRegister: true, scheme: byId("theme").value, language};
    try { history.replaceState(marker, ""); } catch { /* Some file readers deny history access. */ }
    return;
  }
  const params = contextParams();
  for (const link of document.querySelectorAll("a[data-demo]")) {
    const target = new URL(link.href);
    for (const key of ["query", "start", "operation", "lang", "theme", "ui"]) {
      if (params.has(key)) target.searchParams.set(key, params.get(key));
      else target.searchParams.delete(key);
    }
    link.href = target.href;
  }
  // File URLs cannot have their query replaced in every browser. Retain only
  // navigation fields in this history entry. Never persist imported project data.
  if (!requested || contextApplied) {
    // A returned record can be identified by document or attribute as well as tag.
    if (requested === active.data.project.id && incoming.get("revision") === active.data.project.revision
        && active.query === (incoming.get("query") ?? incoming.get("tag"))) {
      for (const name of ["tag", "attribute", "recordRevision"]) {
        if (validText(incoming.get(name))) params.set(name, incoming.get(name));
      }
    }
    const state = {hub: params.toString(), scheme: preferences.mode};
    try {
      if (location.search) {
        const url = new URL(location.href);
        url.search = params;
        history.replaceState(state, "", url);
      } else history.replaceState(state, "");
    } catch {
      // Some file readers forbid replacing the query string.
      try { history.replaceState(state, ""); } catch { /* Companion links still work. */ }
    }
  }
}

function launchDemo(module, record) {
  if (!hasDemo(module)) return element("span", tr(profile.server ? "demoHidden" : "unavailable"), "status");
  const params = contextParams();
  if (record) {
    params.set("tag", record.tag);
    params.set("attribute", record.attribute);
    params.set("recordRevision", record.revision);
  }
  const link = element("a", tr("launch") + " · " + module.id);
  link.dataset.demo = module.id;
  link.href = entries.get(module.id) + "?" + params;
  link.target = "_blank";
  link.rel = "noopener";
  return link;
}

function saveContext(module, record) {
  if (active.provenance && !canUseRegister(active)) return;
  const {id, revision, site} = active.data.project;
  const route = visibleRoutes(active).find(item => item.operation === active.operation);
  const reference = {
    schema: "edwall.hub.launch/1", purpose: "reference", module: module.id,
    project: {id, revision, site}, operation: route?.operation ?? null,
    issued: route?.issued ?? null, applied: route?.applied ?? null,
    record: record ? {tag: record.tag, document: record.document, attribute: record.attribute,
      revision: record.revision, evidence: record.evidence} : null
  };
  saveJson(reference, "EDWall-" + module.id + "-context.json");
}

// The guide follows the installed pair, never an address from a project or a message.
const steps = [
  {from: "Standard", to: "3D", text: "sendStandard"},
  {from: "3D", to: "Audit", text: "sendModel"},
  {from: "Audit", to: "Handover", text: "sendReview"},
  {from: "Handover", to: "Audit", text: "returnComments"},
  {from: "Handover", to: "Hub", text: "sendHub"}
].filter(step => applications.has(step.from) && (step.to === "Hub" || applications.has(step.to)));
let currentStep = steps[0];
const launchedTabs = new Map();

function refreshTabs() {
  for (const [id, tab] of launchedTabs) {
    if (tab.closed) launchedTabs.delete(id);
  }
  for (const button of document.querySelectorAll("[data-resume]")) {
    const id = button.dataset.resume;
    button.hidden = !launchedTabs.has(id);
    const launchLink = button.parentElement.querySelector("a[data-application]");
    if (launchLink) {
      launchLink.textContent = tr(button.hidden ? "application" : "newTab");
      launchLink.setAttribute("aria-label", launchLink.textContent + " · " + id);
    }
  }
}

async function openFromHub(event, id, app) {
  event.preventDefault();
  if (event.button || blockedApp(id) || !event.currentTarget.isConnected) return;
  const tab = window.open("about:blank", "_blank");
  if (!tab) return notice("popupBlocked");
  try {
    tab.opener = null;
    if (!await confirmLaunch(id) || tab.closed) return tab.close();
    const url = new URL(app.entry, location.href);
    if (app.preferences) url.search = new URLSearchParams({lang:language,theme,ui:document.documentElement.dataset.interface});
    tab.location.replace(url);
  } catch {
    tab.close();
    return notice("popupBlocked");
  }
  launchedTabs.set(id, tab);
  refreshTabs();
}

function resumeTab(id) {
  const button = control(tr("returnTab"), () => {
    const tab = launchedTabs.get(id);
    if (tab && !tab.closed) tab.focus();
    else refreshTabs();
  }, "return-tab");
  button.dataset.resume = id;
  button.hidden = !launchedTabs.has(id);
  button.setAttribute("aria-label", tr("returnTab") + " · " + id);
  return button;
}

function showStep(step, moveFocus = false) {
  currentStep = step;
  const buttons = byId("workflow-steps").children;
  for (const button of buttons) button.setAttribute("aria-pressed", button.dataset.step === step.text);
  byId("workflow-instruction").textContent = tr(step.text);
  const actions = byId("workflow-actions");
  const connected = step.from === "Handover";
  byId("workflow-hint").hidden = connected;
  const blocked = [step.from, step.to].find(id => applications.has(id) && blockedApp(id));
  if (blocked) {
    actions.replaceChildren(element("strong", blocked + " · " + tr(appNotice(blocked))));
    if (!checkingApps) actions.append(control(tr("goCheck"),focusAppChoice));
  } else if (connected) {
    // A new receiver page has no channel to the original Audit tab.
    actions.replaceChildren(element("strong", tr("useReceiver")));
  } else {
    const link = launch({id: step.from});
    link.removeAttribute("data-application");
    link.id = "workflow-start";
    link.textContent = tr("newTab") + " · " + step.from;
    link.setAttribute("aria-label", link.textContent);
    actions.replaceChildren(link, resumeTab(step.from));
  }
  if (moveFocus) {
    byId("portable-workflow").open = true;
    buttons[steps.indexOf(step)].focus();
  }
}

function renderWorkflow() {
  if (!steps.length) return;
  byId("portable-workflow").hidden = false;
  byId("workflow-steps").replaceChildren(...steps.map((step, index) => {
    const button = control("", () => showStep(step));
    button.dataset.step = step.text;
    button.setAttribute("aria-controls", "workflow-description");
    button.append(element("span", String(index + 1).padStart(2, "0"), "mono"),
      step.text === "returnComments" ? tr("commentsStep") : directed(step));
    return button;
  }));
  showStep(currentStep);
}
window.addEventListener("focus", refreshTabs);

function launch(module, record) {
  if (!applications.size) return launchDemo(module, record);
  const app = applications.get(module.id);
  if (!app) return element("span", tr("missingFromKit"), "status");
  if (blockedApp(module.id)) return element("span", tr(appNotice(module.id)), checkingApps || !appChecks.has(module.id) ? "status" : "status rejected");
  const label = tr("application") + " · " + module.id;
  const link = element("a", record ? label : tr("application"));
  link.setAttribute("aria-label", label);
  // No static href, including for the context menu or modified clicks. Each
  // launch must recheck the selected file before navigating the reserved tab.
  link.setAttribute("role","button");
  link.tabIndex = 0;
  link.dataset.application = module.id;
  link.addEventListener("click", event => openFromHub(event, module.id, app));
  link.addEventListener("keydown", event => {
    if (!event.repeat && (event.key === "Enter" || event.key === " ")) {
      event.preventDefault();
      link.click();
    }
  });
  return link;
}

function contextButton(module, record) {
  const caption = tr(record && active.provenance && registerSources.has(active) ? "saveRow" : "contextFile");
  const save = control(caption, () => saveContext(module, record), "context-file");
  const ref = sourceRows.get(record);
  save.setAttribute("aria-label", caption + " · " + (ref ? [ref.tag,ref.site,ref.instance].join(" · ") : record?.tag ?? module.id));
  return save;
}

const matrix = JSON.parse(byId("routes").textContent);
const exportRoutes = matrix.routes.filter(row => row.sender === "Standard" && row.receiver === "3D");
const profileLabel = (row) => {
  const name = row.profile === "standard" ? "Standard" : row.profile === "synapse" ? tr("legacyProfile") : row.profile;
  return name + " " + row.version;
};
byId("matrix-version").textContent = matrix.version;
for (const route of exportRoutes) {
  byId("export-profile").add(new Option(profileLabel(route), route.profile + "@" + route.version));
}
function showCompatibility() {
  exportRoutes.forEach((route,index) => {
    byId("export-profile").options[index].textContent = profileLabel(route);
  });
  const format = byId("export-format").value;
  const selected = exportRoutes[byId("export-profile").selectedIndex];
  const supports = (row) => row.supported === true && row.formats.includes(format);
  const alternative = exportRoutes.find(supports);
  const result = byId("compatibility-result");
  if (selected && supports(selected)) {
    result.textContent = profileLabel(selected) + " · " + format.toUpperCase() + " — " + tr("compatible");
  } else {
    result.textContent = tr("unsupported") + " " + (alternative
      ? tr("useProfile") + " " + profileLabel(alternative) + " · " + format.toUpperCase() + "."
      : tr("noRoute"));
  }
}
byId("compatibility").addEventListener("change", showCompatibility);

function indexTime(info) {
  return info.asOf.replace("T", " ").replace("Z", " UTC");
}

function renderCatalog() {
  const {project, modules} = active.data;
  const projectLabel = active.packet ? project.name[language] : project.id;
  const info = active.provenance;
  const edition = info ? tr("temporaryIndex") : project.revision;
  byId("projects").replaceChildren(...catalog.map(({data, packet, provenance}, index) => {
    const option = element("option", packet ? data.project.name[language] + " · " + indexTime(provenance)
      : data.project.id + " / " + data.project.revision);
    option.value = index;
    return option;
  }));
  byId("projects").value = catalog.indexOf(active);
  byId("context").textContent = projectLabel + " / " + project.site + " / " + edition
    + (profile.server ? " · Server" : " · Portable");
  byId("project-name").textContent = project.name[language];
  const scope = active.scope ?? project.scope[language];
  byId("project-scope").textContent = active.packet
    ? scope.replace(/^[a-f0-9]{32}\//i, "Standard · ").replace(/^3D\/[a-f0-9]{64}$/, "3D · Model.xlsx")
    : scope;
  if (!profile.server) {
    const state = byId("catalog-receipt").dataset.state;
    catalogStatus(active.packet ? "received" : state === "received" ? "" : state ?? "");
  }
  byId("diagram-revision").textContent = projectLabel + " / " + edition;
  if (profile.server) byId("modules-title").textContent = tr("demoCatalog");
  byId("module-count").textContent = modules.filter(hasEntry).length + " / " + modules.length;
  if (!byId("verify-apps").hidden) {
    byId("choose-apps").disabled = checkingApps;
    byId("watch-apps").disabled = checkingApps;
    const count = [...appChecks.values()].filter(state => state === "correctApp").length;
    byId("apps-status").textContent = otherFolder ? tr("chooseApps") + (appSelection ? " " + tr("folderKept") : "") : checkingApps ? tr("checkingApps")
      : !appChecks.size ? tr("notChecked") : tr("checkedApps") + " " + count + " / " + applications.size;
  }
  const outstanding = visibleRoutes(active).filter(route => route.state !== "applied");
  const pending = outstanding[0];
  const attention = byId("attention");
  attention.replaceChildren();
  attention.hidden = profile.server || !pending;
  if (!attention.hidden) {
    const source = active.filename ?? (active.data === fixture ? tr("bundled") : project.id);
    attention.append(element("strong", source), element("span", tr("openTransfers") + " · " + outstanding.length));
    const select = element("select");
    select.setAttribute("aria-label", tr("outstanding"));
    for (const route of outstanding) {
      select.add(new Option(directed(route) + " · " + route.issued + " · " + routeStatus(route), route.operation));
    }
    if (outstanding.some(route => route.operation === active.operation)) select.value = active.operation;
    const queue = element("div", undefined, "studio-queue");
    const selectedProject = active;
    for (const route of outstanding) {
      const open = control("", () => {
        if (active !== selectedProject || !open.isConnected || !visibleRoutes(active).some(item => item.operation === route.operation && item.state !== "applied")) return;
        select.value = route.operation;
        active.operation = route.operation;
        renderFlow();
        syncLaunchContext();
        byId("route-id").tabIndex = -1;
        byId("route-id").focus();
      });
      open.append(element("strong",routeName(route)),element("span",directed(route)),
          element("span",route.issued,"mono"),status(route));
      open.dataset.operation = route.operation;
      queue.append(open);
    }
    attention.append(queue, select, control(tr("route"), () => {
      active.operation = select.value;
      renderFlow();
      syncLaunchContext();
      byId("route-id").tabIndex = -1;
      byId("route-id").focus();
    }));
  }
  byId("passport-title").textContent = tr(info ? "registerSource" : "passport");
  byId("passport").replaceChildren(...details(info ? [
    ["source", info.source === info.sender ? info.sender : info.source + " → " + info.sender],
    ["sourceTime", indexTime(info)],
    ["engineeringRevision", info.linked ? tr("byRow") : info.engineeringRevision ?? tr("missingRevision")],
    ["evidence", tr(info.linked ? "sourceIndex" : "referenceTime")]
  ] : [
    ["id", projectLabel], ["site", project.site], ["revision", project.revision],
    ["timezone", project.timezone], ["source", profile.server ? tr("serverWorkspace") : active.packet ? "Handover" : active.filename ?? tr("bundled")],
    ["outstanding", pending ? directed(pending) + " · " + routeStatus(pending) : tr("none")]
  ]).children);
  byId("modules").replaceChildren(...modules.map((module) => {
    const card = element("article");
    const app = applications.get(module.id);
    const description = app ? "Portable · v" + app.version
      : profile.server || (!applications.size && hasDemo(module)) ? tr("demoPage") : module.edition;
    card.append(element("h3", module.id), element("p", description, "small"), launch(module));
    if (app && !blockedApp(module.id)) {
      card.insertBefore(resumeTab(module.id), card.lastChild);
      if (appChecks.has(module.id)) card.append(element("p", tr("correctApp"), "small file-verified"));
    } else if (app && !checkingApps && appChecks.has(module.id)) {
      card.append(element("p", tr("replaceApp"), "small"), element("code", app.entry, "record-evidence"));
    }
    if (!profile.server) {
      const more = element("details");
      more.append(element("summary", tr("more")), contextButton(module));
      card.append(more);
    }
    return card;
  }));
  if (!profile.server) {
    renderWorkflow();
    refreshTabs();
    byId("launch-help").hidden = false;
    // Only the full Portable apps exchange registers. The companion pages are demos.
    byId("review-transfer").hidden = !applications.has("Audit") || !applications.has("Handover");
    byId("launch-note").textContent = tr(applications.size ? "suiteNote" : "standaloneNote");
    byId("demo-pages").replaceChildren(...(applications.size ? modules.filter(hasDemo).map(m => launchDemo(m)) : []));
  }
}

function saveRoute(route) {
  const {id, revision} = active.data.project;
  const summary = {schema: "edwall.hub.route-summary.demo/1", project: id, revision, route};
  saveJson(summary, "EDWall-route-summary.json");
}

function selectRoute(operation) {
  active.operation = operation;
  syncLaunchContext();
  renderRoute();
  const pending = byId("attention").querySelector("select");
  if (pending && [...pending.options].some(o => o.value === operation)) pending.value = operation;
  for (const button of document.querySelectorAll("[data-operation]")) {
    const selected = button.dataset.operation === operation;
    button.setAttribute("aria-pressed", selected);
    button.closest("tr")?.classList.toggle("selected", selected);
  }
}

function routeControl(route, label, className) {
  const button = control(label, () => selectRoute(route.operation), className);
  button.dataset.operation = route.operation;
  button.setAttribute("aria-pressed", route.operation === active.operation);
  return button;
}

function routeName(route) {
  const names = {E02:["Published requirements", "Опубликованные требования"],
    E12:["Checked data", "Проверенные данные"], E16:["Agreed data", "Согласованные данные"],
    E04:["Handover requirements", "Требования к сдаче"], E17:["Approved model", "Проверенная модель"]};
  return names[route.id]?.[language === "ru" ? 1 : 0] ?? directed(route);
}

function renderRoute(routes = visibleRoutes(active)) {
  const route = routes.find(({operation}) => operation === active.operation);
  for (const open of document.querySelectorAll("#attention .studio-queue button")) {
    open.setAttribute("aria-pressed", String(route?.operation === open.dataset.operation));
  }
  byId("route-id").textContent = route ? directed(route) : "";
  if (!route) {
    byId("route").replaceChildren(element("p", tr("emptyRoutes"), "route-actions"));
    return;
  }
  const actions = element("div", undefined, "route-actions");
  actions.append(control(tr("download"), () => saveRoute(route)));
  const step = steps.find(item => item.from === route.from && item.to === route.to);
  if (step) actions.append(control(tr("viewStep"), () => showStep(step, true), "route-guide"));
  const lastReceipt = route.lastReceipt ?? route.receipt;
  const waiting = route.state === "pending";
  const receiptLabel = waiting && lastReceipt ? "previousReceipt" : "receipt";
  let source = route.evidence;
  if (active.data === fixture && language === "ru") {
    source = source.replace(" / publication register / ", " / реестр публикаций / ")
      .replace(" / export / ", " / выгрузка / ");
  }
  byId("route").replaceChildren(details([
    ["direction", directed(route)], ["package", routeName(route)],
    ["issued", route.issued], ["applied", applied(route)], ["state", routeStatus(route)],
    ...(waiting ? [["currentTransfer", tr("pendingDetails")(route.to, route.issued)]] : []),
    [receiptLabel, lastReceipt ? tr("revision") + " " + (lastReceipt.issued ?? lastReceipt.revision) + " · " + indexTime({asOf: lastReceipt.at}) : tr("missing")],
    ["updated", indexTime({asOf: route.at})], ["evidence", source]
  ]), publicationDetails(route), actions);
  if (!profile.server) actions.append(portableExchange(route));
}

const routesPerPage = 50;
function renderFlow(printAll = false, keepDetail = false) {
  if (recovering) return;
  const all = visibleRoutes(active);
  const index = Math.max(0, all.findIndex(route => route.operation === active.operation));
  const start = Math.floor(index / routesPerPage) * routesPerPage;
  const routes = printAll === true ? all : all.slice(start, start + routesPerPage);
  byId("route-previous").disabled = !start;
  byId("route-next").disabled = start + routes.length >= all.length;
  byId("route-range").textContent = (start + 1) + "–" + (start + routes.length) + " / " + all.length;
  byId("route-pager").hidden = all.length <= routesPerPage || printAll === true;
  const register = Boolean(active.table);
  byId("flow-title").textContent = tr(register ? "register" : "flow");
  byId("show-register").setAttribute("aria-pressed", String(register));
  byId("show-diagram").setAttribute("aria-pressed", String(!register));
  byId("register").hidden = !register;
  byId("diagram").hidden = register;
  byId(register ? "diagram" : "register").replaceChildren();
  if (register) renderRegister(routes);
  else byId("diagram").replaceChildren(...routes.map((route) => {
    const lane = element("div", undefined, "lane");
    const edge = routeControl(route, routeName(route), "edge");
    edge.append(element("code", route.issued + " → " + applied(route)), element("small", routeStatus(route)));
    lane.append(element("div", route.from, "node"), edge, element("div", route.to, "node"));
    return lane;
  }));
  if (!keepDetail && printAll !== true) renderRoute(all);
}

function renderRegister(routes) {
  const table = element("table");
  const heading = table.createTHead().insertRow();
  for (const key of ["direction", "package", "issued", "applied", "state", "operation"]) {
    const cell = element("th", tr(key));
    cell.scope = "col";
    heading.append(cell);
  }
  const body = table.createTBody();
  for (const route of routes) {
    const row = body.insertRow();
    row.classList.toggle("selected", route.operation === active.operation);
    for (const value of [directed(route), routeName(route), route.issued, applied(route)]) {
      row.insertCell().textContent = value;
    }
    row.insertCell().append(status(route));
    row.insertCell().append(routeControl(route, tr("route"), "mono"));
  }
  byId("register").replaceChildren(table);
}

function moveRoutes(delta) {
  const routes = active.data.routes;
  const current = Math.max(0, routes.findIndex(row => row.operation === active.operation));
  const first = (Math.floor(current / routesPerPage) + delta) * routesPerPage;
  if (!routes[first]) return;
  active.operation = routes[first].operation;
  renderFlow();
  syncLaunchContext();
  document.querySelector("[data-operation]")?.focus();
}
byId("route-previous").onclick = () => moveRoutes(-1);
byId("route-next").onclick = () => moveRoutes(1);
byId("show-diagram").onclick = () => { active.table = false; renderFlow(false, true); };
byId("show-register").onclick = () => { active.table = true; renderFlow(false, true); };
window.addEventListener("beforeprint", () => renderFlow(true));
window.addEventListener("afterprint", () => {
  // Printing changes the number of visible routes only, never an open transfer form.
  renderFlow(false, true);
});

// Hub owns navigation and local review copies. Original files and engineering
// decisions stay in their source applications. No catalog is stored in web storage.
const documentDesk = (() => {
  const L = globalThis.EDWallLinks;
  let context, panel, pdf, byTag, byDocument, snapshot;
  const host = byId("hub-links"), pdfHost = byId("hub-pdfs"), matches = byId("linked-documents");
  const title = () => language === "ru" ? "Связи с документами" : "Document links";
  const scoped = entry => entry.provenance ? entry.documentLinks?.project :
    entry === catalog[0] && !profile.server ? "" : entry.data.project.id;
  const state = entry => entry.documentLinks || null;
  function live(entry) {
    if (recovering || active !== entry || (entry.provenance && !canUseRegister(entry))) throw Error("changed");
  }
  function save(entry, links) {
    live(entry);
    if (entry.provenance) throw Error("changed");
    const project = scoped(entry) || entry.pdfReport?.project;
    if (project && project !== links.project) throw Error("project");
    entry.documentLinks = entry.documentLinks ? L.merge(entry.documentLinks,links) : L.validate(links);
    if (!profile.server) window.dispatchEvent(new Event("hub-document-change"));
    search();
    if (entry.register) registers.render();
  }
  function reset() {
    panel?.destroy();
    pdf?.destroy();
    panel = pdf = context = snapshot = null;
    byDocument = byTag = null;
    matches.replaceChildren();
    host.replaceChildren();
    pdfHost.replaceChildren();
  }
  function sync() {
    const entry = active;
    if (context !== entry || recovering) {
      reset();
      if (recovering) return;
      context = entry;
      const shared = {module:"Hub",language:()=>language};
      const project = () => scoped(entry) || state(entry)?.project || "";
      if (!entry.provenance) {
        pdf = globalThis.EDWallPDF.mount({...shared,host:pdfHost,project,
          get:()=>entry.pdfReport || null,
          set:report=>{
            live(entry);
            if (project() && report.project !== project()) throw Error("project");
            entry.pdfReport = report;
            if (!profile.server) window.dispatchEvent(new Event("hub-document-change"));
          },onLinks:links=>save(entry,links)});
      }
      if (!entry.provenance || state(entry)) panel = L.mount({...shared,host,
        get:()=>{live(entry);return state(entry);}, readOnly:!!entry.provenance,
        set:links=>save(entry,links),
        onFile:async(file,revision,id)=>{
          live(entry);
          if (project() && id !== project()) throw Error("project");
          await scanFile(file,revision);
        }});
    }
    panel?.refresh();
    pdf?.refresh();
    search();
  }
  function search() {
    matches.replaceChildren();
    if (recovering || active !== context || !panel || !state(context)) return;
    if (snapshot !== state(context)) {
      snapshot = state(context);
      byDocument = new Map();byTag = new Map();
      const push = (map,key,row) => {
        if (!map.has(key)) map.set(key,[]);
        map.get(key).push(row);
      };
      for (const row of L.rows(snapshot)) if (row.action !== "remove") {
        push(byDocument,row.document,row);
        push(byTag,row.tag,row);
      }
    }
    const key = context.query;
    const rows = new Set([...(byTag.get(key) || []),...(byDocument.get(key) || [])]);
    const label = title()+" · "+snapshot.project;
    const summary = element("span",label+" · "+(key ? rows.size : byTag.size+" / "+byDocument.size),"small");
    matches.append(summary);
    for(const row of [...rows].slice(0,25)) {
      const caption = [row.tag+" → "+row.document,row.revision,row.page && (language==="ru"?"Стр. ":"p. ")+row.page].filter(Boolean).join(" · ");
      matches.append(control(caption,()=>panel.show(row.tag),"secondary"));
    }
  }
  async function scanFile(file,revision=""){
    if (!pdf || !file || !/\.pdf$/i.test(file.name)) return;
    const current = context;
    live(current);
    await pdf.scan({file,name:file.name,revision});
    live(current);
  }
  function documents(host,entry,row,open) {
    if (active.register === entry && panel && pdf) {
      registerDocuments(host,entry,row,open,panel,pdf,state(active),language === "ru");
    }
  }
  return {sync,search,reset,scanFile,documents};
})();


byId("im-load").hidden = !!profile.server;
const registers = profile.server ? null : registerView({
  host:byId("im-card"), input:byId("query"), picker:byId("im-picker"), trigger:byId("im-trigger"),
  message:byId("im-message"), language:()=>language, current:()=>active.register, documents:documentDesk.documents,
  select(register) {
    const {project:id,digest} = register.index;
    let entry = catalog.find(item=>item.register?.index.digest === digest);
    if (!entry) {
      const project = {id, site:id, revision:"CSV "+digest.slice(0,12), name:{en:id,ru:id}, timezone:"—",
        scope:{en:"Local registers · source revisions by row",ru:"Локальные реестры · редакции в исходных строках"}};
      entry = {register, data:{project,modules:fixture.modules.map(m=>({...m,demoEntry:false})),routes:[],records:[]},
        filename:"CSV",query:""};
      catalog.push(entry);
    }
    if (active.provenance) cancelLookup(active);
    active = entry;
    notice();
    render();
  }
});
document.querySelector('nav a[href="#exchange"]').addEventListener("click",()=>{
  byId("manual-exchange").open = true;
});

function renderSearch() {
  documentDesk.search();
  if (recovering) return;
  byId("verify-apps").querySelector("[data-back-source]")?.remove();
  const query = active.query;
  registers?.render();
  byId("results").hidden = !!active.register;
  if (active.register) {
    byId("count").textContent = "";
    byId("pager").hidden = byId("suggestions").hidden = true;
    byId("results").replaceChildren();
    byId("query").setAttribute("aria-invalid",String(query.length > maxFieldLength));
    syncLaunchContext();
    return;
  }
  const records = searchRecords(active.data.records, query);
  byId("count").textContent = records.length + " / " + active.data.records.length;
  const size = 50;
  const offset = Math.min(active.offset ?? 0, Math.max(0, Math.floor((records.length - 1) / size) * size));
  const pager = byId("pager");
  active.offset = offset;
  pager.hidden = records.length <= size;
  pager.replaceChildren();
  if (!pager.hidden) {
    const move = (delta) => {
      active.offset = offset + delta;
      renderSearch();
      byId("results").focus();
    };
    const previous = control(tr("previousPage"), () => move(-size), "secondary");
    const next = control(tr("nextPage"), () => move(size), "secondary");
    previous.disabled = offset === 0;
    next.disabled = offset + size >= records.length;
    pager.append(previous, element("span", (offset + 1) + "–" + Math.min(records.length, offset + size)), next);
  }
  byId("results").replaceChildren(...records.slice(offset, offset + size).map((item) => {
    const row = element("div", undefined, "result");
    const module = active.data.modules.find(({id}) => id === item.module);
    const reference = element("span", undefined, "record-reference small");
    const info = active.provenance;
    const ref = sourceRows.get(item);
    if (info) {
      row.dataset.position = active.data.records.indexOf(item) + 1;
      const source = element("details", undefined, "index-source");
      source.append(element("summary", tr(ref ? "sourceCard" : "rowSource")), details([
        ["sourceTime", indexTime(info)],
        ["engineeringRevision", ref?.revision ?? tr("missingRevision")],
        ...(ref ? [["id",ref.project],["sourceSite",ref.site],["sourcePosition",ref.position],["instance",ref.instance],
          ["document",ref.document],["cell",ref.cell],["standardRevision",ref.standard?.revision ?? tr("missingRevision")],
          ["sourceHash",ref.source]] : []),
        ["evidence", item.evidence]
      ]), element("p", info.source + " · SHA-256 " + info.packet), element("p", "Handover · SHA-256 " + info.catalogDigest));
      if (ref && registerSources.has(active)) {
        source.append(editorControl(active,item,"Audit"));
        if (ref.standard) source.append(editorControl(active,item,"Standard"));
      }
      reference.append(source);
    } else {
      reference.append(tr("document") + " ", element("code", item.document, "record-document"),
        " · " + tr("revision") + " ", element("code", item.revision, "record-revision"),
        element("span", item.evidence, "record-evidence"));
    }
    row.append(element("code", ref?.tag ?? item.tag),
      element("strong", ref ? [ref.site,ref.position,ref.instance].join(" · ") : item.name[language]),
      element("code", ref ? ref.document + " · " + ref.revision : info ? tr("tagLabel") : item.attribute),
      reference, info && registerSources.has(active) ? originalRow(active,item) : launch(module, item));
    if (item.equipment || (query && ref)) {
      const label = item.equipment === query || ref?.instance === query ? tr("equipmentKey") :
        item.document === query || ref?.document === query ? tr("document") :
        item.attribute === query ? tr("attribute") : tr("tagLabel");
      reference.append(element("span", [active.data.project.id, item.equipment,
        query ? label + " = " + query : ""].filter(Boolean).join(" · "), "record-evidence"));
    }
    if (!profile.server) row.append(contextButton(module, item));
    return row;
  }));
  const hints = byId("suggestions");
  hints.replaceChildren();
  const choices = !records.length && query ? suggestRecords(active.data.records, query) : [];
  hints.hidden = !choices.length;
  if (choices.length) {
    hints.append(element("span", tr("possible") + " · " + active.data.project.site));
    for (const id of choices) hints.append(control(id, () => {
      active.offset = 0;
      active.query = byId("query").value = id;
      renderSearch();
      byId("results").focus();
    }, "secondary"));
  }
  const tooLong = query.length > maxFieldLength;
  byId("query").setAttribute("aria-invalid", String(tooLong));
  byId("query").setAttribute("aria-describedby", tooLong ? "count results" : "count");
  if (!records.length) byId("results").append(element("p", tr(tooLong ? "queryTooLong" : "noResults"), "result"));
  syncLaunchContext();
}

function render() {
  documentDesk.sync();
  document.documentElement.lang = language;
  preferences.relabel();
  for (const item of document.querySelectorAll("[data-text]")) item.textContent = tr(item.dataset.text);
  byId("recovery").hidden = !recovering;
  byId("workspace").hidden = recovering;
  document.querySelector('nav a[href="#query"]').hidden = recovering;
  const workspaceKind = tr(active.packet ? "indexMode" : active.filename ? "fileMode" : "trainingMode");
  byId("workspace-kind").textContent = [workspaceKind, active.data.project.id,
    profile.server ? "Server" : tr("copyBoundary")].join(" · ");
  if (recovering) {
    byId("recovery-title").focus();
    return;
  }
  byId("query").value = active.query;
  showCompatibility();
  renderCatalog();
  renderFlow();
  renderSearch();
  if (!profile.server) window.dispatchEvent(new Event("hub-project-rendered"));
}

let fileIssue;
function previewFileIssue() {
  if (!fileIssue) return;
  const {reference, time, reason} = fileIssue;
  const text = ["EDWall Hub Portable 0.3.5", tr("noteNumber") + " · " + reference,
    tr("noteTime") + " · " + time.toLocaleString(language === "ru" ? "ru-RU" : "en-GB",{timeZone:"UTC"}) + " UTC",
    tr("noteAction") + " · " + tr("openFile"), tr("noteResult") + " · " + tr(reason)].join("\n");
  const dialog = element("dialog");
  dialog.id = "file-note";
  dialog.setAttribute("aria-label",tr("fileSupport"));
  const buttons = element("div",undefined,"actions");
  buttons.append(control(tr("cancel"),() => dialog.close()),control(tr("saveNote"),() => {
    if (!dialog.open || fileIssue?.reference !== reference) return;
    const link = element("a");
    link.href = URL.createObjectURL(new Blob([text],{type:"text/plain;charset=utf-8"}));
    link.download = "EDWall-Hub-" + reference + ".txt";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href),1000);
    dialog.close();
  },"primary"));
  dialog.append(element("h2",tr("fileSupport"),"panel-head"),element("p",tr("noteScope")),element("pre",text),buttons);
  dialog.addEventListener("close",() => dialog.remove(),{once:true});
  document.body.append(dialog);
  dialog.showModal();
}

function notice(key, translate = false) {
  byId("recovery-error").textContent = recovering && key ? tr(key) : "";
  byId("notice").dataset.key = key ?? "";
  byId("notice").textContent = key ? tr(key) : "";
  byId("notice").hidden = !key;
  if (profile.server) return;
  byId("file-note")?.close();
  byId("file-support")?.remove();
  if (!["invalid","tooLarge","conflict"].includes(key)) {
    fileIssue = undefined;
    return;
  }
  if (!translate || fileIssue?.reason !== key) {
    const numbers = crypto.getRandomValues(new Uint32Array(2));
    const reference = Array.from(numbers,n => String(n % 100000000).padStart(8,"0")).join("");
    fileIssue = {reason:key,time:new Date(),reference};
  }
  const button = control(tr("fileSupport"),previewFileIssue);
  button.id = "file-support";
  button.setAttribute("aria-haspopup","dialog");
  byId(recovering ? "recovery-error" : "notice").after(button);
}

document.addEventListener("keydown", event => {
  if ((!event.ctrlKey && !event.metaKey) || event.altKey || event.shiftKey ||
      event.code !== "KeyK") return;
  // Never forward a project search to the browser while the index is unavailable.
  event.preventDefault();
  if (document.querySelector("dialog[open]")) return;
  if (recovering) {
    byId("recovery-title").focus();
    return;
  }
  byId("query").focus();
  byId("query").select();
});
byId("language").addEventListener("change", (event) => {
  language = event.target.value;
  if (!profile.server) {
    try { localStorage.setItem("edwall.hub.language.v1",language); } catch { /* File storage is optional. */ }
  }
  render();
  notice(byId("notice").dataset.key, true);
});
byId("projects").addEventListener("change", (event) => {
  if (active.provenance) cancelLookup(active);
  active = catalog[Number(event.target.value)];
  notice();
  render();
});
byId("query").addEventListener("input", (event) => {
  active.offset = 0;
  active.query = event.target.value;
  renderSearch();
});
byId("recover-file").addEventListener("click", () => byId("project-file").click());
byId("recover-demo").addEventListener("click", () => {
  ++importRequest;
  recovering = false;
  history.replaceState(null, "");
  notice();
  render();
  byId("query").focus();
});
byId("open-file").addEventListener("click", () => byId("project-file").click());
byId("project-file").addEventListener("change", async (event) => {
  const sequence = ++importRequest;
  const file = event.target.files[0];
  event.target.value = "";
  if (!file) return;
  try {
    const {data, error} = await readProjectFile(file);
    if (sequence !== importRequest) return;
    if (error) return notice(error);
    const existing = catalog.find(({data: {project}}) => project.id === data.project.id
      && project.revision === data.project.revision);
    if (existing && JSON.stringify(existing.data) !== JSON.stringify(data)) return notice("conflict");
    pendingFile = existing ?? {data, filename: file.name, query: "", operation: data.routes[0]?.operation};
    notice();
    byId("preview-summary").textContent = file.name + " · " + data.project.id + " / " + data.project.revision
      + " · " + data.project.name[language];
    byId("preview").showModal();
  } catch {
    if (sequence === importRequest) notice("invalid");
  }
});
function closePreview(apply) {
  if (pendingFile && apply) {
    if (active.provenance) cancelLookup(active);
    if (!catalog.includes(pendingFile)) catalog.push(pendingFile);
    active = pendingFile;
    recovering = false;
    if (restoreContext()) notice();
    render();
  }
  pendingFile = null;
  byId("preview").close();
  if (!apply && active.provenance && resumeIndex(active)) return;
  byId(recovering ? "recover-file" : "open-file").focus();
}
byId("preview").querySelector("[value=apply]").addEventListener("click", () => closePreview(true));
byId("preview").querySelector("[value=cancel]").addEventListener("click", () => closePreview(false));
byId("preview").addEventListener("cancel", (event) => {
  event.preventDefault();
  closePreview(false);
});

const incoming = new URLSearchParams(history.state?.hub ?? location.search);
let contextApplied = false;
const requested = incoming.get("project");
const linkedLanguage = incoming.get("lang") ?? history.state?.language;
if (["ru","en"].includes(linkedLanguage)) language = linkedLanguage;
else if (!profile.server) {
  try { if (localStorage.getItem("edwall.hub.language.v1") === "ru") language = "ru"; } catch { /* Default EN. */ }
}
const appearanceParams = new URLSearchParams(incoming);
if (history.state?.scheme) appearanceParams.set("theme",history.state.scheme);
const preferences = workspaceAppearance(appearanceParams, () => {
  theme = byId("theme").value;
  syncLaunchContext();
});
theme = preferences.mode;
byId("language").value = language;
function restoreContext() {
  if (contextApplied || requested !== active.data.project.id || incoming.get("revision") !== active.data.project.revision) return false;
  const start = Number(incoming.get("start"));
  active.offset = Number.isSafeInteger(start) && start >= 0 && start % 50 === 0 ? start : 0;
  const query = incoming.get("query") ?? incoming.get("tag") ?? "";
  if (query.length <= maxFieldLength) active.query = query;
  const op = incoming.get("operation");
  if (active.data.routes.some(row => row.operation === op)) active.operation = op;
  contextApplied = true;
  return true;
}
window.addEventListener("hashchange", syncLaunchContext);
const matchesRevision = restoreContext();
render();
if (requested && !matchesRevision) {
  notice("requestRevision");
  byId("open-file").focus();
} else if (matchesRevision && active.query) byId("query").focus();
