// Authorized report projections only. The scene never opens the source IFC or a document.
function heatmap(data) {
  const wrap=node("div");wrap.className="heatmap";
  const table=node("table");
  const metrics=data.spec.measures;
  table.append(node("caption",t("Heatmap · darker cells show larger values","Тепловая карта · чем темнее ячейка, тем больше значение")));
  const head=node("tr");head.append(node("th",fieldLabel(data.spec.group)));
  for(const k of metrics)head.append(node("th",fieldLabel(k)));
  table.append(head);
  const max=metrics.map(k=>Math.max(1,...data.groups.map(g=>g.series[k].value)));
  for(const item of data.groups) {
    const row=node("tr");row.append(node("th",item.group));
    for(const [i,k] of metrics.entries()) {
      const s=item.series[k],pct=s.percent;
      const cell=node("td",s.value===null?"—":pct?(100*s.value).toFixed(2)+"%":String(+s.value.toFixed(2)));
      if(s.value!==null) {
        const ratio=Math.max(0,Math.min(1,s.value/(pct?1:max[i])));
        const bad=["missingCount","overdue","unconfirmed","notInspected","openCount"].includes(k);
        const bucket=Math.round(ratio*6);
        cell.className=(bad?"loss":"gain")+bucket;
        cell.title=item.group+" · "+fieldLabel(k)+(s.denominator?" · "+s.numerator+" / "+s.denominator:"");
      }
      row.append(cell);
    }
    table.append(row);
  }
  wrap.append(table);return wrap;
}

