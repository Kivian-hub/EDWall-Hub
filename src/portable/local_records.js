// A file journal belongs to one Hub project revision. It never changes a module database.
const LocalRecords = (() => {
  const digest = x => typeof x === "string" && /^[a-f0-9]{64}$/.test(x);
  const time = x => typeof x === "string" && Number.isFinite(Date.parse(x)) && new Date(x).toISOString() === x;
  const exact = (v, keys) => v && typeof v === "object" && !Array.isArray(v) &&
    Object.keys(v).length === keys.length && keys.every(k=>Object.hasOwn(v,k));
  function check(ok, code = "invalid") {
    if (!ok) throw new Error(code);
  }
  function create(data) {
    return {format:"edwall.hub.journal.v1",project:data.project.id,revision:data.project.revision,entries:[],baselines:[]};
  }
  function receipt(book,entry,r) {
    check(exact(r,["format","project","revision","operation","from","to","version","sha256","status","person","reply","at"]) &&
      r.format === "edwall.hub.receipt.v1" && r.project === book.project && r.revision === book.revision &&
      r.operation === entry.id && r.sha256 === entry.sha256 && r.version === entry.version &&
      r.from === entry.from && r.to === entry.to && validText(r.person) && validText(r.reply) &&
      ["received","returned"].includes(r.status) && time(r.at) && r.at >= entry.at, "wrongReceipt");
    check(!entry.response || Object.keys(r).every(k=>entry.response[k] === r[k]), "conflict");
  }
  function verify(book,data) {
    check(exact(book,["format","project","revision","entries","baselines"]) &&
      book.format === "edwall.hub.journal.v1" && book.project===data.project.id && book.revision===data.project.revision &&
      Array.isArray(book.entries) && book.entries.length<=1000 && Array.isArray(book.baselines) && book.baselines.length<=100);
    const entries = new Map(),versions = new Set(),names = new Set();
    for (const e of book.entries) {
      check(exact(e,["id","from","to","version","sha256","filename","size","owner","note","at","response"]) &&
        moduleIds.has(e.from) && moduleIds.has(e.to) && e.from !== e.to && digest(e.sha256) &&
        typeof e.id==="string" && /^[a-f0-9]{32}$/.test(e.id) && !entries.has(e.id) && time(e.at) &&
        Number.isSafeInteger(e.size) && e.size>0 && e.size<=128*1024*1024 &&
        [e.version,e.filename,e.owner,e.note].every(validText));
      const key=JSON.stringify([e.from,e.to,e.version,e.filename]);
      check(!versions.has(key),"duplicateTransfer");
      versions.add(key);entries.set(e.id,e);
      if (e.response!==null) receipt(book,e,e.response);
    }
    for(const s of book.baselines) {
      check(exact(s,["name","at","items"]) && validText(s.name) && !names.has(s.name) && time(s.at) &&
        Array.isArray(s.items) && s.items.length>0 && s.items.length<=1000);
      names.add(s.name);
      const ids=new Set();
      for(const item of s.items) {
        const e=entries.get(item.id);
        check(exact(item,["id","sha256","version","status"]) && e && !ids.has(item.id) &&
          e.sha256===item.sha256 && item.version===e.version && s.at>=e.at &&
          (item.status==="pending" ||
           (item.status===e.response?.status && e.response.at<=s.at)));
        ids.add(item.id);
      }
    }
    return book;
  }
  function add(book,data,entry) {
    return verify({...book,entries:[...book.entries,entry]},data);
  }
  function respond(book,data,entry,response) {
    check(book.entries.includes(entry),"changed");
    receipt(book,entry,response);
    return verify({...book,entries:book.entries.map(e=>e===entry ? {...e,response}:e)},data);
  }
  function snapshot(book,data,name,at) {
    check(validText(name) && book.entries.length && !book.baselines.some(b=>b.name===name),"nameSnapshot");
    const items=book.entries.map(({id,sha256,version,response})=>({id,sha256,version,status:response?.status||"pending"}));
    return verify({...book,baselines:[...book.baselines,{name,at,items}]},data);
  }
  return {create,verify,add,respond,snapshot,check};
})();

/* showcase-core-start: pure logic, testable without DOM. */
/* Local, offline showcases for the Portable Hub (DEF-004).
   Default owner: R05; default agreed group: [R08]; R10/R17 denied.
   Only kind === "view" may be saved/published; only owner publishes/revokes/re-issues. */
