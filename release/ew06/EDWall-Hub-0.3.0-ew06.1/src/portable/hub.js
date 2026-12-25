const byId = (id) => document.getElementById(id);
const profile = JSON.parse(byId("profile").textContent);
const moduleIds = new Set(["Standard", "Audit", "3D", "Handover"]);
const entries = new Map(profile.modules.filter((name) => moduleIds.has(name)).map((name) => [name, name + ".html"]));
const hasEntry = (module) => module.demoEntry && entries.has(module.id);
const validText = (value) => typeof value === "string" && value.trim() && value.length <= 240;
const localized = (value) => validText(value?.en) && validText(value?.ru);
const unique = (values) => new Set(values).size === values.length;
const utc = (value) => typeof value === "string" && /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(value)
  && Number.isFinite(Date.parse(value)) && new Date(value).toISOString() === value.replace("Z", ".000Z");

function validate(data) {
  if (data?.schema !== "edwall.hub.demo/1") return false;
  const {project, modules, routes, records} = data;
  if (!project || ![project.id, project.revision, project.site, project.timezone].every(validText)
      || !localized(project.name) || !localized(project.scope)) return false;
  if (!Array.isArray(modules) || modules.length !== moduleIds.size || !modules.every((module) =>
    module && moduleIds.has(module.id) && ["Portable", "Server"].includes(module.edition)
    && (module.version === null || validText(module.version)) && typeof module.demoEntry === "boolean"
    && (!module.demoEntry || validText(module.version)))
    || !unique(modules.map(({id}) => id))) return false;
  if (!Array.isArray(routes) || !routes.every((route) =>
    route && [route.id, route.package, route.issued, route.operation, route.evidence].every(validText)
    && utc(route.at) && moduleIds.has(route.from) && moduleIds.has(route.to) && route.from !== route.to
    && ["applied", "pending", "unavailable"].includes(route.state)
    && (route.state === "applied" ? route.issued === route.applied : route.issued !== route.applied)
    && (route.applied === null ? route.receipt === null : validText(route.applied) && route.receipt
      && validText(route.receipt.id) && route.receipt.revision === route.applied && utc(route.receipt.at)))
    || !unique(routes.map(({operation}) => operation))) return false;
  return Array.isArray(records) && records.every((record) =>
    record && [record.tag, record.document, record.attribute, record.revision, record.evidence].every(validText)
    && localized(record.name) && moduleIds.has(record.module));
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
let pendingFile;
let importRequest = 0;
let language = "en";
let theme = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
const tr = (key) => strings[language][key];
const directed = (route) => route.from + " → " + route.to;
const status = (route) => element("span", tr(route.state), "status " + route.state);
const applied = (route) => route.applied ?? tr("unsent");

function launch(module, record) {
  if (!hasEntry(module)) return element("span", tr("unavailable"), "status");
  const {id, revision} = active.data.project;
  const params = new URLSearchParams({project: id, revision, lang: language, theme});
  if (record) {
    params.set("tag", record.tag);
    params.set("attribute", record.attribute);
    params.set("recordRevision", record.revision);
  }
  const link = element("a", tr("launch") + " · " + module.id);
  link.href = entries.get(module.id) + "?" + params;
  link.target = "_blank";
  link.rel = "noopener";
  return link;
}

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
  byId("project-scope").textContent = project.scope[language];
  byId("diagram-revision").textContent = project.id + " / " + project.revision;
  byId("module-count").textContent = modules.filter(hasEntry).length + " / " + modules.length;
  const pending = visibleRoutes(active).find(({state}) => state !== "applied");
  byId("passport").replaceChildren(...details([
    ["id", project.id], ["site", project.site], ["revision", project.revision],
    ["timezone", project.timezone], ["source", profile.server ? tr("serverWorkspace") : active.filename ?? tr("bundled")],
    ["outstanding", pending ? pending.operation + " · " + tr(pending.state) : tr("none")]
  ]).children);
  byId("modules").replaceChildren(...modules.map((module) => {
    const card = element("article");
    card.append(element("h3", module.id), element("p", module.version
      ? module.edition + " / " + module.version : module.edition, "small"), launch(module));
    return card;
  }));
}