function spatialView(data) {
  const wrap=node("section");wrap.className="scene";
  const toolbar=node("div");toolbar.className="actions";
  const pick=node("select"),info=node("p"),canvas=node("canvas");
  canvas.width=1440;canvas.height=740;canvas.tabIndex=0;
  canvas.setAttribute("aria-label",t("3D scene. Use arrow keys and plus or minus.","Вид 3D. Стрелки поворачивают, плюс и минус меняют масштаб."));
  const objects=[];
  for (const row of data.rows) {
    if(!row.fields.geometry)continue;
    try {
      const [pos,parts]=JSON.parse(row.fields.geometry);
      if(!Array.isArray(pos)||pos.length!==3||!pos.every(Number.isFinite)||!Array.isArray(parts)||!parts.length||
        !parts.every(p=>Array.isArray(p)&&p.length===12&&p.every(Number.isFinite)))continue;
      const f=row.fields;
      objects.push({pos,parts,f,label:[f.module,f.tag,f.equipment].filter(Boolean).join(" · ")});
    } catch {continue;}
  }
  if(!objects.length)return node("p",t("No geometry in scope","В выборке нет геометрии"));
  pick.setAttribute("aria-label",t("Model object","Объект модели"));
  objects.sort((a,b)=>a.label.localeCompare(b.label));
  pick.add(new Option(t("All authorized objects","Все доступные объекты"),""));
  objects.forEach((v,i)=>pick.add(new Option(v.label,String(i))));
  let yaw=-.64,pitch=.48,zoom=1,drag=null,hits=[];
  const ctx=canvas.getContext("2d");
  function render() {
    const selected=pick.value===""?null:objects[+pick.value];
    const subset=selected?[selected]:objects;
    const cx=Math.cos(yaw),sx=Math.sin(yaw),cy=Math.cos(pitch),sy=Math.sin(pitch);
    const rotate=([x,y,z])=>[cx*x-sx*y,sy*(sx*x+cx*y)-cy*z,cy*(sx*x+cx*y)+sy*z];
    const faces=[];
    let xmin=Infinity,xmax=-Infinity,ymin=Infinity,ymax=-Infinity;
    for(const obj of subset) {
      for (const raw of obj.parts) {
        const p=raw.slice(0,3),z=raw.slice(3,6),x=raw.slice(6,9);
        const y=[z[1]*x[2]-z[2]*x[1],z[2]*x[0]-z[0]*x[2],z[0]*x[1]-z[1]*x[0]];
        const [w,h,d]=raw.slice(9);
        const n=h?4:16;
        const ring=(level)=>Array.from({length:n},(_,j)=>{
          const u=h?[-1,1,1,-1][j]*w/2:w*Math.cos(j*2*Math.PI/n);
          const v=h?[-1,-1,1,1][j]*h/2:w*Math.sin(j*2*Math.PI/n);
          const q=rotate(p.map((a,i)=>obj.pos[i]+a+u*x[i]+v*y[i]+level*d*z[i]));
          xmin=Math.min(xmin,q[0]);xmax=Math.max(xmax,q[0]);ymin=Math.min(ymin,q[1]);ymax=Math.max(ymax,q[1]);
          return q;
        });
        const lower=ring(0),upper=ring(1);
        function add(points,shade) {
          faces.push({points,shade,obj,depth:points.reduce((s,q)=>s+q[2],0)/points.length});
        }
        add(lower,44);add(upper,62);
        for(let j=0;j<n;j++){const k=(j+1)%n;add([lower[j],lower[k],upper[k],upper[j]],38+13*Math.cos(yaw+j*2*Math.PI/n));}
      }
    }
    const scale=zoom*Math.min(1320/Math.max(.01,xmax-xmin),600/Math.max(.01,ymax-ymin));
    const project=q=>[720+(q[0]-(xmin+xmax)/2)*scale,370+(q[1]-(ymin+ymax)/2)*scale];
    ctx.fillStyle="#101f2b";ctx.fillRect(0,0,1440,740);
    ctx.strokeStyle="#203444";ctx.lineWidth=1;
    for(let i=0;i<1440;i+=64){ctx.beginPath();ctx.moveTo(i,0);ctx.lineTo(i,740);ctx.stroke();}
    for(let i=0;i<740;i+=64){ctx.beginPath();ctx.moveTo(0,i);ctx.lineTo(1440,i);ctx.stroke();}
    for(const face of faces.sort((a,b)=>b.depth-a.depth)) {
      const f=face.obj.f;
      const issue=f.mismatched||f.deviations||f.openCount||f.missingCount||f.notInspected;
      ctx.beginPath();
      for(const q of face.points)ctx.lineTo(...project(q));
      ctx.closePath();ctx.fillStyle="hsl("+(issue?29:174)+" 62% "+face.shade+"%)";ctx.fill();
      ctx.strokeStyle="rgba(3,17,22,.46)";ctx.stroke();
    }
    hits=subset.map(obj=>[obj,...project(rotate(obj.pos))]);
    ctx.font="22px Segoe UI";ctx.fillStyle="#c9e0ea";
    ctx.fillText("IFC V2   ·   "+subset.length+" / "+data.rows.length+"   ·   "+t("Orange: review","Оранжевый — проверить"),22,35);
    if(selected){
      const f=selected.f;
      info.textContent=[selected.label,f.guid,f.document,f.page,selected.pos.join(", ")+" "+t("m","м")].filter(Boolean).join(" · ");
    }else info.textContent=t("Select an object or drag to rotate","Выберите объект или потяните для поворота")+" · "+
      t("Without geometry","Без геометрии")+" "+(data.rows.length-objects.length);
  }
  const change=(a,b,z)=>{yaw+=a;pitch=Math.max(-1.5,Math.min(1.5,pitch+b));zoom=Math.min(12,Math.max(.25,zoom*z));render();};
  pick.onchange=()=>{zoom=1;render();};
  canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);drag=[e.clientX,e.clientY,0];};
  canvas.onpointermove=e=>{
    if(!drag)return;
    const dx=e.clientX-drag[0],dy=e.clientY-drag[1];
    drag=[e.clientX,e.clientY,drag[2]+Math.abs(dx)+Math.abs(dy)];
    change(dx*.009,dy*.009,1);
  };
  canvas.onpointerup=e=>{
    if(drag&&drag[2]<5&&pick.value===""){
      const box=canvas.getBoundingClientRect();
      const dist=([,x,y])=>Math.hypot(x-(e.clientX-box.left)*1440/box.width,y-(e.clientY-box.top)*740/box.height);
      const nearest=hits.sort((a,b)=>dist(a)-dist(b))[0];
      if(nearest&&dist(nearest)<40){pick.value=String(objects.indexOf(nearest[0]));pick.onchange();}
    }
    drag=null;
  };
  canvas.onpointercancel=()=>{drag=null;};
  canvas.onkeydown=e=>{
    const keys={ArrowLeft:[-.2,0,1],ArrowRight:[.2,0,1],ArrowUp:[0,.15,1],ArrowDown:[0,-.15,1],"+":[0,0,1.2],"-":[0,0,.83]};
    if(Object.hasOwn(keys,e.key)){e.preventDefault();change(...keys[e.key]);}
  };
  toolbar.append(pick,button("−",()=>change(0,0,.83)),button("+",()=>change(0,0,1.2)),
    button(t("Reset","Сбросить вид"),()=>{pick.value="";yaw=-.64;pitch=.48;zoom=1;render();}),
    button(t("Save view as PNG","Сохранить вид в PNG"),()=>{
      const a=node("a");a.href=canvas.toDataURL();a.download=data.project+"-IFC.png";a.click();
    }));
  wrap.append(toolbar,canvas,info);render();return wrap;
}

