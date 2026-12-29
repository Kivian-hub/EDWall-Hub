const baselineText = {
  en: {
    trainingCheck: "Training check, version 1",
    revisionUnavailable: "Open the requested revision from the original inventory.",
    invalidInventory: "The inventory or the recorded file does not match the baseline.",
    changed: "The baseline changed. Refresh the catalog and check the selected revision.",
    invalidJournal: "Check the journal and its associated receipts.",
    confirm: "Review and confirm this baseline before continuing.",
    title: "Baseline catalog", refresh: "Refresh baselines", recover: "Recover from inventory",
    missing: "The catalog can be recovered from its pinned inventory and journal.",
    unavailable: "The server could not read the catalog.", denied: "Access to the catalog is unavailable.",
    rejected: "Recovery blocked", waiting: "Waiting for server…", done: "Catalog recovered.",
    active: "Active baseline", candidate: "Candidate", generation: "Generation",
    available: "Available revision", review: "Review required after Standard update",
    composition: "Pinned composition", algorithms: "Algorithms", synthetic: "Rehearsal workspace",
    tail: "An incomplete final journal record was skipped."
  },
  ru: {
    trainingCheck: "Учебная проверка, версия 1",
    revisionUnavailable: "Откройте нужную ревизию по исходной описи.",
    invalidInventory: "Опись или указанный файл не соответствует срезу.",
    changed: "Срез изменился. Обновите каталог и проверьте выбранную ревизию.",
    invalidJournal: "Проверьте журнал и связанные с ним квитанции.",
    confirm: "Проверьте и подтвердите срез, чтобы продолжить.",
    title: "Каталог базовых срезов", refresh: "Обновить срезы", recover: "Восстановить из описи",
    missing: "Каталог можно восстановить из закреплённой описи и журнала.",
    unavailable: "Серверу не удалось прочитать каталог.", denied: "Доступ к каталогу закрыт.",
    rejected: "Восстановление заблокировано", waiting: "Ожидается ответ сервера…", done: "Каталог восстановлен.",
    active: "Действующий срез", candidate: "Кандидат", generation: "Поколение",
    available: "Доступная ревизия", review: "Требуется пересмотр после обновления Standard",
    composition: "Закреплённый состав", algorithms: "Алгоритмы", synthetic: "Учебная область",
    tail: "Оборванная последняя запись журнала пропущена."
  }
};
const baselinePanel = byId("baseline-catalog");
const bt = (key) => baselineText[language][key];
let baselineView;
let baselineDetail;
let baselineLoading = false;
let baselineMessage = "";
let baselineDiagnostic = "";

function baselineLabel(ref) {
  const sample = ref.projectId === "HUB-TRAINING-02" && ref.packageId === "baseline-sample";
  return (sample ? ct("sample") : ref.packageId) + " / " + ref.revision;
}

function algorithmLabel(value) {
  return value === "check/1" ? bt("trainingCheck") : value;
}

async function baselineRequest(action, ref) {
  navState = undefined;
  renderBaselineNavigation();
  baselineLoading = true;
  baselineMessage = "waiting";
  baselineDiagnostic = "";
  renderBaselineCatalog();
  try {
    const query = ref ? "?" + new URLSearchParams({package: ref.packageId, revision: ref.revision}) : "";
    const response = await api("baselines" + query, action === "recover" ? {} : undefined);
    const data = await response.json();
    if (response.status === 403) {
      baselineView = baselineDetail = undefined;
      baselineMessage = "denied";
    } else if (!response.ok) {
      if (data.error === "CATALOG_UNAVAILABLE") {
        baselineView = baselineDetail = undefined;
        baselineMessage = "missing";
      } else {
        baselineMessage = "rejected";
        baselineDiagnostic = new Map([
          ["REVISION_UNAVAILABLE","revisionUnavailable"],["PROJECT_MISMATCH","invalidInventory"],
          ["CATALOG_INVALID","invalidInventory"],["DIGEST_MISMATCH","invalidInventory"],
          ["JOURNAL_CORRUPT","invalidJournal"],["RECEIPT_SCOPE","invalidJournal"],
          ["CONFIRMATION_REQUIRED","confirm"],["STATE_CONFLICT","changed"],
          ["STALE_REVISION","changed"],["IDEMPOTENCY_CONFLICT","changed"]
        ]).get(data.error) ?? "unavailable";
        if (ref) baselineDetail = undefined;
      }
    } else if (ref) {
      baselineDetail = data;
      baselineMessage = "";
    } else {
      baselineView = data;
      baselineDetail = undefined;
      baselineMessage = action === "recover" ? "done" : "";
    }
  } catch {
    baselineMessage = "unavailable";
  } finally {
    baselineLoading = false;
    renderBaselineCatalog(action !== "initial");
  }
}

