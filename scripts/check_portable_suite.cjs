// Offline acceptance on an extracted, verified Portable Suite.
// The standard tests require neither these ZIPs nor a browser installation.
const assert = require("node:assert/strict");
const {createHash} = require("node:crypto");
const {verifySuite} = require("./suite_inventory.cjs");
const path = require("node:path");
const {pathToFileURL, fileURLToPath} = require("node:url");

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
    name: document.documentElement.lang === "ru" ? "Учебный проект" : "Training project",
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

async function sampleRun(hub, open, capture) {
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
  assert.equal(await editor.locator("#schemaVersion").inputValue(), "1.1.0");
  await editor.locator("#inventory").click();
  await editor.locator("#send3D:enabled").waitFor();
  await capture(standard, "Standard");
  const model = await open(editor, "#send3D", "3D");
  const preview = model.locator(".soma-dialog");
  await preview.locator(".soma-preview").getByText(/1\.1\.0/).first().waitFor({timeout: 45000});
  await editor.locator('#send3DStatus[data-state="received"]').waitFor();
  const counts = await preview.locator("tbody tr").evaluateAll(rows =>
    Object.fromEntries(rows.map(row => [row.dataset.table || row.cells[0].textContent, Number(row.cells[2].textContent)])));
  assert.equal(counts.Classes, 21);
  assert.equal(counts.Requirements, 66);
  await capture(model, "3D");
  await preview.getByRole("button", {name: /^(Apply|Применить)$/}).click();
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
  await model.getByText(/Model loaded|Модель загружена/i).first().waitFor({timeout: 45000});
  await model.getByRole("button", {name: /^(Import elements|Импортировать элементы)$/}).click();
  await model.getByText(/Objects linked: 2\.|Связано объектов: 2\./).first().waitFor();
  await capture(model, "3D-loaded");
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

async function verify(browser, root, pins, language, width, theme, sample = false, evidence = null, proof = null) {
  async function capture(page, name) {
    if (proof) await proof.screen(page, name);
    if (!evidence) return;
    for (const frame of page.frames()) {
      const text = await frame.evaluate(() => [document.title, document.body.innerText,
        ...Array.from(document.querySelectorAll('input:not([type]),input[type="text"],input[type="button"],input[type="submit"],textarea')).filter(el =>
          el.checkVisibility({visibilityProperty:true}) && !el.closest("details:not([open])")).map(el => el.value),
        ...Array.from(document.querySelectorAll("[aria-label],[title],[placeholder],[alt]"))
          .filter(el => el.getClientRects().length).flatMap(el =>
            ["aria-label", "title", "placeholder", "alt"].map(attr => el.getAttribute(attr)).filter(Boolean))]
        .join("\n"));
      if (text.trim()) evidence.push({surface: [name, language, width, theme].join("/"),
        flow: sample ? "model" : "table", frame: frame === page.mainFrame() ? "main" : "child", text});
    }
  }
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
      if (selector === "#audit-send" && await page.locator("#confirm-submit").isVisible()) {
        await page.locator("#confirm-submit").click();
      }
      const opened = await ready;
      const target = name === "Hub" ? path.join(root, "EDWall.html") : path.join(root, "Apps", name, pins[name].entry);
      await opened.waitForURL(url => url.protocol === "file:" && fileURLToPath(url) === target);
      await opened.waitForLoadState();
      assert.equal(fileURLToPath(opened.url()), target);
      return opened;
    }

    const hub = await context.newPage();
    await hub.goto(pathToFileURL(path.join(root, "EDWall.html")).href);
    if (await hub.locator("#verify-apps").isVisible()) {
      await hub.setInputFiles("#apps-files", path.join(root, "Apps"));
      await hub.waitForFunction(n=>document.getElementById("apps-status").textContent.endsWith(n+" / "+n),Object.keys(pins).length);
    }
    await hub.selectOption("#language", language);
    const ui = "studio";
    assert.equal(await hub.locator("#interface").count(), 0);
    await hub.keyboard.press("Control+k");
    assert.equal(await hub.evaluate(() => document.activeElement.id), "query");
    await hub.selectOption("#theme", theme);
    await hub.press("#review-transfer summary", "Enter");
    assert(await hub.locator("#review-transfer ol").isVisible());
    // Reach the technical view through the keyboard path exposed to the engineer.
    if (await hub.locator("#manual-exchange").count()) {
      assert.equal(await hub.locator("#exchange").isVisible(), false);
      await hub.press('nav a[href="#exchange"]', "Enter");
      assert(await hub.locator("#exchange").isVisible());
    }
    if (evidence) {
      await hub.press('#diagram [data-operation="OP-042-005"]', "Enter");
      const last = await hub.innerText("#route");
      assert.match(last, /STD-04/);
      assert.doesNotMatch(last, /ACK-042-/);
      await capture(hub, "Hub-receipt");
    }
    await hub.press('#diagram [data-operation="OP-042-009"]', "Enter");
    const original = await hub.innerText("#route");
    if (evidence && language === "ru") assert.match(original, /реестр публикаций/);
    await capture(hub, "Hub");
    assert.equal(await hub.locator("[data-step]").count(), 5);
    let audit;
    if (sample) {
      if (!await hub.locator("#workflow-start").isVisible()) {
        await hub.locator("#portable-workflow summary").first().click();
      }
      await hub.locator('[data-step="sendStandard"]').click();
      audit = await sampleRun(hub, open, capture);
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
    if (sample && await audit.locator("#model-checksum").count()) {
      assert(!await audit.locator("#scope").isVisible());
      const disclosure = audit.locator("#model-options details summary");
      await disclosure.click();
      assert(await audit.locator("#scope").isVisible());
      assert((await audit.innerText("#model-checksum")).includes(await audit.inputValue("#scope")));
      await disclosure.click();
    }
    await capture(audit, "Audit");
    const handover = await open(audit, "#handover-send", "Handover");
    await audit.locator('#handover-status[data-tone="ok"]').waitFor();
    for (const page of [audit, handover]) {
      const expectedUI = pins.spatial ? ui : "atlas";
      assert.equal(await page.locator("html").getAttribute("data-interface"), expectedUI);
      assert.equal(await page.locator("html").getAttribute("lang"), language);
      assert.equal(await page.locator("html").getAttribute("data-theme"), theme);
      assert.equal(await page.evaluate(() => window.opener === null), true);
      const launch = {lang: language, theme};
      if (sample && !pins.spatial) launch.ui = expectedUI;
      else if (!sample && page === audit) launch.ui = ui;
      assert.deepEqual(Object.fromEntries(new URL(page.url()).searchParams), launch);
      assert.equal(new URL(page.url()).hash, "");
    }
    const packet = await download(handover, "#audit-save");
    const receipt = await download(handover, "#audit-receipt");
    assert.deepEqual(await download(audit, "#handover-receipt"), receipt);
    assert.equal(packet.schema, "edwall.audit.review.v1");
    if (!sample) assert.equal(packet.payload.scope, "Local review test");
    // Old kits label their comparison scope with the rules publication.
    // Project-aware kits carry the model project and the revision separately.
    const modelProject = sample && await audit.locator("#std-project").count()
      ? await audit.inputValue("#std-project") : "";
    if (modelProject) {
      assert.equal(modelProject, language === "ru" ? "Новый проект" : "New project");
      assert.equal(packet.payload.scope, modelProject);
      assert.match(await audit.innerText("#model-reference"), /\bR2\b/);
    }
    const ids = sample ? ["P-001", "P-002"] : ["001", "002"];
    assert.deepEqual(packet.payload.rows.map(row => row.id).sort(), ids);
    assert.equal(packet.sha256, sha256(JSON.stringify(packet.payload)));
    assert.equal(receipt.sha256, packet.sha256);
    assert.equal(receipt.count, 2);
    assert.equal(receipt.status, "received");
    assert.match(receipt.nonce, /^[a-f0-9]{32}$/);

    await exchangeComments(audit, handover, ids, packet.sha256, 12);
    if (!sample && proof?.requireRow) {
      const names = await handover.locator("#audit-detail table tbody tr td:nth-child(2)").allTextContents();
      assert.deepEqual(names, ["TEST"]);
      assert.equal(packet.payload.rows[0].recipients[0].recipient, '["TEST"]');
    }
    await capture(handover, "Handover");
    if (await handover.locator("#audit-bundle").count()) {
      assert(await handover.isVisible("#bundle-dirty"));
      const archive = await download(handover, "#audit-bundle");
      assert.deepEqual(archive.packet, packet);
      if (proof) proof.record(archive);
      assert.deepEqual(archive.receipt, receipt);
      assert.equal(archive.history.comments.length, 12);
      await handover.reload();
      await handover.locator("#audit-review").waitFor();
      assert(!await handover.isVisible("#training"));
      const restore = async value => handover.setInputFiles("#audit-file", {
        name:"bundle.json", mimeType:"application/json", buffer:Buffer.from(JSON.stringify(value))
      });
      await restore(archive);
      await handover.locator("#audit-rows button").first().waitFor();
      assert.deepEqual(await download(handover, "#audit-history-save"), archive.history);
      await restore({...archive, history:{...archive.history, sha256:"0".repeat(64)}});
      await handover.locator("#audit-message.audit-error").waitFor();
      await capture(handover, "Handover-error");
      assert.deepEqual(await download(handover, "#audit-bundle"), archive);
      console.log("Discussion restored after reload. Unrelated history rejected without changing the register.");
    }
    const returned = await open(handover, "#audit-hub-send", "Hub");
    await returned.locator('#catalog-receipt[data-state="received"]').waitFor();
    await handover.locator("#audit-hub-status").filter({hasText: /Hub (confirmed|подтвердил)/}).waitFor();
    assert.equal(await returned.evaluate(() => window.opener === null), true);
    assert.equal(await returned.locator("html").getAttribute("data-interface"), ui);
    assert.equal(await returned.locator("html").getAttribute("lang"), language);
    assert.equal(await returned.locator("html").getAttribute("data-theme"), theme);
    assert.equal(await returned.innerText("#count"), "2 / 2");
    if (await returned.locator("#catalog-source-id").count()) {
      assert.equal(await returned.textContent("#catalog-source-id"), packet.payload.scope);
      if (sample && !modelProject) assert.equal(await returned.innerText("#project-scope"), "Standard · R2");
      else assert.equal(await returned.innerText("#project-scope"), packet.payload.scope);
    } else assert.equal(await returned.innerText("#project-scope"), packet.payload.scope);
    if (await returned.locator("#catalog-checksums").count()) {
      assert(!(await returned.innerText("#catalog-receipt")).includes(packet.sha256));
      await returned.locator("#catalog-checksums summary").click();
      assert((await returned.innerText("#audit-checksum")).includes(packet.sha256));
      await returned.locator("#catalog-checksums summary").click();
    } else {
      assert((await returned.innerText("#catalog-receipt")).includes(packet.sha256));
    }
    await returned.fill("#query", ids[1]);
    assert.equal(await returned.innerText("#count"), "1 / 2");
    if (await returned.locator("#results .index-source").count()) {
      const source = returned.locator("#results .index-source");
      await source.locator("summary").click();
      const content = await source.innerText();
      assert(content.includes(packet.sha256));
      assert(content.includes(language==="ru"?"Не передана":"Not supplied"));
      assert(content.includes(packet.payload.asOf.replace("T"," ").replace("Z"," UTC")));
      assert.equal(await returned.innerText("#passport-title"),language==="ru"?"Источник реестра":"Register source");
      assert(!(await returned.innerText("#results")).includes("COHERENT-"));
      assert(await returned.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
    }
    const locate = returned.locator("#results .row-link button");
    if (await locate.count()) {
      const chosen = handover.locator('#audit-rows button[aria-pressed="true"]');
      const first = handover.locator("#audit-rows").getByRole("button", {name: ids[0], exact: true});
      await first.click();
      await handover.fill("#audit-comment", "Local draft · Черновик");
      await locate.press("Enter");
      await handover.locator("#hub-return").waitFor();
      assert.equal(await chosen.textContent(), ids[1]);
      assert.equal(await handover.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),true);
      await capture(handover, "Selected-row");
      assert.equal(await handover.inputValue("#audit-comment"), "");
      assert.equal(await handover.evaluate(() => document.activeElement.id), "audit-detail");
      // The old row still matches the query until Hub handles the return
      // message. Sending Enter to it can race the replacement and lose focus.
      const previousRow = await locate.elementHandle();
      await handover.locator("#hub-return").press("Enter");
      await returned.waitForFunction(old => !old.isConnected, previousRow);
      assert(await locate.evaluate(button => button === document.activeElement));
      await previousRow.dispose();
      assert.equal(await returned.inputValue("#query"), ids[1]);
      assert.equal(await returned.innerText("#count"), "1 / 2");
      assert(!JSON.stringify(await returned.evaluate(() => [location.href,history.state])).includes(ids[1]));
      const reference = await download(returned, "#results .context-file");
      assert.equal(reference.record.tag, ids[1]);
      assert.equal(reference.record.document, "Audit " + packet.sha256);
      assert(!JSON.stringify(reference).includes("Local draft"));
      await first.click();
      assert.equal(await handover.inputValue("#audit-comment"), "Local draft · Черновик");
      const openRow = async value => {
        await handover.setInputFiles("#hub-reference-file", {
          name:"reference.json", mimeType:"application/json", buffer:Buffer.from(JSON.stringify(value))
        });
      };
      for (const [change, en, ru] of [
        [{document:"Audit "+"0".repeat(64)}, "another report", "другому отчёту"],
        [{revision:""}, "date differs", "Дата отчёта"],
        [{evidence:"Handover #1"}, "position", "номер строки"]
      ]) {
        await openRow({...reference, record:{...reference.record,...change}});
        await handover.locator("#audit-hub-status").filter({hasText:language==="ru"?ru:en}).waitFor();
        await capture(handover, "Reference-" + Object.keys(change)[0]);
        assert.equal(await chosen.textContent(), ids[0]);
        assert.equal(await handover.inputValue("#audit-comment"), "Local draft · Черновик");
      }
      await openRow(reference);
      await chosen.filter({hasText:ids[1]}).waitFor();
      assert.equal(await handover.inputValue("#audit-comment"), "");
      console.log("Original row and file fallback verified, 3 mismatches rejected. Draft and filter preserved.");
    } else if (proof?.requireRow) throw Error("Missing link to the original register");
    await capture(returned, "Hub-search");
    assert((await returned.innerText("#results")).includes(ids[1]));
    assert.deepEqual(Object.fromEntries(new URL(returned.url()).searchParams), pins.spatial ? {lang: language, theme} : {lang: language, theme, ui: "atlas"});
    assert.equal(new URL(returned.url()).hash, "");
    if (await returned.locator("#recovery").count()) {
      assert.equal(await returned.evaluate(() => history.state.temporaryRegister), true);
      await returned.reload();
      await returned.locator("#recovery").waitFor();
      assert(!await returned.locator("#workspace").isVisible());
      assert.equal(await returned.innerText("#results"), "");
      assert(!await returned.locator('nav a[href="#query"]').isVisible());
      await returned.locator("#recover-demo").focus();
      await returned.keyboard.press("Control+k");
      assert(await returned.locator("#recovery-title:focus").count());
      await capture(returned, "Hub-recovery");
      await returned.click("#recover-demo");
      assert(await returned.locator("#workspace").isVisible());
      assert(!await returned.locator("#recovery").isVisible());
    }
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
  const pins = verifySuite(root);
  const {chromium} = require(process.env.EDWALL_PLAYWRIGHT_CORE || "playwright-core");
  const browser = await chromium.launch({
    channel: process.env.EDWALL_BROWSER_CHANNEL || "msedge", headless: true,
    args: ["--enable-unsafe-swiftshader", "--disable-background-networking", "--disable-component-update", "--disable-sync",
      "--disable-quic", "--host-resolver-rules=MAP * ~NOTFOUND", "--proxy-server=http://127.0.0.1:1"]
  });
  try {
    await verify(browser, root, pins, "en", 1440, "light");
    await verify(browser, root, pins, "ru", 1024, "dark");
    if (process.argv.includes("--sample")) await verify(browser, root, pins, "en", 1440, "light", true);
  } finally {
    await browser.close();
  }
}

module.exports = {verify};
if (require.main === module) main().catch(error => { console.error(error); process.exitCode = 1; });
