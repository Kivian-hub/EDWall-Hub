const demoPublications = JSON.parse(document.getElementById("publications").textContent);
const transferTracking = new WeakMap();

function visibleRoutes(workspace) {
  const tracked = transferTracking.get(workspace);
  if (!tracked) return workspace.data.routes;
  return workspace.data.routes.map((route) => {
    const transfer = tracked.get(route.operation);
    if (!transfer) return route;
    const receipt = transfer.receipt;
    if (!receipt) return {...route, state: "pending", at: transfer.exportedAt};
    if (receipt.state === "rejected") return {...route, state: "rejected", at: receipt.at, lastReceipt: receipt};
    return {
      ...route, state: "applied", at: receipt.at, applied: receipt.applied,
      receipt: {id: receipt.id, revision: receipt.applied, at: receipt.at}
    };
  });
}

function publicationDetails(route) {
  const item = publicationFor(demoPublications, active.data, route);
  const node = element("section", undefined, "route-actions");
  if (!item) return node;
  const t = exchangeText[language];
  node.append(element("h3", t.records), element("p", item.records.join(" · "), "mono"));
  if (!item.previous || item.previous.revision !== route.applied) {
    if (route.applied !== route.issued) node.append(element("p", t.unknownBase, "small"));
    return node;
  }
  const added = item.records.filter((record) => !item.previous.records.includes(record));
  const removed = item.previous.records.filter((record) => !item.records.includes(record));
  node.append(element("p", t.previous + " " + item.previous.revision),
    element("p", t.added + " · " + (added.join(", ") || t.empty)),
    element("p", t.removed + " · " + (removed.join(", ") || t.empty)));
  return node;
}

function redrawExchange() {
  renderCatalog();
  renderFlow();
  syncLaunchContext();
  byId("route-id").tabIndex = -1;
  byId("route-id").focus();
}

function composePackage(route, item) {
  const opener = document.activeElement;
  const t = exchangeText[language];
  const dialog = element("dialog");
  const heading = element("h2", t.recipients);
  heading.id = "package-heading";
  dialog.setAttribute("aria-labelledby", heading.id);
  const title = element("div", undefined, "panel-head");
  title.append(heading);
  const candidates = visibleRoutes(active).filter((candidate) =>
    publicationFor(demoPublications, active.data, candidate) === item
    && candidate.state !== "applied" && !transferTracking.get(active)?.has(candidate.operation));
  const choices = element("div", undefined, "route-actions");
  const selections = candidates.map((candidate) => {
    const checkbox = element("input");
    checkbox.type = "checkbox";
    checkbox.checked = candidate.operation === route.operation;
    const label = element("label", undefined, "recipient");
    label.append(checkbox, document.createTextNode(candidate.to + " · " + routeName(candidate) + " · " + candidate.issued));
    choices.append(label);
    return checkbox;
  });
  const status = element("p");
  status.setAttribute("role", "status");
  choices.append(status);
  const buttons = element("div", undefined, "actions");
  buttons.append(control(t.cancel, () => dialog.close()), control(t.export, () => {
    const selected = candidates.filter((_, index) => selections[index].checked);
    if (!selected.length) {
      status.textContent = t.noRecipient;
      return;
    }
    const packet = makePackage(active.data, item, selected);
    const tracked = transferTracking.get(active) ?? new Map();
    const exportedAt = new Date().toISOString();
    for (const branch of packet.branches) tracked.set(branch.operation, {packet, branch, exportedAt});
    transferTracking.set(active, tracked);
    saveJson(packet, "EDWall-demo-package.json");
    dialog.close();
    redrawExchange();
  }, "primary"));
  dialog.append(title, choices, buttons);
  dialog.addEventListener("close", () => {
    dialog.remove();
    if (opener && opener.isConnected && typeof opener.focus === "function") opener.focus();
  }, {once: true});
  document.body.append(dialog);
  dialog.showModal();
}

function portableExchange(route) {
  const t = exchangeText[language];
  const container = element("div", undefined, "exchange-controls");
  const status = element("div");
  status.setAttribute("role", "status");
  const tracked = transferTracking.get(active);
  const transfer = tracked?.get(route.operation);
  const item = publicationFor(demoPublications, active.data, route);
  if (item && !transfer && route.state !== "applied") {
    container.append(control(t.compose, () => composePackage(route, item)));
  }
  if (transfer && transfer.receipt?.state !== "applied") {
    container.append(control(t.retry, () => {
      const packet = {...transfer.packet, branches: [transfer.branch]};
      if (transfer.receipt?.state === "rejected") {
        packet.id = safeRandomId();
        tracked.set(route.operation, {packet, branch: transfer.branch, exportedAt: new Date().toISOString()});
        redrawExchange();
      }
      saveJson(packet, "EDWall-demo-retry.json");
    }));
  }
  if (tracked?.size) {
    const workspace = active;
    const input = chooseExchangeFile(t.readReceipt, (receipt) => {
      if (workspace !== active) return;
      const branch = tracked.get(receipt?.operation);
      if (!branch || !matchesReceipt(branch.packet, branch.branch, receipt)) {
        status.textContent = t.invalidReceipt;
        return;
      }
      if (branch.receipt) {
        status.textContent = branch.receipt.state === receipt.state && branch.receipt.at === receipt.at
          ? t[receipt.state] : t.alreadyReceived;
        return;
      }
      branch.receipt = receipt;
      active.operation = receipt.operation;
      redrawExchange();
    }, (key) => { status.textContent = t[key ?? "invalidReceipt"]; });
    input.hidden = true;
    container.append(control(t.readReceipt, () => input.click()), input);
  }
  if (transfer) status.textContent = t[transfer.receipt?.state ?? "awaiting"];
  container.append(status);
  return container;
}
