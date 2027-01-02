"use strict";
function supplyUiInput(placeholder) {
  const el = node("input");
  el.placeholder = placeholder;
  el.setAttribute("aria-label", placeholder);
  return el;
}

function supplyParticipant(person) {
  const title = person?.role && employeeTitle(person.role);
  return title && title !== person.role
    ? [title, person.vendor].filter(Boolean).join(" · ")
    : t("Former participant", "Прежний участник");
}

function supplyUiAvailabilityRow(ev, refresh) {
  const row = node("div");
  row.className = "actions";
  row.dataset.availId = ev.id;
  row.append(node("span", [
    ev.id.slice(0, 8),
    ev.enabled ? t("Enable", "Включить") : t("Disable", "Отключить"),
    ev.state === "applied" ? t("Applied", "Применено") : ev.state === "superseded"
      ? t("Superseded", "Заменено новой заявкой") : t("Pending", "Ожидает применения"),
    supplyParticipant(ev.requestedBy), ev.reason, ev.operator && supplyParticipant(ev.appliedBy), ev.applyReason,
  ].filter(Boolean).join(" · ")));
  if (role === "R17" && ev.state === "pending") {
    const applyReason = supplyUiInput(t("Operator basis", "Основание применения"));
    row.append(applyReason, button(t("Apply state change", "Применить изменение"), async () => {
      await ask("moduleAvailability", { op: "apply", id: ev.id, reason: applyReason.value.trim() });
      await refresh();
      get("notice").textContent = t("Availability state applied", "Изменение доступности применено");
    }));
  }
  return row;
}

function renderAvailabilityPanel() {
  if (!project || !["R05", "R17"].includes(role)) return;
  const host = get("tools");
  if (!host || get("module-availability-panel")) return;
  const panel = node("details");
  panel.id = "module-availability-panel";
  panel.append(node("summary", t("Contract control availability", "Доступность контроля контрактов")));
  const statusLine = node("p", "");
  statusLine.className = "module-status";
  const controls = node("div");
  controls.className = "actions";
  const log = node("div");

  let busy = null;
  let seq = 0;
  async function refresh() {
    if (busy) return busy;
    busy = (async () => {
      const data = await ask("moduleAvailability", { op: "status" });
      if (!panel.isConnected) return;
      statusLine.dataset.enabled = String(Boolean(data.enabled));
      statusLine.textContent = [
        t("Contract control module", "Модуль контроля контрактов"),
        data.enabled ? t("Enabled", "Включён") : t("Disabled", "Отключён"),
      ].join(" · ");
      controls.replaceChildren();
      log.replaceChildren();
      if (role === "R05") {
        const reason = supplyUiInput(t("Reason for state change", "Основание изменения доступности"));
        const nextEnabled = !data.enabled;
        const label = nextEnabled
          ? t("Request resume", "Запросить включение")
          : t("Request pause", "Запросить отключение");
        controls.append(reason, button(label, async () => {
          await ask("moduleAvailability", { op: "request", enabled: nextEnabled, reason: reason.value.trim() });
          await refresh();
          get("notice").textContent = t("Availability request saved", "Запрос изменения доступности сохранён");
        }));
      }
      for (const ev of data.events || []) log.append(supplyUiAvailabilityRow(ev, refresh));
      panel.dataset.availSeq = String(++seq);
    })();
    try { await busy; } finally { busy = null; }
  }

  panel.append(button(t("Refresh module state", "Обновить статус модуля"), refresh), statusLine, controls, log);
  panel.ontoggle = () => { if (panel.open) run(refresh); };
  host.prepend(panel);
}

