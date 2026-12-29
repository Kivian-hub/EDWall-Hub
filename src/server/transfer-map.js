const ct3Text = {
  en: {
    sample: "Training baseline", transferFailed: "Transfer refused. Check the package and recipient.",
    chooseRevision: "The revision is unavailable. Select another publication.",
    conflict: "The transfer changed. Refresh the journal before retrying.",
    receiptNumber: "Operation reference", transferNumber: "Transfer reference",
    title: "Server exchange", refresh: "Refresh journal", issue: "Publication", branches: "Recipients",
    stage: "Stage selected", active: "Applied revision", candidate: "Candidate revision",
    recipient: "Recipient", transfer: "Transfer", generation: "Generation", state: "State",
    preview: "Preview", activate: "Apply revision", cancel: "Cancel transfer", retry: "Retry unconfirmed requests",
    staged: "Awaiting application", applied: "Applied", cancelled: "Cancelled", restored: "Restored",
    idle: "No transfer", files: "Package files", receipts: "Receipt journal", operation: "Operation",
    previous: "Previous revision", current: "Current revision", actor: "Actor", time: "Time (UTC)",
    loading: "Waiting for server…", ready: "Journal refreshed.",
    unknown: "The response was lost. Retry to recover the result on the same operation.",
    unavailable: "The journal could not be loaded.", stale: "The applied revision changed. Preview again.",
    choose: "Choose a recipient.", denied: "Access to the exchange journal has changed."
  },
  ru: {
    sample: "Учебный срез", transferFailed: "Передача отклонена. Проверьте пакет и получателя.",
    chooseRevision: "Ревизия недоступна. Выберите другую публикацию.",
    conflict: "Передача изменилась. Обновите журнал и повторите попытку.",
    receiptNumber: "Номер операции", transferNumber: "Номер передачи",
    title: "Обмен на сервере", refresh: "Обновить журнал", issue: "Публикация", branches: "Получатели",
    stage: "Подготовить для выбранных", active: "Применённая ревизия", candidate: "Ревизия кандидата",
    recipient: "Получатель", transfer: "Передача", generation: "Поколение", state: "Состояние",
    preview: "Предпросмотр", activate: "Применить ревизию", cancel: "Отменить передачу", retry: "Повторить запросы без ответа",
    staged: "Ожидает применения", applied: "Применено", cancelled: "Отменено", restored: "Восстановлено",
    idle: "Передачи нет", files: "Файлы пакета", receipts: "Журнал квитанций", operation: "Операция",
    previous: "Предыдущая ревизия", current: "Текущая ревизия", actor: "Участник", time: "Время (UTC)",
    loading: "Ожидается ответ сервера…", ready: "Журнал обновлён.",
    unknown: "Ответ потерян. Повторите запрос, чтобы получить результат той же операции.",
    unavailable: "Не удалось загрузить журнал.", stale: "Применённая ревизия изменилась. Откройте предпросмотр снова.",
    choose: "Выберите получателя.", denied: "Доступ к журналу обмена изменился."
  }
};
const serverExchange = byId("ct3-exchange");
let exchangeView;
let exchangeBusy = false;
let exchangeMessage = "";
let exchangeErrors = [];
let exchangeRetry = [];
let exchangeRecipients = new Set();
let exchangeRevision;
let exchangeSelection;
let exchangePreview;
const ct = (key) => ct3Text[language][key] ?? key;
const revisionOf = (reference) => reference?.revision ?? "—";
const exchangeRecipient = id => id === "handover-a" ? "Handover A" : id === "handover-b" ? "Handover B" : id;

function exchangeDenied() {
  identity.transferEnabled = false;
  exchangeView = exchangeSelection = exchangePreview = undefined;
  exchangeRetry = [];
  exchangeErrors = [];
  exchangeRecipients.clear();
  exchangeRevision = undefined;
  exchangeMessage = "denied";
}

async function transferRequest(body) {
  const response = await api("transfer", body);
  if (response.status === 403 || response.status === 404) {
    exchangeDenied();
    return undefined;
  }
  if (response.status >= 500) throw new Error("server unavailable");
  return {ok: response.ok, data: await response.json()};
}

async function readTransferJournal() {
  const result = await transferRequest();
  if (!identity.transferEnabled || !result?.ok) return;
  const view = result.data;
  if (!exchangeView) {
    exchangeRecipients = new Set(Object.keys(view.recipients));
    exchangeRevision = view.packages[0]?.revision;
  }
  exchangeView = view;
}

async function refreshTransferMap() {
  exchangeBusy = true;
  exchangeMessage = "loading";
  exchangeErrors = [];
  exchangePreview = undefined;
  renderTransferMap();
  try {
    await readTransferJournal();
    if (identity.transferEnabled) exchangeMessage = exchangeRetry.length ? "unknown" : "ready";
  } catch {
    exchangeMessage = "unavailable";
  } finally {
    exchangeBusy = false;
    renderTransferMap(true);
  }
}

