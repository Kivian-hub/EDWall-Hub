const ew02Text = {
  en: {
    title: "EW-02 · Standard → Hub → 3D route",
    scope: "Training structural; receipt verified against the active receiver revision",
    loading: "Loading the EW-02 route…",
    unavailable: "The EW-02 route is unavailable.",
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
    title: "EW-02 · маршрут Standard → Hub → 3D",
    scope: "Учебная структурная проверка; квитанция сверена с активной ревизией получателя",
    loading: "Загрузка маршрута EW-02…",
    unavailable: "Маршрут EW-02 недоступен.",
    rowsLabel: "строк",
    passedLabel: "пройдено",
    cells: "проверок",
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
    if (!response.ok) throw new Error("EW-02 route is unavailable");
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
  if (!identity.ew02Enabled) { panel.hidden = true; return; }
  panel.hidden = false;
  const header = element("div", undefined, "panel-head");
  const title = element("h2", ew02T("title"));
  title.id = "ew02-route-title";
  header.append(title, element("span", "EW-02", "small"));
  panel.replaceChildren(header, element("p", ew02T("scope"), "route-actions small"));
  if (ew02Busy) { panel.append(element("p", ew02T("loading"), "route-actions")); return; }
  if (!ew02Data) { panel.append(element("p", ew02T("unavailable") + (ew02Message ? " · " + ew02Message : ""), "route-actions")); return; }
  const summary = ew02Data.summary;
  const rowCount = summary && Number.isInteger(summary.rows) ? summary.rows : ew02Data.rows.length;
  const passCount = summary && Number.isInteger(summary.hubPass) ? summary.hubPass : "—";
  const cellsText = summary && Number.isInteger(summary.hubCellsPass)
    ? " · " + summary.hubCellsPass + " " + ew02T("cells") : "";
  panel.append(element("p", rowCount + " " + ew02T("rowsLabel") + " · "
    + passCount + "/" + rowCount + " " + ew02T("passedLabel") + cellsText, "route-actions small"));
  const notice = element("p", "", "route-actions small");
  notice.setAttribute("role", "status");
  if (ew02Message) {
    const [kind, rowId] = ew02Message.split("|");
    notice.textContent = ew02T(kind) + (rowId ? " · " + rowId : "");
  }
  panel.append(notice);
  const list = element("div", undefined, "table");
  for (const row of ew02Data.rows) {
    const line = element("div", undefined, "route-actions");
    line.append(element("strong", row.rowId),
      document.createTextNode(" · " + row.source + " → " + row.recipient + " · " + row.format
        + " · " + row.profile + " · " + ew02T("active") + " " + row.activeRevision
        + " · " + ew02T("receipt") + " " + row.hubReceiptId));
    if (identity.role === "coordinator") {
      const button = control(ew02T("verify") + " · " + row.rowId, () => ew02Verify(row));
      button.disabled = ew02Busy;
      line.append(button);
    }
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
