const deliveryText = {
  en: {
    assignments:"Documents to check", assigned:"Only open documents for your assigned recipient are shown.",
    none:"No open documents for this assignment.", reload:"Refresh documents", object:"Object",
    replaces:"Replaces", replacedBy:"Replaced by", back:"Back to edition", history:"Edition history",
    changed:"Changed", unchanged:"Unchanged", new:"Added", removed:"Removed from this edition",
    carried:"Approval carried over from", pendingEdition:"A new edition is being prepared. The earlier record is shown below.",
    lastKnown: "Last verified record. Check with the receiver for changes.",
    conflict: "The history differs. Check the original handover set.", denied: "Check access with the receiver.",
    retry: "Retry", training: "Training handover set", earlier: "Earlier edition", withdrawn: "Withdrawn",
    received: "Receipt confirmed", viewed: "Viewed", dispatched: "Sent", awaiting_issue: "Awaiting issue",
    approved: "Approved", returned: "Returned", itemPending: "Awaiting review", due: "Due (UTC)",
    title: "Handover sets and customer responses", refresh: "Check Handover", checking: "Checking delivery…",
    unavailable: "Delivery verification unavailable.", empty: "Awaiting a verified handover set.",
    pending: "Awaiting customer response", accepted: "Customer accepted the package",
    accepted_with_comments: "Customer accepted the package with comments",
    rejected: "Customer rejected the package", issued: "Handover set issued", recipient: "Recipient",
    baseline: "Baseline SHA-256", package: "Package SHA-256", archive: "Archive SHA-256",
    assessment: "Assessment SHA-256", recorded: "Recorded (UTC)", decisionPin: "Decision SHA-256", actor: "Account",
    deliveryE30: "Delivery", acceptanceE30: "Acceptance", notes: "Customer comments", prepared: "Prepared"
  },
  ru: {
    assignments:"Документы для проверки", assigned:"Показаны только открытые документы назначенного вам получателя.",
    none:"Открытых документов по вашему назначению нет.", reload:"Обновить документы", object:"Объект",
    replaces:"Взамен редакции", replacedBy:"Заменено редакцией", back:"Назад к редакции", history:"История редакции",
    changed:"Изменено", unchanged:"Без изменений", new:"Добавлено", removed:"Исключено из этой редакции",
    carried:"Согласование перенесено из редакции", pendingEdition:"Готовится новая редакция. Ниже показана предыдущая запись.",
    lastKnown: "Последняя подтверждённая запись. Уточните изменения у получателя.",
    conflict: "История отличается. Сверьте исходный комплект.", denied: "Проверьте права у получателя.",
    retry: "Повторить", training: "Учебный комплект", earlier: "Прошлая редакция", withdrawn: "Отозвано",
    received: "Получение подтверждено", viewed: "Просмотрено", dispatched: "Отправлено", awaiting_issue: "Ожидается выдача",
    approved: "Согласовано", returned: "Возвращено", itemPending: "Ожидается проверка", due: "Срок (UTC)",
    title: "Комплекты выдачи и решения заказчика", refresh: "Сверить с Handover", checking: "Проверка выдачи…",
    unavailable: "Сверка выдачи недоступна.", empty: "Ожидается подтверждённый комплект.",
    pending: "Ожидается решение заказчика", accepted: "Заказчик принял комплект",
    accepted_with_comments: "Заказчик принял комплект с замечаниями",
    rejected: "Заказчик отклонил комплект", issued: "Комплект выдан", recipient: "Адресат",
    baseline: "SHA-256 среза", package: "SHA-256 комплекта", archive: "SHA-256 архива",
    assessment: "SHA-256 расчёта комплектности", recorded: "Зафиксировано (UTC)", decisionPin: "SHA-256 решения",
    actor: "Учётная запись", deliveryE30: "Выдача", acceptanceE30: "Приёмка",
    notes: "Замечания заказчика", prepared: "Подготовлено"
  }
};
const deliveryPanel = byId("registered-deliveries");
const deliveryNotice = element("p", "", "search");
deliveryNotice.setAttribute("role", "status");
deliveryNotice.tabIndex = -1;
const dlt = (key) => deliveryText[language][key];
let deliveryRows = [];
let deliveryBusy = false;
let deliveryError = false;

