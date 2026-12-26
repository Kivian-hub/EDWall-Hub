const deliveryText = {
  en: {
    title: "Handover sets and customer responses", refresh: "Check Handover", checking: "Checking delivery…",
    unavailable: "Delivery verification unavailable.", empty: "Awaiting a verified E20 handover set.",
    pending: "Awaiting customer response", accepted: "Accepted", accepted_with_comments: "Accepted with comments",
    rejected: "Rejected", issued: "E20 issued", response: "E21 customer response", recipient: "Recipient",
    baseline: "E29 baseline SHA-256", package: "E20 package SHA-256", archive: "Archive SHA-256",
    assessment: "Assessment SHA-256", recorded: "Recorded (UTC)", decisionPin: "E21 SHA-256", actor: "Account",
    deliveryE30: "E30 delivery", acceptanceE30: "E30 acceptance", notes: "Customer comments", prepared: "Prepared"
  },
  ru: {
    title: "Комплекты выдачи и решения заказчика", refresh: "Сверить с Handover", checking: "Проверка выдачи…",
    unavailable: "Сверка выдачи недоступна.", empty: "Ожидается подтверждённый комплект E20.",
    pending: "Ожидается решение заказчика", accepted: "Принято", accepted_with_comments: "Принято с замечаниями",
    rejected: "Отклонено", issued: "E20 выдан", response: "E21 · Решение заказчика", recipient: "Адресат",
    baseline: "SHA-256 среза E29", package: "SHA-256 комплекта E20", archive: "SHA-256 архива",
    assessment: "SHA-256 расчёта комплектности", recorded: "Зафиксировано (UTC)", decisionPin: "SHA-256 E21",
    actor: "Учётная запись", deliveryE30: "E30 · Выдача", acceptanceE30: "E30 · Приёмка",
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

async function loadRegisteredDeliveries(checkPeer = false) {
  if (!identity.handoverReceiptsEnabled) {
    deliveryRows = [];
    renderRegisteredDeliveries();
    return;
  }
  if (deliveryBusy) return;
  deliveryBusy = true;
  deliveryError = false;
  renderRegisteredDeliveries();
  try {
    if (checkPeer && !(await api("handover/observe-delivery", {})).ok) {
      throw Error("Delivery verification unavailable");
    }
    const result = await api("handover/deliveries");
    if (result.status === 403 || result.status === 404) {
      deliveryRows = [];
      deliveryPanel.hidden = true;
      return;
    }
    if (!result.ok) throw Error("Delivery journal unavailable");
    const view = await result.json();
    if (identity.handoverReceiptsEnabled) deliveryRows = view.deliveries;
  } catch {
    deliveryError = true;
  } finally {
    deliveryBusy = false;
    renderRegisteredDeliveries(checkPeer);
  }
}

function deliveryDetails(caption, facts) {
  const details = element("details");
  details.append(element("summary", caption));
  const values = element("dl", undefined, "details");
  for (const [label, value] of facts) {
    const row = element("div");
    const description = element("dd");
    description.append(element("code", value));
    row.append(element("dt", dlt(label)), description);
    values.append(row);
  }
  details.append(values);
  return details;
}

function renderRegisteredDeliveries(focusStatus = false) {
  deliveryPanel.hidden = !identity.handoverReceiptsEnabled;
  if (deliveryPanel.hidden) {
    deliveryPanel.replaceChildren();
    return;
  }
  const header = element("div", undefined, "panel-head");
  const title = element("h2", dlt("title"));
  title.id = "registered-deliveries-title";
  header.append(title);
  if (identity.handoverActivationEnabled) {
    const button = control(dlt("refresh"), () => loadRegisteredDeliveries(true));
    button.disabled = deliveryBusy;
    header.append(button);
  }
  deliveryNotice.textContent = deliveryBusy ? dlt("checking") : deliveryError ? dlt("unavailable")
    : deliveryRows.length ? "" : dlt("empty");
  deliveryPanel.replaceChildren(header, deliveryNotice);
  for (const {issue, decision} of deliveryRows) {
    const {release} = issue;
    const outcome = decision?.response;
    const block = element("article", undefined, "route-actions");
    block.dataset.releaseId = release.releaseId;
    block.append(element("h3", release.releaseId + " / " + release.releaseRevision),
                 deliveryDetails(dlt("issued"), [
                   ["recipient", release.recipientId], ["recorded", issue.issuedAt], ["actor", issue.issuerId],
                   ["baseline", issue.baselineSha256], ["package", release.packageSha256],
                   ["archive", issue.archiveSha256], ["assessment", issue.assessmentSha256],
                   ["deliveryE30", dlt(issue.deliveryStatus.status)]
                 ]));
    if (outcome) {
      block.append(deliveryDetails(dlt("response") + " · " + dlt(outcome.outcome), [
        ["actor", outcome.actorId], ["recorded", outcome.recordedAt],
        ["package", outcome.packageSha256], ["decisionPin", decision.sha256],
        ["acceptanceE30", dlt(decision.acceptanceStatus.status)]
      ]));
      if (outcome.notes.length) {
        const notes = element("ul");
        for (const note of outcome.notes) notes.append(element("li", note));
        block.append(element("h4", dlt("notes")), notes);
      }
    } else block.append(element("p", dlt("pending")));
    deliveryPanel.append(block);
  }
  if (focusStatus) deliveryNotice.focus();
}
