"use strict";
const {chromium} = require(process.env.EDWALL_PLAYWRIGHT_CORE || "playwright-core");
const assert = require("node:assert/strict");
const {pathToFileURL} = require("node:url");

async function verifyCompatibility(page,ru) {
  const panel = page.locator("#compatibility");
  await panel.locator("summary").click();
  await panel.locator("#export-profile").press("End");
  await panel.locator("#export-profile").press("Enter");
  const text = await panel.innerText();
  assert.doesNotMatch(text,/Contracts|synapse|EW-\d+|undefined|\[object Object\]/i);
  assert(text.includes(ru ? "Версия правил совместимости" : "Compatibility rules"));
  assert(text.includes(ru ? "Прежний профиль экспорта" : "Previous export profile"));
  assert((await panel.getByRole("status").innerText()).includes("Standard 1.1.0"));
  await panel.locator("summary").click();
}

async function check() {
  const browser = await chromium.launch({channel:process.env.EDWALL_BROWSER || "msedge"});
  try {
    const url = pathToFileURL(process.argv[2]).href;
    const context = await browser.newContext({offline:true, viewport:{width:1366,height:768}});
    const errors = [];
    context.on("weberror", e=>errors.push(e.error().message));
    const page = await context.newPage();
    await page.goto(url);
    await page.locator("#language").press("End");
    await page.locator("#language").press("Enter");
    assert.equal(await page.locator("html").getAttribute("lang"),"ru");
    await verifyCompatibility(page,true);
    const next = await context.newPage();
    await next.goto(url);
    assert.equal(await next.locator("html").getAttribute("lang"),"ru");
    await next.goto(url+"?lang=en&ui=studio");
    assert.equal(await next.locator("html").getAttribute("lang"),"en");
    assert.equal(await next.locator("html").getAttribute("data-interface"),"studio");
    await verifyCompatibility(next,false);
    await next.locator("#studio-density").press("End");
    await next.locator("#studio-density").press("Enter");
    await next.reload();
    assert.equal(await next.locator("html").getAttribute("data-density"),"compact");
    const open = next.locator("#attention .studio-queue button").first();
    await open.click({timeout:3000});
    assert.equal(await open.getAttribute("aria-pressed"),"true");
    assert(await next.locator("#route-id:focus").count());
    const launch = next.locator("a[data-demo]").first();
    assert.equal(new URL(await launch.getAttribute("href"),next.url()).searchParams.get("theme"),"auto");
    await next.emulateMedia({colorScheme:"dark"});
    await next.locator("html[data-theme=dark]").waitFor();
    assert.equal(new URL(await launch.getAttribute("href"),next.url()).searchParams.get("theme"),"auto");
    await next.keyboard.press("Control+k");
    assert(await next.locator("#query:focus").count());
    for (const [width,height] of [[1440,900],[1366,768],[1024,768],[800,700]]) {
      await next.setViewportSize({width,height});
      assert(await next.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    }
    assert.deepEqual(errors,[]);
    console.log("Hub Portable · language, deep link, density, keyboard, four desktop sizes OK");
  } finally { await browser.close(); }
}
check().catch(error=>{console.error(error);process.exitCode=1;});