function brief(target,data) {
  get("brief")?.remove();
  const report=node("div");report.id="brief";
  const overview=node("section"),source=node("section");
  const label=[data.project,t("As of","На дату")+" "+data.spec.date,t("Recipient","Адресат")+" "+user].join(" · ");
  overview.append(node("h2",data.spec.name),node("p",label+" · "+t("Records","Записей")+" "+data.rows.length));
  overview.append(node("p",t("Basis","Основание")+" · "+fieldLabel(data.spec.group)+" · "+[data.spec.query,...Object.values(data.spec.filters).map(sourceLabel)].filter(Boolean).join(" · ")));
  const chart=node("canvas");
  const groups=data.deliverySummary?data.groups.map(g=>({...g,count:g.totals.confirmedCount})):data.groups;
  const max=Math.max(...groups.map(v=>v.count),1);
  if(data.deliverySummary)overview.append(node("p",t("Confirmed rows in the issued registers","Подтверждённые строки в выпущенных реестрах")));
  const columns=Math.ceil(groups.length/12),perColumn=Math.ceil(groups.length/columns);
  const cellWidth=columns===1?820:560;
  chart.width=cellWidth*columns*2; chart.height=perColumn*60+32;
  const ctx=chart.getContext("2d");
  ctx.fillStyle="#f6f7ef";ctx.fillRect(0,0,chart.width,chart.height);
  ctx.scale(2,2);ctx.font="16px Segoe UI";
  for(const [i,item] of groups.entries()) {
    const x=cellWidth*Math.floor(i/perColumn),y=12+30*(i%perColumn);
    ctx.fillStyle="#173b34";ctx.fillText(String(item.group),x+12,y+15,210);
    ctx.fillStyle="#19644f";ctx.fillRect(x+235,y,(cellWidth-303)*item.count/max,18);
    ctx.fillText(item.count,x+cellWidth-56,y+15);
  }
  const figure=node("img");
  figure.alt=groups.map(g=>g.group+" "+g.count).join(", ");
  figure.src=chart.toDataURL();
  overview.append(figure);
  overview.append(node("p",t("Groups","Групп")+" · "+groups.length));
  if(data.deliverySummary){
    source.append(node("h2",t("Issue and acceptance","Выпуск и приёмка")),node("p",label));
    for(const supplier of [...new Set(data.rows.map(r=>r.fields.supplier))].sort()){
      const rows=data.rows.filter(r=>r.fields.supplier===supplier), d=rows[0].fields;
      source.append(node("h3",d.package),node("p",["R05",d.issued,d.release].join(" · ")),
        node("p",["R14",t("Accepted","Принято"),d.decisionDate,d.customerEvent].join(" · ")));
      for(const r of rows){
        const link=node("a",r.fields.registry+" · "+r.fields.confirmedCount);
        link.href="/?"+new URLSearchParams({lang:language.value,project:data.project})+"#"+new URLSearchParams({report:data.id,ref:r.ref});
        link.target="_blank";link.rel="noopener noreferrer";
        source.append(link,document.createTextNode("   "));
      }
    }
    const save=node("a",t("Save chart","Сохранить диаграмму"));
    save.href=figure.src;save.download=project+"-DS.png";
    overview.append(save,button(t("Print two pages","Печать двух страниц"),async()=>{await figure.decode();window.print();}));
    report.append(overview,source);target.append(report);report.scrollIntoView();
    return;
  }
  const risk=data.rows.find(r=>r.fields.modelPreview);
  const info=risk.fields;
  const preview=node("img");
  preview.alt=t("Approved model snapshot","Утверждённый снимок модели");
  preview.src="data:image/png;base64,"+data.image;
  source.append(node("h2",t("Source and model","Источник и модель")),node("p",label),
    node("p",[sourceLabel(info.source),info.id,t("Owner","Ответственный")+" "+info.owner,t("Due","Срок")+" "+info.due,info.package].filter(Boolean).join(" · ")),preview,
    node("p","SHA-256 · "+info.modelPreview));
  const link=node("a",t("Open source","К источнику"));
  link.href="/?"+new URLSearchParams({lang:language.value,project:data.project})+
      "#"+new URLSearchParams({report:data.id,ref:risk.ref});
  link.target="_blank";
  link.rel="noopener noreferrer";
  const saveImage=node("a",t("Save model snapshot","Сохранить снимок модели"));
  saveImage.href=preview.src;saveImage.download=project+"-model.png";
  source.append(link,node("br"),saveImage);
  const saveChart=node("a",t("Save chart","Сохранить диаграмму"));
  saveChart.href=figure.src;
  saveChart.download=project+"-chart.png";
  overview.append(saveChart,button(t("Print two pages","Печать двух страниц"),async()=>{await preview.decode();window.print();}));
  if(data.spec.group==="section" && ["R05","R08"].includes(role) &&
     data.rows.every(r=>r.fields.risk===1 && r.fields.source==="History / Risks")) {
    overview.append(button(t("Download PDF","Скачать PDF"),async()=>{
      const file=await ask("riskPDF",{id:data.id,lang:language.value});
      if(stopped || !report.isConnected)return;
      const a=node("a");a.href=URL.createObjectURL(file);a.download=project+"-risks.pdf";
      a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000);
    }));
  }
  report.append(overview,source);
  target.append(report);
  report.scrollIntoView();
}
