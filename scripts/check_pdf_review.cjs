// Offline test for the PDF worker, highlights, folder traversal and update timer.
const assert = require("node:assert/strict");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const {chromium} = require(process.env.EDWALL_PLAYWRIGHT_CORE || "playwright-core");

// Minimal ASCII drawing with a line and two text labels. Keep the same byte
// length when revising a tag so a file-size-only change detector would fail.
function drawing(tag) {
  const stream = "20 120 m 240 120 l S BT /F1 16 Tf 32 80 Td (" + tag + "   P-1O2) Tj ET\n";
  const objects = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 270 150] /Contents 4 0 R " +
      "/Resources << /Font << /F1 5 0 R >> >> >>",
    "<< /Length " + stream.length + " >>\nstream\n" + stream + "endstream",
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"
  ];
  let raw = "%PDF-1.4\n";
  const offsets = [];
  objects.forEach((object, i) => {
    offsets.push(raw.length);
    raw += (i + 1) + " 0 obj\n" + object + "\nendobj\n";
  });
  const start = raw.length;
  raw += "xref\n0 6\n0000000000 65535 f \n";
  for (const offset of offsets) raw += String(offset).padStart(10, "0") + " 00000 n \n";
  return raw + "trailer\n<< /Root 1 0 R /Size 6 >>\nstartxref\n" + start + "\n%%EOF\n";
}