function supplyUiReplyBlock(rep, refresh) {
  const rbox = node("div");
  rbox.dataset.replyId = rep.id;
  rbox.append(node("p", [
    t("Reply", "Ответ"), supplyParticipant(rep.repliedBy), t("Revision ", "Редакция ") + rep.revision, rep.evidence, rep.note,
    rep.decision
      ? [rep.decision === "accepted" ? t("Accepted", "Принято") : t("Returned", "Возвращено"), supplyParticipant(rep.reviewedBy), rep.reviewReason].filter(Boolean).join(" · ")
      : t("Awaiting review", "Ожидает проверки"),
  ].filter(Boolean).join(" · ")));
  if (rep.sha256) {
    rbox.append(node("p", "SHA-256 · " + rep.sha256),
      button(t("Download PDF", "Скачать PDF") + " · " + rep.evidence, async () => {
        const blob = await ask("supplyFile", { replyId: rep.id });
        const hash = await crypto.subtle.digest("SHA-256", await blob.arrayBuffer());
        const hex = Array.from(new Uint8Array(hash), n => n.toString(16).padStart(2, "0")).join("");
        if (hex !== rep.sha256 || stopped || !rbox.isConnected) throw Error();
        const link = node("a");
        link.href = URL.createObjectURL(blob);
        link.download = rep.evidence;
        link.click();
        setTimeout(() => URL.revokeObjectURL(link.href), 1000);
      }));
  } else if (rep.role === "R10") {
    rbox.append(node("p", t("Older reply without an attachment", "В прежнем ответе нет вложения")));
  }
  if (role === "R09" && !rep.decision) {
    const reason = supplyUiInput(t("Review reason", "Основание решения"));
    rbox.append(
      reason,
      button(t("Return for revision", "Вернуть на доработку"), async () => {
        await ask("supplyReview", { replyId: rep.id, decision: "returned", reason: reason.value.trim() });
        await refresh();
        get("notice").textContent = t("Reply returned", "Ответ возвращён на доработку");
      }),
    );
    if (rep.role !== "R10" || rep.sha256) rbox.append(
      button(t("Accept reply", "Принять ответ"), async () => {
        await ask("supplyReview", { replyId: rep.id, decision: "accepted", reason: reason.value.trim() });
        await refresh();
        get("notice").textContent = t("Reply accepted", "Ответ принят");
      }),
    );
  }
  return rbox;
}

function supplyUiMessageBox(m, refresh) {
  const box = node("details");
  box.open = true;
  box.dataset.messageId = m.id;
  box.append(
    node("summary", [m.kind === "request" ? t("Request", "Запрос") : t("Notice", "Уведомление"),
      supplyParticipant(m.fromParticipant) + " → " + supplyParticipant(m.toParticipant),
      t("Due ", "Срок ") + m.due, m.note].filter(Boolean).join(" · ")),
    node("p", [m.id.slice(0, 12), m.at].join(" · ")),
  );
  for (const rep of m.replies || []) box.append(supplyUiReplyBlock(rep, refresh));
  if (["R10", "R06"].includes(role) && m.kind === "request" &&
      m.replies.every(rep => rep.decision === "returned")) {
    const rev = supplyUiInput(t("Revision", "Редакция"));
    const evid = supplyUiInput(role === "R10" ? t("Attach PDF", "Приложить PDF") :
      t("Document / Evidence", "Документ / Основание"));
    if (role === "R10") {
      evid.type = "file";
      evid.accept = ".pdf,application/pdf";
      box.append(node("p", t("Attach the revised document in PDF, up to 8 MiB.",
        "Приложите документ нужной редакции в PDF до 8 МиБ.")));
    }
    const note = supplyUiInput(t("Reply message", "Текст ответа"));
    const row = node("div");
    row.className = "actions";
    row.append(rev, evid, note, button(t("Send reply", "Отправить ответ"), async () => {
      const data = { messageId: m.id, revision: rev.value.trim(), note: note.value.trim() };
      if (role === "R10") {
        const file = evid.files[0];
        if (!file || !/\.pdf$/i.test(file.name) || !file.size || file.size > 8388608) throw Error("supply_pdf");
        const bytes = new Uint8Array(await file.arrayBuffer());
        if (stopped || !box.isConnected) return;
        let raw = "";
        for (let i = 0; i < bytes.length; i += 8192) raw += String.fromCharCode(...bytes.subarray(i, i + 8192));
        data.content = btoa(raw);
        data.evidence = file.name;
      } else data.evidence = evid.value.trim();
      await ask("supplyReply", data);
      await refresh();
      get("notice").textContent = t("Reply sent", "Ответ отправлен");
    }));
    box.append(row);
  }
  return box;
}