function syncTransferMap() {
  if (!identity.transferEnabled && exchangeView) exchangeDenied();
  if (identity.transferEnabled && !exchangeView && !exchangeBusy) refreshTransferMap();
  else renderTransferMap();
}

function transferCommand(action, recipientId, fields) {
  const {projectId, slot} = exchangeView;
  return {action, projectId, recipientId, slot, ...fields};
}

async function executeTransferBatch(commands) {
  exchangeBusy = true;
  exchangeMessage = "loading";
  exchangeErrors = [];
  exchangeRetry = [];
  exchangePreview = undefined;
  renderTransferMap();
  try {
    for (const command of commands) {
      try {
        const result = await transferRequest(command.requestId ? {...command, requestId: crypto.randomUUID()} : command);
        if (!result) return;
        if (!result.ok) exchangeErrors.push([command.recipientId, result.data.error, result.data.locator]);
      } catch {
        exchangeRetry.push(command);
      }
    }
    await readTransferJournal();
    if (identity.transferEnabled) exchangeMessage = exchangeRetry.length ? "unknown" : "ready";
  } catch {
    exchangeMessage = exchangeRetry.length ? "unknown" : "unavailable";
  } finally {
    exchangeBusy = false;
    renderTransferMap(true);
  }
}

async function previewTransfer(recipientId, transferId) {
  exchangeBusy = true;
  exchangeMessage = "loading";
  exchangeErrors = [];
  exchangePreview = undefined;
  renderTransferMap();
  try {
    const result = await transferRequest(transferCommand("preview", recipientId, {transferId}));
    if (!identity.transferEnabled || !result) return;
    if (result.ok) exchangePreview = result.data;
    else exchangeErrors.push([recipientId, result.data.error, result.data.locator]);
    exchangeMessage = "";
  } catch {
    exchangeMessage = "unavailable";
  } finally {
    exchangeBusy = false;
    renderTransferMap(true);
  }
}

function exchangeButton(label, action, writes = false) {
  const button = control(ct(label), action);
  button.disabled = exchangeBusy || (writes && exchangeRetry.length > 0);
  return button;
}

function exchangeTable(headers, rows) {
  const region = element("div", undefined, "table");
  region.tabIndex = 0;
  region.setAttribute("role", "region");
  region.setAttribute("aria-label", ct(headers[0] === "recipient" ? "branches" : "receipts"));
  const table = element("table");
  const head = table.createTHead().insertRow();
  for (const key of headers) {
    const cell = element("th", ct(key));
    cell.scope = "col";
    head.append(cell);
  }
  const body = table.createTBody();
  for (const values of rows) {
    const row = body.insertRow();
    for (const value of values) {
      const cell = row.insertCell();
      if (typeof value === "string") cell.textContent = value;
      else cell.append(value);
    }
  }
  region.append(table);
  return region;
}

function exchangeControls() {
  const actions = element("div", undefined, "search");
  const packages = element("select");
  packages.id = "ct3-package";
  packages.disabled = exchangeBusy;
  for (const reference of exchangeView.packages) {
    const option = element("option", (reference.packageId === "baseline-sample" ? ct("sample") : reference.packageId) + " / " + reference.revision);
    option.value = reference.revision;
    packages.append(option);
  }
  packages.value = exchangeRevision;
  packages.addEventListener("change", () => { exchangeRevision = packages.value; });
  const label = element("label", ct("issue"));
  label.htmlFor = packages.id;
  const recipients = element("fieldset");
  recipients.append(element("legend", ct("branches")));
  for (const recipientId of Object.keys(exchangeView.recipients)) {
    const toggle = element("input");
    toggle.type = "checkbox";
    toggle.checked = exchangeRecipients.has(recipientId);
    toggle.disabled = exchangeBusy;
    toggle.addEventListener("change", () => {
      if (toggle.checked) exchangeRecipients.add(recipientId);
      else exchangeRecipients.delete(recipientId);
    });
    const choice = element("label", undefined, "recipient");
    choice.append(toggle, document.createTextNode(exchangeRecipient(recipientId)));
    recipients.append(choice);
  }
  actions.append(label, packages, recipients, exchangeButton("stage", () => {
    if (!exchangeRecipients.size) {
      exchangeMessage = "choose";
      renderTransferMap(true);
      return;
    }
    const reference = exchangeView.packages.find((item) => item.revision === exchangeRevision);
    const commands = [...exchangeRecipients].map((id) =>
      transferCommand("stage", id, {transferId: crypto.randomUUID(), reference}));
    exchangeSelection = commands[0];
    executeTransferBatch(commands);
  }, true));
  return actions;
}

function branchMap() {
  const rows = Object.entries(exchangeView.recipients).map(([recipientId, branch]) => {
    const [latest, status] = Object.entries(branch.transfers).at(-1) ?? [];
    const producer = exchangeView.publication.producer === "edwall-hub" ? "Hub" : exchangeView.publication.producer;
    const choose = control(producer + " → " + exchangeRecipient(recipientId), () => {
      exchangeSelection = {recipientId, transferId: latest};
      exchangePreview = undefined;
      renderTransferMap();
      byId("ct3-branch-title")?.focus();
    });
    choose.disabled = exchangeBusy;
    return [choose, revisionOf(branch.references[latest]), revisionOf(branch.active.active),
      String(branch.active.generation), ct(status ?? "idle")];
  });
  return exchangeTable(["recipient", "candidate", "active", "generation", "state"], rows);
}

