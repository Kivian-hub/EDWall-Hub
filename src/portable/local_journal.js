// File-based handovers do not assert an authenticated server identity.
(() => {
  const $=id=>byId("log-"+id);
  const messages={
    "title":["Project files, tasks and snapshots","Файлы проекта, задания и срезы"],
    "intro":["Register a file and assign its recipient. Share the saved journal and the original file separately. A local receipt records a file check, not the customer’s acceptance or a verified identity.","Зарегистрируйте файл и назначьте получателя. Передайте ему сохранённый журнал и сам файл отдельно. Квитанция фиксирует сверку файла. Личность получателя и приёмка заказчиком требуют отдельного подтверждения."],
    "new":["New project","Новый проект"],"load-label":["Open project journal (JSON)","Открыть журнал проекта (JSON)"],
    "save":["Save project journal","Сохранить журнал проекта"],"project-label":["Project code","Код проекта"],"name-label":["Project name","Название проекта"],
    "revision-label":["Project revision","Редакция проекта"],"start":["Create project","Создать проект"],"package-title":["Register a transfer","Зарегистрировать передачу"],
    "from-label":["From","Отправитель"],"to-label":["To","Получатель"],"version-label":["File revision","Редакция файла"],"file-label":["File up to 128 MiB","Файл до 128 МиБ"],
    "owner-label":["Assigned to","Ответственный"],"note-label":["Task or instruction","Задание или инструкция"],"add":["Add to journal","Внести в журнал"],
    "baseline":["Save snapshot","Зафиксировать срез"],"inbox":["Tasks and receipts","Задания и квитанции"],"filter-label":["File, person or task","Файл, исполнитель или задание"],
    "state-label":["Status","Состояние"],"person-label":["Checked by","Кто проверил"],"reply-label":["Comment or reason for return","Комментарий или причина возврата"],
    "copy-label":["Received file for comparison","Полученный файл для сверки"],"accept":["Verify and record receipt","Сверить и подтвердить получение"],
    "reject":["Return for correction","Вернуть на исправление"],"receipt":["Save receipt","Скачать квитанцию"],"import-label":["Load receipt (JSON)","Загрузить квитанцию (JSON)"],
    "versions":["Project snapshots","Срезы проекта"],"pending":["Awaiting receipt","Ожидается квитанция"],"received":["Receipt recorded","Получение подтверждено"],
    "returned":["Returned for correction","Возвращено на исправление"],"all":["All tasks","Все задания"],"empty":["No matching entries.","Нет подходящих записей."],
    "saved":["The journal includes the register and file references. Keep the original files separately.","В журнал включены реестр и ссылки на файлы. Сохраните оригиналы отдельно."],
    "dirty":["Save the journal before closing this tab.","Перед закрытием вкладки сохраните журнал."],
    "already":["That project revision is already open. Save it before opening the file in a new tab.","Эта редакция проекта уже открыта. Сохраните её и откройте файл в новой вкладке."],
    "choose":["Choose a file up to 128 MiB and fill in the recipient, revision and task. Select different modules.","Выберите файл до 128 МиБ и разные модули. Заполните редакцию, ответственного и задание."],
    "invalid":["Check the project code, revision, file and required fields.","Проверьте код проекта, редакцию, файл и обязательные поля."],
    "duplicateTransfer":["This route already has that file revision. Use a new revision for corrections.","В этом маршруте уже есть такая редакция файла. Для исправлений укажите новую редакцию."],
    "wrongReceipt":["The receipt does not match this file, route or revision.","Квитанция относится к другому файлу, маршруту или редакции."],
    "conflict":["A different response is already recorded. The original remains unchanged.","Уже зарегистрирован другой ответ. Прежняя запись сохранена."],
    "different":["The file size or checksum differs from the original. Receipt was not recorded.","Размер или контрольная сумма отличаются от оригинала. Получение не подтверждено."],
    "nameSnapshot":["Register a file first and choose an unused snapshot name.","Сначала зарегистрируйте файл и укажите новое имя среза."],
    "changed":["The active project or task changed. Repeat the operation.","Проект или задание изменились. Повторите действие."],
    "reason":["Enter the name of the person checking the file and a comment.","Укажите имя проверяющего и комментарий."],
    "noFile":["Select the received file for comparison.","Выберите полученный файл для сравнения."],
    "local":["Local register","Локальный реестр"],"snap-label":["Snapshot name","Имя среза"],"view":["Open","Открыть"],
    "max":["The journal is full. Start a new project revision.","Журнал заполнен. Создайте новую редакцию проекта."],
    "copy":["Export snapshot","Скачать срез"],"projectConflict":["A project with this code and revision is already open.","Проект с таким кодом и редакцией уже открыт."]
  };
  const t=k=>messages[k]?.[language==="ru"?1:0]||k;
  const {check}=LocalRecords, moduleNames=[...moduleIds];
  const choices=["all","pending","received","returned"];
  const histories=new WeakMap();
  let context,selection,version=0;
  const state=()=>histories.get(context);
  const now=()=>new Date().toISOString();
  const input=id=>$(id).value.trim();
  const journalLimit=64*1024*1024;
  const status=(key,error=false)=>{
    if(recovering)byId("recovery-error").textContent=key?t(key):"";
    $("message").textContent=key?t(key):"";
    $("message").setAttribute("role",error?"alert":"status");
  };
  function save(name,payload) {
    const raw=JSON.stringify(payload);
    const blob=new Blob([raw],{type:"application/json"});
    check(blob.size<=journalLimit,"max");
    const a=element("a");a.download=name;a.href=URL.createObjectURL(blob);a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),2000);
  }
  async function read(file,cap=journalLimit) {
    check(file && file.size && file.size<=cap);
    const text=new TextDecoder("utf-8",{fatal:true}).decode(await file.arrayBuffer());
    check(boundedStructure(text));return JSON.parse(text);
  }
  async function checksum(file) {
    const bytes=new Uint8Array(await crypto.subtle.digest("SHA-256",await file.arrayBuffer()));
    return Array.from(bytes,x=>x.toString(16).padStart(2,"0")).join("");
  }
  function clearChoice(){
    selection=null;
    $("choice").hidden=true;
    for(const field of ["person","reply","copy","import"])$(field).value="";
  }
  function select(entry,focus=false){
    if(entry!==selection)clearChoice();
    selection=entry;
    $("choice").hidden=false;
    $("current").textContent=[entry.filename,entry.version,entry.from+" → "+entry.to].join(" · ");
    $("detail").textContent=[entry.note,entry.owner,entry.at,"SHA-256 "+entry.sha256,entry.response?.person,
      entry.response?.reply,entry.response?.at].filter(Boolean).join(" · ");
    for(const id of ["person","reply","copy","reject","accept"])$(id).disabled=!!entry.response;
    $("person").closest(".log-grid").hidden=!!entry.response;
    for (const id of ["reject","accept"]) $(id).hidden=!!entry.response;
    $("receipt").disabled=!entry.response;
    if(focus)$("current").focus();
  }
  function drawEntries(){
    if(!state())return;
    const {book}=state(),needle=input("filter").toLowerCase(),filter=input("state");
    const rows=book.entries.filter(e=>(filter==="all"||filter===(e.response?.status||"pending"))&&
      [e.owner,e.filename,e.from,e.to,e.version,e.response?.person,e.note,e.response?.reply].some(v=>v?.toLowerCase().includes(needle)));
    $("entries").replaceChildren();
    for(const e of rows.reverse()) {
      const row=element("div",undefined,"log-row");
      const label=element("strong",e.filename+" · "+e.version);
      row.append(label,element("span",e.from+" → "+e.to),element("span",e.owner),
        element("span",t(e.response?.status||"pending")),control(t("view"),()=>select(e,true)));
      $("entries").append(row);
    }
    if(!rows.length)$("entries").append(element("p",t("empty"),"small"));
    if(selection&&rows.includes(selection))select(selection);
    else clearChoice();
    $("baseline").disabled=!book.entries.length;
    $("archives").replaceChildren();
    const entries=new Map(book.entries.map(e=>[e.id,e]));
    for(const snap of [...book.baselines].reverse()){
      const group=element("details");
      group.append(element("summary",snap.name+" · "+snap.at+" · "+snap.items.length));
      for(const item of snap.items){
        const e=entries.get(item.id);
        group.append(element("p",[e.filename,item.version,e.from+" → "+e.to,t(item.status),item.sha256].join(" · "),"small"));
      }
      group.append(control(t("copy"),()=>save("Project-snapshot.json",{
        format:"edwall.hub.snapshot.v1",project:book.project,revision:book.revision,name:snap.name,at:snap.at,
        items:snap.items.map(i=>{const {filename,from,to}=entries.get(i.id);return {...i,filename,from,to};})
      })));
      $("archives").append(group);
    }
  }
  function sync(){
    const root=byId("local-journal");
    root.hidden=!!active.packet||recovering;
    if(context!==active){
      context=active;version++;
      if(!state())histories.set(active,{book:LocalRecords.create(active.data),dirty:false});
      clearChoice();
      for(const id of ["file","owner","note","version","snap","filter","project","name","revision"])$(id).value="";
      $("state").value="all";$("create").hidden=true;
    }
    if(root.hidden)return;
    for(const id of Object.keys(messages))if($(id))$(id).textContent=t(id);
    const filter=input("state")||"all";
    $("state").replaceChildren(...choices.map(v=>new Option(t(v),v)));$("state").value=filter;
    status(state().dirty?"dirty":null);
    drawEntries();
  }
  function update(book){
    check(JSON.stringify(book).length<20000000,"max");
    version++;histories.set(context,{book,dirty:true});
    status("dirty");drawEntries();
  }
  function guard(fn){
    return async()=>{
      const token=version,project=context;
      const current=()=>check(token===version&&project===active,"changed");
      try{await fn(current);}
      catch(error){status(Object.hasOwn(messages,error.message)?error.message:"invalid",true);}
    };
  }
  function open(data,book,dirty=false,extras={}) {
    check(validate(data)); LocalRecords.verify(book,data);
    const existing=catalog.find(c=>c.data.project.id===data.project.id&&c.data.project.revision===data.project.revision);
    if(existing&&!dirty&&existing===active&&!state().dirty&&JSON.stringify(data)===JSON.stringify(existing.data)){
      delete existing.documentLinks;
      delete existing.pdfReport;
      Object.assign(existing,extras);documentDesk.reset();
      histories.set(existing,{book,dirty:false});version++;clearChoice();recovering=false;render();return;
    }
    check(!existing,dirty?"projectConflict":"already");
    const next={data,...extras,filename:"Project-journal.json",query:"",operation:data.routes[0]?.operation};
    histories.set(next,{book,dirty});
    catalog.push(next);active=next;recovering=false;render();
  }
  for(const id of ["from","to"])$(id).replaceChildren(...moduleNames.map(x=>new Option(x,x)));
  $("from").value="Standard";$("to").value="Audit";
  $("new").onclick=()=>{$("create").hidden=!$("create").hidden;if(!$("create").hidden)$("project").focus();};
  $("start").onclick=guard(()=>{
    const name=input("name");
    const data={schema:fixture.schema,modules:fixture.modules,records:[],routes:[],
      project:{id:input("project"),revision:input("revision"),site:name,timezone:"UTC",name:{en:name,ru:name},
        scope:{en:messages.local[0],ru:messages.local[1]}}};
    open(data,LocalRecords.create(data),true);
  });
  $("add").onclick=guard(async current=>{
    const file=$("file").files[0],owner=input("owner"),note=input("note"),rev=input("version");
    const from=input("from"),to=input("to");
    check(file&&file.size>0&&file.size<=128*1024*1024&&owner&&note&&rev&&from!==to,"choose");
    const sha256=await checksum(file);current();
    await documentDesk.scanFile(file,rev);current();
    check(file===$("file").files[0],"changed");
    const id=Array.from(crypto.getRandomValues(new Uint8Array(16)),x=>x.toString(16).padStart(2,"0")).join("");
    const e={id,from,to,version:rev,owner,note,filename:file.name,size:file.size,at:now(),sha256,response:null};
    $("state").value="all";$("filter").value="";
    update(LocalRecords.add(state().book,active.data,e));select(e);
    $("file").value=$("version").value=$("note").value="";
  });
  function respond(action){
    return guard(async current=>{
      const entry=selection,book=state().book;
      check(entry&&!entry.response,"conflict");
      const person=input("person"),reply=input("reply");
      check(person&&reply,"reason");
      if(action==="received"){
        const file=$("copy").files[0];check(file,"noFile");
        check(file.size===entry.size&&await checksum(file)===entry.sha256,"different");
        check(file===$("copy").files[0],"changed");
      }
      current();check(selection===entry,"changed");
      const response={format:"edwall.hub.receipt.v1",project:book.project,revision:book.revision,operation:entry.id,
        from:entry.from,to:entry.to,version:entry.version,sha256:entry.sha256,status:action,person,reply,at:now()};
      apply(entry,response);
    });
  }
  function apply(entry,response){
    const next=LocalRecords.respond(state().book,active.data,entry,response);
    $("state").value="all";update(next);select(next.entries.find(e=>e.id===entry.id));
  }
  $("accept").onclick=respond("received");$("reject").onclick=respond("returned");
  $("receipt").onclick=guard(()=>{check(selection?.response);save("Transfer-receipt.json",selection.response);});
  $("import").onchange=guard(async current=>{
    const entry=selection,file=$("import").files[0];$("import").value="";
    const data=await read(file,65536);current();check(entry&&entry===selection,"changed");apply(entry,data);
  });
  $("baseline").onclick=guard(()=>{update(LocalRecords.snapshot(state().book,active.data,input("snap"),now()));$("snap").value="";});
  window.addEventListener("hub-document-change",()=>{
    if(context===active && !active.provenance && active!==catalog[0]){state().dirty=true;status("dirty");}
  });
  $("save").onclick=guard(async current=>{
    const workspace={format:"edwall.hub.workspace.v1",register:active.data,journal:state().book};
    if(active.documentLinks && active.documentLinks.project===active.data.project.id)workspace.documentLinks=await EDWallLinks.seal(active.documentLinks);
    if(active.pdfReport && active.pdfReport.project===active.data.project.id)workspace.pdfReport=await EDWallPDF.pack(active.pdfReport);
    current();check(new TextEncoder().encode(JSON.stringify(workspace)).length<=journalLimit,"max");
    save("Project-journal.json",workspace);
    state().dirty=false;status("saved");
  });
  $("load").onchange=guard(async current=>{
    const file=$("load").files[0];$("load").value="";
    check(file && file.size>0 && file.size<=journalLimit);
    const data=JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(await file.arrayBuffer()));
    current();check(data?.format==="edwall.hub.workspace.v1");
    const extras={};
    if(Object.hasOwn(data,"documentLinks"))extras.documentLinks=await EDWallLinks.open(data.documentLinks);
    if(Object.hasOwn(data,"pdfReport"))extras.pdfReport=await EDWallPDF.unpack(data.pdfReport);
    check(Object.values(extras).every(s=>s.project===data.register.project.id));
    current();open(data.register,data.journal,false,extras);
    byId("local-journal").open=true;
    $("title").focus();
  });
  $("filter").oninput=drawEntries;$("state").onchange=drawEntries;
  const recover=control(t("load-label"),()=>$("load").click());
  byId("recover-file").after(recover);
  window.addEventListener("hub-project-rendered",sync);sync();
})();
