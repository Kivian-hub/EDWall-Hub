// Run with an isolated Edge profile, a built Hub directory, and an empty output directory.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const {chromium} = require(process.env.EDWALL_PLAYWRIGHT_CORE);
const build = path.resolve(process.argv[2]);
const out = path.resolve(process.argv[3]);
fs.mkdirSync(out);
const entry = (filename, lang) => pathToFileURL(path.join(build, filename)).href + "?lang=" + lang;
const project = JSON.parse(fs.readFileSync(path.join(__dirname, "../fixtures/hub-project.json")));
const original = project.routes[0];
const words = {
  en: ["Awaiting receipt", "Previous receipt", "No receipt", "Applied", "Rejected by recipient",
       "Awaiting a receipt from Audit for issued revision STD-05. Approval is separate."],
  ru: ["Ожидается квитанция", "Предыдущая квитанция", "Нет квитанции", "Применено", "Отклонено получателем",
       "Ждём квитанцию от Audit по выпущенной редакции STD-05. Согласование проходит отдельно."]
};

async function run() {
  const browser = await chromium.launch({channel:"msedge", headless:true, args:[
    "--disable-background-networking", "--disable-component-update", "--disable-sync",
    "--proxy-server=http://127.0.0.1:1", "--host-resolver-rules=MAP * ~NOTFOUND"
  ]});
  const errors = [];
  try {
    for (const lang of ["en","ru"]) {
      const [pending,previous,missing,applied,rejected,explanation] = words[lang];
      const context = await browser.newContext({serviceWorkers:"block", acceptDownloads:true, viewport:{width:390,height:860}});
      context.on("page", page => {
        page.on("pageerror", e => errors.push(e.message));
        page.on("console", msg => { if (["error","warning"].includes(msg.type())) console.log(msg.type(),msg.text()); });
      });
      await context.route("**/*", r => {
        if (/^(file:|blob:|data:)/.test(r.request().url())) return r.continue();
        errors.push(r.request().url());
        return r.abort();
      });
      const page = await context.newPage();
      page.setDefaultTimeout(6000);
      const folder = path.join(out, lang);
      fs.mkdirSync(folder);
      const details = page.locator("#route .details").first();
      async function capture(name) {
        const text = await details.innerText();
        fs.writeFileSync(path.join(folder,name+".txt"),await page.locator("body").innerText());
        await details.screenshot({path:path.join(folder,name+".png")});
        assert.equal(await details.evaluate(el=>el.scrollWidth<=el.clientWidth),true);
        assert.doesNotMatch(text,/Awaiting confirmation|Ожидается подтверждение|undefined|null/);
        return text;
      }
      async function download(tab,button,name,expected) {
        const [file] = await Promise.all([tab.waitForEvent("download",{timeout:6000}),button.press("Enter")]);
        assert.equal(file.suggestedFilename(),expected);
        const dest=path.join(folder,name+"-"+expected);
        await file.saveAs(dest);
        console.log(lang,name,expected);
        return dest;
      }
      async function summary(name) {
        const file=await download(page,page.locator("#route > .route-actions > button").first(),name,"EDWall-route-summary.json");
        const data=JSON.parse(fs.readFileSync(file));
        assert.equal(data.schema,"edwall.hub.route-summary.demo/1");
        return data.route;
      }
      for (const outcome of ["applied","rejected"]) {
        await page.goto(entry("EDWall.html",lang));
        const before=await capture("pending");
        assert.ok(before.includes(pending) && before.includes(explanation), before);
        assert.ok(before.includes(previous) && before.includes("STD-04"));
        assert.ok((await page.innerText("#passport")).includes(pending));
        assert.ok((await page.innerText("#diagram")).includes(pending));
        assert.ok((await page.locator("#attention option").first().textContent()).includes(pending));
        await page.locator("#show-register").press("Enter");
        assert.ok((await page.innerText("#register")).includes(pending));
        if (outcome==="applied") {
          const viewport=page.viewportSize();
          await page.setViewportSize({width:794,height:1123});
          await page.emulateMedia({media:"print"});
          const layout=await page.locator("#exchange").evaluate(node=>{
            const [tablePanel,detailPanel]=Array.from(node.children,n=>n.getBoundingClientRect());
            const table=node.querySelector("#register table").getBoundingClientRect();
            return {tablePanel,detailPanel,table,width:node.clientWidth};
          });
          fs.writeFileSync(path.join(folder,"print.json"),JSON.stringify(layout,null,2));
          assert.ok(layout.tablePanel.bottom<=layout.detailPanel.top,"Route details follow the register on paper");
          assert.equal(layout.tablePanel.width,layout.width);
          assert.equal(layout.detailPanel.width,layout.width);
          assert.ok(layout.table.right<=layout.tablePanel.right && layout.table.left>=layout.tablePanel.left);
          await page.pdf({format:"A4",path:path.join(folder,"Route.pdf"),printBackground:true});
          await page.emulateMedia({media:"screen"});
          await page.setViewportSize(viewport);
        }
        assert.deepEqual(await summary(outcome+"-before"),original);
        await page.locator("#route .exchange-controls button").first().press("Enter");
        const recipients=page.locator("dialog[open] .recipient");
        const label=await recipients.first().innerText();
        fs.writeFileSync(path.join(folder,"recipients.txt"),await page.locator("dialog[open]").innerText());
        assert.equal(label,lang==="ru"?"Audit · Опубликованные требования · STD-05":"Audit · Published requirements · STD-05");
        const packet=await download(page,page.locator("dialog[open] .primary"),outcome,"EDWall-demo-package.json");
        assert.equal(JSON.parse(fs.readFileSync(packet)).branches[0].route,original.id);
        const waiting=await capture(outcome+"-waiting");
        assert.ok(waiting.includes(explanation) && waiting.includes(previous));
        const receiver=await context.newPage();
        await receiver.goto(entry("Audit.html",lang));
        await receiver.locator("#file-exchange input").setInputFiles(packet);
        const receipt=await download(receiver,receiver.locator("#file-exchange .route-actions > div button").nth(outcome==="applied"?0:1),outcome,"EDWall-demo-receipt.json");
        await receiver.close();
        await page.locator("#route .exchange-controls input").setInputFiles(receipt);
        const finalLabel=outcome==="applied"?applied:rejected;
        await details.getByText(finalLabel,{exact:true}).first().waitFor();
        const after=await capture(outcome);
        assert.ok(!after.includes(pending) && !after.includes(explanation) && !after.includes(previous),after);
        const row=await summary(outcome);
        assert.equal(row.state,outcome);
        assert.equal(row.applied,outcome==="applied"?"STD-05":"STD-04");
        assert.equal(row.operation,original.operation);
        assert.equal(row.issued,original.issued);
        assert.equal(outcome==="applied"?row.receipt.revision:row.lastReceipt.issued,"STD-05");
      }
      await page.locator("#show-diagram").press("Enter");
      await page.locator("#diagram [data-operation]").nth(1).press("Enter");
      await page.locator("#route .exchange-controls button").first().press("Enter");
      const recipients=page.locator("dialog[open] .recipient");
      const labels=await recipients.allInnerTexts();
      fs.writeFileSync(path.join(folder,"recipients-both.txt"),await page.locator("dialog[open]").innerText());
      assert.deepEqual(labels,lang==="ru"
        ? ["3D · Проверенные данные · VAL-08","Handover · Согласованные данные · VAL-08"]
        : ["3D · Checked data · VAL-08","Handover · Agreed data · VAL-08"]);
      await recipients.nth(1).locator("input").check();
      await page.locator("dialog[open]").screenshot({path:path.join(folder,"recipients-both.png")});
      const both=await download(page,page.locator("dialog[open] .primary"),"both","EDWall-demo-package.json");
      const branches=JSON.parse(fs.readFileSync(both)).branches;
      assert.deepEqual(branches.map(b=>[b.receiver,b.route,b.operation]),
        project.routes.slice(1).map(r=>[r.to,r.id,r.operation]));
      for (const [i,b] of branches.entries()) {
        await page.locator("#diagram [data-operation]").nth(i+1).press("Enter");
        const view=await capture("pending-"+b.receiver);
        assert.ok(view.includes(explanation.replace("Audit",b.receiver).replace("STD-05","VAL-08")));
        assert.ok(view.includes(missing) && !view.includes(previous));
      }
      const first=structuredClone(project);
      first.project.id="First transfer";
      Object.assign(first.routes[0],{issued:"001-$&",to:"3D",applied:null,receipt:null});
      await page.locator("#project-file").setInputFiles({name:"Project.json",mimeType:"application/json",buffer:Buffer.from(JSON.stringify(first))});
      await page.locator('#preview button[value="apply"]').press("Enter");
      const fresh=await capture("first");
      assert.ok(fresh.includes(explanation.replace("Audit","3D").replace("STD-05",()=>"001-$&")),fresh);
      assert.ok(fresh.includes(missing) && !fresh.includes(previous));
      assert.deepEqual(await summary("first"),first.routes[0]);
      await context.close();
    }
  } finally { await browser.close(); }
  assert.deepEqual(errors,[]);
  console.log("Both languages verified for a first transfer, a previous receipt, application and rejection.");
}
run().catch(error => {console.error(error);process.exitCode=1;});
