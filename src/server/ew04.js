const ew04Text = {
  en: {
    title: "EW-04 · Exchange status (training)", package: "Package",
    scope: "Training structural. Dispatch, receipt and the recipient's decision are three separate facts; one does not imply another.",
    loading: "Loading the EW-04 exchange status…",
    unavailable: "The EW-04 exchange status is unavailable.",
    dispatch: "Dispatch", receipt: "Receipt", decision: "Recipient decision",
    recorded: "Recorded", notRecorded: "Not recorded", notReceived: "Not received",
    from: "From", to: "To", at: "Time (UTC)", request: "Request", requestStatus: "Request status",
    manifest: "Manifest SHA-256", payload: "Payload SHA-256", receiptId: "Receipt ID",
    receiptSha: "Receipt SHA-256", evidence: "Evidence", verifierExit: "Verifier exit",
    verifierChecks: "Verifier checks", closure: "Closure passed", value: "Decision value",
    recipient: "Recipient", productAcceptance: "Product acceptance", publication: "Publication",
    profileState: "Profile state", yes: "yes", no: "no", attr: "attribute", rel: "relation",
    returnTitle: "Return request (E18/E19 training analog)", kind: "Return kind", status: "Return status",
    reason: "Reason", responsible: "Responsible", dueAt: "Due (UTC)", preparedAt: "Prepared (manifest)",
    subject: "Subject", snapshot: "Snapshot", modelRevision: "Model revision", element: "Element",
    savedView: "Saved view", requirement: "Requirement", sourceFiles: "Source files",
    releaseTitle: "R4 release (training)", baseline: "Baseline", set: "Handover set",
    composition: "Composition SHA-256", releaseDecision: "Release decision",
    responseTitle: "Customer response E21 (training)", responseOutcome: "Outcome",
    responseActor: "Actor", responseRecordedAt: "Recorded (UTC)", recordSha: "Response record SHA-256"
  },
  ru: {
    title: "EW-04 · Состояние обмена (учебный)", package: "Пакет",
    scope: "Учебная структурная проверка. Отправка, квитанция и решение получателя — три отдельных факта; один не выводится из другого.",
    loading: "Загрузка состояния обмена EW-04…",
    unavailable: "Состояние обмена EW-04 недоступно.",
    dispatch: "Отправка", receipt: "Квитанция", decision: "Решение получателя",
    recorded: "Зафиксировано", notRecorded: "Не зафиксировано", notReceived: "Не получена",
    from: "От", to: "Кому", at: "Время (UTC)", request: "Запрос", requestStatus: "Статус запроса",
    manifest: "SHA-256 манифеста", payload: "SHA-256 данных", receiptId: "ID квитанции",
    receiptSha: "SHA-256 квитанции", evidence: "Доказательство", verifierExit: "Код проверки",
    verifierChecks: "Проверок", closure: "Целостность пройдена", value: "Значение решения",
    recipient: "Получатель", productAcceptance: "Продуктовая приёмка", publication: "Публикация",
    profileState: "Состояние профиля", yes: "да", no: "нет", attr: "атрибут", rel: "связь",
    returnTitle: "Возврат (учебный аналог E18/E19)", kind: "Вид возврата", status: "Статус возврата",
    reason: "Причина", responsible: "Ответственный", dueAt: "Срок (UTC)", preparedAt: "Подготовлен (манифест)",
    subject: "Предмет", snapshot: "Снимок", modelRevision: "Ревизия модели", element: "Элемент",
    savedView: "Сохранённый вид", requirement: "Требование", sourceFiles: "Исходные файлы",
    releaseTitle: "Выпуск R4 (учебный)", baseline: "Базовый срез", set: "Комплект передачи",
    composition: "SHA-256 состава", releaseDecision: "Решение о выпуске",
    responseTitle: "Ответ заказчика E21 (учебный)", responseOutcome: "Исход",
    responseActor: "Участник", responseRecordedAt: "Зафиксировано (UTC)", recordSha: "SHA-256 записи ответа"
  }
};

