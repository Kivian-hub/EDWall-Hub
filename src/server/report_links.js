/* Resolve only an opaque Hub reference. A link is never a permission. */
function reportLink(key) {
  const link=new URL("/",location.origin);
  link.searchParams.set("project",project);
  link.hash="view="+key;
  return link.href;
}

async function followView(text,exporting) {
  const address=new URL(text, location.origin);
  const match=/^#view=([0-9a-f]{64})$/.exec(address.hash);
  const name=address.searchParams.get("project");
  if (!match || address.pathname!=="/" || !/^[-A-Za-z0-9_]{1,64}$/.test(name)) throw Error();
  const key=match[1], token=serial;
  const data=await post({project:name,generation,action:exporting?"exportView":"openView",id:key});
  if(stopped || token!==serial) return;
  if(exporting) {
    download(data,name+"-"+data.spec.kind);
    return;
  }
  if(!catalog.projects.includes(name))throw Error();
  if(project!==name) {
    get("project").value=name;
    await load();
  }
  const saved=get("saved");
  if(!saved || !Array.from(saved.options).some(v=>v.value===key)) throw Error();
  saved.value=key;
  get("analytics").open=true;
  get("open-view").click();
}

function linkTools() {
  const panel=node("details"), input=node("input");
  panel.id="view-links";
  panel.append(node("summary",t("Saved report link","Ссылка на сохранённый отчёт")));
  input.type="url";
  input.placeholder=t("Report URL","Ссылка на отчёт");
  input.setAttribute("aria-label",input.placeholder);
  const controls=node("div");
  controls.className="actions";
  controls.append(input,button(t("Open by link","Открыть по ссылке"),()=>followView(input.value,false)),
      button(t("Export by link","Выгрузить по ссылке"),()=>followView(input.value,true)));
  panel.append(controls);
  get("pending").append(panel);
}

function download(data,name) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:"application/json"}));
  const link = node("a"); link.href = url; link.download = name+".json"; link.click();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function displayFields(fields) {
  if (role!=="R17" || typeof fields.event!=="string") return fields;
  const split=fields.event.indexOf(" ");
  if(split<1) return fields;
  try {
    const data=JSON.parse(fields.event.slice(split+1));
    return {...data,category:fields.event.slice(0,split),month:String(data.date || "").slice(0,7)};
  } catch {return fields;}
}

// Checking a recipient uses the same report grants as the final send, without publishing anything.
function sharingTools(form,control,saved,open) {
  const holder=node("details");
  holder.append(node("summary",t("Check sharing permissions","Проверить права на рассылку")));
  const scope=control("select","audience",t("Audience","Аудитория"));
  scope.add(new Option(t("Named accounts","Именные получатели"),"named"));
  scope.add(new Option(t("Entire project with forwarding","Весь проект с правом пересылки"),"project"));
  const field=control("input","check-people",t("Recipient accounts","Учётные записи получателей"));
  const note=node("p");
  const clear=()=>{note.textContent="";field.hidden=scope.value!=="named";};
  scope.onchange=field.oninput=clear;
  saved.addEventListener("change",clear);
  const check=button(t("Check access","Проверить доступ"),async()=>{
    const key=saved.value;
    const recipients=scope.value==="project"?["*"]:field.value.split(",").map(s=>s.trim());
    clear();
    try {
      await ask("checkShare",{id:key,recipients});
      if(key===saved.value)note.textContent=t("Named sharing allowed. Nothing sent.","Именная передача разрешена. Ничего не отправлено.");
    } catch(error) {
      if(key===saved.value)note.textContent=t("Sharing not authorized. Nothing sent.","Рассылка не разрешена. Ничего не отправлено.");
      throw error;
    }
  });
  holder.append(scope,field,check,note);
  form.append(holder);
  if(role!=="R05")return;
  const people=control("input","people",t("Recipients, comma-separated","Получатели через запятую"));
  form.append(people,button(t("Share with recipients","Передать получателям"),async()=>{
    await ask("shareView",{id:saved.value,recipients:people.value.split(",").map(s=>s.trim())});
    await open();
  }));
}
