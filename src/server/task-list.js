// A read-only projection of the current user's verified journal. No duplicate decisions.
const taskPanel = byId("handover-tasks");
byId("workspace").prepend(taskPanel);
const taskText = {
  en: {
    urgent:"Open earliest overdue record", changed:"The journal changed. Review the updated list.",
    awaiting:"Awaiting response from", sentBy:"Issued by",
    title:"Handover follow-up", source:"Registered project", all:"All actions", blocked:"Blocked", waiting:"Awaiting review",
    filter:"Show", first:"First column", due:"Due (UTC)", recipient:"Recipient", action:"Action",
    overdue:"Overdue", open:"Go to record", verify:"Check delivery", review:"Review the returned set",
    follow:"Check the response", empty:"No matching actions.", save:"Save my view",
    saved:"View saved for this account.", problem:"Unable to save this view. Try again.",
    unavailable:"The list could not be refreshed.", loading:"Loading records…", queue:"Back to actions",
    catalog:"Training catalog", exchange:"Transfer diagram", applied:"Check application", none:"No date"
  },
  ru: {
    urgent:"К первой просроченной записи", changed:"Журнал изменился. Проверьте обновлённый список.",
    awaiting:"Ожидается ответ от", sentBy:"Выдал",
    title:"Действия по выдаче", source:"Проект в журнале выдачи", all:"Все действия", blocked:"Заблокировано", waiting:"Ожидается проверка",
    filter:"Показать", first:"Первый столбец", due:"Срок (UTC)", recipient:"Адресат", action:"Действие",
    overdue:"Просрочено", open:"К записи", verify:"Сверить выдачу", review:"Разобрать возврат комплекта",
    follow:"Проверить ответ", empty:"По этому фильтру задач нет.", save:"Сохранить мой вид",
    saved:"Вид сохранён для этой учётной записи.", problem:"Не удалось сохранить вид. Повторите попытку.",
    unavailable:"Не удалось обновить список.", loading:"Загрузка записей…", queue:"К списку действий",
    catalog:"Учебный каталог", exchange:"Схема передач", applied:"Проверить применение", none:"Без срока"
  }
};
const taskLabel = name => taskText[language][name];
let taskView = {version:1, filter:"all", first:"action"};
let taskMessage = "";
let taskBusy = false, taskReady = false, taskScheduled = false;
let taskReturn;
const canFollowUp = () => identity.handoverReceiptsEnabled || identity.assignmentsEnabled;
const deliveryPath = () => identity.assignmentsEnabled ? "handover/assignments" : "handover/deliveries";

function scheduleTasks() {
  if (taskScheduled) return;
  taskScheduled = true;
  queueMicrotask(() => {taskScheduled = false; renderTasks();});
}

async function loadTaskView() {
  if (!canFollowUp()) return;
  try {
    const response = await api("handover/view");
    if (response.ok && canFollowUp()) taskView = await response.json();
    else taskMessage = "unavailable";
  } catch {
    taskMessage = "unavailable";
  } finally {
    taskReady = true;
    renderTasks();
  }
}

async function saveTaskView() {
  const fromSave = taskPanel.querySelector("button[data-save-view]") === document.activeElement;
  taskBusy = true;
  renderTasks();
  try {
    const response = await api("handover/view",taskView);
    if (response.status === 403 || response.status === 404) {
      identity.handoverReceiptsEnabled = false;
      await Promise.all([refreshRegisteredReceipts(),loadRegisteredDeliveries()]);
    }
    taskMessage = response.ok ? "saved" : "problem";
  } catch {
    taskMessage = "problem";
  } finally {
    // Rendering removes the original button. A late receipt must not take
    // focus from a new search, editor or dialog opened while it was pending.
    const returnToSave = fromSave && document.activeElement === document.body;
    taskBusy = false;
    renderTasks();
    if (returnToSave) taskPanel.querySelector("button[data-save-view]")?.focus();
  }
}

