// Optional offline acceptance on an extracted, verified Portable Suite.
// The standard tests require neither these ZIPs nor a browser installation.
const assert = require("node:assert/strict");
const {createHash} = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");
const {pathToFileURL, fileURLToPath} = require("node:url");

const pins = require("../src/portable/portable-releases.json");
const sha256 = bytes => createHash("sha256").update(bytes).digest("hex");
const csv = (name, rows) => ({name, mimeType: "text/csv", buffer: Buffer.from(rows.join("\r\n") + "\r\n")});

async function download(page, selector) {
  const ready = page.waitForEvent("download");
  await page.press(selector, "Enter");
  const stream = await (await ready).createReadStream();
  const chunks = [];
  for await (const chunk of stream) chunks.push(chunk);
  return JSON.parse(Buffer.concat(chunks).toString("utf8"));
}

// Only the native directory picker is replaced in this optional headless exercise.
// Each app, the Standard sample generator and every transfer run in the released HTML.
function temporaryFolder() {
  const files = new Map();
  const directory = {
    name: "Hub check",
    async *values() { yield* files.values(); },
    async removeEntry(name) { files.delete(name); },
    async getFileHandle(name, {create} = {}) {
      if (!files.has(name)) {
        if (!create) throw new DOMException(name, "NotFoundError");
        let file = new File([], name), locked = false;
        files.set(name, {
          name, kind: "file", async getFile() { return file; },
          async createWritable() {
            if (locked) throw new DOMException(name, "NoModificationAllowedError");
            locked = true;
            let next = file;
            return {
              async write(data) { next = new File([data], name); },
              async close() { file = next; locked = false; },
              async abort() { locked = false; }
            };
          }
        });
      }
      return files.get(name);
    }
  };
  window.showDirectoryPicker = async () => directory;
}

async function sampleRun(hub, open) {
  const standard = await open(hub, "#workflow-start", "Standard");
  await standard.evaluate(temporaryFolder);
  await standard.locator("#portable-home .primary").click();
  const editor = standard.frameLocator("iframe");
  await editor.locator("#workspace").waitFor({timeout: 45000});
  await editor.locator("#emptySample").click();
  await editor.locator("#sampleDismiss").click();
  await editor.locator('#bar [data-page="export"]').click();
  await editor.locator("#edition").selectOption("R2");
  await editor.locator("#destination").selectOption("EDWall-3D");
  await editor.locator("#schemaVersion").selectOption("1.1.0");
  await editor.locator("#inventory").click();
  await editor.locator("#send3D:enabled").waitFor();
  const model = await open(editor, "#send3D", "3D");
  const preview = model.locator(".soma-dialog");
  await preview.locator(".soma-preview").getByText(/1\.1\.0/).first().waitFor({timeout: 45000});
  await editor.locator('#send3DStatus[data-state="received"]').waitFor();
  const counts = await preview.locator("tbody tr").evaluateAll(rows =>
    Object.fromEntries(rows.map(row => [row.cells[0].textContent, Number(row.cells[2].textContent)])));
  assert.equal(counts.Classes, 21);
  assert.equal(counts.Requirements, 66);
  await preview.getByRole("button", {name: "Apply", exact: true}).click();
  await preview.waitFor({state: "hidden"});
  await model.setInputFiles("#ifc-upload-input", {
    name: "Review.ifc", mimeType: "application/octet-stream",
    buffer: Buffer.from(`ISO-10303-21;
HEADER;
FILE_DESCRIPTION(('ViewDefinition [CoordinationView]'),'2;1');
FILE_NAME('Review.ifc','2026-12-26T00:00:00',('Test'),('Test'),'Hub','Hub','');
FILE_SCHEMA(('IFC4'));
ENDSEC;
DATA;
#1=IFCCARTESIANPOINT((0.,0.,0.));
#2=IFCAXIS2PLACEMENT3D(#1,$,$);
#3=IFCGEOMETRICREPRESENTATIONCONTEXT($,'Model',3,1.E-5,#2,$);
#4=IFCSIUNIT(*,.LENGTHUNIT.,$,.METRE.);
#5=IFCUNITASSIGNMENT((#4));
#6=IFCPROJECT('0jEJ9jn7387xnNGiRurAGA',$,'Review',$,$,$,$,(#3),#5);
#7=IFCSITE('2xyjNo8eh8twRP08yCm0Cm',$,'Test area',$,$,$,$,$,.ELEMENT.,$,$,$,$,$);
#8=IFCRELAGGREGATES('1eYORq1lL68AyVR3qqlGXK',$,$,$,#6,(#7));
#9=IFCDIRECTION((0.,0.,1.));
#10=IFCRECTANGLEPROFILEDEF(.AREA.,$,$,1.,0.5);
#11=IFCEXTRUDEDAREASOLID(#10,#2,#9,1.);
#12=IFCSHAPEREPRESENTATION(#3,'Body','SweptSolid',(#11));
#13=IFCPRODUCTDEFINITIONSHAPE($,$,(#12));
#14=IFCLOCALPLACEMENT($,#2);
#15=IFCBUILDINGELEMENTPROXY('3ej2w7Jjd0AHhSssKyZVqE',$,'P-001',$,'PUMP',#14,#13,'P-001',.NOTDEFINED.);
#16=IFCCARTESIANPOINT((2.,0.,0.));
#17=IFCAXIS2PLACEMENT3D(#16,$,$);
#18=IFCLOCALPLACEMENT($,#17);
#19=IFCBUILDINGELEMENTPROXY('1Q4MXLDEH3NAlX70Ogg8w7',$,'P-002',$,'PUMP',#18,#13,'P-002',.NOTDEFINED.);
#20=IFCRELCONTAINEDINSPATIALSTRUCTURE('396OEGix53Q9zquka_s_lG',$,$,$,(#15,#19),#7);
ENDSEC;
END-ISO-10303-21;`)
  });
  await model.getByText(/Model loaded/i).first().waitFor({timeout: 45000});
  await model.getByRole("button", {name: "Import elements", exact: true}).click();
  await model.getByText(/Objects linked: 2\./).first().waitFor();
  const audit = await open(model, "#audit-send", "Audit");
  await model.locator('#audit-status[data-state="received"]').waitFor({timeout: 45000});
  await audit.locator("#handover-send:enabled").waitFor();
  return audit;
}

