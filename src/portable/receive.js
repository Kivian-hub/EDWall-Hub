// Only the receiver-generated capability carries the catalog and receipt.
// The opener sees a readiness signal with its own nonce and no project data.
function catalogStatus(state) {
  const status = byId("catalog-receipt");
  status.dataset.state = state;
  status.hidden = !state;
  status.textContent = state ? tr("catalog" + state) : "";
  const details = byId("catalog-checksums");
  details.hidden = state !== "received";
  byId("catalog-source-id").textContent = state === "received" ? active.scope : "";
  byId("audit-checksum").textContent = "";
  byId("handover-checksum").textContent = "";
  if (state === "received") {
    status.textContent += " · " + active.data.records.length;
    byId("checksums-title").textContent = language === "ru" ? "Контрольные суммы файлов" : "File checksums";
    byId("audit-checksum").textContent = active.provenance.source + " · SHA-256 " + active.packet;
    byId("handover-checksum").textContent = active.filename;
  } else {
    details.open = false;
  }
}

function validAnchor(value) {
  if (value === null) return true;
  const fields = (entry, names) => entry && Object.keys(entry).length === names.length &&
    names.every(key => validText(entry[key]) && !/[\x00-\x1f\x7f-\x9f]/.test(entry[key]));
  if (Object.keys(value).length !== 10 || !Object.hasOwn(value,"standard")) return false;
  const {standard, ...record} = value;
  if (!fields(record, ["project","site","position","instance","revision","document","tag","cell","source"]) ||
      !/^[a-f0-9]{64}$/.test(record.source)) return false;
  return standard === null || (fields(standard,
    ["revision","publicationSha256","stageId","classId","propertyId","requirementId"]) &&
    /^[a-f0-9]{64}$/.test(standard.publicationSha256));
}