let ew04Data = null;
let ew04Busy = false;
let ew04Message = "";

const ew04T = (key) => ew04Text[language][key];

async function ew04Load() {
  if (!identity.ew04Enabled) return;
  ew04Busy = true;
  renderEw04();
  try {
    const response = await api("ew04");
    if (!response.ok) throw new Error("EW-04 exchange status is unavailable");
    ew04Data = await response.json();
    ew04Message = "";
  } catch {
    ew04Data = null;
    ew04Message = "unavailable";
  } finally {
    ew04Busy = false;
    renderEw04();
  }
}

function ew04Rows(kind, block) {
  if (kind === "dispatch") return [
    [ew04T("from"), block.from], [ew04T("to"), block.to], [ew04T("at"), block.at],
    [ew04T("request"), block.request], [ew04T("requestStatus"), block.requestStatus],
    [ew04T("manifest"), block.manifestSha256], [ew04T("payload"), block.payloadSha256]
  ];
  if (kind === "receipt") return [
    [ew04T("receiptId"), block.id], [ew04T("receiptSha"), block.sha256], [ew04T("at"), block.at],
    [ew04T("evidence"), block.evidence], [ew04T("verifierExit"), String(block.verifierExit)],
    [ew04T("verifierChecks"), String(block.verifierChecks)],
    [ew04T("closure"), block.closurePassed ? ew04T("yes") : ew04T("no")]
  ];
  return [
    [ew04T("value"), block.value], [ew04T("recipient"), block.recipient],
    [ew04T("productAcceptance"), block.productAcceptance ? ew04T("yes") : ew04T("no")],
    [ew04T("publication"), block.publication ? ew04T("yes") : ew04T("no")],
    [ew04T("profileState"), block.profileState]
  ];
}

function ew04Block(kind, title, block) {
  const node = element("article", undefined, "ew04-block");
  node.dataset.part = kind;
  node.dataset.recorded = block ? "yes" : "no";
  node.append(element("h4", title));
  if (!block) {
    node.append(element("p", ew04T(kind === "receipt" ? "notReceived" : "notRecorded"), "small"));
    return node;
  }
  const list = element("dl", undefined, "details");
  for (const [label, value] of ew04Rows(kind, block)) {
    const line = element("div");
    line.append(element("dt", label), element("dd", value));
    list.append(line);
  }
  node.append(list);
  return node;
}

function ew04SubjectText(subject) {
  if (subject.kind === "attribute") return ew04T("attr") + " · " + subject.objectId + " · " + subject.propertyId;
  return ew04T("rel") + " · " + subject.objectId + " · " + subject.relationId + " → " + subject.targetId;
}

function ew04ReturnBlock(block) {
  const node = element("section", undefined, "ew04-return");
  node.dataset.part = "return";
  node.dataset.kind = block.kind;
  node.append(element("h4", ew04T("returnTitle")));
  const rows = [
    [ew04T("kind"), block.kind], [ew04T("status"), block.status], [ew04T("reason"), block.reason],
    [ew04T("responsible"), block.responsibleId], [ew04T("dueAt"), block.dueAt],
    [ew04T("preparedAt"), block.preparedAt], [ew04T("evidence"), block.evidence.join(" · ")]
  ];
  if (block.kind === "return-data") rows.push([ew04T("subject"), ew04SubjectText(block.subject)]);
  if (block.kind === "return-model") rows.push(
    [ew04T("snapshot"), block.snapshotId], [ew04T("modelRevision"), block.modelRevision],
    [ew04T("element"), block.elementId], [ew04T("savedView"), block.savedViewId],
    [ew04T("requirement"), block.requirement]
  );
  rows.push([ew04T("manifest"), block.manifestSha256], [ew04T("payload"), block.payloadSha256],
    [ew04T("sourceFiles"), block.manifest + " · " + block.payload]);
  const list = element("dl", undefined, "details");
  for (const [label, value] of rows) {
    const line = element("div");
    line.append(element("dt", label), element("dd", value));
    list.append(line);
  }
  node.append(list);
  return node;
}


