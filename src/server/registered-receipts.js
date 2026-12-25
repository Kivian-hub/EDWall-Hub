const registeredReceiptText = {
  en: {
    title: "Handover exchange · Technical receipts",
    boundary: "This journal records staging at the receiver. Activation and acceptance are separate actions.",
    link: "Handover receipts", refresh: "Refresh receipts", older: "Load older receipts", loading: "Loading receipts…",
    unavailable: "The journal is unavailable.", empty: "No technical receipts yet.",
    route: "Route", package: "Package", baseline: "E29 baseline", status: "Technical status",
    evidence: "Evidence", staged: "Staged at Handover", details: "Receipt details",
    transfer: "Transfer", request: "Request", actor: "Receiver account", time: "Recorded (UTC)",
    manifest: "Manifest SHA-256", baselinePin: "E29 SHA-256",
    receiptPin: "Receipt SHA-256", policyPin: "Receiver policy SHA-256"
  },
  ru: {
    title: "Обмен с Handover · Технические квитанции",
    boundary: "Журнал фиксирует подготовку пакета у получателя. Активация и приёмка учитываются отдельно.",
    link: "Квитанции Handover", refresh: "Обновить квитанции", older: "Показать более ранние", loading: "Загрузка квитанций…",
    unavailable: "Журнал недоступен.", empty: "Технических квитанций пока нет.",
    route: "Маршрут", package: "Пакет", baseline: "Срез E29", status: "Технический статус",
    evidence: "Доказательство", staged: "Подготовлено в Handover", details: "Детали квитанции",
    transfer: "Передача", request: "Запрос", actor: "Учётная запись получателя", time: "Получено (UTC)",
    manifest: "SHA-256 манифеста", baselinePin: "SHA-256 E29",
    receiptPin: "SHA-256 квитанции", policyPin: "SHA-256 политики получателя"
  }
};
const registeredReceiptPanel = byId("registered-handover-exchange");
const producerTitle = {"edwall-standard": "Standard", "edwall-audit": "Audit", "edwall-3d": "3D"};
const hrt = (key) => registeredReceiptText[language][key];
let registeredReceiptView;
let registeredReceiptBusy = false;
let registeredReceiptError = false;

async function refreshRegisteredReceipts(before, focusStatus = false) {
  if (!identity.handoverReceiptsEnabled) {
    registeredReceiptView = undefined;
    renderRegisteredReceipts();
    return;
  }
  if (registeredReceiptBusy) return;
  registeredReceiptBusy = true;
  registeredReceiptError = false;
  renderRegisteredReceipts();
  const path = "handover/receipts" + (before ? "?before=" + encodeURIComponent(before) : "");
  try {
    const response = await api(path);
    if (response.status === 403 || response.status === 404) {
      identity.handoverReceiptsEnabled = false;
      registeredReceiptView = undefined;
      return;
    }
    if (!response.ok) throw new Error("Receipt journal unavailable");
    const page = await response.json();
    if (identity.handoverReceiptsEnabled) {
      if (before && registeredReceiptView) page.entries = [...registeredReceiptView.entries, ...page.entries];
      registeredReceiptView = page;
    }
  } catch {
    registeredReceiptError = true;
  } finally {
    registeredReceiptBusy = false;
    renderRegisteredReceipts(focusStatus);
  }
}

function receiptDetails(entry) {
  const {receipt, baseline, policySha256, receiptSha256} = entry;
  const details = element("details");
  details.append(element("summary", hrt("details")));
  const list = element("dl", undefined, "details");
  for (const [key, value] of [
    ["transfer", receipt.transferId], ["request", receipt.requestId], ["actor", receipt.actorId],
    ["time", receipt.recordedAt], ["manifest", receipt.reference.manifestSha256],
    ["baselinePin", baseline.sha256], ["receiptPin", receiptSha256], ["policyPin", policySha256]
  ]) {
    const row = element("div");
    const data = element("dd");
    data.append(element("code", value));
    row.append(element("dt", hrt(key)), data);
    list.append(row);
  }
  details.append(list);
  return details;
}

function renderRegisteredReceipts(focusStatus = false) {
  const panel = registeredReceiptPanel;
  panel.hidden = !identity.handoverReceiptsEnabled;
  const link = byId("registered-receipts-link");
  link.hidden = panel.hidden;
  link.textContent = hrt("link");
  if (panel.hidden) {
    panel.replaceChildren();
    return;
  }
  const header = element("div", undefined, "panel-head");
  const title = element("h2", hrt("title"));
  title.id = "registered-handover-title";
  const refresh = control(hrt("refresh"), () => refreshRegisteredReceipts(undefined, true));
  refresh.disabled = registeredReceiptBusy;
  header.append(title, refresh);
  const boundary = element("p", hrt("boundary"), "search");
  const view = registeredReceiptView;
  const message = registeredReceiptBusy ? hrt("loading") : registeredReceiptError ? hrt("unavailable")
    : view ? [view.projectId, view.scope, view.entries.length].join(" · ") : "";
  const status = element("p", message, "search mono");
  status.setAttribute("role", "status");
  status.tabIndex = -1;
  panel.replaceChildren(header, boundary, status);
  if (focusStatus) status.focus();
  if (!view?.entries.length) {
    if (view && !registeredReceiptBusy) panel.append(element("p", hrt("empty"), "search"));
    return;
  }
  const region = element("div", undefined, "table");
  const table = element("table");
  const head = table.createTHead().insertRow();
  for (const key of ["route", "package", "baseline", "status", "evidence"]) {
    const cell = element("th", hrt(key));
    cell.scope = "col";
    head.append(cell);
  }
  const body = table.createTBody();
  for (const entry of view.entries) {
    const {receipt, baseline, producer} = entry;
    const row = body.insertRow();
    row.dataset.transferId = receipt.transferId;
    row.insertCell().textContent = producerTitle[producer] + " → Handover · " + receipt.slot;
    row.insertCell().append(element("code", receipt.reference.packageId + " / " + receipt.reference.revision));
    row.insertCell().append(element("code", baseline.id + " / " + baseline.revision));
    row.insertCell().textContent = hrt("staged");
    row.insertCell().append(receiptDetails(entry));
  }
  region.append(table);
  panel.append(region);
  if (view.nextBefore) {
    const more = control(hrt("older"), () => refreshRegisteredReceipts(view.nextBefore, true));
    more.disabled = registeredReceiptBusy;
    const footer = element("div", undefined, "search");
    footer.append(more);
    panel.append(footer);
  }
}
