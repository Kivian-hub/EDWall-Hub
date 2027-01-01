// Run through check_server_workflows.py with an isolated Edge context.
const {chromium}=require(process.env.EDWALL_PLAYWRIGHT_CORE);
const fs=require("node:fs"), path=require("node:path"), assert=require("node:assert/strict");
const [origin,dir,lang]=process.argv.slice(2), ru=lang==="ru", label=(en,r)=>ru?r:en;
assert.match(origin,/^http:\/\/127\.0\.0\.1:\d+$/);
const file=(name)=>path.join(dir,name), save=(name,data)=>fs.writeFileSync(file(name),JSON.stringify(data,null,2));
const {pin,reference}=JSON.parse(fs.readFileSync(file("reference.json")));
const trace=[], events=[], errors=[], keys=[], outside=[];
let page, drop;
const el=selector=>page.locator(selector);
const btn=(parent,en,r)=>parent.getByRole("button",{name:label(en,r),exact:true});
async function press(target,key="Enter") {
  const text=await target.evaluate(e=>[e.tagName,e.id,e.textContent?.slice(0,54)]);
  keys.push({target:text,key});
  await target.press(key);
}
const wait=(api,method="GET")=>page.waitForResponse(r=>new URL(r.url()).pathname==="/api/"+api && r.request().method()===method);
async function row(promise) {
  const response=await promise;
  const info={path:new URL(response.url()).pathname,method:response.request().method(),status:response.status(),
              reference:response.headers()["x-hub-reference"]};
  assert.equal(info.status,200,info.path);
  if(!["/api/login","/api/logout"].includes(info.path)) {
    info.body=await response.json();
    if(info.method==="POST")info.sent=response.request().postDataJSON();
  }
  trace.push(info);
  return info;
}
async function act(target,endpoint,method="GET",key="Enter") {
  const [record]=await Promise.all([row(wait(endpoint,method)),press(target,key)]);
  return record;
}
function check(info,command,checks,details={}) {
  console.log(lang,info.method,info.path,command);
  assert(Object.keys(checks).length>=2);
  for(const [k,[expected,actual]] of Object.entries(checks)) assert.deepEqual(actual,expected,k);
  const name="key-"+events.length+"-"+command+".json";
  const proof=[path.basename(path.dirname(dir)),lang,name].join("/");
  const value={path:info.path,method:info.method,status:info.status,command,role:"coordinator",
     channel:"keyboard",outcome:"effect",checks,proof};
  save(name,{...value,request:info,details,trigger:keys.at(-1)});
  events.push(value);
}
async function capture(name,selector="body") {
  const body=await el(selector).innerText();
  fs.writeFileSync(file(name+".txt"),body);
  await page.screenshot({path:file(name+".png")});
  return body;
}
async function note(language,collect) {
  const dialog=el("#support-history");
  const list=await act(el("#open-support"),"support");
  const input=dialog.locator("input");
  await input.waitFor();
  const entries=list.body.entries, target=entries.find(x=>x.reference===reference);
  if(collect)check(list,"list",{operationCount:[3,entries.filter(x=>x.operation===target.operation).length],reason:["conflict",target.reason]});
  await input.pressSequentially(target.operation);
  const matches=dialog.locator("li button");
  assert.equal(await matches.count(),3);
  if(collect)check(list,"find",{visible:[3,await matches.count()],operation:[true,(await matches.allInnerTexts()).some(t=>t.includes(reference))]},{filter:target.operation,onLoadedRows:true});
  const select=matches.filter({hasText:reference});
  const opened=await act(select,"support");
  const preview=dialog.locator("pre");
  assert((await preview.innerText()).includes(target.operation));
  if(collect) {
    check(opened,"preview",{same:[target,opened.body.entries[0]],reference:[true,(await preview.innerText()).includes(reference)]});
    const back=await act(dialog.locator("#support-content button").first(),"support");
    await input.waitFor();
    check(back,"back",{filter:[target.operation,await input.inputValue()],count:[3,await matches.count()],focus:[true,await select.evaluate(e=>e===document.activeElement)]});
    await act(select,"support");
  }
  const text=await preview.innerText();
  await capture("preview-"+language,"#support-history");
  const [downloaded,result]=await Promise.all([page.waitForEvent("download"),
      act(dialog.locator("#support-content button").last(),"support")]);
  assert.equal(downloaded.suggestedFilename(),"EDWall-Hub-"+reference+".txt");
  const local=file(language+"-"+downloaded.suggestedFilename());
  await downloaded.saveAs(local);
  const actual=fs.readFileSync(local,"utf8");
  assert.equal(actual,text);
  assert(!/Water|Book-|E26|[A-Z]:\\|@|coordinator|error_|sha256/.test(text));
  if(collect)check(result,"save",{reference:[reference,result.body.entries[0].reference],preview:[text,actual]});
  await page.keyboard.press("Escape");
  await dialog.waitFor({state:"hidden"});
}
async function lost(target,api,when) {
  let previous;
  drop={api,when,async capture(route){
    const sent=route.request().postDataJSON();
    const result=await route.fetch({maxRedirects:0});
    previous={path:"/api/"+api,method:"POST",status:result.status(),sent,body:await result.json(),
              reference:result.headers()["x-hub-reference"],discarded:true};
    trace.push(previous);
    await route.abort("failed");
  }};
  await Promise.all([page.waitForEvent("requestfailed",r=>r.url()===origin+"/api/"+api),press(target)]);
  assert.equal(previous.status,200);
  return previous;
}
(async()=>{
  const browser=await chromium.launch({channel:"msedge",headless:true,args:["--disable-background-networking",
    "--no-first-run","--disable-sync","--no-proxy-server","--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"]});
  try{
    const ctx=await browser.newContext({viewport:{width:ru?800:1360,height:880},serviceWorkers:"block"});
    await ctx.route("**/*",route=>{
      const req=route.request();
      if(drop && req.url()===origin+"/api/"+drop.api && req.method()==="POST" &&
          (!drop.when || req.postDataJSON().action===drop.when)) {
        const rule=drop;drop=null;
        return rule.capture(route);
      }
      if(new URL(route.request().url()).origin===origin)return route.continue();
      outside.push(route.request().url());return route.abort();
    });
    page=await ctx.newPage();
    page.setDefaultTimeout(8000);
    page.on("pageerror",error=>errors.push(String(error)));
    await page.goto(origin+"/?lang="+lang+"&ui="+(ru?"eims":"atlas")+"&theme="+(ru?"dark":"light"));
    await el("#user").pressSequentially("coordinator");
    await press(el("#user"),"Tab");
    await page.keyboard.type(process.env.TRAINING_LOGIN);
    const [initial,review,history,login]=await Promise.all([row(wait("transfer")),row(wait("ew02")),row(wait("ew04")),
          act(el("#password"),"login","POST")]);
    const panel=el("#server-panel"), exchange=el("#ct3-exchange"), baseline=el("#baseline-catalog"), navigation=el("#baseline-navigation");
    await el("#ct3-package").waitFor();
    await el(".ew04-transfer").first().waitFor();
    await el("#ew02-route button").first().waitFor();
    const state=await act(btn(panel,"Refresh catalog","Обновить каталог"),"workspace");
    check(login,"sign-in",{user:["coordinator",state.body.user],role:["coordinator",state.body.role],panel:[true,(await panel.innerText()).includes("coordinator")]});
    check(state,"refresh",{modules:[["Standard","Audit"],state.body.modules],revision:[0,state.body.revision]});
    check(review,"list",{rows:[16,await el("#ew02-route button").count()],digest:[true,await el("#ew02-route code").first().evaluate((e,d)=>e.textContent.includes(d),review.body.rows[0].hubReceiptSha256)]});
    check(history,"list",{rows:[history.body.transfers.length,await el(".ew04-transfer").count()],
      route:[true,(await el(".ew04-transfer").first().innerText()).includes(history.body.transfers[0].route)],readOnly:[0,await el(".ew04-transfer button").count()]});
    await note(lang,true);
    await press(el("#language"),ru?"Home":"End");
    await note(ru?"en":"ru",false);
    await press(el("#language"),ru?"End":"Home");
    const verified=await act(el("#ew02-route button").first(),"ew02","POST");
    await el("#ew02-route [role=status]").filter({hasText:label("Receipt verified","Квитанция совпала")}).waitFor();
    check(verified,"verify",{verified:[true,verified.body.verified],row:[review.body.rows[0].rowId,verified.body.rowId],receipt:[review.body.rows[0].hubReceiptSha256,verified.body.receiptSha256]});
    const restored=await act(btn(baseline,"Recover from inventory","Восстановить из описи"),"baselines","POST");
    const detailButton=baseline.locator("button").filter({hasText:" / R1"});
    await detailButton.waitFor();
    check(restored,"recover",{pin:[pin,restored.body.active],generation:[4,restored.body.generation],status:[true,(await baseline.innerText()).includes(label("Catalog recovered","Каталог восстановлен"))]});
    const baselines=await act(btn(baseline,"Refresh baselines","Обновить срезы"),"baselines");
    check(baselines,"refresh",{catalog:[restored.body,baselines.body],active:[pin,baselines.body.active]});
    const detail=await act(detailButton,"baselines");
    await el("#baseline-detail").waitFor();
    check(detail,"detail",{active:[true,detail.body.active],reference:[pin,detail.body.reference],
      displayed:[true,(await el("#baseline-detail").innerText()).includes(pin.manifestSha256)]});
    await press(btn(baseline,"Search in this revision","Искать в этой ревизии"));
    const query=el("#nav-query");
    assert(await query.evaluate(e=>e===document.activeElement));
    await query.pressSequentially("P-101");
    const search=await act(query,"navigation");
    const found=el("#nav-results li");
    await found.waitFor();
    check(search,"open",{slice:[pin,search.body.reference],query:["P-101",await query.inputValue()]},{onLoadedRows:true});
    check(search,"search",{count:[1,await found.count()],record:["pump-01",search.body.results[0].id],
      exact:[true,(await found.innerText()).includes("PUMP-19")]});
    const source=await act(found.locator("button"),"navigation/source");
    await el("#nav-source").waitFor();
    check(source,"source",{value:["14 bar",source.body.source.fields[0].value],revision:["R5",source.body.source.revision],
          rendered:[true,(await el("#nav-source").innerText()).includes("14 bar")]});
    await capture("source","#baseline-navigation");
    const back=await act(btn(navigation,"Back to results","Назад к результатам"),"navigation");
    await found.waitFor();
    check(back,"back",{same:[search.body,back.body],query:["P-101",await query.inputValue()],focus:[true,await query.evaluate(e=>e===document.activeElement)]});
    const workspace=wait("workspace");
    const toggle=await lost(btn(panel,"Show example · 3D","Показать пример · 3D"),"registry");
    const retry=await act(btn(panel,"Retry operation","Повторить операцию"),"registry","POST");
    const after=await row(workspace);
    check(toggle,"toggle",{module:["3D",toggle.body.module],changed:[1,toggle.body.revision],shown:[true,after.body.modules.includes("3D")]});
    check(retry,"retry",{sameOperation:[toggle.sent,retry.sent],sameReceipt:[toggle.body,retry.body],once:[1,after.body.revision]});
    const journal=await act(btn(exchange,"Refresh journal","Обновить журнал"),"transfer");
    check(journal,"refresh",{recipients:[["handover-a","handover-b"],Object.keys(journal.body.recipients)],same:[initial.body,journal.body]});
    const choice=el("#ct3-package"), recipients=exchange.locator("input[type=checkbox]");
    await press(choice,"End");
    check(journal,"revision",{selection:["R2",await choice.inputValue()],label:[true,(await choice.locator("option:checked").innerText()).includes("R2")]},{onLoadedRows:true});
    await press(recipients.last(),"Space");
    check(journal,"recipient",{first:[true,await recipients.first().isChecked()],last:[false,await recipients.last().isChecked()]},{onLoadedRows:true});
    const stage=btn(exchange,"Stage selected","Подготовить для выбранных");
    const staged=await act(stage,"transfer","POST");
    const prepare=btn(exchange,"Preview","Предпросмотр");
    await prepare.waitFor();
    check(staged,"stage",{target:["handover-a",staged.sent.recipientId],revision:["R2",staged.sent.reference.revision],
      state:["staged",staged.body.status]});
    const preview=await act(prepare,"transfer","POST");
    const apply=btn(exchange,"Apply revision","Применить ревизию");
    await apply.waitFor();
    check(preview,"preview",{generation:[0,preview.body.generation],revision:["R2",preview.body.candidate.revision],apply:[true,await apply.isEnabled()]});
    const activation=await lost(apply,"transfer","activate");
    const again=await act(btn(exchange,"Retry unconfirmed requests","Повторить запросы без ответа"),"transfer","POST");
    const refreshed=await act(btn(exchange,"Refresh journal","Обновить журнал"),"transfer");
    const branch=refreshed.body.recipients["handover-a"];
    check(activation,"activate",{generation:[1,activation.body.generation],current:["R2",branch.active.active.revision],receipt:[activation.body,branch.receipts[0]]});
    check(again,"retry",{idempotency:[activation.sent.idempotencyKey,again.sent.idempotencyKey],receipt:[activation.body,again.body],
      once:[1,branch.receipts.length],newRequest:[true,again.sent.requestId!==activation.sent.requestId]});
    await press(choice,"Home");
    await act(stage,"transfer","POST");
    const cancel=await act(btn(exchange,"Cancel transfer","Отменить передачу"),"transfer","POST");
    const updated=await act(btn(exchange,"Refresh journal","Обновить журнал"),"transfer");
    const north=updated.body.recipients["handover-a"];
    check(cancel,"cancel",{state:["cancelled",north.transfers[cancel.sent.transferId]],generation:[1,north.active.generation],active:["R2",north.active.active.revision]});
    await press(btn(exchange,"Hub → Handover A","Hub → Handover A"));
    check(updated,"branch",{name:["Handover A",await el("#ct3-branch-title").innerText()],choices:[2,await el("#ct3-branch-transfer option").count()]},{onLoadedRows:true});
    await press(el("#ct3-branch-transfer"),"End");
    check(updated,"operation",{first:[staged.sent.transferId,await el("#ct3-branch-transfer").inputValue()],
      selected:["applied",north.transfers[await el("#ct3-branch-transfer").inputValue()]]},{onLoadedRows:true});
    const captured=await capture("catalog");
    assert(!/baseline-sample|check\/1|handover-[ab]|EW0[24]|data\/payload|undefined|[a-z]_[a-z]/.test(captured));
    await press(exchange.locator("summary").filter({hasText:label("Package files","Файлы пакета")}));
    assert((await exchange.innerText()).includes("data/payload.json"));
    const logout=await act(btn(panel,"Sign out","Выйти"),"logout","POST");
    await el("#signin").waitFor();
    const rejected=await ctx.request.get(origin+"/api/workspace");
    check(logout,"sign-out",{blocked:[401,rejected.status()],login:[true,await el("#user").isVisible()]});
    const loginAs=async user=>{
      const r=await ctx.request.post(origin+"/api/login",{headers:{Origin:origin},
        data:{user,password:process.env.TRAINING_LOGIN}});
      assert.equal(r.status(),200);
    };
    await loginAs("coordinator");
    await page.goto(origin+"/?lang="+lang);
    await el("#ew02-route button").first().waitFor();
    await el(".ew04-transfer").first().waitFor();
    await detailButton.waitFor();
    await act(detailButton,"baselines");
    await el("#baseline-detail").waitFor();
    const oldLogout=btn(panel,"Sign out","Выйти");
    await oldLogout.focus();
    await loginAs("reader");
    const [stale,actual]=await Promise.all([wait("logout","POST"),row(wait("workspace")),press(oldLogout)]);
    assert.equal(stale.status(),403);
    assert.equal(actual.body.role,"reader");
    await panel.getByText(label(/reader · Reader/,/reader · Читатель/)).waitFor();
    const protectedRows=await el("#ew02-route button,.ew04-transfer,#baseline-detail,#ct3-package").count();
    assert.equal(protectedRows,0);
    const liveAccount=await (await ctx.request.get(origin+"/api/workspace")).json();
    assert.equal(liveAccount.role,"reader");
    save("changed-user.json",{blocked:stale.status(),role:liveAccount.role,protectedRows});
    await capture("changed-user");
    assert.deepEqual(errors,[]);assert.deepEqual(outside,[]);
    save("keyboard.json",events);
  } finally {
    save("trace.json",{trace,keys,errors,outside});
    if(page && !fs.existsSync(file("keyboard.json")))await capture("stop");
    await browser.close();
  }
})().catch(err=>{console.error(err);process.exitCode=1});