function saveRoute(route) {
  const {id, revision} = active.data.project;
  const summary = {schema: "edwall.hub.route-summary.demo/1", project: id, revision, route};
  saveJson(summary, "EDWall-route-summary.json");
}

function selectRoute(operation) {
  active.operation = operation;
  renderRoute();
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

function renderRoute() {
  const route = visibleRoutes(active).find(({operation}) => operation === active.operation);
  byId("route-id").textContent = route?.operation ?? "";
  if (!route) {
    byId("route").replaceChildren(element("p", tr("emptyRoutes"), "route-actions"));
    return;
  }
  const actions = element("div", undefined, "route-actions");
  actions.append(control(tr("download"), () => saveRoute(route)));
  const lastReceipt = route.lastReceipt ?? route.receipt;
  byId("route").replaceChildren(details([
    ["direction", directed(route)], ["package", route.id + " / " + route.package],
    ["issued", route.issued], ["applied", applied(route)], ["state", tr(route.state)],
    ["receipt", lastReceipt ? lastReceipt.id + " · " + lastReceipt.at : tr("missing")],
    ["updated", route.at], ["evidence", route.evidence]
  ]), publicationDetails(route), actions);
  if (!profile.server) actions.append(portableExchange(route));
}

function renderFlow() {
  const routes = visibleRoutes(active);
  byId("diagram").replaceChildren(...routes.map((route) => {
    const lane = element("div", undefined, "lane");
    const edge = routeControl(route, route.id + " · " + route.package, "edge");
    edge.append(element("code", route.issued + " → " + applied(route)), element("small", tr(route.state)));
    lane.append(element("div", route.from, "node"), edge, element("div", route.to, "node"));
    return lane;
  }));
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
  renderRoute();
}

function renderSearch() {
  const query = active.query;
  const records = active.data.records.filter((item) => !query || [item.tag, item.document, item.attribute].includes(query));
  byId("count").textContent = records.length + " / " + active.data.records.length;
  byId("results").replaceChildren(...records.map((item) => {
    const row = element("div", undefined, "result");
    const module = active.data.modules.find(({id}) => id === item.module);
    row.append(element("code", item.tag), element("strong", item.name[language]),
      element("code", item.attribute), element("span", item.evidence, "small"), launch(module, item));
    return row;
  }));
  if (!records.length) byId("results").append(element("p", tr("noResults"), "result"));
}

function render() {
  document.documentElement.lang = language;
  for (const item of document.querySelectorAll("[data-text]")) item.textContent = tr(item.dataset.text);
  byId("theme").textContent = tr("theme");
  byId("query").value = active.query;
  renderCatalog();
  renderFlow();
  renderSearch();
}

function notice(key) {
  byId("notice").dataset.key = key ?? "";
  byId("notice").textContent = key ? tr(key) : "";
  byId("notice").hidden = !key;
}

function setTheme() {
  document.documentElement.dataset.theme = theme;
  byId("theme").setAttribute("aria-pressed", theme === "dark");
}

byId("theme").addEventListener("click", () => {
  theme = theme === "light" ? "dark" : "light";
  setTheme();
  renderCatalog();
  renderSearch();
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
  active.query = event.target.value;
  renderSearch();
});
byId("open-file").addEventListener("click", () => byId("project-file").click());
byId("project-file").addEventListener("change", async (event) => {
  const sequence = ++importRequest;
  const file = event.target.files[0];
  event.target.value = "";
  if (!file) return;
  if (file.size > 1024 * 1024) return notice("tooLarge");
  try {
    const data = JSON.parse(await file.text());
    if (sequence !== importRequest) return;
    if (!validate(data)) return notice("invalid");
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

setTheme();
render();
