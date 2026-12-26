const navigationText = {
  en: {
    title: "Sources in this baseline", open: "Search in this revision", query: "Exact tag or document",
    search: "Find source", source: "Open source", unavailable: "Source module unavailable",
    empty: "No accessible sources found.", error: "Source unavailable.", back: "Back to results",
    revision: "Source revision", proof: "Source file SHA-256", loading: "Loading source data…"
  },
  ru: {
    title: "Источники в этом срезе", open: "Искать в этой ревизии", query: "Точный тег или документ",
    search: "Найти источник", source: "Открыть источник", unavailable: "Модуль источника недоступен",
    empty: "Доступные источники не найдены.", error: "Источник недоступен.", back: "Назад к результатам",
    revision: "Ревизия источника", proof: "SHA-256 файла источника", loading: "Загрузка данных источника…"
  }
};
const navPanel = byId("baseline-navigation");
const nv = (key) => navigationText[language][key];
let navState;

function openBaselineNavigation(reference) {
  navState = {ref: reference, query: "", results: null, source: null, busy: false, error: false};
  renderBaselineNavigation("nav-query");
}

async function fetchNavigation(record) {
  const state = navState;
  state.busy = true;
  state.error = false;
  state.source = null;
  state.results = null;
  renderBaselineNavigation();
  const {projectId, packageId, revision, manifestSha256} = state.ref;
  const params = new URLSearchParams({project: projectId, package: packageId, revision, digest: manifestSha256});
  params.set(record ? "record" : "q", record ?? state.query);
  try {
    const response = await api("navigation" + (record ? "/source" : "") + "?" + params);
    if (!response.ok) throw new Error("source unavailable");
    const result = await response.json();
    if (record) state.source = result;
    else state.results = result.results;
  } catch {
    state.error = true;
  } finally {
    state.busy = false;
    if (state === navState) renderBaselineNavigation(record ? "nav-source" : "nav-query");
  }
}

function renderBaselineNavigation(focusId) {
  navPanel.hidden = !identity.navigationEnabled || !navState;
  if (navPanel.hidden) {
    navPanel.replaceChildren();
    return;
  }
  const header = element("div", undefined, "panel-head");
  const {ref, source, results} = navState;
  const title = element("h2", nv("title"));
  title.id = "baseline-navigation-title";
  header.append(title, element("code", ref.projectId + " · " + baselineLabel(ref)));
  navPanel.replaceChildren(header);
  if (source || navState.error) {
    const backWrap = element("div", undefined, "route-actions");
    backWrap.append(control(nv("back"), () => {
      if (navState.query) fetchNavigation();
      else {
        navState.error = false;
        navState.source = null;
        renderBaselineNavigation("nav-query");
      }
    }));
    navPanel.append(backWrap);
  }
  if (source) {
    const body = element("div", undefined, "route-actions");
    body.id = "nav-source";
    body.tabIndex = -1;
    body.append(element("h3", source.record.tag + " · " + source.record.document),
      element("p", source.record.module + " · " + nv("revision") + " · " + source.source.revision),
      element("p", nv("proof") + " · " + source.source.sha256, "mono"));
    const list = element("dl", undefined, "details");
    for (const field of source.source.fields) {
      const row = element("div");
      row.append(element("dt", field.name), element("dd", field.value + " · " + field.locator));
      list.append(row);
    }
    body.append(list);
    navPanel.append(body);
  } else {
    const form = element("form", undefined, "search");
    const label = element("label", nv("query"));
    label.htmlFor = "nav-query";
    const input = element("input");
    input.id = "nav-query";
    input.type = "search";
    input.maxLength = 240;
    input.required = true;
    input.value = navState.query;
    input.disabled = navState.busy;
    input.addEventListener("input", () => { navState.query = input.value; });
    const submit = element("button", nv("search"));
    submit.type = "submit";
    submit.disabled = navState.busy;
    form.append(label, input, submit);
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      fetchNavigation();
    });
    navPanel.append(form);
  }
  if (results) {
    const list = element("ul");
    list.id = "nav-results";
    for (const row of results) {
      const item = element("li", undefined, "result");
      item.append(element("code", row.tag), element("span", row.document), element("small", row.module));
      item.append(row.available ? control(nv("source"), () => fetchNavigation(row.id)) : element("span", nv("unavailable")));
      list.append(item);
    }
    navPanel.append(list);
  }
  const message = navState.busy ? "loading" : navState.error ? "error" : results?.length === 0 ? "empty" : "";
  if (message) {
    const notice = element("p", nv(message), "route-actions");
    notice.setAttribute("role", "status");
    navPanel.append(notice);
  }
  if (focusId) byId(focusId)?.focus();
}
