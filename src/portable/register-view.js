// One view inside the current search context. Entries are scoped to the open tab.
function registerView({host, input, picker, trigger, message, language, current, select, documents}) {
  const t = (ru,en) => language() === "ru" ? ru : en;
  const el = (type, caption, css) => {
    const node = document.createElement(type);
    if (css) node.className = css;
    if (caption !== undefined) node.textContent = caption;
    return node;
  };
  function button(label, action) {
    const node = el("button",label);
    node.type = "button";
    node.onclick = action;
    return node;
  }
  const title = kind => ({
    Tags:t("Реестр тегов","Tag register"), Equipment:t("Оборудование","Equipment"),
    Documents:t("Документы","Documents"), Links:t("Связи","Links")
  })[kind];
  const hint = () => t("Выберите вместе четыре файла","Select these four files together") +
    " · Tags.csv, Equipment.csv, Documents.csv, Links.csv";
  let generation = 0;
  trigger.onclick = () => {
    message.textContent = hint();
    picker.click();
  };
  picker.onchange = async () => {
    const files = [...picker.files];
    picker.value = "";
    if (!files.length) return;
    const attempt = ++generation;
    const prior = current();
    message.textContent = t("Сверяем реестры…","Checking registers…");
    try {
      const index = await registerIndex.open(files);
      if (attempt !== generation || prior !== current()) return;
      select({index, trail:[], first:0, kind:"", query:""});
      message.textContent = "";
      input.focus();
    } catch (error) {
      if (attempt !== generation) return;
      message.textContent = error.message === "project"
        ? t("Проверьте проект во всех четырёх реестрах. Набор не заменён.",
            "Check project IDs in all four registers. The open set was kept.")
        : hint() + t(". Проверьте заголовки и формат UTF-8 с разделителем «;» (до 32 МиБ).",
            ". Check headers and semicolon-separated UTF-8 format (up to 32 MiB).");
    }
  };
  const address = (row,i) => String.fromCharCode(65+i) + row.number;
  function source(index,row,column) {
    const dialog = el("dialog",undefined,"im-original");
    const heading = el("h2",index.project+" · "+row.kind+".csv · "+address(row,column));
    dialog.setAttribute("aria-label",heading.textContent);
    dialog.append(heading,button(t("Закрыть","Close"),()=>dialog.close()));
    const list = el("dl");
    row.values.forEach((value,i)=>{
      const pair = el("div");
      const cell = el("dd",value || t("Пусто","Empty"));
      if (i === column) cell.append(el("strong"," ← "+t("Выбрано","Selected")));
      pair.append(el("dt",address(row,i)+" · "+row.headers[i]),cell);
      list.append(pair);
    });
    dialog.append(list,el("code","SHA-256 · "+index.hashes[row.kind]));
    document.body.append(dialog);
    dialog.onclose = () => dialog.remove();
    dialog.showModal();
    list.children[column].scrollIntoView({block:"nearest"});
  }
  function describe(row) {
    const v = row.values;
    return (row.kind === "Tags" ? [v[1],v[3],v[0]] :
      row.kind === "Equipment" ? [v[1],v[2],v[0]] :
      row.kind === "Documents" ? [v[0],v[1],v[3]] : [v[2],v[3],v[4]]).join(" · ");
  }
  function render(focus = false) {
    trigger.textContent = t("Открыть реестры CSV","Open CSV registers");
    trigger.title = hint();
    const entry = current();
    host.hidden = !entry;
    host.replaceChildren();
    if (!entry) return;
    const {index, trail} = entry;
    if (input.value !== entry.query) {
      entry.query = input.value;
      entry.first = 0;
      trail.length = 0;
    }
    const {query} = entry;
    const tabs = el("div",undefined,"im-actions");
    const choose = kind => {
      entry.kind = kind;
      entry.first = 0;
      trail.length = 0;
      render(true);
    };
    for (const kind of ["",...Object.keys(index.tables)]) {
      const tab = button(kind ? title(kind)+" · "+index.tables[kind].length : t("Поиск","Search"),()=>choose(kind));
      tab.setAttribute("aria-pressed",String(kind === entry.kind));
      tabs.append(tab);
    }
    const version = el("details");
    version.append(el("summary",index.project+" · "+t("Локальный срез","Local snapshot")+" "+index.digest.slice(0,12)+
      t(" · Для сверки, без согласования"," · For review only, no approval")));
    for (const [kind,hash] of Object.entries(index.hashes)) version.append(el("p",kind+".csv · SHA-256 "+hash));
    host.append(tabs,version);
    const open = row => {
      if (trail.length >= 100) trail.shift();
      trail.push(row);
      render(true);
    };
    function page(items,first,move) {
      const size = 20, body = el("div",undefined,"im-list");
      const pager = el("div",undefined,"im-actions");
      if (items.length > size) {
        pager.append(el("span",(first+1)+"–"+Math.min(items.length,first+size)+" / "+items.length));
        if (first) pager.append(button(t("Назад","Previous"),()=>move(first-size)));
        if (first+size < items.length) pager.append(button(t("Далее","Next"),()=>move(first+size)));
      }
      body.append(pager,...items.slice(first,first+size).map(item=>item()));
      return body;
    }
    function card(row) {
      const v = row.values;
      const controls = el("div",undefined,"im-actions");
      controls.append(button(t("К результатам","Back to results"),()=>{ trail.length = 0; render(true); }));
      if (trail.length > 1) controls.append(button(t("Назад к карточке","Previous card"),()=>{ trail.pop(); render(true); }));
      controls.append(button(t("Исходная строка","Source row")+" · "+row.kind+".csv · "+row.number,
        ()=>source(index,row,Math.max(0,v.indexOf(query)))));
      host.append(controls,el("h2",describe(row)));
      if (row.kind === "Tags" || row.kind === "Equipment") {
        if (index.ambiguous(row)) host.append(el("strong",t("Номер повторяется. Сверьте тег и исходную строку.",
          "Repeated identifier. Check the tag and source row.")));
        if (row.kind === "Tags") {
          const devices = index.equipment(row);
          host.append(el("h3",title("Equipment")+" · "+devices.length));
          devices.forEach(device=>host.append(button(describe(device),()=>open(device))));
          const linked = index.connections(row);
          const connections = el("details");
          connections.append(el("summary",title("Links")+" · "+linked.length));
          const fill = start => {
            connections.querySelector(".im-list")?.remove();
            connections.append(page(linked.map(({link,target})=>()=>{
              const line = el("div",undefined,"im-actions");
              line.append(button(describe(link),()=>source(index,link,2)));
              line.append(target ? button(target.values[1],()=>open(target)) : el("span",t("Требует сверки","Check match")));
              return line;
            }),start,fill));
          };
          fill(0);
          host.append(connections);
          documents?.(host,entry,row,open);
          host.append(el("p",t("В этих реестрах нет подтверждения связи с 3D, паспортом, стандартом и решениями.",
            "These registers contain no confirmed model, passport, standard or decision links.")));
        } else {
          const tag = index.parent(row);
          host.append(tag ? button(t("Карточка тега","Tag card")+" · "+tag.values[1],()=>open(tag))
            : el("p",t("Однозначная позиция не найдена","No unique tag match")));
        }
      } else if (row.kind === "Documents") documents?.(host,entry,row,open);
      const grid = el("div",undefined,"im-grid");
      v.forEach((value,i)=>{
        const cell = button("",()=>source(index,row,i));
        cell.append(el("small",row.headers[i]+" · "+address(row,i)),el("strong",value || t("Нет данных","Unknown")));
        grid.append(cell);
      });
      host.append(el("h3",t("Атрибуты и источники","Attributes and sources")),grid);
    }
    if (trail.length) card(trail.at(-1));
    else {
      const {exact,possible} = index.find(query,entry.kind);
      const results = exact.length ? exact : possible;
      const note = query.length > 240 ? t("Сократите запрос до 240 символов","Limit the query to 240 characters") :
        !query ? t("Строки","Rows") : exact.length ? t("Точное значение","Exact value") :
        possible.length ? t("Только похожие строки. Сверьте обозначение","Suggestions only. Verify the identifier") :
        t("Не найдено","No match");
      host.append(el("p",note+" · "+results.length));
      const move = first => { entry.first = first; render(true); };
      host.append(page(results.map(row=>()=>button(describe(row)+" · "+row.kind+".csv · "+row.number,()=>open(row))),entry.first,move));
    }
    if (focus) {
      host.tabIndex = -1;
      host.focus({preventScroll:true});
      host.scrollIntoView({block:"start"});
    }
  }
  return {render};
}

