const ew04Text = {
  en: {
    title: "Exchange status (training)", package: "Package",
    scope: "Training example. Dispatch, receipt and the recipient's decision are recorded separately.",
    checksums:"Check file integrity", passed:"Passed", failed:"Failed",
    loading: "Loading the exchange status…",
    unavailable: "The exchange status is unavailable.",
    dispatch: "Dispatch", receipt: "Receipt", decision: "Recipient decision",
    recorded: "Recorded", notRecorded: "Not recorded", notReceived: "Not received",
    from: "From", to: "To", at: "Time (UTC)", request: "Request", requestStatus: "Request status",
    manifest: "Manifest SHA-256", payload: "Payload SHA-256", receiptId: "Receipt ID",
    receiptSha: "Receipt SHA-256", evidence: "Evidence", verifierExit: "Verification",
    verifierChecks: "Verifier checks", closure: "Closure passed", value: "Decision value",
    recipient: "Recipient", productAcceptance: "Product acceptance", publication: "Publication",
    profileState: "Profile state", yes: "yes", no: "no", attr: "attribute", rel: "relation",
    returnTitle: "Return request (training)", kind: "Return kind", status: "Return status",
    reason: "Reason", responsible: "Responsible", dueAt: "Due (UTC)", preparedAt: "Prepared (manifest)",
    subject: "Subject", snapshot: "Snapshot", modelRevision: "Model revision", element: "Element",
    savedView: "Saved view", requirement: "Requirement", sourceFiles: "Source files",
    releaseTitle: "Release (training)", baseline: "Baseline", set: "Handover set",
    composition: "Composition SHA-256", releaseDecision: "Release decision",
    responseTitle: "Customer response (training)", responseOutcome: "Outcome",
    responseActor: "Actor", responseRecordedAt: "Recorded (UTC)", recordSha: "Response record SHA-256"
  },
  ru: {
    title: "Состояние учебного обмена", package: "Пакет",
    scope: "Учебный пример. Отправка, получение и решение получателя фиксируются отдельно.",
    checksums:"Сверить контрольные суммы", passed:"Пройдена", failed:"Не пройдена",
    loading: "Загрузка состояния обмена…",
    unavailable: "Состояние обмена недоступно.",
    dispatch: "Отправка", receipt: "Квитанция", decision: "Решение получателя",
    recorded: "Зафиксировано", notRecorded: "Не зафиксировано", notReceived: "Не получена",
    from: "От", to: "Кому", at: "Время (UTC)", request: "Запрос", requestStatus: "Статус запроса",
    manifest: "SHA-256 манифеста", payload: "SHA-256 данных", receiptId: "ID квитанции",
    receiptSha: "SHA-256 квитанции", evidence: "Доказательство", verifierExit: "Проверка",
    verifierChecks: "Проверок", closure: "Целостность подтверждена", value: "Решение",
    recipient: "Получатель", productAcceptance: "Приёмка продукта", publication: "Публикация",
    profileState: "Состояние профиля", yes: "да", no: "нет", attr: "атрибут", rel: "связь",
    returnTitle: "Возврат (учебный пример)", kind: "Вид возврата", status: "Статус возврата",
    reason: "Причина", responsible: "Ответственный", dueAt: "Срок (UTC)", preparedAt: "Подготовлен (манифест)",
    subject: "Предмет", snapshot: "Снимок", modelRevision: "Ревизия модели", element: "Элемент",
    savedView: "Сохранённый вид", requirement: "Требование", sourceFiles: "Исходные файлы",
    releaseTitle: "Выпуск (учебный)", baseline: "Базовый срез", set: "Комплект передачи",
    composition: "SHA-256 состава", releaseDecision: "Решение о выпуске",
    responseTitle: "Ответ заказчика (учебный)", responseOutcome: "Исход",
    responseActor: "Участник", responseRecordedAt: "Зафиксировано (UTC)", recordSha: "SHA-256 записи ответа"
  }
};

let ew04Data = null;
let ew04Busy = false;
let ew04Message = "";

const ew04T = (key) => ew04Text[language][key];

