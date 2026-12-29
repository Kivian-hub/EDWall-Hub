const ew02Text = {
  en: {
    title: "Standard → Hub → 3D route",
    scope: "Training example. Check the receipt against the active revision at the receiver.",
    route: "Route", example:"Training profile",
    loading: "Loading the route…",
    unavailable: "The route is unavailable.",
    rowsLabel: "rows",
    passedLabel: "passed",
    cells: "checks",
    active: "Active revision",
    receipt: "Hub receipt",
    verify: "Verify active receipt",
    verified: "Receipt verified against active revision",
    mismatch: "Receipt does not match the active revision",
    rejected: "The verification request was rejected"
  },
  ru: {
    title: "Маршрут Standard → Hub → 3D",
    scope: "Учебный пример. Сверьте квитанцию с действующей ревизией у получателя.",
    route: "Маршрут", example:"Учебный профиль",
    loading: "Загрузка маршрута…",
    unavailable: "Маршрут недоступен.",
    rowsLabel: "строк",
    passedLabel: "пройдено",
    cells: "Проверок",
    active: "Активная ревизия",
    receipt: "Квитанция Hub",
    verify: "Проверить активную квитанцию",
    verified: "Квитанция совпала с активной ревизией",
    mismatch: "Квитанция не совпадает с активной ревизией",
    rejected: "Запрос проверки отклонён"
  }
};

let ew02Data = null;
let ew02Busy = false;
let ew02Message = "";

const ew02T = (key) => ew02Text[language][key];

function ew02RequestBody(row) {
  return {
    action: "verify_active_receipt", rowId: row.rowId,
    receiptId: row.hubReceiptId, receiptSha256: row.hubReceiptSha256,
    activeRevision: row.activeRevision, activePackageId: row.activePackageId,
    activeDataDigest: row.activeDataDigest
  };
}

async function ew02Load() {
  if (!identity.ew02Enabled) return;
  ew02Busy = true;
  renderEw02();
  try {
    const response = await api("ew02");
    if (!response.ok) throw new Error("route is unavailable");
    ew02Data = await response.json();
    ew02Message = "";
  } catch {
    ew02Data = null;
    ew02Message = "unavailable";
  } finally {
    ew02Busy = false;
    renderEw02();
  }
}

async function ew02Verify(row) {
  if (ew02Busy) return;
  ew02Busy = true;
  ew02Message = "";
  renderEw02();
  try {
    const response = await api("ew02", ew02RequestBody(row));
    const data = await response.json();
    if (response.ok && data.verified === true) ew02Message = "verified|" + row.rowId;
    else if (data.error === "ACTIVE_REVISION_MISMATCH" || data.error === "RECEIPT_MISMATCH") ew02Message = "mismatch|" + row.rowId;
    else ew02Message = "rejected";
  } catch {
    ew02Message = "rejected";
  } finally {
    ew02Busy = false;
    renderEw02();
  }
}

function renderEw02() {
  const panel = byId("ew02-route");
  if (!identity.ew02Enabled) { panel.hidden = true; panel.replaceChildren(); return; }
  panel.hidden = false;
  const header = element("div", undefined, "panel-head");
  const title = element("h2", ew02T("title"));
  title.id = "ew02-route-title";
  header.append(title);
  panel.replaceChildren(header, element("p", ew02T("scope"), "route-actions small"));
  if (ew02Busy) { panel.append(element("p", ew02T("loading"), "route-actions")); return; }
  if (!ew02Data) { panel.append(element("p", ew02T("unavailable"), "route-actions")); return; }
  const summary = ew02Data.summary;
  const rowCount = summary && Number.isInteger(summary.rows) ? summary.rows : ew02Data.rows.length;
  const passCount = summary && Number.isInteger(summary.hubPass) ? summary.hubPass : "—";
  const cellsText = summary && Number.isInteger(summary.hubCellsPass)
    ? " · " + (language === "ru" ? ew02T("cells") + " · " + summary.hubCellsPass
      : summary.hubCellsPass + " " + ew02T("cells")) : "";
  panel.append(element("p", rowCount + " " + ew02T("rowsLabel") + " · "
    + passCount + "/" + rowCount + " " + ew02T("passedLabel") + cellsText, "route-actions small"));
  const notice = element("p", "", "route-actions small");
  notice.setAttribute("role", "status");
  if (ew02Message) {
    const [kind, rowId] = ew02Message.split("|");
    const index = ew02Data.rows.findIndex(row=>row.rowId===rowId);
    notice.textContent = ew02T(kind) + (index >= 0 ? " · " + ew02T("route") + " " + (index+1) : "");
  }
  panel.append(notice);
  const list = element("div", undefined, "table");
  for (const [index,row] of ew02Data.rows.entries()) {
    const line = element("div", undefined, "route-actions");
    const label = ew02T("route")+" "+(index+1);
    const profile = row.profile === "synthetic" ? ew02T("example") : row.profile;
    line.append(element("strong", label),
      document.createTextNode(" · " + row.source + " → " + row.recipient + " · " + row.format.toUpperCase()
        + " · " + profile + " · " + ew02T("active") + " " + row.activeRevision));
    if (identity.role === "coordinator") {
      const button = control(ew02T("verify") + " · " + label, () => ew02Verify(row));
      button.disabled = ew02Busy;
      line.append(button);
    }
    const receipt = element("details");
    receipt.append(element("summary",ew02T("receipt")),element("code","SHA-256 "+row.hubReceiptSha256));
    line.append(receipt);
    list.append(line);
  }
  panel.append(list);
}

function syncEw02Route() {
  if (identity.ew02Enabled && !ew02Data && !ew02Busy && !ew02Message) ew02Load();
  else renderEw02();
}

byId("language").addEventListener("change", () => { if (identity.ew02Enabled) renderEw02(); });
if (identity.ew02Enabled) syncEw02Route();
