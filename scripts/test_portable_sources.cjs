// Offline transport tests. Real Hub code, synthetic Handover and Standard peers.
// Run against the full application suite separately to qualify real source data.
const assert = require("node:assert/strict");
const {createHash} = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const {chromium} = require(process.env.EDWALL_PLAYWRIGHT_CORE);
const base = path.resolve(process.argv[2]);
const digest = buffer => createHash("sha256").update(buffer).digest("hex");
const standard = {revision:"Rev 02", publicationSha256:"cd".repeat(32),
  stageId:"stage",classId:"class",propertyId:"property",requirementId:"internal-identity"};
const anchors = ["East","West","West"].map((site,i)=>({
  project:"Demo plant",site,tag:"M-102",instance:"Unit-0"+i,document:"Motors.csv",cell:"C"+(i+2),
  revision:"Rev 07",position:"Drive 4",source:"bf".repeat(32), standard:i===0?null:standard
}));
const tags = ["row-A","row-B","row-C"], packet = "ab".repeat(32);
const body = {schema:"edwall.handover.catalog.v2",scope:"Power",asOf:"2026-12-27T13:30:00Z",tags,sha256:packet,anchors};
const nonce = "23".repeat(16);
const page = fs.readFileSync(path.resolve(__dirname,"../portable/EDWall.html"),"utf8");
const entry = "Apps/Standard/Test.html";
const peer = '<!doctype html><title>Fixture</title><script>' +
  "const channel=new MessageChannel();window.channel=channel.port1;window.log=[];window.channel.onmessage=e=>window.log.push(e.data);" +
  "window.opener?.postMessage({nonce:location.hash.split('=')[1],type:'edwall.source.ready.v1',receiver:'Standard'},'*',[channel.port2]);" +
  "</script>";
const app = {entry,version:"1.0",bytes:Buffer.byteLength(peer),sha256:digest(peer),preferences:true};
const profile = {applications:{Standard:app},server:null,modules:[]};
const html = page.replace(/(<script type="application\/json" id="profile">).*?(<\/script>)/,"$1"+JSON.stringify(profile)+"$2");

async function send({body,nonce,lang,ui,theme,hash}) {
  const bytes = new TextEncoder().encode(JSON.stringify(body)).buffer;
  const {port1,port2} = new MessageChannel();
  window.link = port1;
  window.requests = [];
  window.cancelled = [];
  window.allowed = true;
  port1.onmessage = event => {
    window.requests.push(event.data);
    event.ports[0].onmessage = e => {
      if (e.data?.cancel===true) window.cancelled.push(event.data.position);
    };
    if (window.allowed==="pending") return;
    event.ports[0].postMessage(window.allowed === true ? {selected:true} : {selected:false,reason:window.allowed});
  };
  addEventListener("message",e=>{
    if (e.data?.nonce === nonce && e.data.receiver==="Hub") {
      e.ports[0].postMessage({type:"edwall.portable.send.v1",nonce,sender:"Handover",receiver:"Hub",
        sha256:hash,bytes,standard:null,count:body.tags.length},[bytes,port2]);
    }
  },{once:true});
  window.open("EDWall.html?lang="+lang+"&ui="+ui+"&theme="+theme+"#edwall-handover="+nonce,"_blank");
}