(function () {
  "use strict";
  function allowedOf(showcase) {
    return Array.isArray(showcase && showcase.allowedRecipients) && showcase.allowedRecipients.length
      ? showcase.allowedRecipients : ["R08"];
  }
  function createShowcase(opts) {
    if (!opts || opts.kind !== "view") throw new Error("Only kind 'view' can be saved; charts are not showcases.");
    if (opts.owner !== "R05") throw new Error("Only R05 can create a showcase.");
    if (!opts.name) throw new Error("Enter a view name.");
    if (!/^[0-9a-f]{32}$/.test(opts.id || "")) throw new Error("id must be 32 hex.");
    const allowed = Array.isArray(opts.allowedRecipients) && opts.allowedRecipients.length
      ? opts.allowedRecipients.map(String) : ["R08"];
    return {
      id: opts.id, kind: "view", name: opts.name, owner: opts.owner,
      allowedRecipients: allowed, spec: opts.spec || {}, data: opts.data || null,
      created: opts.created || new Date().toISOString(), recipients: [], status: "active"
    };
  }
  function canPublish(showcase, role) { return Boolean(role) && role === "R05" && showcase.owner === role; }
  function publish(showcase, role, recipient) {
    if (!canPublish(showcase, role)) throw new Error("Only the owner R05 can publish.");
    if (!allowedOf(showcase).includes(recipient)) {
      throw new Error("Recipient " + recipient + " is not in the agreed group. Publication refused.");
    }
    return Object.assign({}, showcase, {
      recipients: Array.from(new Set([...(showcase.recipients || []), recipient])), status: "active"
    });
  }
  function canOpen(showcase, role) {
    return Boolean(role) && showcase.status === "active" &&
      Array.isArray(showcase.recipients) && showcase.recipients.includes(role);
  }
  function canList(showcase, role) {
    return Boolean(role) && (showcase.owner === role || canOpen(showcase, role));
  }
  function revoke(showcase, role) {
    if (!canPublish(showcase, role)) throw new Error("Only the owner R05 can revoke.");
    return Object.assign({}, showcase, { status: "revoked" });
  }
  function reissue(oldShowcase, newId, role) {
    const actor = arguments.length >= 3 ? role : oldShowcase.owner;
    if (!canPublish(oldShowcase, actor)) throw new Error("Only the owner R05 can re-issue.");
    if (!/^[0-9a-f]{32}$/.test(newId || "")) throw new Error("id must be 32 hex.");
    const recipients = Array.isArray(oldShowcase.recipients) && oldShowcase.recipients.length
      ? oldShowcase.recipients.slice() : allowedOf(oldShowcase).slice(0, 1);
    return Object.assign({}, oldShowcase, {
      id: newId, status: "active", recipients, created: new Date().toISOString()
    });
  }
  const api = { createShowcase, canPublish, publish, canOpen, canList, revoke, reissue };
  if (typeof window !== "undefined") window.LocalShowcases = api;
  if (typeof module !== "undefined") module.exports = api;
})();
/* showcase-core-end */