async function decodeCatalog(message, nonce) {
  const {type, sender, receiver, sha256, bytes, standard, count} = message;
  if (type !== "edwall.portable.send.v1" || sender !== "Handover" || receiver !== "Hub"
      || message.nonce !== nonce || standard !== null || !Number.isInteger(count)
      || count < 1 || count > maxRecords || !(bytes instanceof ArrayBuffer)
      || !bytes.byteLength || bytes.byteLength > maxProjectBytes) throw Error("Invalid catalog envelope");
  const hash = await crypto.subtle.digest("SHA-256", bytes);
  const digest = Array.from(new Uint8Array(hash), b => b.toString(16).padStart(2, "0")).join("");
  if (digest !== sha256) throw Error("Invalid catalog digest");
  const raw = new TextDecoder("utf-8", {fatal: true}).decode(bytes);
  if (!boundedStructure(raw)) throw Error("Malformed catalog");
  const body = JSON.parse(raw);
  const {schema, scope, asOf, tags, sha256: packet} = body;
  const linked = schema === "edwall.handover.catalog.v2";
  const handover = schema === "edwall.handover.catalog.v3";
  const hasLinks = Object.hasOwn(body,"documentLinks");
  const hasAliases = Object.hasOwn(body,"linkTags");
  const source = handover ? "Handover" : "Audit";
  if ((!linked && !handover && schema !== "edwall.handover.catalog.v1")
      || Object.keys(body).length !== (linked || handover ? 6 : 5) + Number(hasLinks) + Number(hasAliases)
      || (handover && (!hasLinks || hasAliases || body.source !== "Handover"))
      || (hasAliases && (!hasLinks || !Array.isArray(body.linkTags) || body.linkTags.length !== count ||
          !body.linkTags.every(tag => tag === null || validText(tag))))
      || (linked && (!Array.isArray(body.anchors) || body.anchors.length !== count || !body.anchors.every(validAnchor)))
      || !boundedText(scope, 512)
      || !(utc(asOf) || (typeof asOf === "string" && /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$/.test(asOf)
        && Number.isFinite(Date.parse(asOf)) && new Date(asOf).toISOString() === asOf))
      || typeof packet !== "string" || !/^[a-f0-9]{64}$/.test(packet)
      || !Array.isArray(tags) || tags.length !== count || !tags.every(validText) || !unique(tags)) {
    throw Error("Invalid Handover catalog");
  }

  let documentLinks = null;
  if (hasLinks) {
    documentLinks = await globalThis.EDWallLinks.open(body.documentLinks);
    const allowed = new Set(tags.map((tag,i) => (linked && body.anchors[i]?.tag) || body.linkTags?.[i] || tag));
    if (!documentLinks.events.length || documentLinks.events.some(e=>!allowed.has(e.tag)) ||
        (linked && body.anchors.some(a=>a && a.project !== documentLinks.project))) throw Error("Invalid document scope");
    if (handover) {
      const rawData = new TextEncoder().encode(JSON.stringify({scope,asOf,tags,documentLinks:body.documentLinks}));
      const checked = await crypto.subtle.digest("SHA-256",rawData);
      if (scope !== documentLinks.project || packet !== Array.from(new Uint8Array(checked),n=>n.toString(16).padStart(2,"0")).join("")) {
        throw Error("Invalid issue");
      }
    }
  }
  const label = scope.length <= maxFieldLength ? scope : scope.slice(0, maxFieldLength - 1)
    .replace(/[\uD800-\uDBFF]$/, "") + "…";
  const data = {
    schema: fixture.schema,
    project: {
      id: source + "-" + packet.slice(0, 16), revision: asOf, site: "Handover", timezone: "UTC",
      name: {en: "Handover register", ru: "Реестр Handover"}, scope: {en: label, ru: label}
    },
    modules: fixture.modules.map(({id}) => ({id, edition: "Portable", demoEntry: false, version: null})),
    routes: [],
    records: tags.map((tag, i) => ({
      tag, module: "Handover", document: source + " " + packet, revision: asOf, attribute: "Tag",
      evidence: "Handover #" + (i + 1), name: {en: "Register row", ru: "Строка реестра"}
    }))
  };
  if (!validate(data)) throw Error("Invalid Hub project");
  if (linked) body.anchors.forEach((anchor,i) => {
    if (anchor) {
      if (anchor.standard) Object.freeze(anchor.standard);
      sourceRows.set(data.records[i], Object.freeze(anchor));
    }
  });
  // A v1 index contains a reporting instant, not an engineering revision.
  // Retain the old lookup keys for launch references. Never infer engineering facts from a scope label.
  const provenance = Object.freeze({
    source, sender: "Handover", asOf, packet, catalogDigest: sha256, engineeringRevision: null,
    linked: linked && body.anchors.some(Boolean)
  });
  return {data, packet, scope, provenance, documentLinks, filename: "Handover · SHA-256 " + sha256, query: ""};
}

function rememberCatalog(entries, project) {
  const prior = entries.find(entry => entry.provenance?.packet === project.packet);
  if (prior) {
    if (prior.provenance.catalogDigest !== project.provenance.catalogDigest) throw Error("Conflicting register");
    return prior;
  }
  entries.push(project);
  return project;
}

// A capability belongs to this tab and this exact register. Only the row key
// and position return to its source. Each click gets a fresh, single-use reply port.
const registerSources = new Map();
function sourceError(reason) {
  return new Map([
    ["denied","accessLost"], ["project","sourceProject"], ["revision","sourceRevision"],
    ["document","sourceDocument"], ["missing","sourceMissing"], ["unavailable","editorClosed"]
  ]).get(reason) ?? "wrongRow";
}