function taskRows() {
  const list = [];
  for (const item of registeredReceiptView?.pending || []) {
    const state = item.state === "unavailable" ? "unavailablePeer" : item.state;
    list.push({recipient:item.recipient, status:"blocked", action:hrt(item.purpose)+" · "+hrt(state),
      target:[...registeredReceiptPanel.querySelectorAll("[data-pending]")]
        .find(line=>line.dataset.pending===receiptKey(item.transferId,item.recipient))});
  }
  for (const [name,state] of Object.entries(deliveryStates)) {
    if (!["unavailable","conflict","denied","awaiting_issue"].includes(state)) continue;
    list.push({recipient:name, status:state==="awaiting_issue"?"waiting":"blocked", action:taskLabel("verify")+" · "+dlt(state),
      target:[...deliveryPanel.querySelectorAll("[data-followup]")].find(line=>line.dataset.followup===name)});
  }
  for (const row of deliveryRows) {
    if (row.withdrawn || row.superseded) continue;
    const release = row.issue.release;
    const recipient = release.recipientId;
    if (["denied","unavailable","conflict","awaiting_issue"].includes(deliveryStates[recipient])) continue;
    const card = [...deliveryPanel.querySelectorAll("article")].find(el=>el.dataset.recipient===recipient &&
      el.dataset.revision===release.releaseRevision && el.dataset.releaseId===release.releaseId);
    if (!card) continue;
    if (row.decision) {
      if (row.decision.response.outcome==="rejected")
        list.push({recipient, status:"blocked", action:taskLabel("review")+" · "+release.releaseRevision, target:card});
      continue;
    }
    const open = (row.documents || []).filter(item=>item.status!=="approved");
    if (!open.length) list.push({recipient, status:"waiting", action:taskLabel("follow"), target:card});
    for (const doc of open) {
      const state = doc.status==="returned" ? "blocked" : Date.parse(doc.dueAt)<Date.now() ? "overdue" : "waiting";
      list.push({recipient, status:state, due:doc.dueAt, issuer:row.issue.issuerId, action:doc.path+" · "+doc.obligation,
        target:[...card.querySelectorAll("[data-document]")].find(el=>el.dataset.document===doc.path)});
    }
  }
  return list.filter(row=>row.target).sort((a,b)=>Number(b.status==="overdue")-Number(a.status==="overdue") ||
    (a.due || "~").localeCompare(b.due || "~"));
}

function taskChoice(name, keys) {
  const label = element("label",taskLabel(name)+" ");
  const select = element("select");
  select.dataset.view = name;
  for (const id of keys) select.add(new Option(taskLabel(id),id));
  select.value = taskView[name];
  select.disabled = taskBusy || !taskReady;
  select.onchange = () => {
    taskView[name] = select.value;
    taskMessage = "";
    renderTasks();
    taskPanel.querySelector("[data-view="+name+"]").focus();
  };
  label.append(select);
  return label;
}

// Check the live account and journal before following a cached action. If a
// document was withdrawn or replaced, never jump to the same path in a new issue.
async function openTask(target, button, returnLabel = taskLabel("queue")) {
  if (!canFollowUp() || !target?.isConnected || !button.isConnected) return;
  const pending = registeredReceiptPanel.contains(target);
  button.disabled = true;
  try {
    const response = await api(pending ? "handover/receipts" : deliveryPath());
    if (!response.ok) throw Error("Cannot refresh journal");
    const view = await response.json();
    if (!canFollowUp() || !target.isConnected || !button.isConnected) return;
    if (pending && JSON.stringify(view.pending) !== JSON.stringify(registeredReceiptView?.pending)) {
      registeredReceiptView = view;
      taskMessage = "changed";
      return renderRegisteredReceipts();
    }
    if (!pending && (JSON.stringify(view.deliveries) !== JSON.stringify(deliveryRows) ||
        JSON.stringify(view.recipients || {}) !== JSON.stringify(deliveryStates))) {
      deliveryRows = view.deliveries;
      deliveryStates = view.recipients || {};
      taskMessage = "changed";
      return renderRegisteredDeliveries();
    }
  } catch {
    if (identity.assignmentsEnabled) {
      deliveryRows = [];
      deliveryError = true;
      renderRegisteredDeliveries();
    }
    taskMessage = "unavailable";
    renderTasks();
    return;
  } finally {
    button.disabled = false;
  }
  taskReturn?.remove();
  taskReturn = control(returnLabel,()=>{
    taskReturn.remove();
    if (button.isConnected) button.focus();
    else taskPanel.querySelector("select")?.focus();
  });
  taskReturn.className = "return-queue";
  if (target.matches("li")) target.append(taskReturn);
  else target.after(taskReturn);
  target.tabIndex = -1;
  target.focus({preventScroll:true});
  target.scrollIntoView({block:"center"});
}

