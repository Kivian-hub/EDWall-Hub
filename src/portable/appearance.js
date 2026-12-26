// Screen preferences are independent of the project, permissions and exchange records.
function workspaceAppearance(params, change) {
  const get = id => document.getElementById(id);
  const media = matchMedia("(prefers-color-scheme: dark)");
  const read = key => { try { return localStorage.getItem(key); } catch { return null; } };
  const save = (key,value) => { try { localStorage.setItem(key,value); } catch {} };
  const uiKey = "edwall.interface.v1", themeKey = "edwall.hub.scheme.v1";
  const root = document.documentElement, control = get("interface");
  const ui = params.get("ui");
  control.value = (["atlas","eims"].includes(ui) ? ui : read(uiKey)) === "eims" ? "eims" : "atlas";
  const valid = value => ["light","dark","auto"].includes(value);
  let mode = valid(params.get("theme")) ? params.get("theme") : read(themeKey);
  if (!valid(mode)) mode = "auto";
  function relabel() {
    const ru = root.lang === "ru";
    get("ui-label").textContent = ru ? "Интерфейс" : "Interface";
    get("auto-theme").textContent = ru ? "Авто" : "Auto";
    get("auto-theme").title = ru ? "Следовать системной теме" : "Follow device theme";
    get("auto-theme").setAttribute("aria-label", get("auto-theme").title);
    if (get("find-project")) get("find-project").textContent = ru ? "Поиск" : "Search";
  }
  function apply(notify) {
    root.dataset.interface = control.value;
    root.dataset.theme = mode === "auto" ? (media.matches ? "dark" : "light") : mode;
    get("theme").setAttribute("aria-pressed",root.dataset.theme === "dark");
    get("auto-theme").setAttribute("aria-pressed",mode === "auto");
    if (notify) change(root.dataset.theme);
  }
  function setMode(value) {
    mode = value;
    save(themeKey,mode);
    apply(true);
  }
  get("theme").addEventListener("click", () => setMode(root.dataset.theme === "light" ? "dark" : "light"));
  get("auto-theme").addEventListener("click", () => setMode(mode === "auto" ? root.dataset.theme : "auto"));
  media.addEventListener("change", () => { if (mode === "auto") apply(true); });
  control.addEventListener("change", () => {
    save(uiKey, control.value);
    apply(true);
  });
  apply(false);
  relabel();
  return {relabel, get mode() { return mode; }};
}
