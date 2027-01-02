// In-memory, read-only engineering registers. No decision or cross-project join.
const registerIndex = (() => {
  const fields = {
    Tags: "ID;Тег;Код;Наименование;Класс;Area;Unit;System;Модуль;Раздел;A1;A2;A3;A4;A5;A6;A7;A8",
    Equipment: "ID;Изделие;Тег;Код;Наименование;Класс;Модуль;A1;A2;A3;A4;A5;A6;A7;A8",
    Documents: "Номер;Редакция;Код пары;Название;Стадия;Листов;Файл",
    Links: "ID связи;Проект;Откуда;Вид связи;Куда;Модуль"
  };
  function requireValue(test, reason = "format") {
    if (!test) throw Error(reason);
  }
  function parse(kind, text) {
    const headers = fields[kind].split(";");
    const rows = [];
    let pos = 0;
    // Bound row, column and cell counts during parsing, including malformed input.
    const token = /(?:"((?:[^"]|"")*)"|([^";\r\n]*))(;|\r\n?|\n|$)/y;
    while (pos < text.length) {
      const values = [];
      let next;
      do {
        token.lastIndex = pos;
        const found = token.exec(text);
        requireValue(found && values.length < headers.length && found[0].length <= 8192);
        pos = token.lastIndex;
        values.push(found[1] === undefined ? found[2] : found[1].replaceAll('""','"'));
        next = found[3];
      } while (next === ";");
      requireValue(values.length === headers.length && values[0].trim() && rows.length <= 100000);
      if (!rows.length) requireValue(headers.every((h,i) => h === values[i]));
      rows.push({kind, values, headers, number:rows.length + 1});
    }
    requireValue(rows.length >= 1);
    return rows.slice(1);
  }
  async function hash(bytes) {
    const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
    return Array.from(digest,b => b.toString(16).padStart(2,"0")).join("");
  }
  function group(rows,key) {
    const groups = new Map();
    for (const row of rows) {
      const id = key(row);
      if (!groups.has(id)) groups.set(id,[]);
      groups.get(id).push(row);
    }
    return groups;
  }
  const position = row => JSON.stringify([row.values[0],row.values[1],row.values[8]]);
  const instance = row => JSON.stringify([row.values[0],row.values[2],row.values[6]]);
  async function open(files) {
    const selected = [...files];
    requireValue(selected.length === 4 && selected.reduce((n,f)=>n+f.size,0) <= 32*1024*1024, "files");
    const tables = {}, hashes = {};
    for (const kind of Object.keys(fields)) {
      const file = selected.find(f => f.name.toLowerCase() === kind.toLowerCase()+".csv");
      requireValue(file, "files");
      const bytes = await file.arrayBuffer();
      const text = new TextDecoder("utf-8",{fatal:true}).decode(bytes);
      requireValue(!text.includes("\0"));
      tables[kind] = parse(kind,text);
      hashes[kind] = await hash(bytes);
    }
    const {Tags, Equipment, Links, Documents} = tables;
    const project = Links[0]?.values[1];
    requireValue(project && project.trim() === project && project.length <= 100 && Tags.length, "project");
    requireValue(Links.every(r => r.values[1] === project) &&
      Object.values(tables).every(rows => rows.every(r => r.values[0].startsWith(project+"-"))), "project");
    const digest = await hash(new TextEncoder().encode(JSON.stringify(hashes)));
    const positions = group(Tags,position), instances = group(Equipment,instance);
    const byTag = group(Tags,r=>r.values[1]), byEQ = group(Equipment,r=>r.values[1]);
    const outgoing = group(Links,r=>r.values[2]), incoming = group(Links,r=>r.values[4]);
    const duplicates = group(Links,r=>JSON.stringify(r.values.slice(1)));
    function parent(row) {
      const hit = positions.get(instance(row));
      return hit?.length === 1 ? hit[0] : null;
    }
    function equipment(row) {
      return positions.get(position(row)).length === 1 ? instances.get(position(row)) || [] : [];
    }
    function connections(row) {
      const tag = row.values[1];
      return [...new Set([...(outgoing.get(tag)||[]),...(incoming.get(tag)||[])])].map(link=>{
        const other = link.values[2] === tag ? link.values[4] : link.values[2];
        const candidates = byTag.get(other) || [], devices = byEQ.get(other) || [];
        const unique = tag && other && tag !== other && byTag.get(tag).length === 1 &&
          duplicates.get(JSON.stringify(link.values.slice(1))).length === 1 &&
          candidates.length + devices.length === 1;
        const target = unique && (candidates[0] || (parent(devices[0]) === row && devices[0]));
        return {link, other, target:target || null};
      });
    }
    function find(query,kind) {
      const exact = [], possible = [], match = query.toLowerCase();
      if (query.length > 240) return {exact,possible};
      for (const rows of kind ? [tables[kind]] : [Tags,Equipment,Documents]) {
        for (const row of rows) {
          if (!query || row.values.includes(query)) exact.push(row);
          else if (row.values.some(v=>v.toLowerCase().includes(match))) possible.push(row);
        }
      }
      return {exact,possible};
    }
    return {project, digest, hashes, tables, find, connections, parent, equipment,
      ambiguous:row=>(row.kind === "Equipment" ? byEQ : byTag).get(row.values[1]).length > 1};
  }
  return {open};
})();
