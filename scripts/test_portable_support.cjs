// Run against the extracted Suite entry or the standalone page, never a server.
const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");
const {pathToFileURL} = require("node:url");
const {chromium} = require(process.env.EDWALL_PLAYWRIGHT_CORE);
const input = path.resolve(process.argv[2]);
const output = path.resolve(process.argv[3]);
const privateText = "Personal-Only C:/Private/Personal.doc person@example.invalid";
const errors = [], checks = [];

async function verify(browser, ui, theme, width) {
  const context = await browser.newContext({offline:true,serviceWorkers:"block",viewport:{width,height:900}});
  context.setDefaultTimeout(8000);
  context.on("request", req => { if (/^https?:/.test(req.url())) errors.push(req.url()); });
  context.on("weberror", e => errors.push(e.error().message));
  const page = await context.newPage();
  const downloads = [];
  page.on("download", d => downloads.push(d.suggestedFilename()));
  try {
    await page.goto(pathToFileURL(input).href + "?ui=" + ui + "&theme=" + theme);
    const project = JSON.parse(await page.locator("#fixture").textContent());
    const send = data => page.locator("#project-file").setInputFiles({
      name:"Private.json",mimeType:"application/json",buffer:Buffer.from(JSON.stringify(data))
    });
    const existing = await page.locator("#context").innerText();
    const ids = new Set();
    for (const [key, content] of [
      ["invalid", {file:privateText}],
      ["tooLarge", {routes:Array(1001).fill(privateText)}],
      ["conflict", {...project, project:{...project.project,name:{en:privateText,ru:privateText}}}]
    ]) {
      await send(content);
      await page.locator("#notice[data-key=" + key + "]").waitFor();
      let reference;
      for (const lang of ["en","ru"]) {
        const label = [ui,theme,width,key,lang].join("-");
        await page.locator("#language").selectOption(lang);
        const open = page.locator("#file-support");
        const before = downloads.length;
        await open.press("Enter");
        const preview = page.locator("#file-note pre");
        const note = await preview.textContent();
        assert.equal(note.split("\n").length,5);
        assert(note.includes(lang === "ru" ? "Номер обращения" : "Reference"));
        assert(note.endsWith(await page.locator("#notice").innerText()));
        assert(!/Private|Personal|example\.invalid|\.json\b|C:|\bundefined\b|tooLarge|\bconflict\b|\binvalid\b|EPC-042|[a-f0-9]{40}/i.test(note));
        const id = note.match(/\b\d{16}\b/)[0];
        if (reference) assert.equal(id,reference);
        reference = id;
        const modal = page.locator("#file-note");
        assert(await modal.evaluate(el => el.scrollWidth<=el.clientWidth+1));
        await page.screenshot({path:path.join(output,label+".png")});
        await page.keyboard.press("Escape");
        await modal.waitFor({state:"detached"});
        assert.equal(downloads.length,before);
        assert(await open.evaluate(el => el === document.activeElement));
        await open.press("Enter");
        const save = modal.locator(".primary");
        await save.scrollIntoViewIfNeeded();
        assert(await save.evaluate(el => {
          const box=el.getBoundingClientRect();
          return box.width>=44 && box.height>=44 && el.contains(document.elementFromPoint(box.x+box.width/2,box.y+box.height/2));
        }));
        const [file] = await Promise.all([page.waitForEvent("download"),save.press("Enter")]);
        assert.equal(file.suggestedFilename(),"EDWall-Hub-"+id+".txt");
        const target = path.join(output,label+".txt");
        await file.saveAs(target);
        assert.equal(fs.readFileSync(target,"utf8"),note);
        assert.equal(downloads.length,before+1);
        assert.equal(await page.locator("#context").innerText(),existing);
        checks.push(label);
      }
      ids.add(reference);
    }
    assert.equal(ids.size,3);
    await send(project);
    await page.locator("#preview").waitFor();
    await page.keyboard.press("Escape");
    assert.equal(await page.locator("#file-support").count(),0);
    assert.equal(await page.locator("#file-note").count(),0);
    await page.reload();
    assert.equal(await page.locator("#file-support").count(),0);
    const html = await page.content();
    assert([...ids].every(id => !html.includes(id)));
  } finally { await context.close(); }
}

(async () => {
  fs.mkdirSync(output);
  const browser = await chromium.launch({channel:"msedge",headless:true,args:["--disable-background-networking"]});
  try {
    for (const [ui,theme,width] of [["studio","dark",683],["studio","light",1440],
                                     ["studio","dark",800],["studio","light",768]]) await verify(browser,ui,theme,width);
    assert.equal(checks.length,24);
    assert.deepEqual(errors,[]);
    console.log(checks.length,"local notes reviewed and saved, no external requests");
  } finally {
    fs.writeFileSync(path.join(output,"result.json"), JSON.stringify({checks,errors},null,2));
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode=1; });