function renderSupplyThreadPanel() {
  if (!project || !["R06", "R09", "R10", "R16"].includes(role)) return;
  const host = get("tools");
  if (!host || get("supply-workflow-panel")) return;
  const panel = node("details");
  panel.id = "supply-workflow-panel";
  panel.append(node("summary", t("Supply requests and replies", "Запросы и ответы по поставкам")));
  const body = node("div");
  if (role === "R16") panel.append(node("p", t(
    "Deadline figures use the imported contract register. The messages below belong to this review.",
    "Сроки рассчитаны по исходному реестру обязательств. Ниже показана переписка текущей проверки.")));

  let busy = null;
  let seq = 0;
  async function refresh() {
    if (busy) return busy;
    busy = (async () => {
      let data;
      try { data = await ask("supplyThread"); }
      catch (error) { body.replaceChildren(); throw error; }
      if (!panel.isConnected) return;
      body.replaceChildren();
      if (!data.messages.length) {
        body.append(node("p", t("No supply requests yet.", "Запросов по поставкам пока нет.")));
      } else {
        for (const m of data.messages) body.append(supplyUiMessageBox(m, refresh));
      }
      panel.dataset.threadSeq = String(++seq);
    })();
    try { await busy; } finally { busy = null; }
  }

  panel.append(button(t("Load supply thread", "Загрузить переписку"), refresh), body);
  panel.ontoggle = () => { if (panel.open) run(refresh); };
  host.append(panel);
}

function enhanceSupplyTools() {
  // Clearing the page also triggers this observer. Never rebuild revoked controls.
  if (stopped || !project) return;
  renderAvailabilityPanel();
  renderSupplyThreadPanel();
}

const supplyToolsHost = get("tools");
if (supplyToolsHost) {
  new MutationObserver(enhanceSupplyTools).observe(supplyToolsHost, { childList: true });
  enhanceSupplyTools();
}

function addSupplyTools() {
  const bar = node("div");
  bar.className = "actions";
  const output = node("div");
  bar.append(button(t("Inbox","Входящие"), async () => {
    const {messages} = await ask("inbox");
    output.replaceChildren(...messages.map(m => node("p", [m.at,m.note,m.due].join(" · "))));
    if (!messages.length) output.textContent = t("No messages","Нет сообщений");
  }));
  if (["R09","R16"].includes(role)) {
    const cutoff = node("input");
    cutoff.type = "date";
    cutoff.value = new Date().toISOString().slice(0,10);
    cutoff.setAttribute("aria-label",t("As of","На дату"));
    bar.append(cutoff,button(t("Check deadlines","Проверить сроки"), async () => {
      const s = await ask("supply",{date:cutoff.value});
      output.textContent = role === "R09" ?
        [t("Assigned register","Назначенные записи"),t("Deliveries","Поставки"),s.deliveries,
          t("Received","Получено"),s.deliveryReceipts,t("Reviewed","Проверено"),s.reviewed,
          t("Accepted","Принято"),s.accepted].join(" · ") :
        [t("Obligations","Обязательства"),s.obligations,t("Received late","Поступило поздно"),s.lateReceipt,
         t("Completed late","Исполнено поздно"),s.lateCompletion,t("Open","Без исполнения"),s.outstanding].join(" · ");
      if (role==="R09") output.append(node("p",t(
        "The initial R00 training register excludes later reviews and approvals in the workbook.",
        "В начальной учебной выдаче R00 более поздние проверки и приёмки из книги не учитываются.")));
      if(s.passports)output.append(node("div",[t("Passport revisions in Hub","Редакции паспортов в Hub"),
        t("Received","Получено"),s.passports.received,t("Returned","Возвращено"),s.passports.returned,
        t("Accepted","Принято"),s.passports.accepted].join(" · ")));
    }));
  }
  get("tools").append(bar,output);
}