function forgetRegister(project, reason) {
  cancelLookup(project);
  clearInterval(registerSources.get(project)?.watch);
  registerSources.get(project)?.port.close();
  registerSources.delete(project);
  const index = catalog.indexOf(project);
  if (index < 1) return;
  catalog.splice(index,1);
  if (pendingFile === project) {
    pendingFile = null;
    byId("preview-summary").textContent = "";
    byId("preview").close();
  }
  if (active === project) {
    active = catalog[0];
    if (project.provenance.linked) {
      // Never silently substitute a similarly named training record. Remove
      // the previous projection from the DOM, including collapsed controls.
      recovering = true;
      ++importRequest;
      pendingFile = null;
      byId("preview").close();
      catalogStatus("");
      byId("query").value = "";
      byId("verify-apps").querySelector("[data-back-source]")?.remove();
      for (const id of ["projects","context","project-name","project-scope","preview-summary","passport",
                        "results","count","pager","suggestions","diagram-revision","diagram","register","route",
                        "route-id","attention","modules","workflow-actions"]) byId(id).replaceChildren();
      syncLaunchContext();
    }
    notice(reason === "unavailable" ? "registerClosed" : sourceError(reason));
    render();
    if (!recovering) byId("query").focus();
  } else renderCatalog();
}

function cancelLookup(project) {
  const source = registerSources.get(project);
  if (!source) return;
  source.request?.cancel?.();
  source.request = source.returnTo = source.deferred = null;
}

function canUseRegister(project) {
  if (!project.provenance?.linked) return true;
  const source = registerSources.get(project);
  if (source && !source.tab.closed) return true;
  forgetRegister(project,"unavailable");
  return false;
}

function returnToIndex(project, source, prior) {
  if (active !== project || registerSources.get(project) !== source || source.returnTo !== prior) return;
  prior.complete?.();
  source.request = null;
  source.returnTo = null;
  // Consume the reply now. A modal must keep its focus until the user chooses
  // whether to switch projects. Keep only the selection, never the old ports.
  const {position,tag,module,query,offset,open} = prior;
  source.deferred = {position,tag,module,query,offset,open};
  if (!byId("preview").open) resumeIndex(project);
}

function resumeIndex(project) {
  const source = registerSources.get(project);
  const prior = source?.deferred;
  if (!prior) return false;
  source.deferred = null;
  if (active !== project || recovering || !canUseRegister(project) || source.tab.closed ||
      project.data.records[prior.position-1]?.tag !== prior.tag) return false;
  byId("query").value = project.query = prior.query;
  project.offset = prior.offset;
  renderSearch();
  const row = byId("results").querySelector('[data-position="' + prior.position + '"]');
  if (!row) return false;
  const passport = row.querySelector(".index-source");
  if (passport) passport.open = prior.open;
  row.querySelector('[data-locate="' + prior.module + '"]')?.focus();
  return true;
}

function trackRegisterSource(project, port, tab) {
  cancelLookup(project);
  clearInterval(registerSources.get(project)?.watch);
  registerSources.get(project)?.port.close();
  const source = {port,tab};
  registerSources.set(project,source);
  if (project.provenance.linked) source.watch = setInterval(() => canUseRegister(project),1000);
  port.onmessage = ({data}) => {
    if (registerSources.get(project) !== source || data?.catalog !== project.provenance.catalogDigest) return;
    if (data.type === "edwall.handover.revoke.v1") return forgetRegister(project,data.reason);
    const prior = source.returnTo;
    if (data.type !== "edwall.handover.back.v1" || !prior || prior.module === "Standard" || Object.keys(data).length !== 4 ||
        data.position !== prior.position || data.tag !== prior.tag) return;
    returnToIndex(project,source,prior);
  };
}

function sourceReference(project, item, module) {
  return {schema:"edwall.source.v1",module,packet:project.packet,position:project.data.records.indexOf(item)+1,
    tag:item.tag,anchor:sourceRows.get(item)};
}

function editorControl(project,item,module) {
  const group = originalRow(project,item,module);
  const save = control(tr("saveSource")+" · "+module, () => {
    if (active === project && save.isConnected && canUseRegister(project) && registerSources.has(project)) {
      saveJson(sourceReference(project,item,module), "EDWall-"+module+"-reference.json");
    }
  },"secondary");
  save.dataset.reference = module;
  group.insertBefore(save,group.lastChild);
  return group;
}