function baselineButton(label, handler) {
  const button = control(label, handler);
  button.disabled = baselineLoading;
  return button;
}

function renderBaselineCatalog(focusStatus = false) {
  baselinePanel.hidden = !identity.baselineEnabled;
  if (baselinePanel.hidden) { baselinePanel.replaceChildren(); return; }
  const header = element("div", undefined, "panel-head");
  const title = element("h2", bt("title"));
  title.id = "baseline-catalog-title";
  header.append(title, element("span", bt("synthetic"), "small"));
  const actions = element("div", undefined, "search");
  actions.append(baselineButton(bt("refresh"), () => baselineRequest("refresh")));
  if (identity.role === "coordinator") {
    actions.append(baselineButton(bt("recover"), () => baselineRequest("recover")));
  }
  const status = element("div", baselineMessage ? bt(baselineMessage) : "", "route-actions");
  status.setAttribute("role", "status");
  status.tabIndex = -1;
  if (baselineDiagnostic) status.append(element("span", " · " + bt(baselineDiagnostic)));
  baselinePanel.replaceChildren(header, actions, status);
  if (baselineView) {
    const view = element("div", undefined, "route-actions");
    view.append(element("h3", baselineView.projectId),
      element("p", bt("active") + " · " + baselineLabel(baselineView.active) + " · "
        + bt("generation") + " " + baselineView.generation));
    if (baselineView.candidate) {
      view.append(element("p", bt("candidate") + " · " + baselineLabel(baselineView.candidate)));
      if (baselineView.algorithmDiff.length) {
        view.append(element("p", bt("algorithms") + " · " + baselineView.algorithmDiff.map(algorithmLabel).join(" → ")));
      }
    }
    if (baselineView.reviewRequired.length) view.append(element("p", bt("review")));
    if (baselineView.discardedUnterminatedTail) view.append(element("p", bt("tail")));
    const revisions = element("div", undefined, "search");
    for (const ref of baselineView.revisions) {
      const prefix = ref.manifestSha256 === baselineView.active.manifestSha256 ? bt("active")
        : ref.manifestSha256 === baselineView.candidate?.manifestSha256 ? bt("candidate") : bt("available");
      revisions.append(baselineButton(prefix + " · " + baselineLabel(ref), () => baselineRequest("detail", ref)));
    }
    baselinePanel.append(view, revisions);
  }
  if (baselineDetail) {
    const detail = element("div", undefined, "route-actions");
    detail.id = "baseline-detail";
    detail.tabIndex = -1;
    detail.append(element("h3", baselineLabel(baselineDetail.reference)),
      element("p", bt("algorithms") + " · " + baselineDetail.algorithms.map(algorithmLabel).join(", ")),
      element("h4", bt("composition")));
    const members = element("ul");
    for (const ref of baselineDetail.composition) {
      const member = element("li");
      member.append(element("strong", baselineLabel(ref)), document.createTextNode(" · "),
        element("code", ref.manifestSha256));
      members.append(member);
    }
    detail.append(members);
    if (identity.navigationEnabled) {
      detail.append(baselineButton(nv("open"), () => openBaselineNavigation(baselineDetail.reference)));
    }
    baselinePanel.append(detail);
  }
  if (focusStatus) (baselineDetail ? byId("baseline-detail") : status).focus();
}

function syncBaselineCatalog() {
  if (identity.baselineEnabled && !baselineView && !baselineLoading && !baselineMessage) baselineRequest("initial");
  else renderBaselineCatalog();
}