async function run() {
  const browser = await chromium.launch({
    channel: process.env.EDWALL_BROWSER_CHANNEL || "msedge", headless: true,
    args: ["--disable-background-networking", "--disable-sync", "--no-first-run"]
  });
  try {
    const page = await browser.newPage({offline:true});
    const errors = [];
    page.on("pageerror", e => errors.push(e.message));
    page.on("console", m => { if (["warning","error"].includes(m.type())) console.log(m.text()); });
    page.on("request", r => { if (/^https?:/.test(r.url())) errors.push(r.url()); });
    await page.goto(pathToFileURL(path.join(__dirname, "..", "portable", "EDWall.html")).href);
    await page.evaluate(([first, second]) => {
      // Simulate the read permission and clock. Read, hash and render actual PDFs.
      const source = (name, data) => ({kind:"file",name,
        getFile:async () => new File([data], name, {lastModified:1})});
      const nested = {kind:"directory",name:"Area",async *values() {
        yield source("Sheet.PDF",first);
        yield source("Table.txt",first);
      }};
      let replacement = first;
      window.showDirectoryPicker = async () => ({name:"Drawings",async *values() {
        yield nested;
        yield source("Sheet.pdf",replacement);
      }});
      const timeout = window.setTimeout.bind(window);
      const cancel = window.clearTimeout.bind(window);
      let trigger;
      window.setTimeout = (fn, ms, ...args) => {
        if (ms !== 120000) return timeout(fn,ms,...args);
        trigger = fn;
        return -1;
      };
      window.clearTimeout = id => {
        if (id === -1) trigger = null;
        else cancel(id);
      };
      window.replaceSheet = async () => { replacement = second; await trigger(); };
      window.scheduled = () => !!trigger;
      const standard = {Manifest:{project_id:"North",revision:2,package_id:"Publication"},
        Classes:[{id:"pump",name:"Pump"}], ClassRules:[{class_id:"pump",expression:"^P-[0-9]{3}$"}]};
      window.testStandard = standard;
      const digest = crypto.subtle.digest.bind(crypto.subtle);
      window.fileHashes = 0;
      crypto.subtle.digest = (algorithm, data) => {
        if (data.byteLength === first.length && new Uint8Array(data.buffer ?? data)[0] === 37) fileHashes++;
        return digest(algorithm, data);
      };
      window.panel = EDWallPDF.mount({module:"Audit",standard:() => standard});
      panel.show();
    },[drawing("P-101"),drawing("P-103")]);
    const dialog = page.locator("[data-pdf-review=Audit] dialog[open]");
    const button = name => dialog.getByRole("button",{name,exact:true});
    await button("Choose folder").click();
    // New scans focus the last document. Check its findings, then view the whole folder.
    await dialog.getByText("Drawings · Files checked: 2", {exact:true}).waitFor();
    const document = dialog.getByRole("combobox", {name:"Document", exact:true});
    const findings = dialog.locator(".worklist article");
    await findings.nth(1).waitFor();
    assert.equal(await findings.count(), 2);
    assert((await findings.first().innerText()).includes("Drawings/Sheet.pdf"));
    await document.press("Home");
    await findings.nth(3).waitFor();
    assert.equal(await findings.count(), 4);
    assert.equal(await document.inputValue(), "");
    const locations = await findings.allInnerTexts();
    for (const name of ["Drawings/Area/Sheet.PDF", "Drawings/Sheet.pdf"]) {
      assert.equal(locations.filter(text => text.includes(name)).length, 2);
    }
    const docs = () => page.evaluate(() => panel.current().documents);
    const before = await docs();
    assert.equal(before.length,2);
    assert.equal(await page.evaluate(() => fileHashes), 2, "hash each folder input once");
    assert.equal(before[0].name,"Drawings/Area/Sheet.PDF");
    assert.deepEqual(before[0].items.map(i => i.kind),["exact","near"]);
    await page.evaluate(() => panel.checkFolder());
    assert.deepEqual(await docs(),before);
    assert.equal(await page.evaluate(() => fileHashes), 4, "verify unchanged files on every scan");
    await dialog.locator("input[type=number]").fill("2");
    await button("Start schedule").click();
    await page.evaluate(() => replaceSheet());
    const after = await docs();
    assert.deepEqual(after.slice(0,2),before);
    assert.equal(after.length,3);
    assert.equal(await page.evaluate(() => fileHashes), 6, "do not hash a replacement twice");
    assert.notEqual(after[2].sha256,before[1].sha256);
    assert.equal(after[2].items[0].tag,"P-103");
    await button("Stop schedule").click();
    assert.equal(await page.evaluate(() => scheduled()),false);
    await dialog.locator("article").nth(1).getByRole("button",{name:"Show in PDF"}).click();
    const pixels = await dialog.locator("canvas").evaluate(canvas => {
      const data = canvas.getContext("2d").getImageData(0,0,canvas.width,canvas.height).data;
      let marks = 0, ink = 0;
      for (let i=0; i<data.length; i+=4) {
        if (data[i]>200 && data[i+1]>110 && data[i+2]<180) marks++;
        if (data[i]<70 && data[i+3]===255) ink++;
      }
      return {marks,ink};
    });
    assert(pixels.marks>100 && pixels.ink>100,JSON.stringify(pixels));
    await page.evaluate(() => {
      panel.destroy();
      window.panel = EDWallPDF.mount({module:"Audit"});
      const tags = Array.from({length:55}, (_, i) => "P-" + (100 + i)).join(" ");
      panel.load(EDWallPDF.scan({name:"Batch.pdf", sha256:"a".repeat(64), standard:testStandard,
        locations:[{page:1,text:tags}]}));
      panel.show();
    });
    const rows = dialog.locator("article");
    assert.equal(await rows.count(), 25);
    await button("Next").click();
    assert.equal(await rows.first().locator("strong").textContent(), "P-125");
    await button("Next").click();
    assert.equal(await rows.count(), 5);
    const search = dialog.locator("input[type=search]");
    await search.fill("p-11");
    assert.equal(await rows.count(), 10);
    await search.fill("PUMP");
    assert.equal(await rows.count(), 25);
    const status = dialog.locator(".filters select");
    await status.selectOption("reviewed");
    assert.equal(await rows.count(), 0);
    await status.selectOption("status");
    assert.equal(await rows.count(), 25);
    await status.selectOption("near");
    assert.equal(await rows.count(), 0);
    await status.selectOption("exact");
    assert.equal(await rows.count(), 25);
    await page.evaluate(async () => {
      try {
        await panel.scan({name:"Invalid.pdf",bytes:new Uint8Array([1,2,3]),sha256:"b".repeat(64)});
      } catch (error) {
        if (error.message === "digest") return;
        throw error;
      }
      throw new Error("Changed source was accepted");
    });
    assert.deepEqual(errors,[]);
    console.log("PDF folder, revised sheet and rendered highlight verified.",pixels);
  } finally {
    await browser.close();
  }
}
run().catch(e => { console.error(e); process.exitCode = 1; });