function ew04ReleaseBlock(block) {
  const node = element("section", undefined, "ew04-release");
  node.dataset.part = "release";
  node.append(element("h4", ew04T("releaseTitle")));
  const rows = [
    [ew04T("baseline"), block.baseline.packageId + " / " + block.baseline.revision],
    [ew04T("manifest"), block.baseline.manifestSha256],
    [ew04T("payload"), block.baseline.payloadSha256],
    [ew04T("set"), block.set.packageId + " / " + block.set.revision],
    [ew04T("manifest"), block.set.manifestSha256],
    [ew04T("payload"), block.set.payloadSha256],
    [ew04T("composition"), block.compositionSha256],
    [ew04T("releaseDecision"), block.decisionId + " · " + block.decisionSha256],
    [ew04T("evidence"), block.baseline.evidence + " · " + block.set.evidence]
  ];
  const list = element("dl", undefined, "details");
  for (const [label, value] of rows) {
    const line = element("div");
    line.append(element("dt", label), element("dd", value));
    list.append(line);
  }
  node.append(list);
  return node;
}

function ew04ResponseBlock(block) {
  const node = element("section", undefined, "ew04-response");
  node.dataset.part = "response";
  node.append(element("h4", ew04T("responseTitle")));
  const rows = [
    [ew04T("package"), block.packageId + " / " + block.revision],
    [ew04T("manifest"), block.manifestSha256], [ew04T("payload"), block.payloadSha256],
    [ew04T("responseOutcome"), block.outcome], [ew04T("responseActor"), block.actorId],
    [ew04T("responseRecordedAt"), block.recordedAt], [ew04T("recordSha"), block.recordSha256],
    [ew04T("evidence"), block.evidence]
  ];
  const list = element("dl", undefined, "details");
  for (const [label, value] of rows) {
    const line = element("div");
    line.append(element("dt", label), element("dd", value));
    list.append(line);
  }
  node.append(list);
  return node;
}

function renderEw04() {
  const panel = byId("ew04-exchange-status");
  if (!identity.ew04Enabled) { panel.hidden = true; return; }
  panel.hidden = false;
  const header = element("div", undefined, "panel-head");
  const title = element("h2", ew04T("title"));
  title.id = "ew04-exchange-title";
  header.append(title, element("span", "EW-04", "small"));
  panel.replaceChildren(header, element("p", ew04T("scope"), "route-actions small"));
  if (ew04Busy) { panel.append(element("p", ew04T("loading"), "route-actions")); return; }
  if (!ew04Data) {
    panel.append(element("p", ew04T("unavailable") + (ew04Message ? " · " + ew04Message : ""), "route-actions"));
    return;
  }
  for (const transfer of ew04Data.transfers) {
    const article = element("div", undefined, "ew04-transfer");
    article.dataset.transferId = transfer.transferId;
    const head = element("div", undefined, "panel-head");
    head.append(element("h3", transfer.transferId),
      element("span", transfer.route + " · " + transfer.packageId + " / " + transfer.revision, "mono"));
    const grid = element("div", undefined, "ew04-grid");
    grid.append(
      ew04Block("dispatch", ew04T("dispatch"), transfer.dispatch),
      ew04Block("receipt", ew04T("receipt"), transfer.receipt),
      ew04Block("decision", ew04T("decision"), transfer.decision)
    );
    article.append(head, grid);
    if (transfer.returnRequest) article.append(ew04ReturnBlock(transfer.returnRequest));
    if (transfer.release) article.append(ew04ReleaseBlock(transfer.release));
    if (transfer.response) article.append(ew04ResponseBlock(transfer.response));
    panel.append(article);
  }
}

function syncEw04Route() {
  if (identity.ew04Enabled && !ew04Data && !ew04Busy && !ew04Message) ew04Load();
  else renderEw04();
}

byId("language").addEventListener("change", () => { if (identity.ew04Enabled) renderEw04(); });
if (identity.ew04Enabled) syncEw04Route();