async function exchangeComments(audit, handover, ids, digest, count) {
  const expected = [];
  for (let i = 0; i < count; i++) {
    const fromAudit = i % 2 === 1;
    const from = fromAudit ? audit : handover;
    const id = ids[Math.floor(i / 4) % ids.length];
    const message = "Review / Сверка " + id + " #" + String(i + 1).padStart(3, "0");
    expected.push({from: fromAudit ? "Audit" : "Handover", id, comment: message});
    await from.locator(fromAudit ? "#register" : "#audit-rows")
      .getByRole("button", {name: id, exact: true}).click();
    await from.fill(fromAudit ? "#handover-reply" : "#audit-comment", message);
    await from.locator(fromAudit ? "#handover-reply-send" : "#audit-comment-send").click();
    await audit.locator("#handover-history").filter({hasText: message}).waitFor();
    await handover.locator("#audit-history").filter({hasText: message}).waitFor();
  }
  const saved = await download(audit, "#handover-history-save");
  const returned = await download(handover, "#audit-history-save");
  assert.deepEqual(returned, saved);
  assert.equal(saved.schema, "edwall.audit.comments.v2");
  assert.equal(saved.sha256, digest);
  assert.deepEqual(saved.comments.map(({from, id, comment}) => ({from, id, comment})), expected);
  assert.equal(new Set(saved.comments.map(row => row.key)).size, count);
}