let deliveryStates = {};
let assignmentScope;
async function loadRegisteredDeliveries(checkPeer = false, recipient = null) {
  if (!canFollowUp()) {
    deliveryRows = [];
    deliveryStates = {};
    renderRegisteredDeliveries();
    return;
  }
  if (deliveryBusy) return;
  const generation = accountGeneration;
  deliveryBusy = true;
  deliveryError = false;
  renderRegisteredDeliveries();
  try {
    if (checkPeer && identity.handoverActivationEnabled) {
      const result = await api("handover/observe-delivery", recipient ? {recipient} : {});
      if (!result.ok) deliveryError = true;
      else {
        const states = (await result.json()).recipients || {};
        if (generation !== accountGeneration) return;
        deliveryStates = recipient ? {...deliveryStates, ...states} : states;
        deliveryRows = deliveryRows.filter(row => deliveryStates[row.issue.release.recipientId] !== "denied");
      }
    }
    if (generation !== accountGeneration) return;
    const result = await api(deliveryPath());
    if (result.status === 403 || result.status === 404) {
      deliveryRows = [];
      identity.handoverReceiptsEnabled = false;
      identity.assignmentsEnabled = false;
      assignmentScope = undefined;
      deliveryStates = {};
      deliveryPanel.hidden = true;
      return;
    }
    if (!result.ok) throw Error("Delivery journal unavailable");
    const view = await result.json();
    if (canFollowUp() && generation === accountGeneration) {
      deliveryRows = view.deliveries;
      if (identity.assignmentsEnabled) assignmentScope = {projectId:view.projectId,scope:view.scope};
      if (view.recipients) deliveryStates = view.recipients;
    }
  } catch {
    deliveryError = true;
    if (identity.assignmentsEnabled) deliveryRows = [];
  } finally {
    deliveryBusy = false;
    renderRegisteredDeliveries(checkPeer);
  }
}

// Follow the verified package link within this recipient's release. Revision labels need not sort.
function editionLinks(block, issue) {
  const release = issue.release;
  const chain = deliveryRows.filter(row => row.issue.release.releaseId === release.releaseId &&
    row.issue.release.recipientId === release.recipientId);
  const edition = pin => pin && chain.find(row => row.issue.release.packageSha256 === pin)?.issue.release;
  const previous = edition(issue.previousPackageSha256);
  const next = chain.find(row => row.issue.previousPackageSha256 === release.packageSha256)?.issue.release;
  if (previous || next) {
    const controls = element("div", undefined, "edition-links");
    for (const [label, other] of [["replaces",previous],["replacedBy",next]]) {
      if (!other) continue;
      const link = control(dlt(label)+" "+other.releaseRevision, () => {
        const target = [...deliveryPanel.querySelectorAll("article")].find(el =>
          el.dataset.recipient === release.recipientId && el.dataset.releaseId === release.releaseId &&
          el.dataset.revision === other.releaseRevision);
        openTask(target, link, dlt("back")+" "+release.releaseRevision);
      });
      controls.append(link);
    }
    block.append(controls);
  }
  return edition;
}

function editionHistory(issue, events) {
  const details = element("details");
  const list = element("ol");
  const record = (state, at, actor, document) => list.append(element("li",
    [dlt(state), document, receiptDate(at), actor].filter(Boolean).join(" · ")));
  record("issued",issue.issuedAt,issue.issuerId);
  for (const event of events) {
    const action = event.response || event;
    record(action.outcome || action.event,action.recordedAt,action.actorId,action.document);
  }
  details.append(element("summary",dlt("history")),list);
  return details;
}

function deliveryDetails(caption, facts) {
  const details = element("details");
  details.append(element("summary", caption));
  const values = element("dl", undefined, "details");
  for (const [label, value] of facts) {
    const row = element("div");
    const description = element("dd");
    description.append(element("code", label === "recorded" ? receiptDate(value) : value));
    row.append(element("dt", dlt(label)), description);
    values.append(row);
  }
  details.append(values);
  return details;
}

