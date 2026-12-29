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
  // Earlier server workspaces stored an explicit choice in this tab. Never
  // replace a current preference or import a server session into a local file.
  if (!valid(mode) && (location.protocol === "http:" || location.protocol === "https:")) {
    let previous;
    try { previous = sessionStorage.getItem("hub-theme"); } catch {}
    if (previous === "dark" || previous === "light") {
      mode = previous;
      save(themeKey,mode);
    }
  }
  if (!valid(mode)) mode = "auto";
  function relabel() {
    const ru = root.lang === "ru";
    get("ui-label").textContent = ru ? "Интерфейс" : "Interface";
    get("theme").setAttribute("aria-label", ru ? "Тема" : "Theme");
    const labels = ru ? ["Авто", "Светлая", "Тёмная"] : ["Auto", "Light", "Dark"];
    for (const [i, option] of [...get("theme").options].entries()) option.textContent = labels[i];
    if (get("find-project")) get("find-project").textContent = ru ? "Поиск" : "Search";
  }
  function apply(notify) {
    root.dataset.interface = control.value;
    root.dataset.theme = mode === "auto" ? (media.matches ? "dark" : "light") : mode;
    get("theme").value = mode;
    if (notify) change(root.dataset.theme);
  }
  function setMode(value) {
    mode = value;
    save(themeKey,mode);
    apply(true);
  }
  get("theme").addEventListener("change", () => setMode(get("theme").value));
  media.addEventListener("change", () => { if (mode === "auto") apply(true); });
  control.addEventListener("change", () => {
    save(uiKey, control.value);
    apply(true);
  });
  apply(false);
  relabel();
  return {relabel, get mode() { return mode; }};
}
