const exchangeText = {
  en: {
    compose: "Prepare demo package", receive: "Open demo package", readReceipt: "Open demo receipt",
    export: "Save package", cancel: "Cancel", retry: "Save again for this recipient",
    records: "Publication entries", added: "Added", removed: "Removed", previous: "Compared with",
    unknownBase: "Previous contents unavailable", empty: "None", recipients: "Recipients",
    awaiting: "Saved locally · awaiting receipt", rejected: "Rejected by recipient", applied: "Applied",
    appliedButton: "Confirm demo application", rejectButton: "Reject demo package",
    invalidPackage: "Invalid package or wrong recipient.", invalidReceipt: "Receipt does not match an exported branch.",
    alreadyReceived: "This branch has a different final receipt.",
    savedReceipt: "Demo receipt saved.", noRecipient: "Choose at least one recipient.",
    fileLimit: "Choose a JSON file up to 256 KiB."
  },
  ru: {
    compose: "Подготовить демопакет", receive: "Открыть демопакет", readReceipt: "Открыть демоквитанцию",
    export: "Сохранить пакет", cancel: "Отмена", retry: "Сохранить повторно для этого получателя",
    records: "Состав публикации", added: "Добавлено", removed: "Убрано", previous: "Сравнение с",
    unknownBase: "Состав предыдущей ревизии недоступен", empty: "Нет", recipients: "Получатели",
    awaiting: "Сохранено локально · ожидается квитанция", rejected: "Отклонено получателем", applied: "Применено",
    appliedButton: "Подтвердить применение в стенде", rejectButton: "Отклонить демопакет",
    invalidPackage: "Некорректный пакет или другой получатель.", invalidReceipt: "Квитанция не соответствует выгруженной ветви.",
    alreadyReceived: "У ветви уже есть другая итоговая квитанция.",
    savedReceipt: "Демоквитанция сохранена.", noRecipient: "Выберите хотя бы одного получателя.",
    fileLimit: "Выберите файл JSON размером до 256 КиБ."
  }
};

const packageSchema = "edwall.hub.transfer.demo/1";
const receiptSchema = "edwall.hub.receipt.demo/1";
const textField = (value) => typeof value === "string" && value.length > 0 && value.length <= 240;
const branchFields = ["route", "operation", "receiver", "previous"];

function publicationFor(release, data, route) {
  const {id, revision} = data.project;
  if (id !== release.project || revision !== release.revision) return undefined;
  return release.publications.find((item) => item.from === route.from
    && item.package === route.package && item.revision === route.issued);
}

function safeRandomId() {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") return crypto.randomUUID();
  const bytes = new Uint8Array(16);
  crypto.getRandomValues(bytes);
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

function makePackage(data, publication, routes, id = safeRandomId()) {
  return {
    schema: packageSchema, id, project: data.project.id, revision: data.project.revision,
    from: publication.from, package: publication.package, issued: publication.revision,
    records: publication.records,
    branches: routes.map((route) => ({
      route: route.id, operation: route.operation, receiver: route.to, previous: route.applied
    }))
  };
}

function addressedBranch(packet, receiver, fixture, release) {
  if (packet?.schema !== packageSchema || !textField(packet.id)
      || !Array.isArray(packet.branches) || !packet.branches.length
      || packet.project !== fixture.project.id || packet.revision !== fixture.project.revision) return undefined;
  const operations = new Set();
  for (const branch of packet.branches) {
    if (!branch || operations.has(branch.operation)) return undefined;
    operations.add(branch.operation);
    const route = fixture.routes.find((item) => item.operation === branch.operation);
    if (!route || route.id !== branch.route || route.to !== branch.receiver || route.applied !== branch.previous
        || route.from !== packet.from || route.package !== packet.package || route.issued !== packet.issued) return undefined;
    const publication = publicationFor(release, fixture, route);
    if (!publication || JSON.stringify(packet.records) !== JSON.stringify(publication.records)) return undefined;
  }
  return packet.branches.find((branch) => branch.receiver === receiver);
}

function makeReceipt(packet, branch, state) {
  return {
    schema: receiptSchema, id: packet.id + "/" + branch.operation,
    packet: packet.id, project: packet.project, revision: packet.revision, from: packet.from,
    package: packet.package, issued: packet.issued, ...branch,
    state, applied: state === "applied" ? packet.issued : branch.previous,
    at: new Date().toISOString()
  };
}

function receiptTime(value) {
  if (typeof value !== "string" || !/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{3})?Z$/.test(value)) return false;
  const date = new Date(value);
  return Number.isFinite(date.getTime()) && date.toISOString() === (value.includes(".") ? value : value.replace("Z", ".000Z"));
}

function matchesReceipt(packet, branch, receipt) {
  if (receipt?.schema !== receiptSchema || !["applied", "rejected"].includes(receipt.state)
      || !receiptTime(receipt.at)) return false;
  const expected = makeReceipt(packet, branch, receipt.state);
  return Object.keys(receipt).length === Object.keys(expected).length
    && [...branchFields, "id", "packet", "project", "revision", "from", "package", "issued", "applied"]
    .every((key) => receipt[key] === expected[key]);
}

function saveJson(data, filename) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2) + "\n"], {type: "application/json"}));
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function chooseExchangeFile(label, onFile, onError) {
  const input = document.createElement("input");
  input.type = "file";
  input.accept = ".json,application/json";
  input.setAttribute("aria-label", label);
  input.addEventListener("change", async () => {
    const file = input.files[0];
    input.value = "";
    if (!file) return;
    if (file.size > 256 * 1024) {
      onError("fileLimit");
      return;
    }
    try {
      onFile(JSON.parse(await file.text()));
    } catch {
      onError();
    }
  });
  return input;
}
