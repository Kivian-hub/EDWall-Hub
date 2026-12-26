const registeredReceiptText = {
  en: {
    title: "Handover exchange · Technical receipts",
    boundary: "Staging and activation are separate technical events. Customer acceptance belongs to the handover set.",
    link: "Handover receipts", refresh: "Refresh receipts", older: "Load older receipts", loading: "Loading receipts…",
    unavailable: "The journal is unavailable.", empty: "No technical receipts yet.",
    route: "Route", package: "Package", baseline: "E29 baseline", status: "Technical status",
    evidence: "Evidence", staged: "Staged at Handover", details: "Receipt details",
    activation: "Activation", observe: "Check activation", observing: "Checking…",
    unobserved: "Awaiting verification", applied: "Confirmed", waiting: "Awaiting activation",
    observationError: "Verification unavailable", generation: "Generation",
    activationDetails: "Activation receipt", operation: "Operation",
    transfer: "Transfer", request: "Request", actor: "Receiver account", time: "Recorded (UTC)",
    manifest: "Manifest SHA-256", baselinePin: "E29 SHA-256",
    receiptPin: "Receipt SHA-256", policyPin: "Receiver policy SHA-256"
  },
  ru: {
    title: "Обмен с Handover · Технические квитанции",
    boundary: "Подготовка и активация учитываются отдельно. Решение заказчика относится к комплекту выдачи.",
    link: "Квитанции Handover", refresh: "Обновить квитанции", older: "Показать более ранние", loading: "Загрузка квитанций…",
    unavailable: "Журнал недоступен.", empty: "Технических квитанций пока нет.",
    route: "Маршрут", package: "Пакет", baseline: "Срез E29", status: "Технический статус",
    evidence: "Доказательство", staged: "Подготовлено в Handover", details: "Детали квитанции",
    activation: "Активация", observe: "Сверить активацию", observing: "Проверка…",
    unobserved: "Ожидает сверки", applied: "Подтверждена", waiting: "Ожидает активации",
    observationError: "Сверка недоступна", generation: "Поколение",
    activationDetails: "Квитанция активации", operation: "Операция",
    transfer: "Передача", request: "Запрос", actor: "Учётная запись получателя", time: "Получено (UTC)",
    manifest: "SHA-256 манифеста", baselinePin: "SHA-256 E29",
    receiptPin: "SHA-256 квитанции", policyPin: "SHA-256 политики получателя"
  }
};
const registeredReceiptPanel = byId("registered-handover-exchange");
const registeredReceiptStatus = element("p", "", "search mono");
registeredReceiptStatus.setAttribute("role", "status");
registeredReceiptStatus.tabIndex = -1;
const producerTitle = {"edwall-standard": "Standard", "edwall-audit": "Audit", "edwall-3d": "3D"};
const hrt = (key) => registeredReceiptText[language][key];
let registeredReceiptView;
let registeredReceiptBusy = false;
let registeredReceiptError = false;
const activationChecks = new Map();

async function refreshRegisteredReceipts(before, focusStatus = false) {
  if (!identity.handoverReceiptsEnabled) {
    registeredReceiptView = undefined;
    activationChecks.clear();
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

async function observeReceiptActivation(transferId) {
  activationChecks.set(transferId, "observing");
  renderRegisteredReceipts();
  try {
    const response = await api("handover/activation-status", {transferId});
    if (!response.ok) throw new Error("Activation observation unavailable");
    const result = await response.json();
    const entry = registeredReceiptView?.entries.find((item) => item.receipt.transferId === transferId);
    if (entry && result.state === "applied") entry.activation = result.activation;
    if (identity.handoverReceiptsEnabled) {
      activationChecks.set(transferId, result.state === "staged" ? "waiting" : "applied");
    }
  } catch {
    if (identity.handoverReceiptsEnabled) activationChecks.set(transferId, "observationError");
  } finally {
    renderRegisteredReceipts();
    Array.from(registeredReceiptPanel.querySelectorAll("tr[data-transfer-id]"))
      .find((row) => row.dataset.transferId === transferId)?.querySelector("[data-check-activation]")?.focus();
  }
}

function exchangeEvidence(label, facts) {
  const details = element("details");
  details.append(element("summary", hrt(label)));
  const list = element("dl", undefined, "details");
  for (const [key, value] of facts) {
    const row = element("div");
    const data = element("dd");
    data.append(element("code", value));
    row.append(element("dt", hrt(key)), data);
    list.append(row);
  }
  details.append(list);
  return details;
}

function receiptDetails({receipt, baseline, policySha256, receiptSha256}) {
  return exchangeEvidence("details", [
    ["transfer", receipt.transferId], ["request", receipt.requestId], ["actor", receipt.actorId],
    ["time", receipt.recordedAt], ["manifest", receipt.reference.manifestSha256],
    ["baselinePin", baseline.sha256], ["receiptPin", receiptSha256], ["policyPin", policySha256]
  ]);
}

function activationCell(cell, entry) {
  const transferId = entry.receipt.transferId;
  const check = activationChecks.get(transferId);
  const activation = entry.activation;
  const status = activation ? hrt("applied") + " · " + hrt("generation") + " " + activation.receipt.generation
    : hrt(check || "unobserved");
  const label = element("span", status, activation ? "status applied" : "status");
  cell.append(label);
  if (activation) {
    const {receipt, receiptSha256, policySha256} = activation;
    cell.append(exchangeEvidence("activationDetails", [
      ["operation", receipt.operationId], ["actor", receipt.actorId], ["time", receipt.recordedAt],
      ["receiptPin", receiptSha256], ["policyPin", policySha256]
    ]));
  }
  if (identity.handoverActivationEnabled) {
    const checkButton = control(hrt("observe"), () => observeReceiptActivation(transferId));
    checkButton.dataset.checkActivation = "";
    checkButton.disabled = check === "observing";
    cell.append(checkButton);
    if (activation && check === "observationError") cell.append(element("div", hrt(check)));
  }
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
  registeredReceiptStatus.textContent = message;
  panel.replaceChildren(header, boundary, registeredReceiptStatus);
  if (focusStatus) registeredReceiptStatus.focus();
  if (!view?.entries.length) {
    if (view && !registeredReceiptBusy) panel.append(element("p", hrt("empty"), "search"));
    return;
  }
  const region = element("div", undefined, "table");
  const table = element("table");
  const head = table.createTHead().insertRow();
  for (const key of ["route", "package", "baseline", "status", "activation", "evidence"]) {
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
    activationCell(row.insertCell(), entry);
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