const SHOWCASE_TEXT = {
  title: ["Local showcases (offline)", "Локальные витрины (офлайн)"],
  hint: [
    "Stored only in this browser. Session is per tab; showcases persist by project and are visible only to their owner or recipients.",
    "Хранится только в этом браузере. Сеанс привязан к вкладке; витрины сохраняются по проекту и видны только владельцу и получателям."
  ],
  role: ["Role", "Роль"], login: ["Login", "Войти"], logout: ["Logout", "Выйти"],
  data: ["Project data (JSON)", "Данные проекта (JSON)"], fields: ["Fields", "Поля"],
  name: ["View name", "Название витрины"], kind: ["Kind", "Тип"],
  save: ["Save view", "Сохранить витрину"], share: ["Publish to", "Опубликовать для"],
  publish: ["Publish", "Опубликовать"], openId: ["Open by id", "Открыть по ID"],
  open: ["Open", "Открыть"], exp: ["Export view", "Выгрузить витрину"],
  revoke: ["Revoke access", "Отозвать доступ"], reissue: ["Re-issue (new id)", "Перевыпустить (новый ID)"],
  notLogged: ["Not logged in", "Вход не выполнен"], loggedAs: ["Logged in as ", "Вход: "]
};
function showcaseIsRu() {
  const sel = document.getElementById("language");
  return (sel ? sel.value : document.documentElement.lang) === "ru";
}
function showcaseTr(k) { return SHOWCASE_TEXT[k] ? SHOWCASE_TEXT[k][showcaseIsRu() ? 1 : 0] : k; }
function showcaseEl(tag, attrs, text) {
  const n = document.createElement(tag);
  if (attrs) for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  if (text !== undefined) n.textContent = text;
  return n;
}
function buildShowcasePanel() {
  const section = showcaseEl("section", { class: "panel block", id: "local-views", "aria-labelledby": "local-views-title" });
  section.append(showcaseEl("h2", { id: "local-views-title" }, showcaseTr("title")),
    showcaseEl("p", { class: "small", id: "lv-hint" }, showcaseTr("hint")));
  const dlRoles = showcaseEl("datalist", { id: "lv-roles" });
  for (const r of ["R05", "R08", "R10", "R17"]) dlRoles.append(showcaseEl("option", { value: r }));
  const dlShare = showcaseEl("datalist", { id: "lv-publish-list" });
  for (const r of ["R08", "R10", "R17"]) dlShare.append(showcaseEl("option", { value: r }));
  const field = (lblId, lblKey, ctrl) => {
    const l = showcaseEl("label"); l.append(showcaseEl("span", { id: lblId }, showcaseTr(lblKey)), ctrl); return l;
  };
  const row1 = showcaseEl("div", { class: "log-grid" });
  row1.append(
    field("lv-role-lbl", "role", showcaseEl("input", { id: "lv-role", type: "text", list: "lv-roles", value: "R05" })),
    field("lv-data-lbl", "data", showcaseEl("input", { id: "lv-data", type: "file", accept: ".json" })),
    dlRoles, dlShare
  );
  const act1 = showcaseEl("div", { class: "actions" });
  act1.append(showcaseEl("button", { type: "button", id: "lv-login", class: "primary" }, showcaseTr("login")),
    showcaseEl("button", { type: "button", id: "lv-logout" }, showcaseTr("logout")),
    showcaseEl("span", { id: "lv-session", role: "status" }));
  const row2 = showcaseEl("div", { class: "log-grid" });
  const kindSel = showcaseEl("select", { id: "lv-kind" });
  kindSel.append(showcaseEl("option", { value: "view" }, "view"), showcaseEl("option", { value: "chart" }, "chart"));
  row2.append(
    field("lv-fields-lbl", "fields", showcaseEl("input", { id: "lv-fields", type: "text", value: "id,status,risk,openCount,section,supplier,source,asOf" })),
    field("lv-name-lbl", "name", showcaseEl("input", { id: "lv-name", type: "text" })),
    field("lv-kind-lbl", "kind", kindSel),
    field("lv-share-lbl", "share", showcaseEl("input", { id: "lv-share", type: "text", list: "lv-publish-list", value: "R08" })),
    field("lv-open-id-lbl", "openId", showcaseEl("input", { id: "lv-open-id", type: "text" }))
  );
  const act2 = showcaseEl("div", { class: "actions" });
  act2.append(
    showcaseEl("button", { type: "button", id: "lv-save", class: "primary" }, showcaseTr("save")),
    showcaseEl("button", { type: "button", id: "lv-publish" }, showcaseTr("publish")),
    showcaseEl("button", { type: "button", id: "lv-open" }, showcaseTr("open")),
    showcaseEl("button", { type: "button", id: "lv-export" }, showcaseTr("exp")),
    showcaseEl("button", { type: "button", id: "lv-revoke" }, showcaseTr("revoke")),
    showcaseEl("button", { type: "button", id: "lv-reissue" }, showcaseTr("reissue"))
  );
  section.append(row1, act1, showcaseEl("ul", { id: "lv-rows" }), row2, act2,
    showcaseEl("p", { id: "lv-status", role: "status" }), showcaseEl("ul", { id: "lv-list" }));
  (document.getElementById("workspace") || document.body).appendChild(section);
}
function applyShowcaseLocale(render) {
  const map = [
    ["local-views-title", "title"], ["lv-hint", "hint"], ["lv-role-lbl", "role"], ["lv-data-lbl", "data"],
    ["lv-fields-lbl", "fields"], ["lv-name-lbl", "name"], ["lv-kind-lbl", "kind"], ["lv-share-lbl", "share"],
    ["lv-open-id-lbl", "openId"], ["lv-login", "login"], ["lv-logout", "logout"], ["lv-save", "save"],
    ["lv-publish", "publish"], ["lv-open", "open"], ["lv-export", "exp"], ["lv-revoke", "revoke"], ["lv-reissue", "reissue"]
  ];
  for (const [id, key] of map) { const n = document.getElementById(id); if (n) n.textContent = showcaseTr(key); }
  render();
}
function mountLocalShowcases() {
  const profileEl = document.getElementById("profile");
  let isPortable = true;
  try { isPortable = JSON.parse(profileEl.textContent).server === null; } catch {}
  if (!isPortable) return;
  const core = window.LocalShowcases;
  const SESSION_KEY = "edwall.session.v1", LAST_KEY = "edwall.showcases.last";
  const $ = (id) => document.getElementById(id);
  let loadedData = null;
  const lastProject = () => { try { return localStorage.getItem(LAST_KEY) || ""; } catch { return ""; } };
  const storeKey = () => "edwall.showcases.v1." + String((loadedData && loadedData.project) ||
    lastProject() || ($("projects") || {}).value || "local-project").replace(/[^A-Za-z0-9_-]+/g, "_");
  const load = () => { try { return JSON.parse(localStorage.getItem(storeKey()) || "[]"); } catch { return []; } };
  const saveAll = (v) => { try { localStorage.setItem(storeKey(), JSON.stringify(v)); } catch {} };
  const currentRole = () => { try { return JSON.parse(sessionStorage.getItem(SESSION_KEY) || "null"); } catch { return null; } };
  const newId = () => { const a = new Uint8Array(16); crypto.getRandomValues(a); return Array.from(a, (b) => b.toString(16).padStart(2, "0")).join(""); };
  buildShowcasePanel();
  const status = (m) => { $("lv-status").textContent = m; };
  const findByName = () => load().find((x) => x.name === $("lv-name").value.trim());
  function render() {
    const role = currentRole();
    $("lv-session").textContent = role ? showcaseTr("loggedAs") + role : showcaseTr("notLogged");
    const listEl = $("lv-list"); listEl.replaceChildren();
    for (const v of load().filter((item) => core.canList(item, role))) {
      listEl.append(showcaseEl("li", null, v.id.slice(0, 8) + " · " + v.name + " · owner " + v.owner +
        " · kind " + v.kind + " · recipients " + (v.recipients || []).join(", ") +
        " · rows " + ((v.data && v.data.rows) || []).length + " · " + v.status));
    }
  }
  function openShowcase(id) {
    const v = load().find((x) => x.id === id);
    if (!v) { status("Showcase not found."); return null; }
    if (v.status === "revoked") { status("Access to showcase was revoked. Old link refused."); return null; }
    if (!core.canOpen(v, currentRole())) { status("Access denied for current role."); return null; }
    const rows = (v.data && v.data.rows) || [];
    status("Opened showcase " + id.slice(0, 8) + " for " + currentRole() +
      ". rows: " + rows.length + ". " + rows.slice(0, 3).map((r) => JSON.stringify(r.fields)).join(" | "));
    render(); return v;
  }
  const openFromHash = () => { const m = /#showcase=([0-9a-f]{32})/.exec(location.hash || ""); if (m) openShowcase(m[1]); };
  $("lv-data").addEventListener("change", (e) => {
    const f = e.target.files && e.target.files[0]; if (!f) return;
    const reader = new FileReader();
    reader.onload = () => {
      try {
        const d = JSON.parse(reader.result);
        loadedData = Array.isArray(d) ? { project: "project", rows: d }
          : { project: d.project || "project", rows: d.rows || [], allowedRecipients: d.allowedRecipients };
        try { localStorage.setItem(LAST_KEY, loadedData.project); } catch {}
        const rowsEl = $("lv-rows"); rowsEl.replaceChildren();
        loadedData.rows.forEach((r, i) => {
          const li = showcaseEl("li"), lbl = showcaseEl("label");
          lbl.append(showcaseEl("input", { type: "checkbox", id: "lv-row-" + i, value: String(i) }),
            " " + String(r.ref || r.fields?.id || "row " + i));
          li.append(lbl); rowsEl.append(li);
        });
        status("Loaded project data: " + loadedData.project + ", " + loadedData.rows.length + " rows.");
      } catch (err) { status("Invalid project data: " + err.message); }
    };
    reader.readAsText(f);
  });
  $("lv-login").addEventListener("click", () => {
    const role = $("lv-role").value.trim();
    try { sessionStorage.setItem(SESSION_KEY, JSON.stringify(role)); } catch {}
    status("Logged in as " + role + "."); render(); openFromHash();
  });
  $("lv-logout").addEventListener("click", () => {
    try { sessionStorage.removeItem(SESSION_KEY); } catch {}
    status("Logged out."); render();
  });
  $("lv-save").addEventListener("click", () => {
    const role = currentRole(), fields = $("lv-fields").value.split(",").map((s) => s.trim()).filter(Boolean);
    const picked = loadedData ? loadedData.rows.filter((r, i) => $("lv-row-" + i)?.checked)
      .map((r) => ({ ref: r.ref || r.fields?.id, fields: Object.fromEntries(fields.map((k) => [k, r.fields?.[k]])) })) : [];
    try {
      const v = core.createShowcase({
        id: newId(), kind: $("lv-kind").value, name: $("lv-name").value.trim(),
        owner: role, allowedRecipients: loadedData && loadedData.allowedRecipients,
        spec: { project: loadedData?.project || ($("projects") || {}).value || "local-project",
          interface: ($("interface") || {}).value || "atlas", theme: ($("theme") || {}).value || "auto",
          language: ($("language") || {}).value || "en", fields },
        data: loadedData ? { project: loadedData.project, rows: picked } : null
      });
      const all = load(); all.push(v); saveAll(all);
      status("View '" + v.name + "' saved for " + v.owner + ". id: " + v.id + ". Link: #showcase=" + v.id + ". rows: " + picked.length);
      $("lv-open-id").value = v.id; render();
    } catch (err) { status(err.message); }
  });
  $("lv-publish").addEventListener("click", () => {
    const v = findByName(); if (!v) { status("Save the view first, then publish it."); return; }
    try {
      const recipient = $("lv-share").value.trim(), pub = core.publish(v, currentRole(), recipient);
      saveAll(load().map((x) => x.id === v.id ? pub : x));
      status("View '" + pub.name + "' published to " + recipient + ". Link: #showcase=" + pub.id);
    } catch (err) { status(err.message); } render();
  });
  $("lv-open").addEventListener("click", () => openShowcase($("lv-open-id").value.trim()));
  $("lv-export").addEventListener("click", () => {
    const v = openShowcase($("lv-open-id").value.trim()); if (!v) return;
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([JSON.stringify(v, null, 2)], { type: "application/json" }));
    a.download = v.name.replace(/[^A-Za-z0-9_-]+/g, "_") + ".json"; a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000); status("Exported '" + v.name + "'.");
  });
  $("lv-revoke").addEventListener("click", () => {
    const v = findByName(); if (!v) { status("No such view."); return; }
    try { saveAll(load().map((x) => x.id === v.id ? core.revoke(x, currentRole()) : x));
      status("Access to '" + v.name + "' revoked. Old link refused."); } catch (err) { status(err.message); } render();
  });
  $("lv-reissue").addEventListener("click", () => {
    const old = findByName(); if (!old) { status("No such view."); return; }
    const role = currentRole();
    try {
      const revoked = core.revoke(old, role), v = core.reissue(old, newId(), role);
      saveAll(load().map((x) => x.id === old.id ? revoked : x).concat([v]));
      status("Re-issued '" + v.name + "' with new id: " + v.id + ". Link: #showcase=" + v.id);
      $("lv-open-id").value = v.id;
    } catch (err) { status(err.message); } render();
  });
  $("lv-role").addEventListener("change", render);
  const langSel = $("language"); if (langSel) langSel.addEventListener("change", () => applyShowcaseLocale(render));
  window.addEventListener("hashchange", openFromHash);
  applyShowcaseLocale(render); openFromHash();
}
if (typeof document !== "undefined") mountLocalShowcases();