// Reserve the tab during the click, but wait for the source's permission before
// launching Standard. The address and history contain no project or record data.
function standardLookup(project,item,source,request,tab,finish) {
  const nonce = Array.from(crypto.getRandomValues(new Uint8Array(16)),
    b => b.toString(16).padStart(2,"0")).join("");
  const target = new URL(applications.get("Standard").entry,location.href);
  target.search = new URLSearchParams({lang:language,theme,ui:document.documentElement.dataset.interface});
  target.hash = "edwall-source=" + nonce;
  let port, timer, launched = false, selected = false;
  const current = () => active === project && registerSources.get(project) === source && source.request === request;
  function close(revoked = false) {
    clearTimeout(timer);
    window.removeEventListener("message",ready);
    if (!launched && !tab.closed) tab.close();
    if (revoked) port?.postMessage({revoked:true});
    port?.close();
  }
  function fail(key) {
    close();
    finish(key);
  }
  function ready(event) {
    if (!event.isTrusted || event.origin !== "null" || event.source !== tab || event.ports.length !== 1 ||
        event.data?.type !== "edwall.source.ready.v1" || event.data.nonce !== nonce ||
        event.data.receiver !== "Standard" || Object.keys(event.data).length !== 3) return;
    clearTimeout(timer);
    window.removeEventListener("message",ready);
    port = event.ports[0];
    if (!current() || tab.closed || source.tab.closed || blockedApp("Standard")) return fail("editorClosed");
    port.onmessageerror = () => fail("wrongRow");
    port.onmessage = ({data}) => {
      if (!current()) return close(true);
      if (selected) {
        if (data?.back === true && Object.keys(data).length === 1) {
          close();
          returnToIndex(project,source,request);
        }
        return;
      }
      if (data?.selected !== true || Object.keys(data).length !== 1) return fail(sourceError(data?.reason));
      selected = true;
      finish("locatedEditor",true);
    };
    port.postMessage(sourceReference(project,item,"Standard"));
    finish("selectSource");
  }
  return {
    close,
    async launch() {
      if (!await confirmLaunch("Standard")) return fail(blockedApp("Standard") ? appNotice("Standard") : "editorClosed");
      if (!current() || tab.closed || source.tab.closed || blockedApp("Standard")) return fail("editorClosed");
      window.addEventListener("message",ready);
      timer = setTimeout(() => fail("editorClosed"), 30000);
      try {
        tab.location.replace(target.href);
        launched = true;
      } catch { fail("editorClosed"); }
    }
  };
}

