// Screen preferences are independent of the project, permissions and exchange records.
function workspaceAppearance(params, change) {
  const get = id => document.getElementById(id);
  const media = matchMedia("(prefers-color-scheme: dark)");
  const read = key => { try { return localStorage.getItem(key); } catch { return null; } };
  const save = (key,value) => { try { localStorage.setItem(key,value); } catch {} };
  const uiKey = "edwall.interface.v1", themeKey = "edwall.hub.scheme.v1";
  const root = document.documentElement, control = get("interface");
  const ui = params.get("ui");
  const families = ["atlas","eims","studio"];
  const family = families.includes(ui) ? ui : read(uiKey);
  control.value = families.includes(family) ? family : "atlas";
  const density = document.createElement("select");
  density.id = "studio-density";
  density.append(new Option("Regular","regular"),new Option("Compact","compact"));
  const densityKey = "edwall.studio.density.v1";
  density.value = read(densityKey) === "compact" ? "compact" : "regular";
  get("theme").after(density);
  function layout() {
    density.hidden = control.value !== "studio";
    if (density.hidden) delete root.dataset.density;
    else root.dataset.density = density.value;
  }
  density.onchange = () => { save(densityKey,density.value); layout(); };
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
    density.setAttribute("aria-label",ru ? "Плотность" : "Density");
    density.options[0].text = ru ? "Обычная" : "Regular";
    density.options[1].text = ru ? "Компактная" : "Compact";
    get("ui-label").textContent = ru ? "Интерфейс" : "Interface";
    get("theme").setAttribute("aria-label", ru ? "Тема" : "Theme");
    const labels = ru ? ["Авто", "Светлая", "Тёмная"] : ["Auto", "Light", "Dark"];
    for (const [i, option] of [...get("theme").options].entries()) option.textContent = labels[i];
    if (get("find-project")) get("find-project").textContent = ru ? "Поиск" : "Search";
  }
  function apply(notify) {
    root.dataset.interface = control.value;
    layout();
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