// This optional journal is a training fixture. Keep the original keys and
// provenance in the journal, including the full references for API callers.
const trainingTerms = new Map([
  ["ANSWERED",["Answered","Ответ получен"]], ["draft",["Draft","Черновик"]],
  ["accepted-training-structural",["Structure checked in training","Структура проверена в учебном примере"]],
  ["accepted-training",["Accepted in training","Принято в учебном примере"]],
  ["rejected-training",["Rejected in training","Отклонено в учебном примере"]],
  ["return-data",["Data correction","Исправление данных"]],
  ["return-model",["Model correction","Исправление модели"]],
  ["open",["Open","Открыт"]], ["reopened",["Reopened","Открыт повторно"]],
  ["withdrawn",["Withdrawn","Отозван"]], ["resolved",["Resolved","Устранено"]],
  ["audit-training-owner",["Audit specialist","Специалист Audit"]],
  ["3d-training-owner",["3D specialist","Специалист 3D"]],
  ["synthetic-customer-EW04",["Training customer","Учебный заказчик"]],
  ["EW04-TRAINING-OBJECT-01",["Object 1","Объект 1"]],
  ["EW04-TRAINING-SNAPSHOT-01",["Snapshot 1","Снимок 1"]],
  ["M-EW04-TRAINING-1",["Revision 1","Редакция 1"]],
  ["G-EW04-TRAINING-01",["Element 1","Элемент 1"]],
  ["EW04-TRAINING-VIEW-01",["View 1","Вид 1"]],
  ["power",["power","мощность"]],
  ["Training-only data return: source evidence for the power attribute is missing",
    ["The power value has no supporting source.","Для значения мощности не указан источник."]],
  ["Training-only model return: the saved view shows a mismatch with the requirement",
    ["The saved view shows a discrepancy with the requirement.","На сохранённом виде видно расхождение с требованием."]],
  ["Training-only requirement: the element name and power binding must match the accepted slice",
    ["The element name and power link must match the accepted baseline.",
     "Имя элемента и связь со значением мощности должны соответствовать принятому срезу."]]
]);
const trainingTerm = value => trainingTerms.get(value)?.[language === "ru" ? 1 : 0] ?? value;

function exchangeFacts(node,rows) {
  const facts = element("dl",undefined,"details");
  const hashes = element("dl",undefined,"details");
  const more = element("details");
  for (const [label,value] of rows) {
    const row = element("div");
    row.append(element("dt",label),element("dd",value));
    (/^[a-f0-9]{64}$/.test(value) ? hashes : facts).append(row);
  }
  node.append(facts);
  if (hashes.children.length) {
    more.append(element("summary",ew04T("checksums")),hashes);
    node.append(more);
  }
  return node;
}