// Reuse the existing link history and PDF viewer. A document register row alone
// is never evidence of a link. Opening a link still requires the original.
function registerDocuments(host, entry, row, open, panel, pdf, links, ru) {
  const t = (local,en) => ru ? local : en;
  function action(label, fn) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = label;
    button.onclick = fn;
    host.append(button);
  }
  const index = entry.index;
  if (row.kind === "Tags") {
    const tag = row.values[1];
    action(t("Связи с документами","Document links"),()=>panel.show(tag));
    if (links && links.project === index.project && !index.ambiguous(row)) {
      const details = globalThis.EDWallLinks.dossier(links).get(tag);
      if (details) {
        const data = document.createElement("div");
        globalThis.EDWallLinks.showDossier(data,details,ru,{pdf:link=>{
          if (!pdf.openLink(link)) panel.show(tag);
        }});
        host.append(data);
      }
    }
    return;
  }
  const name = row.values[6].split(/[\\/]/).pop();
  const revision = row.values[1];
  action(t("Сверить оригинал PDF","Review original PDF"),()=>{
    const picker = document.createElement("input");
    picker.type = "file";
    picker.accept = ".pdf";
    const status = document.createElement("p");
    status.setAttribute("role","status");
    host.append(status);
    picker.onchange = async () => {
      const file = picker.files[0];
      if (!file || !status.isConnected) return;
      if (file.name !== name || !/\.pdf$/i.test(name)) {
        status.textContent = t("Выберите файл из описи","Select the listed file")+" · "+name;
        return;
      }
      try {
        await pdf.scan({file,name,revision});
        if (status.isConnected) pdf.show();
      } catch {
        status.textContent = t("Проверьте формат и редакцию PDF.","Check the PDF format and revision.");
      }
    };
    picker.click();
  });
  if (!links || links.project !== index.project) return;
  for (const link of globalThis.EDWallLinks.rows(links)) {
    if (link.document !== name || link.revision !== revision || link.action === "remove") continue;
    action(link.tag+" · "+(link.page || link.locator),()=>{
      if (!pdf.openLink(link)) panel.show(link.tag);
    });
    const tags = index.tables.Tags.filter(tag=>tag.values[1]===link.tag);
    if (tags.length === 1) action(t("Карточка","Tag card")+" · "+link.tag,()=>open(tags[0]));
  }
}