document.addEventListener("keydown",event=>{
  if (event.key !== "Escape" || event.defaultPrevented || !taskReturn?.isConnected) return;
  if (event.target === taskReturn || event.target.matches('[data-document],[data-followup],[data-pending],article[data-release-id]')) {
    event.preventDefault();
    taskReturn.click();
  }
});

function renderTasks() {
  taskPanel.hidden = !canFollowUp() ||
    (!identity.assignmentsEnabled && !registeredReceiptView?.pending && !Object.keys(deliveryStates).length && !deliveryRows.length);
  taskPanel.replaceChildren();
  if (taskPanel.hidden) {
    taskReturn?.remove();
    return;
  }
  const title = element("h2",taskLabel("title"));
  title.id = "tasks-heading";
  const header = element("div",undefined,"panel-head");
  header.append(title);
  for (const [key,id] of [["catalog","modules-title"],["exchange","exchange"]]) {
    const link = element("a",taskLabel(key));
    link.href = "#"+id;
    header.append(link);
  }
  const actions = element("div", undefined,"search");
  const save = control(taskLabel("save"),saveTaskView);
  save.dataset.saveView = "";
  save.disabled = taskBusy || !taskReady;
  const columns=["action","recipient","due"];
  actions.append(taskChoice("filter",["all","overdue","blocked","waiting"]),taskChoice("first",columns),save);
  const notice = element("p",undefined,"small");
  notice.setAttribute("role","status");
  const all=taskRows();
  const overdue=all.filter(row=>row.status==="overdue");
  const rows=all.filter(row=>taskView.filter==="all" || row.status===taskView.filter);
  const loading = !taskReady || deliveryBusy || registeredReceiptBusy;
  const message = loading?"loading":deliveryError||registeredReceiptError?"unavailable":taskMessage || (!rows.length?"empty":"");
  notice.textContent=message ? taskLabel(message) : "";
  taskPanel.append(header);
  const scope = identity.assignmentsEnabled ? assignmentScope : registeredReceiptView;
  if (scope) {
    taskPanel.append(element("p",[identity.organization,taskLabel("source"),receiptScope(scope),
      st(identity.role),identity.user].filter(Boolean).join(" · "),"search"));
  }
  if (!loading && overdue.length) {
    const first = overdue[0];
    const urgent = control(taskLabel("urgent"),()=>openTask(first.target,urgent),"primary");
    urgent.dataset.overdue = "";
    const summary = element("div",undefined,"search task-priority");
    summary.append(element("strong",taskLabel("overdue")+" · "+overdue.length),
      element("span",first.recipient+" · "+receiptDate(first.due)),urgent);
    taskPanel.append(summary);
  }
  taskPanel.append(actions,notice);
  if (!rows.length) return;
  const list=element("ol");
  for (const row of rows) {
    const entry=element("li");
    const action=element("div");
    action.append(element("span",taskLabel(row.status),"status "+(row.status==="waiting"?"pending":"rejected")),
                  element("span",row.action));
    if (row.issuer) action.append(element("span",taskLabel("sentBy")+" · "+row.issuer,"small"));
    const cells={action,recipient:element("strong",row.issuer && row.status!=="blocked"
        ? taskLabel("awaiting")+" · "+row.recipient : row.recipient),
                 due:element("span",row.due?taskLabel("due")+" "+receiptDate(row.due):taskLabel("none"))};
    for (const key of [taskView.first,...columns.filter(key=>key!==taskView.first)]) entry.append(cells[key]);
    const open=control(taskLabel("open"),()=>openTask(row.target,open));
    open.setAttribute("aria-label",[taskLabel("open"),row.recipient,row.action].join(" · "));
    open.disabled=loading;
    entry.append(open);
    list.append(entry);
  }
  taskPanel.append(list);
}