async function exercise(browser,lang,ui,theme) {
  const dir = path.join(base,[lang,ui,theme].join("-"));
  fs.mkdirSync(path.join(dir,"Apps","Standard"),{recursive:true});
  fs.writeFileSync(path.join(dir,"EDWall.html"),html);
  fs.writeFileSync(path.join(dir,entry),peer);
  fs.writeFileSync(path.join(dir,"Sender.html"),"<!doctype html><title>Sender</title>");
  const ctx = await browser.newContext({offline:true,serviceWorkers:"block",viewport:{width:lang==="ru"?800:1440,height:900}});
  const errors = [], requests = [];
  ctx.on("request",request=>{
    const url=request.url();
    requests.push(url);
    if (!url.startsWith("file:") && !/^edge:\/\/(downloads-hub|resources|fileicon)\//.test(url)) errors.push(url);
  });
  ctx.on("weberror",e=>errors.push(String(e.error())));
  ctx.setDefaultTimeout(9000);
  const sender = await ctx.newPage();
  const hash = digest(JSON.stringify(body));
  const capture = async (p,name) => {
    fs.writeFileSync(path.join(dir,name+".txt"),await p.locator("body").innerText());
    await p.screenshot({path:path.join(dir,name+".png"),fullPage:true});
  };
  const expected = {schema:"edwall.source.v1",module:"Standard",packet,position:3,tag:tags[2],anchor:anchors[2]};
  let hub;
  try {
    await sender.goto(pathToFileURL(path.join(dir,"Sender.html")).href);
    const opened = ctx.waitForEvent("page");
    await sender.evaluate(send,{body,nonce,lang,ui,theme,hash});
    hub = await opened;
    await hub.locator('#catalog-receipt[data-state="received"]').waitFor();
    assert.equal(await hub.locator("a[data-application],#workflow-start").count(),0);
    await hub.fill("#query","M-102");
    assert.equal(await hub.innerText("#count"),"3 / 3");
    await hub.fill("#query","Unit-02");
    const row = hub.locator('#results [data-position="3"]');
    await row.locator("summary").press("Enter");
    assert.equal(await hub.innerText("#count"),"1 / 3");
    const card = await row.innerText();
    for (const key of ["M-102","Demo plant","West","Drive 4","Unit-02","Motors.csv","Rev 07","Rev 02","C4"]) assert(card.includes(key),key);
    assert(!card.includes("internal-identity"));
    const openStandard = row.locator("[data-locate=Standard]");
    await openStandard.click();
    await hub.locator("[data-back-source]").waitFor();
    await hub.setInputFiles("#apps-files",path.join(dir,"Apps"));
    await hub.waitForFunction(()=>document.getElementById("apps-status").textContent.endsWith("1 / 1"));
    await hub.locator("[data-back-source]").click();
    assert(await openStandard.evaluate(el=>document.activeElement===el));
    assert.equal(await hub.locator("a[data-application][href]").count(),0);
    fs.mkdirSync(path.join(dir,"Other"));
    fs.writeFileSync(path.join(dir,"Other","marker.txt"),"Fixture");
    await hub.bringToFront();
    const chooser = hub.waitForEvent("filechooser");
    await hub.locator("#choose-apps").press("Enter");
    await (await chooser).setFiles(path.join(dir,"Other"));
    await hub.locator("#apps-status").filter({hasText:lang==="ru"?"прежний выбор":"previous folder"}).waitFor();
    assert.equal(await hub.locator("#modules [data-application=Standard]").count(),1);
    await hub.setInputFiles("#apps-files",path.join(dir,"Apps"));
    await hub.waitForFunction(()=>document.getElementById("apps-status").textContent.endsWith("1 / 1"));
    await capture(hub,"record");
    const audit = row.locator("[data-locate=Audit]");
    await audit.click();
    const auditNote = row.locator(".editor-link [role=status]").first();
    await auditNote.filter({hasText:lang==="ru"?"Источник выбран":"Source selected"}).waitFor();
    assert.deepEqual(await sender.evaluate(()=>window.requests.at(-1)),
      {type:"edwall.handover.source.v1",catalog:hash,tag:tags[2],position:3,module:"Audit"});
    const back = {type:"edwall.handover.back.v1",catalog:hash,tag:tags[2],position:3};
    const previewFile=async(page=hub)=>{
      await page.bringToFront();
      await page.fill("#query","Motors.csv");
      await page.setInputFiles("#project-file",path.resolve(__dirname,"../fixtures/hub-project.json"));
      await page.locator("#preview[open]").waitFor();
    };
    const returnBehindPreview=async(editorPage,mode)=>{
      await previewFile();
      if (editorPage) await editorPage.evaluate(()=>window.channel.postMessage({back:true}));
      else await sender.evaluate(data=>window.link.postMessage(data),back);
      await hub.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve()))));
      assert.equal(await hub.inputValue("#query"),"Motors.csv");
      assert(await hub.evaluate(()=>document.activeElement.closest("#preview")!==null));
      if (mode==="escape") await hub.keyboard.press("Escape");
      else await hub.locator('#preview [value="'+mode+'"]').click();
    };
    await returnBehindPreview(null,"cancel");
    assert.equal(await hub.evaluate(()=>document.activeElement.dataset.locate),"Audit");
    assert.equal(await hub.inputValue("#query"),"Unit-02");
    assert(await row.locator(".index-source").evaluate(el=>el.open));
    await returnBehindPreview(null,"cancel");
    assert.equal(await hub.inputValue("#query"),"Motors.csv");
    assert.equal(await hub.evaluate(()=>document.activeElement.id),"open-file");
    await hub.fill("#query","Unit-02");
    await row.locator("summary").press("Enter");
    await audit.click();
    await auditNote.filter({hasText:lang==="ru"?"Источник выбран":"Source selected"}).waitFor();
    await hub.fill("#query","Motors.csv");
    await sender.evaluate(data=>window.link.postMessage(data),back);
    await hub.waitForFunction(()=>document.activeElement.dataset.locate==="Audit");
    assert.equal(await hub.inputValue("#query"),"Unit-02");
    await row.locator("[data-locate=Handover]").click();
    await row.locator(".row-link [role=status]").filter({hasText:lang==="ru"?"Строка выбрана":"Row selected"}).waitFor();
    await returnBehindPreview(null,"escape");
    assert.equal(await hub.evaluate(()=>document.activeElement.dataset.locate),"Handover");
    assert.equal(await hub.inputValue("#query"),"Unit-02");
    for (const mode of ["pending",true]) {
      await sender.evaluate(mode=>window.allowed=mode,mode);
      await audit.click();
      if (mode===true) await row.locator(".editor-link [role=status]").first()
        .filter({hasText:lang==="ru"?"Источник выбран":"Source selected"}).waitFor();
      await hub.selectOption("#projects","0");
      await sender.waitForFunction(n=>window.cancelled.length===n,mode===true?2:1);
      assert.equal(await hub.locator("#results [data-locate]").count(),0);
      await hub.selectOption("#projects","1");
      await row.locator("summary").press("Enter");
    }
    await hub.fill("#query","Unit-02");
    await row.locator("summary").press("Enter");
    const pagePromise = ctx.waitForEvent("page");
    await openStandard.press("Enter");
    const editor = await pagePromise;
    await editor.waitForURL(url=>url.pathname.endsWith("Test.html"));
    await editor.waitForFunction(()=>window.log.length===1);
    assert.deepEqual(await editor.evaluate(()=>window.log[0]),expected);
    await editor.evaluate(()=>window.channel.postMessage({selected:true}));
    await row.locator(".editor-link [role=status]").last().filter({hasText:lang==="ru"?"Источник выбран":"Source selected"}).waitFor();
    await returnBehindPreview(editor,"escape");
    assert.equal(await hub.evaluate(()=>document.activeElement.dataset.locate),"Standard");
    assert.equal(await hub.inputValue("#query"),"Unit-02");
    assert(!JSON.stringify(await hub.evaluate(()=>[history.state,location.href])).includes("Unit-02"));
    for (const module of ["Standard","Audit"]) {
      const saving = hub.waitForEvent("download");
      await row.locator("[data-reference="+module+"]").press("Enter");
      const file = path.join(dir,module+".json");
      await (await saving).saveAs(file);
      assert.deepEqual(JSON.parse(fs.readFileSync(file,"utf8")),{...expected,module});
    }
    for (const width of [683,800,1024,1440]) {
      await hub.setViewportSize({width,height:900});
      assert(await hub.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),"overflow "+width);
    }
    for (const reason of ["revision","document","project","missing","unavailable"]) {
      await sender.evaluate(reason=>window.allowed=reason,reason);
      const old = await auditNote.innerText();
      await audit.press("Enter");
      await hub.waitForFunction(old=>document.querySelector(".editor-link [role=status]").innerText!==old,old);
      assert((await auditNote.innerText()).trim());
      await capture(hub,reason);
    }
    await sender.evaluate(()=>window.allowed=true);
    await audit.click();
    await auditNote.filter({hasText:lang==="ru"?"Источник выбран":"Source selected"}).waitFor();
    await returnBehindPreview(null,"apply");
    assert.equal(await hub.locator("#results [data-locate]").count(),0);
    await hub.selectOption("#projects","1");
    assert.equal(await hub.inputValue("#query"),"Motors.csv");
    await hub.fill("#query","Unit-02");
    await row.locator("summary").press("Enter");
    const secondPromise = ctx.waitForEvent("page");
    await openStandard.click();
    const second = await secondPromise;
    await second.waitForURL(url=>url.pathname.endsWith("Test.html"));
    await second.waitForFunction(()=>window.log.length===1);
    await previewFile();
    await sender.evaluate(catalog=>window.link.postMessage({type:"edwall.handover.revoke.v1",catalog,reason:"denied"}),hash);
    await hub.locator("#recovery-error").filter({hasText:lang==="ru"?"отозван":"withdrawn"}).waitFor();
    await second.waitForFunction(()=>window.log[1]?.revoked===true);
    assert.equal(await hub.locator("#projects option").count(),0);
    assert.equal(await hub.locator("#workspace").isVisible(),false);
    assert.equal(await hub.locator("#results").textContent(),"");
    assert(!await hub.locator("#preview").isVisible());
    assert.equal(await hub.inputValue("#query"),"");
    assert.equal(await hub.locator("#catalog-source-id").textContent(),"");
    assert(!/Unit-02|Motors\.csv/.test(await hub.locator("body").textContent()));
    await capture(hub,"revoked");
    await hub.locator("#recover-demo").press("Enter");
    await hub.locator("#workspace").waitFor();
    // Check the selected file again at the moment of launch after replacement.
    fs.writeFileSync(path.join(dir,entry),peer.replace("Fixture","Changed"));
    await hub.locator("#modules [data-application=Standard]").press("Enter");
    await hub.waitForFunction(()=>document.getElementById("apps-status").textContent.endsWith("0 / 1"));
    assert.equal(await hub.locator("a[data-application]").count(),0);
    // The real picker cannot be automated headlessly. Simulate its read-only
    // directory handle and verify that each launch resolves a fresh file.
    await hub.evaluate(text=>{
      window.fixtureFile = text;
      window.reads = 0;
      window.showDirectoryPicker = async options => {
        if (options.mode!=="read") throw Error("Unexpected access");
        return {name:"Apps",async getDirectoryHandle(directory) {
          if (directory!=="Standard") throw Error("Unexpected folder");
          return {async getFileHandle(name){
            if (name!=="Test.html") throw Error("Unexpected file");
            return {async getFile(){
              window.reads++;
              if (!window.fixtureFile) throw new DOMException("File missing","NotFoundError");
              return new File([window.fixtureFile],name);
            }};
          }};
        }};
      };
    },peer);
    await hub.locator("#watch-apps").press("Enter");
    await hub.waitForFunction(()=>document.getElementById("apps-status").textContent.endsWith("1 / 1"));
    const launch = hub.locator("#modules [data-application=Standard]");
    await hub.evaluate(()=>window.fixtureFile=window.fixtureFile.replace("Fixture","Changed"));
    await launch.press("Enter");
    await hub.waitForFunction(()=>document.getElementById("apps-status").textContent.endsWith("0 / 1"));
    assert((await hub.innerText("#modules")).includes(lang==="ru"?"Другая сборка":"Different build"));
    assert((await hub.evaluate(()=>window.reads))>=2);
    await hub.evaluate(()=>{window.fixtureFile="";window.dispatchEvent(new Event("focus"))});
    await hub.locator("#modules").filter({hasText:lang==="ru"?"Файл отсутствует":"File missing"}).waitFor();
    await hub.evaluate(text=>{window.fixtureFile=text;window.dispatchEvent(new Event("focus"))},peer);
    await launch.waitFor();
    assert.equal(await launch.count(),1);
    await capture(hub,"restored");
    const again = ctx.waitForEvent("page");
    await sender.evaluate(send,{body,nonce,lang,ui,theme,hash});
    const copy = await again;
    await copy.locator('#catalog-receipt[data-state="received"]').waitFor();
    await copy.fill("#query","Unit-02");
    await copy.locator("#results summary").press("Enter");
    await copy.locator("[data-locate=Audit]").click();
    await copy.locator(".editor-link [role=status]").first()
      .filter({hasText:lang==="ru"?"Источник выбран":"Source selected"}).waitFor();
    await previewFile(copy);
    await sender.evaluate(data=>window.link.postMessage(data),back);
    await copy.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve()))));
    await sender.close();
    await copy.locator("#recovery-error").filter({hasText:lang==="ru"?"Связь с реестром":"no longer connected"}).waitFor();
    assert.equal(await copy.locator("#results").textContent(),"");
    assert.equal(await copy.locator("#workspace").isVisible(),false);
    assert(!await copy.locator("#preview").isVisible());
    assert.equal(await copy.inputValue("#query"),"");
    assert.equal(await copy.locator("[data-reference]").count(),0);
    assert(!/Unit-02|Motors\.csv/.test(await copy.locator("body").textContent()));
    assert.deepEqual(errors,[]);
    console.log(lang,ui,theme,"exact row, deferred return from Audit/Handover/Standard, project switch, files, errors, revocation and replaced file passed");
  } catch(error) {
    if (hub) await capture(hub,"failure");
    console.error(errors);
    throw error;
  } finally {
    await ctx.close();
    fs.writeFileSync(path.join(dir,"requests.json"),JSON.stringify(requests,null,2));
  }
}
(async()=>{
  const browser=await chromium.launch({channel:"msedge",headless:true,args:["--disable-background-networking","--host-resolver-rules=MAP * ~NOTFOUND"]});
  try {
    for(const lang of ["en","ru"]) for(const ui of ["atlas","eims"]) for (const theme of ["light","dark"]) {
      await exercise(browser,lang,ui,theme);
    }
  } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