async function verify(browser, root, language, width, theme, sample = false) {
  const context = await browser.newContext({
    viewport: {width, height: 900}, serviceWorkers: "block", offline: true, acceptDownloads: true
  });
  context.setDefaultTimeout(15000);
  const errors = [];
  context.on("weberror", event => errors.push(String(event.error())));
  await context.route(/^https?:/i, route => {
    errors.push("Unexpected network request");
    return route.abort();
  });
  try {
    async function open(page, selector, name) {
      const ready = context.waitForEvent("page");
      await page.locator(selector).click();
      const opened = await ready;
      const target = name === "Hub" ? path.join(root, "EDWall.html") : path.join(root, "Apps", name, pins[name].entry);
      await opened.waitForURL(url => url.protocol === "file:" && fileURLToPath(url) === target);
      await opened.waitForLoadState();
      assert.equal(fileURLToPath(opened.url()), target);
      return opened;
    }

    const hub = await context.newPage();
    await hub.goto(pathToFileURL(path.join(root, "EDWall.html")).href);
    await hub.selectOption("#language", language);
    const ui = language === "ru" ? "eims" : "atlas";
    await hub.selectOption("#interface", ui);
    await hub.keyboard.press("Control+k");
    assert.equal(await hub.evaluate(() => document.activeElement.id), "query");
    if (theme === "dark") await hub.press("#theme", "Enter");
    await hub.press("#review-transfer summary", "Enter");
    assert(await hub.locator("#review-transfer ol").isVisible());
    await hub.press('#diagram [data-operation="OP-042-009"]', "Enter");
    const original = await hub.innerText("#route");
    assert.equal(await hub.locator("[data-step]").count(), 5);
    let audit;
    if (sample) {
      audit = await sampleRun(hub, open);
    } else {
      await hub.press("#route .route-guide", "Enter");
      assert.equal(await hub.getAttribute('[data-step][aria-pressed="true"]', "data-step"), "sendReview");
      audit = await open(hub, "#workflow-start", "Audit");
      await audit.setInputFiles("#source", csv("Works.csv", [
        "work_id,cost,currency", "001,12.34,RUB", "002,56.78,RUB"
      ]));
      await audit.setInputFiles("#right", csv("Assignments.csv", [
        "assignment_id,work_id,contractor", "A-1,001,TEST", "A-2,002,TEST"
      ]));
      await audit.fill("#scope", "Local review test");
      await hub.bringToFront();
      await hub.press("#workflow-actions [data-resume]", "Enter");
      assert.equal(context.pages().length, 2);
      assert.equal(await audit.inputValue("#scope"), "Local review test");
      await audit.press("#run", "Enter");
      await audit.locator("#handover-send:enabled").waitFor();
    }
    const handover = await open(audit, "#handover-send", "Handover");
    await audit.locator('#handover-status[data-tone="ok"]').waitFor();
    for (const page of [audit, handover]) {
      assert.equal(await page.locator("html").getAttribute("data-interface"), ui);
      assert.equal(await page.locator("html").getAttribute("lang"), language);
      assert.equal(await page.locator("html").getAttribute("data-theme"), theme);
      assert.equal(await page.evaluate(() => window.opener === null), true);
      assert.deepEqual(Object.fromEntries(new URL(page.url()).searchParams), {lang: language, theme, ui});
      assert.equal(new URL(page.url()).hash, "");
    }
    const packet = await download(handover, "#audit-save");
    const receipt = await download(handover, "#audit-receipt");
    assert.deepEqual(await download(audit, "#handover-receipt"), receipt);
    assert.equal(packet.schema, "edwall.audit.review.v1");
    if (!sample) assert.equal(packet.payload.scope, "Local review test");
    const ids = sample ? ["P-001", "P-002"] : ["001", "002"];
    assert.deepEqual(packet.payload.rows.map(row => row.id).sort(), ids);
    assert.equal(packet.sha256, sha256(JSON.stringify(packet.payload)));
    assert.equal(receipt.sha256, packet.sha256);
    assert.equal(receipt.count, 2);
    assert.equal(receipt.status, "received");
    assert.match(receipt.nonce, /^[a-f0-9]{32}$/);

    await exchangeComments(audit, handover, ids, packet.sha256, 12);
    const returned = await open(handover, "#audit-hub-send", "Hub");
    await returned.locator('#catalog-receipt[data-state="received"]').waitFor();
    await handover.locator("#audit-hub-status").filter({hasText: /Hub (confirmed|подтвердил)/}).waitFor();
    assert.equal(await returned.evaluate(() => window.opener === null), true);
    assert.equal(await returned.locator("html").getAttribute("data-interface"), ui);
    assert.equal(await returned.locator("html").getAttribute("lang"), language);
    assert.equal(await returned.locator("html").getAttribute("data-theme"), theme);
    assert.equal(await returned.innerText("#count"), "2 / 2");
    assert.equal(await returned.innerText("#project-scope"), packet.payload.scope);
    assert((await returned.innerText("#catalog-receipt")).includes(packet.sha256));
    await returned.fill("#query", ids[1]);
    assert.equal(await returned.innerText("#count"), "1 / 2");
    assert((await returned.innerText("#results")).includes(ids[1]));
    assert.deepEqual(Object.fromEntries(new URL(returned.url()).searchParams), {lang: language, theme, ui});
    assert.equal(new URL(returned.url()).hash, "");
    assert.equal(await hub.innerText("#route"), original);
    assert.deepEqual(errors, []);
    console.log(language, theme, width, sample ? "Standard → 3D → Audit → Handover" : "Audit → Handover",
      "→ Hub, 2 rows, matching receipts and 12 messages passed");
  } finally {
    await context.close();
  }
}

async function main() {
  assert(process.argv[2], "Pass the extracted Suite directory containing EDWall.html");
  const root = path.resolve(process.argv[2]);
  const read = name => fs.readFileSync(path.join(root, name));
  assert.deepEqual(JSON.parse(read("applications.json")), pins);
  const inventory = new Set(read("FILES.sha256").toString("utf8").split(/\r?\n/));
  for (const name of ["EDWall.html", "applications.json", ...Object.keys(pins).map(id => "Apps/" + id + "/" + pins[id].entry)]) {
    assert(inventory.has(sha256(read(name)) + "  " + name), "Inventory mismatch for " + name);
  }
  const {chromium} = require(process.env.EDWALL_PLAYWRIGHT_CORE || "playwright-core");
  const browser = await chromium.launch({
    channel: process.env.EDWALL_BROWSER_CHANNEL || "msedge", headless: true,
    args: ["--enable-unsafe-swiftshader", "--disable-background-networking", "--disable-component-update", "--disable-sync",
      "--disable-quic", "--host-resolver-rules=MAP * ~NOTFOUND", "--proxy-server=http://127.0.0.1:1"]
  });
  try {
    await verify(browser, root, "en", 1440, "light");
    await verify(browser, root, "ru", 390, "dark");
    if (process.argv.includes("--sample")) await verify(browser, root, "en", 1440, "light", true);
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
