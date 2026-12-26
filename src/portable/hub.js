const byId = (id) => document.getElementById(id);
const profile = JSON.parse(byId("profile").textContent);
const entries = new Map(profile.modules.filter((name) => moduleIds.has(name)).map((name) => [name, name + ".html"]));
// Only the trusted build profile can supply launch targets. Project JSON cannot.
const applications = new Map(Object.entries(profile.applications ?? {}));
const hasDemo = (module) => module.demoEntry && entries.has(module.id);
const hasEntry = (module) => applications.size ? applications.has(module.id) : hasDemo(module);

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
let pendingFile;
let importRequest = 0;
let language = "en";
let theme = "light";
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
  if (active.packet || location.hash.startsWith("#edwall-handover=")) return;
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
  if (!hasDemo(module)) return element("span", tr("unavailable"), "status");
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

function openFromHub(event, id, url) {
  // Modified clicks keep native link behavior and noopener protection.
  if (event.button || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  const tab = window.open("about:blank", "_blank");
  if (!tab) return;
  try {
    // Disown the opener before any app code runs. Only retain a handle for focus.
    tab.opener = null;
    tab.location.replace(url);
  } catch {
    tab.close();
    return;
  }
  event.preventDefault();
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
  if (connected) {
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
  if (!app) return element("span", tr("unavailable"), "status");
  const label = tr("application") + " · " + module.id;
  const link = element("a", record ? label : tr("application"));
  link.setAttribute("aria-label", label);
  link.href = app.entry + (app.preferences ? "?" + new URLSearchParams({lang: language, theme, ui: document.documentElement.dataset.interface}) : "");
  link.dataset.application = module.id;
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  link.addEventListener("click", event => openFromHub(event, module.id, link.href));
  return link;
}

function contextButton(module, record) {
  const save = control(tr("contextFile"), () => saveContext(module, record), "context-file");
  save.setAttribute("aria-label", tr("contextFile") + " · " + (record?.tag ?? module.id));
  return save;
}

const matrix = JSON.parse(byId("routes").textContent);
const exportRoutes = matrix.routes.filter(row => row.sender === "Standard" && row.receiver === "3D");
const profileLabel = (row) => row.profile + " " + row.version;
byId("matrix-version").textContent = matrix.version;
for (const route of exportRoutes) {
  byId("export-profile").add(new Option(profileLabel(route), route.profile + "@" + route.version));
}
function showCompatibility() {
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

function renderCatalog() {
  const {project, modules} = active.data;
  byId("projects").replaceChildren(...catalog.map(({data}, index) => {
    const option = element("option", data.project.id + " / " + data.project.revision);
    option.value = index;
    return option;
  }));
  byId("projects").value = catalog.indexOf(active);
  byId("context").textContent = project.id + " / " + project.site + " / " + project.revision
    + (profile.server ? " · Server" : " · Portable");
  byId("project-name").textContent = project.name[language];
  byId("project-scope").textContent = active.scope ?? project.scope[language];
  if (!profile.server) {
    const state = byId("catalog-receipt").dataset.state;
    catalogStatus(active.packet ? "received" : state === "received" ? "" : state ?? "");
  }
  byId("diagram-revision").textContent = project.id + " / " + project.revision;
  byId("module-count").textContent = modules.filter(hasEntry).length + " / " + modules.length;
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
      select.add(new Option(route.operation + " · " + routeStatus(route), route.operation));
    }
    if (outstanding.some(route => route.operation === active.operation)) select.value = active.operation;
    attention.append(select, control(tr("route"), () => {
      active.operation = select.value;
      renderFlow();
      syncLaunchContext();
      byId("route-id").tabIndex = -1;
      byId("route-id").focus();
    }));
  }
  byId("passport").replaceChildren(...details([
    ["id", project.id], ["site", project.site], ["revision", project.revision],
    ["timezone", project.timezone], ["source", profile.server ? tr("serverWorkspace") : active.filename ?? tr("bundled")],
    ["outstanding", pending ? pending.operation + " · " + routeStatus(pending) : tr("none")]
  ]).children);
  byId("modules").replaceChildren(...modules.map((module) => {
    const card = element("article");
    const app = applications.get(module.id);
    const description = app ? "Portable · v" + app.version
      : !applications.size && hasDemo(module) ? tr("demoPage") : module.edition;
    card.append(element("h3", module.id), element("p", description, "small"), launch(module));
    if (app) card.insertBefore(resumeTab(module.id), card.lastChild);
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

function renderRoute(routes = visibleRoutes(active)) {
  const route = routes.find(({operation}) => operation === active.operation);
  byId("route-id").textContent = route?.operation ?? "";
  if (!route) {
    byId("route").replaceChildren(element("p", tr("emptyRoutes"), "route-actions"));
    return;
  }
  const actions = element("div", undefined, "route-actions");
  actions.append(control(tr("download"), () => saveRoute(route)));
  const step = steps.find(item => item.from === route.from && item.to === route.to);
  if (step) actions.append(control(tr("viewStep"), () => showStep(step, true), "route-guide"));
  const lastReceipt = route.lastReceipt ?? route.receipt;
  byId("route").replaceChildren(details([
    ["direction", directed(route)], ["package", route.id + " / " + route.package],
    ["issued", route.issued], ["applied", applied(route)], ["state", routeStatus(route)],
    ["receipt", lastReceipt ? lastReceipt.id + " · " + lastReceipt.at : tr("missing")],
    ["updated", route.at], ["evidence", route.evidence]
  ]), publicationDetails(route), actions);
  if (!profile.server) actions.append(portableExchange(route));
}

const routesPerPage = 50;
function renderFlow(printAll = false, keepDetail = false) {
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
    const edge = routeControl(route, route.id + " · " + route.package, "edge");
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
    for (const value of [directed(route), route.package, route.issued, applied(route)]) {
      row.insertCell().textContent = value;
    }
    row.insertCell().append(status(route));
    row.insertCell().append(routeControl(route, route.operation, "mono"));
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

function renderSearch() {
  const query = active.query;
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
    reference.append(tr("document") + " ", element("code", item.document, "record-document"),
      " · " + tr("revision") + " ", element("code", item.revision, "record-revision"),
      element("span", item.evidence, "record-evidence"));
    row.append(element("code", item.tag), element("strong", item.name[language]),
      element("code", item.attribute), reference, launch(module, item));
    if (!profile.server) row.append(contextButton(module, item));
    return row;
  }));
  const tooLong = query.length > maxFieldLength;
  byId("query").setAttribute("aria-invalid", String(tooLong));
  byId("query").setAttribute("aria-describedby", tooLong ? "count results" : "count");
  if (!records.length) byId("results").append(element("p", tr(tooLong ? "queryTooLong" : "noResults"), "result"));
  syncLaunchContext();
}

function render() {
  document.documentElement.lang = language;
  preferences.relabel();
  for (const item of document.querySelectorAll("[data-text]")) item.textContent = tr(item.dataset.text);
  byId("query").value = active.query;
  showCompatibility();
  renderCatalog();
  renderFlow();
  renderSearch();
}

function notice(key) {
  byId("notice").dataset.key = key ?? "";
  byId("notice").textContent = key ? tr(key) : "";
  byId("notice").hidden = !key;
}

document.addEventListener("keydown", event => {
  if ((!event.ctrlKey && !event.metaKey) || event.altKey || event.shiftKey ||
      event.code !== "KeyK" || document.querySelector("dialog[open]")) return;
  event.preventDefault();
  byId("query").focus();
  byId("query").select();
});
byId("language").addEventListener("change", (event) => {
  language = event.target.value;
  render();
  notice(byId("notice").dataset.key);
});
byId("projects").addEventListener("change", (event) => {
  active = catalog[Number(event.target.value)];
  notice();
  render();
});
byId("query").addEventListener("input", (event) => {
  active.offset = 0;
  active.query = event.target.value;
  renderSearch();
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
    if (!catalog.includes(pendingFile)) catalog.push(pendingFile);
    active = pendingFile;
    if (restoreContext()) notice();
    render();
  }
  pendingFile = null;
  byId("preview").close();
  byId("open-file").focus();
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
if (incoming.get("lang") === "ru") language = "ru";
const appearanceParams = new URLSearchParams(incoming);
if (history.state?.scheme) appearanceParams.set("theme",history.state.scheme);
const preferences = workspaceAppearance(appearanceParams, resolved => {
  theme = resolved;
  for (const link of document.querySelectorAll("a[data-application]")) {
    const app = applications.get(link.dataset.application);
    if (app?.preferences) link.href = app.entry + "?" + new URLSearchParams({
      lang:language, theme, ui:document.documentElement.dataset.interface
    });
  }
  syncLaunchContext();
});
theme = document.documentElement.dataset.theme;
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