function originalRow(project, item, module = "Handover") {
  const editor = module !== "Handover";
  const group = element("div", undefined, editor ? "editor-link" : "row-link");
  const note = element("span", "", "small");
  note.setAttribute("role", "status");
  const caption = tr(editor ? "locate" + module : "locateRow");
  const unavailable = editor ? "editorClosed" : "noSourceTab";
  const action = control(caption, () => {
    if (!canUseRegister(project)) return;
    const source = registerSources.get(project);
    if (active !== project || !action.isConnected || !source || source.tab.closed) {
      note.textContent = tr(unavailable);
      return;
    }
    let tab;
    if (module === "Standard") {
      if (!applications.has(module) || blockedApp(module)) {
        note.textContent = tr(!applications.has(module) ? "missingFromKit" : appNotice(module));
        if (applications.has(module) && !checkingApps) {
          note.dataset.files = "pending";
          const resume = control(tr("backToSource"), () => action.focus());
          const choices = byId("verify-apps");
          choices.querySelector("[data-back-source]")?.remove();
          resume.dataset.backSource = "";
          resume.addEventListener("click", () => resume.remove());
          choices.append(resume);
          focusAppChoice();
        }
        return;
      }
      delete note.dataset.files;
      tab = window.open("about:blank","_blank");
      if (!tab) {
        note.textContent = tr(unavailable);
        return;
      }
    }
    cancelLookup(project);
    const position = project.data.records.indexOf(item) + 1;
    const request = {position, tag:item.tag, module, query:project.query, offset:project.offset,
      open:action.closest(".result").querySelector(".index-source")?.open};
    source.request = request;
    const {port1,port2} = new MessageChannel();
    action.disabled = true;
    function finish(key, selected = false) {
      clearTimeout(timer);
      port1.onmessage = null;
      port1.onmessageerror = null;
      if (module !== "Audit" || !selected) port1.close();
      action.disabled = false;
      if (registerSources.get(project) !== source) return;
      if (key === "accessLost") return forgetRegister(project,"denied");
      if (source.request !== request) return;
      if (selected && active === project) source.returnTo = request;
      if (active === project && action.isConnected) note.textContent = tr(key);
    }
    const standard = tab && standardLookup(project,item,source,request,tab,finish);
    function reject(key) {
      standard?.close();
      finish(key);
    }
    const timer = setTimeout(() => {
      if (editor) port1.postMessage({cancel:true});
      reject(unavailable);
    }, editor ? 10000 : 3000);
    request.complete = () => port1.close();
    request.cancel = () => {
      standard?.close(true);
      clearTimeout(timer);
      if (editor) port1.postMessage({cancel:true});
      port1.close();
      action.disabled = false;
    };
    port1.onmessage = ({data}) => {
      clearTimeout(timer);
      if (module !== "Audit") port1.close();
      if (data?.selected !== true || Object.keys(data).length !== 1) return reject(sourceError(data?.reason));
      if (standard) standard.launch();
      else finish(editor ? "locatedEditor" : "locatedRow", true);
    };
    port1.onmessageerror = () => reject("wrongRow");
    try {
      const target = editor ? {type:"edwall.handover.source.v1",module} : {type:"edwall.handover.locate.v1"};
      source.port.postMessage({...target, catalog:project.provenance.catalogDigest, tag:item.tag, position}, [port2]);
      if (!editor) source.tab.focus();
    } catch { reject(unavailable); }
  });
  action.dataset.locate = module;
  const ref = sourceRows.get(item);
  action.setAttribute("aria-label", caption+" · "+(ref ? [ref.tag,ref.site,ref.instance].join(" · ") : item.tag));
  group.append(action,note);
  return group;
}

function receiveCatalog() {
  const nonce = /^#edwall-handover=([0-9a-f]{32})$/.exec(location.hash)?.[1];
  if (!nonce || location.protocol !== "file:" || window.top !== window) return;
  window.addEventListener("pagehide", () => {
    for (const [project,source] of registerSources) {
      cancelLookup(project);
      clearInterval(source.watch);
      source.port.close();
    }
    registerSources.clear();
  }, {once:true});
  const sender = window.opener;
  window.opener = null;
  const target = new URL(location.href);
  target.hash = "";
  history.replaceState(null, "", target);
  if (!sender) return catalogStatus("rejected");
  const {port1, port2} = new MessageChannel();
  const request = importRequest;
  catalogStatus("waiting");
  function finish(status, sha256 = "", count = 0) {
    clearTimeout(timeout);
    port1.onmessage = port1.onmessageerror = null;
    catalogStatus(status);
    port1.postMessage({type: "edwall.portable.receipt.v1", nonce, sha256, count, status});
    port1.close();
  }
  const timeout = setTimeout(() => finish("rejected"), 180000);
  port1.onmessageerror = () => finish("rejected");
  port1.onmessage = async ({data, ports}) => {
    clearTimeout(timeout);
    port1.onmessage = port1.onmessageerror = null;
    const sha = typeof data?.sha256 === "string" && /^[a-f0-9]{64}$/.test(data.sha256) ? data.sha256 : "";
    try {
      const project = await decodeCatalog(data, nonce);
      if (project.provenance.linked && ports?.length !== 1) return finish("rejected",sha);
      if (request !== importRequest || active !== catalog[0]) return finish("rejected", sha);
      active = rememberCatalog(catalog, project);
      if (ports?.length === 1) {
        trackRegisterSource(active,ports[0],sender);
      }
      render();
      finish("received", sha, data.count);
    } catch {
      finish("rejected", sha);
    }
  };
  try {
    sender.postMessage({type: "edwall.portable.ready.v1", nonce, receiver: "Hub"}, "*", [port2]);
  } catch { finish("rejected"); }
}
receiveCatalog();