function exchangeReference(label,value) {
  const ref = element("details");
  ref.append(element("summary",ct(label)),element("code",value));
  return ref;
}

function branchDetails() {
  const {recipientId, transferId} = exchangeSelection;
  const branch = exchangeView.recipients[recipientId];
  const container = element("section");
  const heading = element("h3", exchangeRecipient(recipientId));
  heading.id = "ct3-branch-title";
  heading.tabIndex = -1;
  const controls = element("div", undefined, "search");
  if (Object.keys(branch.transfers).length) {
    const transfers = element("select");
    transfers.id = "ct3-branch-transfer";
    transfers.disabled = exchangeBusy;
    let number = Object.keys(branch.transfers).length;
    for (const [id, status] of Object.entries(branch.transfers).reverse()) {
      const option = element("option", number-- + " · " + revisionOf(branch.references[id]) + " · " + ct(status));
      option.value = id;
      transfers.append(option);
    }
    transfers.value = transferId;
    transfers.addEventListener("change", () => {
      exchangeSelection.transferId = transfers.value;
      exchangePreview = undefined;
      renderTransferMap();
      byId(transfers.id).focus();
    });
    const label = element("label", ct("transfer"));
    label.htmlFor = transfers.id;
    controls.append(label, transfers, exchangeReference("transferNumber",transferId));
    if (branch.transfers[transferId] === "staged") {
      controls.append(exchangeButton("preview", () => previewTransfer(recipientId, transferId)),
        exchangeButton("cancel", () => commitTransfer("cancel", recipientId, transferId), true));
      if (exchangePreview) {
        controls.append(element("span", ct("active") + " " + revisionOf(exchangePreview.active) + " · "
          + ct("candidate") + " " + revisionOf(exchangePreview.candidate) + " · "
          + ct("generation") + " " + exchangePreview.generation),
        exchangeButton("activate", () => commitTransfer("activate", recipientId, transferId), true));
      }
    }
  }
  const title = element("div", undefined, "panel-head");
  title.append(heading, exchangeReference("files", exchangeView.publication.files.map(({path}) => path).join(", ")));
  container.append(title, controls);
  if (branch.receipts.length) {
    const journal = element("div", undefined, "panel-head");
    journal.append(element("h3", ct("receipts")));
    container.append(journal, exchangeTable(["operation", "state", "previous", "current", "actor", "time"],
      branch.receipts.slice().reverse().map((item) => [
        exchangeReference("receiptNumber",item.operationId), ct(item.status), revisionOf(item.previous), revisionOf(item.current), item.actorId, item.recordedAt
      ])));
  }
  return container;
}

function commitTransfer(action, recipientId, transferId) {
  const fields = {transferId, requestId: crypto.randomUUID(), idempotencyKey: crypto.randomUUID()};
  if (action === "activate") fields.expectedGeneration = exchangePreview.generation;
  executeTransferBatch([transferCommand(action, recipientId, fields)]);
}

function renderTransferMap(focusStatus = false) {
  const allowed = identity.transferEnabled;
  byId("exchange").hidden = allowed;
  document.querySelector("nav [data-text=exchange]").href = allowed ? "#ct3-exchange" : "#exchange";
  serverExchange.hidden = !allowed && exchangeMessage !== "denied";
  if (serverExchange.hidden) return;
  const title = element("div", undefined, "panel-head");
  const heading = element("h2", ct("title"));
  heading.id = "ct3-exchange-title";
  title.append(heading);
  if (exchangeView) title.append(element("span", ct("sample")));
  if (allowed) title.append(exchangeButton("refresh", refreshTransferMap));
  const status = element("p", ct(exchangeMessage), "route-actions");
  status.tabIndex = -1;
  status.setAttribute("role", "status");
  for (const [recipient, code] of exchangeErrors) {
    const key = new Map([["STALE_REVISION","stale"],["ACCESS_DENIED","denied"],
      ["REVISION_UNAVAILABLE","chooseRevision"],["IDEMPOTENCY_CONFLICT","conflict"],
      ["STATE_CONFLICT","conflict"]]).get(code) ?? "transferFailed";
    status.append(element("span", " " + exchangeRecipient(recipient) + " · " + ct(key)));
  }
  serverExchange.classList.add("ct3-scope");
  serverExchange.replaceChildren(title, status);
  if (exchangeRetry.length) {
    const actions = element("div", undefined, "actions");
    actions.append(exchangeButton("retry", () => executeTransferBatch(exchangeRetry)));
    serverExchange.append(actions);
  }
  if (exchangeView) {
    serverExchange.append(exchangeControls(), branchMap());
    if (exchangeSelection) serverExchange.append(branchDetails());
  }
  if (focusStatus) status.focus();
}