async function ew04Load() {
  if (!identity.ew04Enabled) return;
  ew04Busy = true;
  renderEw04();
  try {
    const response = await api("ew04");
    if (!response.ok) throw new Error("exchange status is unavailable");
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
    [ew04T("requestStatus"), trainingTerm(block.requestStatus)],
    [ew04T("manifest"), block.manifestSha256], [ew04T("payload"), block.payloadSha256]
  ];
  if (kind === "receipt") return [
    [ew04T("receiptSha"), block.sha256], [ew04T("at"), block.at],
    [ew04T("verifierExit"), ew04T(block.verifierExit === 0 ? "passed":"failed")],
    [ew04T("verifierChecks"), String(block.verifierChecks)],
    [ew04T("closure"), block.closurePassed ? ew04T("yes") : ew04T("no")]
  ];
  return [
    [ew04T("value"), trainingTerm(block.value)], [ew04T("recipient"), block.recipient],
    [ew04T("productAcceptance"), block.productAcceptance ? ew04T("yes") : ew04T("no")],
    [ew04T("publication"), block.publication ? ew04T("yes") : ew04T("no")],
    [ew04T("profileState"), trainingTerm(block.profileState)]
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
  return exchangeFacts(node,ew04Rows(kind,block));
}

function ew04SubjectText(subject) {
  if (subject.kind === "attribute") return ew04T("attr") + " · " + trainingTerm(subject.objectId) + " · " + trainingTerm(subject.propertyId);
  return ew04T("rel") + " · " + subject.objectId + " · " + subject.relationId + " → " + subject.targetId;
}

function ew04ReturnBlock(block) {
  const node = element("section", undefined, "ew04-return");
  node.dataset.part = "return";
  node.dataset.kind = block.kind;
  node.append(element("h4", ew04T("returnTitle")));
  const rows = [
    [ew04T("kind"), trainingTerm(block.kind)], [ew04T("status"), trainingTerm(block.status)], [ew04T("reason"), trainingTerm(block.reason)],
    [ew04T("responsible"), trainingTerm(block.responsibleId)], [ew04T("dueAt"), block.dueAt],
    [ew04T("preparedAt"), block.preparedAt]
  ];
  if (block.kind === "return-data") rows.push([ew04T("subject"), ew04SubjectText(block.subject)]);
  if (block.kind === "return-model") rows.push(
    [ew04T("snapshot"), trainingTerm(block.snapshotId)], [ew04T("modelRevision"), trainingTerm(block.modelRevision)],
    [ew04T("element"), trainingTerm(block.elementId)], [ew04T("savedView"), trainingTerm(block.savedViewId)],
    [ew04T("requirement"), trainingTerm(block.requirement)]
  );
  rows.push([ew04T("manifest"), block.manifestSha256], [ew04T("payload"), block.payloadSha256]);
  return exchangeFacts(node,rows);
}


function ew04ReleaseBlock(block) {
  const node = element("section", undefined, "ew04-release");
  node.dataset.part = "release";
  node.append(element("h4", ew04T("releaseTitle")));
  const rows = [
    [ew04T("baseline"), tr("revision")+" "+block.baseline.revision],
    [ew04T("baseline")+" · "+ew04T("manifest"), block.baseline.manifestSha256],
    [ew04T("baseline")+" · "+ew04T("payload"), block.baseline.payloadSha256],
    [ew04T("set"), tr("revision")+" "+block.set.revision],
    [ew04T("set")+" · "+ew04T("manifest"), block.set.manifestSha256],
    [ew04T("set")+" · "+ew04T("payload"), block.set.payloadSha256],
    [ew04T("composition"), block.compositionSha256],
    [ew04T("releaseDecision")+" SHA-256", block.decisionSha256]
  ];
  return exchangeFacts(node,rows);
}

function ew04ResponseBlock(block) {
  const node = element("section", undefined, "ew04-response");
  node.dataset.part = "response";
  node.append(element("h4", ew04T("responseTitle")));
  const rows = [
    [ew04T("package"), tr("revision")+" "+block.revision],
    [ew04T("manifest"), block.manifestSha256], [ew04T("payload"), block.payloadSha256],
    [ew04T("responseOutcome"), trainingTerm(block.outcome)], [ew04T("responseActor"), trainingTerm(block.actorId)],
    [ew04T("responseRecordedAt"), block.recordedAt], [ew04T("recordSha"), block.recordSha256]
  ];
  return exchangeFacts(node,rows);
}

function renderEw04() {
  const panel = byId("ew04-exchange-status");
  if (!identity.ew04Enabled) { panel.hidden = true; panel.replaceChildren(); return; }
  panel.hidden = false;
  const header = element("div", undefined, "panel-head");
  const title = element("h2", ew04T("title"));
  title.id = "ew04-exchange-title";
  header.append(title);
  panel.replaceChildren(header, element("p", ew04T("scope"), "route-actions small"));
  if (ew04Busy) { panel.append(element("p", ew04T("loading"), "route-actions")); return; }
  if (!ew04Data) {
    panel.append(element("p", ew04T("unavailable"), "route-actions"));
    return;
  }
  for (const transfer of ew04Data.transfers) {
    const article = element("div", undefined, "ew04-transfer");
    article.dataset.transferId = transfer.transferId;
    const head = element("div", undefined, "panel-head");
    head.append(element("h3", transfer.route),
      element("span", tr("revision") + " " + transfer.revision, "mono"));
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
