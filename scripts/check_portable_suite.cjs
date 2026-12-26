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

async function verify(browser, root, language, width, theme) {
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
      await page.press(selector, "Enter");
      const opened = await ready;
      await opened.waitForLoadState();
      assert.equal(fileURLToPath(opened.url()), path.join(root, "Apps", name, pins[name].entry));
      return opened;
    }

    const hub = await context.newPage();
    await hub.goto(pathToFileURL(path.join(root, "EDWall.html")).href);
    await hub.selectOption("#language", language);
    if (theme === "dark") await hub.press("#theme", "Enter");
    await hub.press("#review-transfer summary", "Enter");
    assert(await hub.locator("#review-transfer ol").isVisible());
    await hub.press('#diagram [data-operation="OP-042-009"]', "Enter");
    const original = await hub.innerText("#route");
    const audit = await open(hub, '#modules [data-application="Audit"]', "Audit");
    await audit.setInputFiles("#source", csv("Works.csv", [
      "work_id,cost,currency", "001,12.34,RUB", "002,56.78,RUB"
    ]));
    await audit.setInputFiles("#right", csv("Assignments.csv", [
      "assignment_id,work_id,contractor", "A-1,001,TEST", "A-2,002,TEST"
    ]));
    await audit.fill("#scope", "Local review test");
    await audit.press("#run", "Enter");
    await audit.locator("#handover-send:enabled").waitFor();
    const handover = await open(audit, "#handover-send", "Handover");
    await audit.locator('#handover-status[data-tone="ok"]').waitFor();
    for (const page of [audit, handover]) {
      assert.equal(await page.locator("html").getAttribute("lang"), language);
      assert.equal(await page.locator("html").getAttribute("data-theme"), theme);
      assert.equal(await page.evaluate(() => window.opener === null), true);
      assert.deepEqual(Object.fromEntries(new URL(page.url()).searchParams), {lang: language, theme});
      assert.equal(new URL(page.url()).hash, "");
    }
    const packet = await download(handover, "#audit-save");
    const receipt = await download(handover, "#audit-receipt");
    assert.deepEqual(await download(audit, "#handover-receipt"), receipt);
    assert.equal(packet.schema, "edwall.audit.review.v1");
    assert.equal(packet.payload.scope, "Local review test");
    assert.deepEqual(packet.payload.rows.map(row => row.id), ["001", "002"]);
    assert.equal(packet.sha256, sha256(JSON.stringify(packet.payload)));
    assert.equal(receipt.sha256, packet.sha256);
    assert.equal(receipt.count, 2);
    assert.equal(receipt.status, "received");
    assert.match(receipt.nonce, /^[a-f0-9]{32}$/);

    const message = "Check row 002 / Проверьте строку 002";
    await handover.locator("#audit-rows").getByRole("button", {name: "002", exact: true}).press("Enter");
    await handover.fill("#audit-comment", message);
    await handover.press("#audit-comment-send", "Enter");
    await audit.locator("#handover-comment").filter({hasText: message}).waitFor();
    assert.equal(await audit.innerText("#handover-comment-id"), "002");
    assert.equal(await audit.innerText("#handover-comment"), message);
    assert.equal(await hub.innerText("#route"), original);
    assert.deepEqual(errors, []);
    console.log(language, theme, width, "2 rows, matching receipt and return comment passed");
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
    args: ["--disable-background-networking", "--disable-component-update", "--disable-sync",
      "--disable-quic", "--host-resolver-rules=MAP * ~NOTFOUND", "--proxy-server=http://127.0.0.1:1"]
  });
  try {
    await verify(browser, root, "en", 1440, "light");
    await verify(browser, root, "ru", 390, "dark");
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
