"use strict";
function dispatchDesk(epoch) {
  const panel=node("section"), cards=node("div"), status=node("p");
  status.setAttribute("role","status");
  const current=()=>epoch===serial && panel.isConnected && !stopped;
  const text=t("Exchange journal","Журнал обменов");
  let turn=0;
  function participant(code) {
    if(code.startsWith(project+"-"))code=code.slice(project.length+1);
    const match=/^(R\d{2})(?:-(.+))?$/.exec(code);
    if(!match)return code;
    const extra=match[2]==="Intake"?t("Intake","Приём"):match[2];
    return [employeeTitle(match[1]),extra].filter(Boolean).join(" · ");
  }
  function actionLabel(kind) {
    const names={
      issue:["Sent","Отправлено"],receive:["Received","Получено"],
      register:["Registered","Зарегистрировано"],approve:["Approved","Согласовано"],
      apply:["Assignments applied","Назначения применены"],
      withdraw:["Withdrawal requested","Запрошен отзыв"],revoke:["Access withdrawn","Доступ отозван"]
    };
    return Object.hasOwn(names,kind)?t(...names[kind]):t("Journal entry","Запись журнала");
  }
  function card(row,staff) {
    const entry=row.record, item=node("details");
    item.className="inset";
    const latest=row.received||row.issued;
    const state=row.waiting?t("Waiting for receipts","Ожидаются квитанции"):row.received?t("Received","Получено"):row.issued?t("Sent","Отправлено"):t("Ready","Подготовлено");
    item.append(node("summary",[entry.id,participant(entry.sender)+" → "+participant(entry.recipient),state].join(" · ")),
      node("h3",entry.title),node("p",entry.basis),node("p",entry.condition));
    for(const ref of entry.references)item.append(node("p",ref.file+" · "+ref.sha256));
    for(const r of entry.fields)item.append(node("p",[r.page,r.field,r.value].join(" · ")));
    item.append(node("p","SHA-256 · "+row.sha256));
    for(const event of [row.issued,row.received].filter(Boolean))
      item.append(node("p",[participant(event.actor),actionLabel(event.kind),event.at,event.id].join(" · ")));
    const send=staff===entry.sender;
    const next={
      "09.04":["Before sending, verify the supervision entry in Audit → Exchange journal","Перед отправкой сверьте запись надзора в Audit → Журнал обменов","0903",true],
      "09.09":["After receipt and remeasurement, check the notification in Audit → Exchange journal","После получения и повторного замера сверьте уведомление в Audit → Журнал обменов","0910",false],
      "09.12":["Before sending, verify the reinspection entry in Audit → Exchange journal","Перед отправкой проверьте запись повторного осмотра в Audit → Журнал обменов","0911",true],
      "10.02":["After receipt and checking the attachments, open Audit → Exchange journal","После получения и проверки приложений откройте Audit → Журнал обменов","1003",false]
    }[entry.code];
    if(next && send===next[3])item.append(node("p",t(next[0],next[1])+" · "+project+"-EPC-"+next[2]));
    if(row.waiting){
      item.append(node("p",t("Check the required receipts with the coordinator. Reopen Exchange journal after confirmation.",
        "Сверьте обязательные квитанции с координатором. После подтверждения снова откройте журнал обменов.")));
    }
    if(!row.waiting && (send?!row.issued:!row.received)){
      const check=node("input"), label=node("label");
      check.type="checkbox";
      label.append(check,document.createTextNode(t("I checked the address, basis and version","Проверены адресат, основание и версия")));
      const go=button(send?t("Send extract","Передать выписку"):t("Confirm receipt","Подтвердить получение"),async()=>{
        if(!check.checked){check.focus();return;}
        const result=await ask(send?"dispatchIssue":"dispatchReceive",
          {code:entry.code,sha256:row.sha256,parent:latest?.id||null});
        if(!current())return;
        if(result.waiting){
          status.textContent=t("Waiting for required records","Не получены обязательные документы");
          return;
        }
        await load();
        if(current())status.textContent=[entry.id,actionLabel(result.kind),result.id].join(" · ");
      });
      item.append(label,go);
    }
    item.append(button(t("Save extract","Сохранить выписку"),async()=>{
      const request=++turn;
      let data;
      try {
        data=await ask("dispatchDesk");
      } catch (error) {
        if(current() && request===turn)cards.replaceChildren();
        throw error;
      }
      if(!current() || request!==turn)return;
      const fresh=data.rows?.find(r=>r.record.id===entry.id);
      if(data.staff!==staff || fresh?.sha256!==row.sha256 ||
          fresh.issued?.id!==row.issued?.id || fresh.received?.id!==row.received?.id){
        await load();
        if(current())status.textContent=t("Record updated. Check the new version.",
                                         "Запись изменилась. Сверьте новую версию.");
        return;
      }
      const link=node("a");
      link.href=URL.createObjectURL(new Blob([JSON.stringify(fresh,null,2)],{type:"application/json"}));
      link.download=entry.id+".json";link.click();setTimeout(()=>URL.revokeObjectURL(link.href),2000);
    }));
    return item;
  }
  async function load(){
    const next=++turn;
    let data;
    try {data=await ask("dispatchDesk");}
    catch(error){
      if(current() && next===turn){cards.replaceChildren();status.textContent="";}
      throw error;
    }
    if(!current()||next!==turn)return;
    cards.replaceChildren(node("h2",text+" · "+project+" · "+participant(data.staff)+" · "+data.rows.length),
        ...data.rows.map(row=>card(row,data.staff)));
    status.textContent="";
  }
  panel.append(button(text,load),node("p",t("Training receipt only. Engineering decisions stay with the issuer.",
      "Учебная передача. Решение по документу остаётся у ответственного сотрудника.")),status,cards);
  get("tools").append(panel);
}
