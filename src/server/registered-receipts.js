const registeredReceiptText = {
  en: {
    E04: "Requirements", E16: "Verified data", E17: "Confirmed model", version: "Revision",
    pending: "Awaiting dispatch", retry: "Retry sending", unavailablePeer: "Receiver unavailable",
    denied: "Check access with the receiver", conflict: "Check the package and receiver registration",
    count: "Receipt count", commissioning: "Commissioning", training: "Training project", approvedSet: "Project snapshot",
    title: "Transfer receipts from Handover",
    boundary: "A package can be received before it is applied. The customer decides separately whether to accept the handover set.",
    link: "Handover receipts", refresh: "Refresh receipts", older: "Load older receipts", loading: "Loading receipts…",
    unavailable: "The journal is unavailable.", empty: "No receipts yet.",
    route: "Route", package: "Package", baseline: "Baseline", status: "Receipt status",
    evidence: "Receipt", staged: "Received by Handover", details: "Receipt details",
    activation: "Application", observe: "Check application", observing: "Checking…",
    unobserved: "Awaiting verification", applied: "Applied", waiting: "Awaiting application",
    observationError: "Verification unavailable", generation: "Update no.",
    activationDetails: "Application receipt", operation: "Operation",
    transfer: "Transfer", request: "Request", actor: "Receiver account", time: "Recorded (UTC)",
    manifest: "Manifest SHA-256", baselinePin: "Baseline SHA-256",
    receiptPin: "Receipt SHA-256", policyPin: "Receiver policy SHA-256"
  },
  ru: {
    E04: "Требования", E16: "Проверенные данные", E17: "Подтверждённая модель", version: "Редакция",
    pending: "Ожидает отправки", retry: "Повторить отправку", unavailablePeer: "Получатель недоступен",
    denied: "Проверьте права у получателя", conflict: "Сверьте пакет и регистрацию получателя",
    count: "Количество квитанций", commissioning: "Пусконаладка", training: "Учебный проект", approvedSet: "Срез проекта",
    title: "Квитанции передачи в Handover",
    boundary: "Пакет можно получить до его применения. Решение о приёмке комплекта заказчик принимает отдельно.",
    link: "Квитанции Handover", refresh: "Обновить квитанции", older: "Показать более ранние", loading: "Загрузка квитанций…",
    unavailable: "Журнал недоступен.", empty: "Квитанций пока нет.",
    route: "Маршрут", package: "Пакет", baseline: "Срез проекта", status: "Получение",
    evidence: "Квитанция", staged: "Получено в Handover", details: "Детали квитанции",
    activation: "Применение", observe: "Проверить применение", observing: "Проверка…",
    unobserved: "Ожидает сверки", applied: "Применено", waiting: "Ожидает применения",
    observationError: "Сверка недоступна", generation: "Обновление №",
    activationDetails: "Квитанция применения", operation: "Операция",
    transfer: "Передача", request: "Запрос", actor: "Учётная запись получателя", time: "Получено (UTC)",
    manifest: "SHA-256 манифеста", baselinePin: "SHA-256 среза",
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

const receiptKey = (transferId, recipient) => JSON.stringify([recipient, transferId]);

async function retryPending({recipient, transferId}) {
  if (registeredReceiptBusy || !identity.handoverReceiptsEnabled) return;
  registeredReceiptBusy = true;
  renderRegisteredReceipts();
  try {
    const response = await api("handover/retry", {recipient, transferId});
    if (!response.ok) throw Error("Retry failed");
    const result = await response.json();
    if (!Object.hasOwn(result.recipients, recipient)) throw Error("Missing destination");
  } catch {
    registeredReceiptBusy = false;
    registeredReceiptError = true;
    renderRegisteredReceipts(true);
    return;
  }
  registeredReceiptBusy = false;
  await refreshRegisteredReceipts(undefined, true);
}

async function observeReceiptActivation(transferId, recipient) {
  const key = receiptKey(transferId, recipient);
  activationChecks.set(key, "observing");
  renderRegisteredReceipts();
  try {
    const response = await api("handover/activation-status", {transferId, recipient});
    if (!response.ok) throw new Error("Activation observation unavailable");
    const result = await response.json();
    const entry = registeredReceiptView?.entries.find((item) => item.receipt.transferId === transferId && item.recipient === recipient);
    if (entry && result.state === "applied") entry.activation = result.activation;
    if (identity.handoverReceiptsEnabled) {
      activationChecks.set(key, result.state === "staged" ? "waiting" : "applied");
    }
  } catch {
    if (identity.handoverReceiptsEnabled) activationChecks.set(key, "observationError");
  } finally {
    renderRegisteredReceipts();
    Array.from(registeredReceiptPanel.querySelectorAll("tr[data-transfer-id]"))
      .find((row) => row.dataset.transferId === transferId && row.dataset.recipient === recipient)?.querySelector("[data-check-activation]")?.focus();
  }
}

function receiptDate(value) {
  const parts = /^(\d{4})-(\d\d)-(\d\d)T(\d\d:\d\d:\d\d(?:\.\d+)?)Z$/.exec(value);
  if (!parts) return value;
  const [, year, month, day, time] = parts;
  const date = language === "ru" ? [day, month, year].join(".") : [year, month, day].join("-");
  return date + " " + time;
}

function exchangeEvidence(label, facts) {
  const details = element("details");
  details.append(element("summary", hrt(label)));
  const list = element("dl", undefined, "details");
  for (const [key, value] of facts) {
    const row = element("div");
    const data = element("dd");
    data.append(element("code", key === "time" ? receiptDate(value) : value));
    row.append(element("dt", hrt(key)), data);
    list.append(row);
  }
  details.append(list);
  return details;
}

function receiptLabel(value, slot) {
  // The wire identifiers are retained on the receipt and used for subsequent requests.
  const generated = /^(?:tx|stage|key|apply)-(?:E04|E16|E17)$/;
  return generated.test(value) ? hrt(slot) : value;
}

function receiptDetails({receipt, baseline, policySha256, receiptSha256}) {
  return exchangeEvidence("details", [
    ["transfer", receiptLabel(receipt.transferId, receipt.slot)], ["request", receiptLabel(receipt.requestId, receipt.slot)], ["actor", receipt.actorId],
    ["time", receipt.recordedAt], ["manifest", receipt.reference.manifestSha256],
    ["baselinePin", baseline.sha256], ["receiptPin", receiptSha256], ["policyPin", policySha256]
  ]);
}

function activationCell(cell, entry) {
  const transferId = entry.receipt.transferId;
  const check = activationChecks.get(receiptKey(transferId, entry.recipient));
  const activation = entry.activation;
  const status = activation ? hrt("applied") + " · " + hrt("generation") + " " + activation.receipt.generation
    : hrt(check || "unobserved");
  const label = element("span", status, activation ? "status applied" : "status");
  cell.append(label);
  if (activation) {
    const {receipt, receiptSha256, policySha256} = activation;
    cell.append(exchangeEvidence("activationDetails", [
      ["operation", receiptLabel(receipt.operationId, receipt.slot)], ["actor", receipt.actorId], ["time", receipt.recordedAt],
      ["receiptPin", receiptSha256], ["policyPin", policySha256]
    ]));
  }
  if (identity.handoverActivationEnabled) {
    const checkButton = control(hrt("observe"), () => observeReceiptActivation(transferId, entry.recipient));
    checkButton.dataset.checkActivation = "";
    checkButton.disabled = check === "observing";
    cell.append(checkButton);
    if (activation && check === "observationError") cell.append(element("div", hrt(check)));
  }
}

function receiptScope(view) {
  return [/^[0-9a-f]{32}$/i.test(view.projectId) ? hrt("training") : view.projectId,
          view.scope === "commissioning" ? hrt("commissioning") : view.scope].join(" · ");
}

function renderRegisteredReceipts(focusStatus = false) {
  const panel = registeredReceiptPanel;
  panel.hidden = !identity.handoverReceiptsEnabled;
  scheduleTasks();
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
    : view ? receiptScope(view) + " · " + hrt("count") + " " + view.entries.length : "";
  registeredReceiptStatus.textContent = message;
  panel.replaceChildren(header, boundary, registeredReceiptStatus);
  if (focusStatus) registeredReceiptStatus.focus();
  for (const pending of view?.pending || []) {
    const state = pending.state === "unavailable" ? "unavailablePeer" : pending.state;
    const line = element("p", [pending.recipient, hrt(pending.purpose), hrt(state)].join(" · ") + " ", "search");
    if (state !== "conflict") {
      const retry = control(hrt("retry"), () => retryPending(pending));
      retry.disabled = registeredReceiptBusy;
      retry.setAttribute("aria-label", [hrt("retry"), pending.recipient, hrt(pending.purpose)].join(" · "));
      line.append(retry);
    }
    line.dataset.pending = receiptKey(pending.transferId, pending.recipient);
    panel.append(line);
  }
  if (!view?.entries.length) {
    if (view && !registeredReceiptBusy) panel.append(element("p", hrt("empty"), "search"));
    return;
  }
  const region = element("div", undefined, "table");
  const table = element("table");
  table.setAttribute("role", "table");
  table.setAttribute("aria-labelledby", title.id);
  const head = table.createTHead().insertRow();
  for (const key of ["route", "package", "baseline", "status", "activation", "evidence"]) {
    const cell = element("th", hrt(key));
    cell.scope = "col";
    head.append(cell);
  }
  const body = table.createTBody();
  body.setAttribute("role", "rowgroup");
  for (const entry of view.entries) {
    const {receipt, baseline, producer} = entry;
    const row = body.insertRow();
    row.setAttribute("role", "row");
    row.dataset.transferId = receipt.transferId;
    if (entry.recipient) row.dataset.recipient = entry.recipient;
    row.insertCell().textContent = producerTitle[producer] + " → Handover" + (entry.recipient ? " · " + entry.recipient : "");
    const {packageId, revision} = receipt.reference;
    const title = /^(st-e04|E16-[a-f0-9]{24}|confirmed-model)$/.test(packageId) ? hrt(receipt.slot) : packageId;
    const edition = /^(AU|3D)-[0-9]+$/.test(revision) ? hrt("version") + " " + revision.split("-")[1] : revision;
    const snapshot = baseline.id === "COHERENT-BASE" ? hrt("approvedSet") : baseline.id;
    row.insertCell().textContent = title + " / " + edition;
    row.insertCell().textContent = snapshot + " / " + baseline.revision;
    row.insertCell().textContent = hrt("staged");
    activationCell(row.insertCell(), entry);
    row.insertCell().append(receiptDetails(entry));
    for (const cell of row.cells) {
      // Keep the table headers for assistive technology at narrow widths.
      const caption = element("span", head.cells[cell.cellIndex].textContent, "receipt-label");
      caption.setAttribute("aria-hidden", "true");
      cell.setAttribute("role", "cell");
      cell.prepend(caption);
    }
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
