const fileExchange = document.getElementById("file-exchange");
const moduleName = fileExchange.dataset.module;
const words = exchangeText[russian ? "ru" : "en"];
const generatedReceipts = new Map();
const exchangeStatus = document.createElement("p");
exchangeStatus.setAttribute("role", "status");
const packagePreview = document.createElement("div");

function moduleButton(label, action) {
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = label;
  button.addEventListener("click", action);
  return button;
}

const receiver = chooseExchangeFile(words.receive, (packet) => {
  exchangeStatus.textContent = "";
  packagePreview.replaceChildren();
  const branch = addressedBranch(packet, moduleName, moduleFixture, modulePublications);
  if (!branch) {
    exchangeStatus.textContent = words.invalidPackage;
    return;
  }
  const context = document.createElement("p");
  context.textContent = packet.project + " / " + packet.revision + " · " + packet.from + " → " + moduleName
    + " · " + packet.issued + " · " + packet.records.join(", ");
  packagePreview.append(context);
  const key = packet.id + "/" + branch.operation;
  function receipt(state) {
    const result = generatedReceipts.get(key) ?? makeReceipt(packet, branch, state);
    generatedReceipts.set(key, result);
    saveJson(result, "EDWall-demo-receipt.json");
    exchangeStatus.textContent = words.savedReceipt + " " + words[result.state];
    packagePreview.replaceChildren(context, moduleButton(words[result.state], () => receipt(result.state)));
  }
  const previous = generatedReceipts.get(key);
  if (previous) packagePreview.append(moduleButton(words[previous.state], () => receipt(previous.state)));
  else packagePreview.append(moduleButton(words.appliedButton, () => receipt("applied")),
    moduleButton(words.rejectButton, () => receipt("rejected")));
}, (key) => {
  packagePreview.replaceChildren();
  exchangeStatus.textContent = words[key ?? "invalidPackage"];
});
receiver.hidden = true;
const head = document.createElement("div");
head.className = "panel-head";
const heading = document.createElement("h2");
heading.textContent = russian ? "Файловый обмен" : "File exchange";
head.append(heading);
const controls = document.createElement("div");
controls.className = "route-actions";
controls.append(moduleButton(words.receive, () => receiver.click()), receiver);
for (const publication of modulePublications.publications.filter(({from}) => from === moduleName)) {
  const routes = moduleFixture.routes.filter((route) => publicationFor(modulePublications, moduleFixture, route) === publication);
  controls.append(moduleButton(words.export + " · " + publication.revision, () => {
    saveJson(makePackage(moduleFixture, publication, routes), "EDWall-demo-package.json");
  }));
}
controls.append(packagePreview, exchangeStatus);
fileExchange.append(head, controls);
fileExchange.hidden = false;