function renderRegisteredDeliveries(focusStatus = false) {
  deliveryPanel.hidden = !canFollowUp();
  scheduleTasks();
  if (deliveryPanel.hidden) {
    deliveryPanel.replaceChildren();
    return;
  }
  const header = element("div", undefined, "panel-head");
  const assigned = identity.assignmentsEnabled;
  deliveryPanel.classList.toggle("assignment", Boolean(assigned));
  const title = element("h2", dlt(assigned ? "assignments" : "title"));
  title.id = "registered-deliveries-title";
  header.append(title);
  if (identity.handoverActivationEnabled || assigned) {
    const button = control(dlt(assigned ? "reload" : "refresh"), () => loadRegisteredDeliveries(true));
    button.disabled = deliveryBusy;
    header.append(button);
  }
  deliveryNotice.textContent = deliveryBusy ? dlt("checking") : deliveryError ? dlt("unavailable")
    : assigned ? dlt(deliveryRows.length ? "assigned" : "none") : deliveryRows.length ? "" : dlt("empty");
  deliveryPanel.replaceChildren(header, deliveryNotice);
  if (identity.handoverActivationEnabled) {
    for (const [name, state] of Object.entries(deliveryStates)) {
      if (!["unavailable", "awaiting_issue", "denied", "conflict"].includes(state)) continue;
      const message = element("p", name + " · " + dlt(state) + " ");
      const retry = control(dlt("retry"), () => loadRegisteredDeliveries(true, name));
      retry.disabled = deliveryBusy;
      retry.setAttribute("aria-label", dlt("retry") + " · " + name);
      if (state !== "conflict") message.append(retry);
      message.dataset.followup = name;
      deliveryPanel.append(message);
    }
  }
  for (const {issue, decision, documents, dispatched, viewed, received, withdrawn, superseded, removed, events} of deliveryRows) {
    const {release} = issue;
    const outcome = decision?.response;
    const block = element("article", undefined, "route-actions");
    block.dataset.releaseId = release.releaseId;
    block.dataset.recipient = release.recipientId;
    block.dataset.revision = release.releaseRevision;
    const label = release.releaseId === "COHERENT-E20" ? dlt("training") : release.releaseId;
    block.append(element("h3", label + " / " + release.releaseRevision + " · " + release.recipientId));
    const edition = assigned ? null : editionLinks(block, issue);
    if (!assigned) block.append(deliveryDetails(dlt("issued"), [
                   ["recipient", release.recipientId], ["recorded", issue.issuedAt], ["actor", issue.issuerId],
                   ["baseline", issue.baselineSha256], ["package", release.packageSha256],
                   ["archive", issue.archiveSha256], ["assessment", issue.assessmentSha256],
                   ["deliveryE30", dlt(issue.deliveryStatus.status)]
                 ]));
    if (events) block.append(editionHistory(issue, events));
    if (deliveryStates[release.recipientId] === "awaiting_issue") {
      block.append(element("p",dlt("pendingEdition")));
    } else if (["unavailable", "conflict"].includes(deliveryStates[release.recipientId])) {
      block.append(element("p", dlt("lastKnown")));
    }
    if (documents) {
      const flags = {dispatched, viewed, received, withdrawn, earlier: superseded};
      const states = Object.keys(flags).filter(key => flags[key]).map(dlt);
      if (!assigned) block.append(element("p", states.join(" · ") || dlt("prepared")));
      const list = element("ul");
      for (const doc of documents) {
        const state = dlt(doc.status === "pending" ? "itemPending" : doc.status);
        const source = edition?.(doc.sourcePackageSha256);
        const carried = source && source.packageSha256 !== release.packageSha256;
        const item = element("li", [doc.path, doc.objectId && dlt("object")+" "+doc.objectId,
          issue.previousPackageSha256 && doc.change && dlt(doc.change), state,
          carried && dlt("carried")+" "+source.releaseRevision, doc.obligation,
          dlt("due")+" "+receiptDate(doc.dueAt)].filter(Boolean).join(" · "));
        item.dataset.document = doc.path;
        list.append(item);
      }
      block.append(list);
      for (const path of removed || []) block.append(element("p",dlt("removed")+" · "+path));
    }
    if (outcome) {
      block.append(deliveryDetails(dlt(outcome.outcome), [
        ["actor", outcome.actorId], ["recorded", outcome.recordedAt],
        ["package", outcome.packageSha256], ["decisionPin", decision.sha256],
        ["acceptanceE30", dlt(decision.acceptanceStatus.status)]
      ]));
      if (outcome.notes.length) {
        const notes = element("ul");
        for (const note of outcome.notes) notes.append(element("li", note));
        block.append(element("h4", dlt("notes")), notes);
      }
    } else if (!assigned && !withdrawn && !superseded && deliveryStates[release.recipientId] !== "awaiting_issue") {
      block.append(element("p", dlt("pending")));
    }
    deliveryPanel.append(block);
  }
  if (focusStatus) deliveryNotice.focus();
}
