// Only the receiver-generated capability carries the catalog and receipt.
// The opener sees a readiness signal with its own nonce and no project data.
function catalogStatus(state) {
  const status = byId("catalog-receipt");
  status.dataset.state = state;
  status.hidden = !state;
  status.textContent = state ? tr("catalog" + state) : "";
  if (state === "received") {
    status.textContent += " · " + active.data.records.length + " · Audit SHA-256 " + active.packet;
  }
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
  if (schema !== "edwall.handover.catalog.v1" || Object.keys(body).length !== 5
      || typeof scope !== "string" || !scope.trim() || scope.length > 512
      || !(utc(asOf) || (typeof asOf === "string" && /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$/.test(asOf)
        && Number.isFinite(Date.parse(asOf)) && new Date(asOf).toISOString() === asOf))
      || typeof packet !== "string" || !/^[a-f0-9]{64}$/.test(packet)
      || !Array.isArray(tags) || tags.length !== count || !tags.every(validText) || !unique(tags)) {
    throw Error("Invalid Handover catalog");
  }

  const label = scope.length <= maxFieldLength ? scope : scope.slice(0, maxFieldLength - 1) + "…";
  const data = {
    schema: fixture.schema,
    project: {
      id: "Audit-" + packet.slice(0, 16), revision: asOf, site: "Handover", timezone: "UTC",
      name: {en: "Handover register", ru: "Реестр Handover"}, scope: {en: label, ru: label}
    },
    modules: fixture.modules.map(({id}) => ({id, edition: "Portable", demoEntry: false, version: null})),
    routes: [],
    records: tags.map((tag, i) => ({
      tag, module: "Handover", document: "Audit " + packet, revision: asOf, attribute: "Tag",
      evidence: "Handover #" + (i + 1), name: {en: "Register row", ru: "Строка реестра"}
    }))
  };
  if (!validate(data)) throw Error("Invalid Hub project");
  return {data, packet, scope, filename: "Handover · SHA-256 " + sha256, query: ""};
}

function receiveCatalog() {
  const nonce = /^#edwall-handover=([0-9a-f]{32})$/.exec(location.hash)?.[1];
  if (!nonce || location.protocol !== "file:" || window.top !== window) return;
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
  port1.onmessage = async ({data}) => {
    clearTimeout(timeout);
    port1.onmessage = port1.onmessageerror = null;
    const sha = typeof data?.sha256 === "string" && /^[a-f0-9]{64}$/.test(data.sha256) ? data.sha256 : "";
    try {
      const project = await decodeCatalog(data, nonce);
      if (request !== importRequest || active !== catalog[0]) return finish("rejected", sha);
      catalog.push(project);
      active = project;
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
