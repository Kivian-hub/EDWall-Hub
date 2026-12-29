// Offline check of the text layer. Nothing in a Standard export is executable.
(function(global) {
  "use strict";
  const schema = "edwall.pdf-review.v1";
  const ok = (v,reason="invalid") => { if (!v) throw Error(reason); };
  const hash = async bytes => Array.from(new Uint8Array(await global.crypto.subtle.digest("SHA-256",bytes)),
    n => n.toString(16).padStart(2,"0")).join("");
  const field = (s,n=512,blank=false) => typeof s === "string" && s.length<=n && (blank || !!s.trim()) &&
    !/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f-\u009f\uD800-\uDFFF]/u.test(s);
  const digest = s => typeof s==="string" && /^[0-9a-f]{64}$/.test(s);
  const clean = s => String(s ?? "").replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f-\u009f\uD800-\uDFFF]/gu," ");
  const key = doc => JSON.stringify([doc.name,doc.revision,doc.sha256,doc.standard.package,doc.standard.revision]);
  const blank = project => ({schema,project,documents:[]});
  const exact = (v,keys) => v && typeof v==="object" && !Array.isArray(v) &&
    Object.keys(v).length===keys.length && keys.every(k=>Object.hasOwn(v,k));
  function validate(report) {
    ok(exact(report,["schema","project","documents"]) && report.schema===schema && field(report.project));
    ok(Array.isArray(report.documents) && report.documents.length<=2000,"limit");
    let count=0;
    const keys=new Set();
    for(const doc of report.documents) {
      ok(exact(doc,["name","revision","sha256","standard","pages","unreadable","unsupported","items","origin"]));
      ok(["3D","Audit","Handover","Hub"].includes(doc.origin));
      ok(field(doc.name) && field(doc.revision,512,true) && digest(doc.sha256));
      ok(exact(doc.standard,["project","revision","package"]) && Object.values(doc.standard).every(v=>field(v)));
      ok(!keys.has(key(doc)));keys.add(key(doc));
      ok(Number.isInteger(doc.pages) && doc.pages>0 && doc.pages<=500 &&
        Array.isArray(doc.unreadable) && doc.unreadable.length<=doc.pages &&
        doc.unreadable.every(n=>Number.isInteger(n) && n>=1 && n<=doc.pages));
      ok(Array.isArray(doc.unsupported) && doc.unsupported.length<=5000 && doc.unsupported.every(v=>field(v)));
      ok(Array.isArray(doc.items) && (count+=doc.items.length)<=150000,"limit");
      const places=new Set();
      for (const row of doc.items) {
        ok(exact(row,["tag","kind","page","offset","fragment","classes","reviews"]));
        ok(field(row.tag,128) && ["exact","near"].includes(row.kind) && Number.isInteger(row.page) &&
          row.page>=1 && row.page<=doc.pages && Number.isInteger(row.offset) && row.offset>=0 && row.offset<=2000000 &&
          field(row.fragment,400) && row.fragment.includes(row.tag));
        const where = row.page+":"+row.offset;
        ok(!places.has(where));places.add(where);
        ok(Array.isArray(row.classes) && row.classes.length && row.classes.length<=5000 &&
          row.classes.every(c=>exact(c,["id","code","name","expression","case_sensitive"]) && Object.values(c).every(v=>field(v))));
        ok(Array.isArray(row.reviews) && row.reviews.length<=1000 && row.reviews.every(r=>
          exact(r,["author","at","action","note","suggestion"]) && ["comment","confirm","reject","correct"].includes(r.action) &&
          field(r.author) && field(r.note,4096) && field(r.suggestion,128,r.action!=="correct") &&
          field(r.at,64) && Number.isFinite(Date.parse(r.at))));
      }
    }
    return report;
  }
  function combine(a,b) {
    validate(b);
    if (!a) return b;
    validate(a);
    ok(a.project===b.project,"project");
    const docs=new Map(a.documents.map(d=>[key(d),d]));
    for(const doc of b.documents) {
      const prior=docs.get(key(doc));
      if(!prior) {docs.set(key(doc),doc);continue;}
      const facts=d=>JSON.stringify({...d,origin:null,items:d.items.map(({reviews,...r})=>r)});
      ok(facts(doc)===facts(prior),"conflict");
      const items=prior.items.map((row,i)=>{
        const left=row.reviews,right=doc.items[i].reviews;
        ok(left.slice(0,right.length).every((r,j)=>JSON.stringify(right[j])===JSON.stringify(r)),"conflict");
        return left.length>=right.length ? row : doc.items[i];
      });
      docs.set(key(doc),{...doc,items});
    }
    return validate({...a,documents:[...docs.values()]});
  }
  // Compile the anchored, finite mask syntax into character transitions.
  // Dynamic programming measures the shortest edit distance to any permitted spelling.
  function compile(rule) {
    const expr=rule.expression;
    if (!field(expr,240) || expr[0]!=="^" || !expr.endsWith("$") || (rule.limitation && rule.limitation!=="\\N") ||
        (rule.dialect && rule.dialect!=="ECMAScript") || (rule.match_mode && rule.match_mode!=="full")) return null;
    const insensitive=[false,"false",0].includes(rule.case_sensitive);
    const sequence=[];
    let source=expr.slice(1,-1),min=0;
    while(source) {
      const atom=/^(\[[\p{L}\p{N}_\-.\/:]+\]|\\[dws.\-\/:_]|[\p{L}\p{N}_\-/:])(\?|\+|\*|\{(\d{1,3})(?:,(\d{0,3}))?\})?/u.exec(source);
      if (!atom) return null;
      const lower=["?","*"].includes(atom[2])?0:Number(atom[3]||1);
      const upper=atom[4]==="" || ["+","*"].includes(atom[2])?128:Number(atom[4]||atom[3]||1);
      if (upper<lower || upper>128 || !upper || sequence.length+upper>512) return null;
      let re;
      // The token above is exactly one literal, escape or flat character class.
      try {re=new RegExp("^(?:"+atom[1]+")$",insensitive?"iu":"u");} catch {return null;}
      for(let j=0;j<upper;j++) sequence.push({re,optional:j>=lower});
      min+=lower;
      source=source.slice(atom[0].length);
    }
    if(!min || min>128) return null;
    return {min,max:sequence.length,sequence};
  }
  function distance(word,rule,cap) {
    if(word.length<rule.min-cap || word.length>rule.max+cap) return cap+1;
    let a=new Uint16Array(word.length+1),b=new Uint16Array(a.length);
    for(let i=0;i<a.length;i++)a[i]=i;
    for(const {re,optional} of rule.sequence) {
      const cost=optional?0:1;
      b[0]=a[0]+cost;
      let best=b[0];
      for(let i=1;i<a.length;i++) {
        b[i]=Math.min(a[i]+cost,b[i-1]+1,a[i-1]+Number(!re.test(word[i-1])));
        if(b[i]<best)best=b[i];
      }
      if(best>cap)return best;
      [a,b]=[b,a];
    }
    return a[word.length];
  }
  function prepare(data) {
    ok(data,"standard");
    const info=data.meta || data.Manifest?.find?.(r=>r.table_name==="Manifest") || data.Manifest?.[0] || data.Manifest;
    const classes=data.classes instanceof Map ? data.classes : new Map((data.Classes || []).map(c=>[c.id,c]));
    const rules=data.masks instanceof Map ? Array.from(data.masks.values()).flat() : data.ClassRules;
    ok(info && Array.isArray(rules) && rules.length>0 && rules.length<=5000,"standard");
    const standard={project:info.project_id,revision:String(info.revision ?? ""),package:info.package_id || data.digest};
    ok(Object.values(standard).every(v=>field(v)),"standard");
    const supported=[], unsupported=new Set();
    for(const rule of rules) {
      const cls=classes.get(rule.class_id);
      if(!cls || cls.status==="inactive" || cls.role==="document" || rule.role==="document")continue;
      const code=cls.code||cls.name||cls.id;
      const machine=compile(rule);
      if(!machine){unsupported.add(code);continue;}
      const ref={id:cls.id,code,name:cls.name||code,expression:rule.expression,case_sensitive:String(rule.case_sensitive ?? true)};
      supported.push({machine,ref});
    }
    ok(supported.length || unsupported.size,"standard");
    return {standard,supported,unsupported:[...unsupported]};
  }
  function scan({name,revision="",sha256,locations,project,standard,origin="3D"}) {
    const profile=prepare(standard);
    ok(Array.isArray(locations) && locations.length && locations.length<=500,"limit");
    const result=blank(project || profile.standard.project);
    const doc={name,origin,revision:String(revision ?? ""),sha256,standard:profile.standard,
      pages:locations.length,unreadable:[],unsupported:profile.unsupported,items:[]};
    const cache=new Map();
    let budget=85000000, length=0;
    function classify(tag) {
      if(cache.has(tag))return cache.get(tag);
      const word=[...tag], candidates=[];
      // Require evidence of a designation before allowing edits to English or Russian prose.
      const cap=word.length>=3 && /\d/u.test(tag) && /[\p{L}_.:/\-]/u.test(tag) ?
        (word.length>=10 ? 2 : 1) : 0;
      let best=cap+1;
      for(const {machine,ref} of profile.supported) {
        if(word.length<machine.min-cap || word.length>machine.max+cap)continue;
        budget-=machine.max*word.length;
        ok(budget>=0,"complex");
        const edits=distance(word,machine,cap);
        if(edits>cap || edits>best)continue;
        if(edits<best){candidates.length=0;best=edits;}
        candidates.push(ref);
      }
      const value=candidates.length ? {kind:best===0 ? "exact":"near",classes:candidates} : null;
      cache.set(tag,value);
      return value;
    }
    for(const [idx,block] of locations.entries()) {
      const page=block.page ?? idx+1;
      const content=clean(block.text);
      ok((length+=content.length)<=2000000,"limit");
      if(!content.trim()){doc.unreadable.push(page);continue;}
      const tokens=/[\p{L}\p{N}]+(?:[_.:\/\-\u2010-\u2015\u2212]+[\p{L}\p{N}]+)*/gu;
      for(const m of content.matchAll(tokens)) {
        const tag=m[0];
        if(tag.length>128)continue;
        const match=classify(tag);
        if(!match)continue;
        ok(doc.items.length<150000,"limit");
        const fragment=clean(content.slice(Math.max(0,m.index-60),m.index+tag.length+60)).trim();
        doc.items.push({tag,...match,page,offset:m.index,fragment,reviews:[]});
      }
    }
    result.documents.push(doc);
    return validate(result);
  }


"use strict";

const sheetNS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main";
const relNS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships";
const decoder = new TextDecoder("utf-8", {fatal: true});
const limit = 32 * 1024 * 1024;

function readZip(bytes) {
    const data = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
    const short = offset => data.getUint16(offset, true);
    const long = offset => data.getUint32(offset, true);
    let end = bytes.length - 22;
    while (end >= Math.max(0, bytes.length - 65557) &&
           (long(end) !== 0x06054b50 || end + 22 + short(end + 20) !== bytes.length)) end--;
    if (end < 0 || end < bytes.length - 65557 || short(end + 4) || short(end + 6)) {
        throw new Error("INVALID_XLSX");
    }
    const entries = new Map();
    let offset = long(end + 16);
    for (let index = 0; index < short(end + 10); index++) {
        if (offset + 46 > end || long(offset) !== 0x02014b50) throw new Error("INVALID_XLSX");
        const length = short(offset + 28);
        const name = decoder.decode(bytes.subarray(offset + 46, offset + 46 + length));
        if (entries.has(name)) throw new Error("INVALID_XLSX");
        entries.set(name, {method: short(offset + 10), flags: short(offset + 8),
                           compressed: long(offset + 20), size: long(offset + 24),
                           local: long(offset + 42)});
        offset += 46 + length + short(offset + 30) + short(offset + 32);
    }
    async function readMember(name, consume) {
        const entry = entries.get(name);
        const max = consume && /^xl\/worksheets\/sheet[1-9][0-9]*\.xml$/.test(name) ? limit : limit;
        if (!entry || entry.size > max || entry.flags & 1 ||
            entry.local + 30 > bytes.length || long(entry.local) !== 0x04034b50) {
            throw new Error("INVALID_XLSX");
        }
        const start = entry.local + 30 + short(entry.local + 26) + short(entry.local + 28);
        if (start + entry.compressed > bytes.length) throw new Error("INVALID_XLSX");
        const payload = bytes.subarray(start, start + entry.compressed);
        if (entry.method === 0 && payload.length === entry.size) {
            if (!consume) return payload;
            for (let i = 0; i < payload.length; i += 65536) consume(payload.subarray(i, i + 65536));
            return;
        }
        if (entry.method !== 8) throw new Error("INVALID_XLSX");
        const reader = new Blob([payload]).stream().pipeThrough(new DecompressionStream("deflate-raw")).getReader();
        const output = consume ? null : new Uint8Array(entry.size);
        let position = 0;
        try {
            while (true) {
                const {value, done} = await reader.read();
                if (done) break;
                if (position + value.length > entry.size) throw new Error("INVALID_XLSX");
                if (consume) consume(value);
                else output.set(value, position);
                position += value.length;
            }
        } finally {
            await reader.cancel();
        }
        if (position !== entry.size) throw new Error("INVALID_XLSX");
        return output;
    }
    readMember.size = name => entries.get(name)?.size;
    return readMember;
}

function xmlChildren(node, name) {
    return [...(node?.children ?? [])].filter(child => child.namespaceURI === sheetNS && child.localName === name);
}

function xlsxText(node) {
    return [...xmlChildren(node, "t"), ...xmlChildren(node, "r").flatMap(run => xmlChildren(run, "t"))]
        .map(item => item.textContent).join("");
}

function workbookTarget(link) {
    const target = link?.getAttribute("Target") ?? "";
    const path = target.startsWith("/") ? target.slice(1) : "xl/" + target;
    if (link?.getAttribute("TargetMode") === "External" ||
        !/^xl\/(?:[\w.-]+\/)*[\w.-]+\.xml$/.test(path) || path.split("/").includes("..")) {
        throw new Error("INVALID_XLSX");
    }
    return path;
}

async function openWorkbook(bytes) {
    const member = readZip(bytes);
    async function xml(path) {
        const text = decoder.decode(await member(path));
        if (/<!DOCTYPE|<!ENTITY/.test(text)) throw new Error("INVALID_XLSX");
        const parsed = new DOMParser().parseFromString(text, "text/xml");
        if (parsed.querySelector("parsererror")) throw new Error("INVALID_XLSX");
        return parsed.documentElement;
    }
    const workbook = await xml("xl/workbook.xml");
    const sheets = xmlChildren(xmlChildren(workbook, "sheets")[0], "sheet");
    return {sheets, xml, member};
}

async function readWorksheet(bytes, name, requested) {
    const {sheets: all, xml, member} = await openWorkbook(bytes);
    const sheets = all.filter(sheet => !requested || sheet.getAttribute("name") === requested);
    if (sheets.length !== 1) throw new Error("SELECT_SHEET");
    const links = [...(await xml("xl/_rels/workbook.xml.rels")).children];
    const sheetId = sheets[0].getAttributeNS(relNS, "id");
    const link = links.find(item => item.getAttribute("Id") === sheetId &&
                           item.getAttribute("Type") === relNS + "/worksheet");
    const sheet = sheets[0].getAttribute("name");
    const path = workbookTarget(link);
    const worksheet = await xml(path);
    const stringsLink = links.find(item => item.getAttribute("Type") === relNS + "/sharedStrings");
    const strings = stringsLink ? xmlChildren(await xml(workbookTarget(stringsLink)), "si").map(xlsxText) : [];
    const prefix = name + "#" + sheet + "!";
    const records = new Map();
    for (const row of xmlChildren(xmlChildren(worksheet, "sheetData")[0], "row")) {
        const rowIndex = Number(row.getAttribute("r"));
        if (!Number.isInteger(rowIndex) || rowIndex < 1 || rowIndex > 1048576 || records.has(rowIndex)) {
            throw new Error("INVALID_XLSX");
        }
        const cells = new Map();
        records.set(rowIndex, cells);
        for (const cell of xmlChildren(row, "c")) {
            const reference = cell.getAttribute("r");
            const match = /^([A-Z]{1,3})([1-9][0-9]*)$/.exec(reference);
            if (!match || Number(match[2]) !== rowIndex || cells.has(match[1])) throw new Error("INVALID_XLSX");
            if (xmlChildren(cell, "f").length) throw new Error("FORMULA_CELL · " + prefix + reference);
            const type = cell.getAttribute("t") || "n";
            const value = xmlChildren(cell, "v")[0]?.textContent ?? null;
            let text = value;
            if (type === "inlineStr") text = xlsxText(xmlChildren(cell, "is")[0]);
            else if (type === "s" && /^[0-9]+$/.test(value ?? "") && Number(value) < strings.length) {
                text = strings[Number(value)];
            } else if (type === "n" && (value === null || /^-?[0-9]+(?:\.[0-9]+)?$/.test(value))) {
                text = value;
            } else if (type === "b" && (value === "0" || value === "1")) {
                text = value === "1";
            } else if (type !== "str") throw new Error("UNSUPPORTED_CELL · " + prefix + reference);
            cells.set(match[1], {value: text, address: prefix + reference, numeric: type === "n" && text !== null});
        }
    }
    const header = [...(records.get(1) ?? [])].filter(([, cell]) => cell.value !== null);
    const letters = header.map((_, index) => columnLabel(index));
    if (letters.some(letter => !records.get(1).has(letter))) throw new Error("INVALID_HEADER");
    const columns = letters.map(letter => {
        const cell = records.get(1).get(letter);
        return cell.numeric ? null : cell.value;
    });
    validateColumns(columns);
    const rows = [];
    for (const [index, cells] of [...records].sort(([a], [b]) => a - b)) {
        if (index === 1 || ![...cells.values()].some(cell => cell.value !== null)) continue;
        if ([...cells].some(([letter, cell]) => !letters.includes(letter) && cell.value !== null)) {
            throw new Error("INVALID_WIDTH · " + prefix + index);
        }
        rows.push({index, address: prefix + index, cells: new Map(columns.map((column, i) => [
            column, cells.get(letters[i]) ?? {value: null, address: prefix + letters[i] + index},
        ]))});
    }
    return {columns, rows, sheet};
}

function validateColumns(columns) {
    if (!columns?.length || columns.some(name => typeof name !== "string" || !name.trim()) ||
        new Set(columns).size !== columns.length) {
        throw new Error("INVALID_HEADER");
    }
}

function csvDelimiter(text) {
    const marks = new Set();
    let quoted = false;
    for (const ch of text) {
        if (ch === '"') quoted = !quoted;
        else if (!quoted && (ch === "\n" || ch === "\r")) break;
        else if (!quoted && ",;\t".includes(ch)) marks.add(ch);
    }
    return marks.size === 1 ? [...marks][0] : ",";
}

function csvRecords(text, strict = false, delimiter = ",") {
    const records = [];
    let record = [], field = "", quoted = false, closed = false, started = false;
    function fieldEnd() {
        record.push(field);
        field = "";
        started = false;
        closed = false;
    }
    for (let index = 0; index < text.length; index++) {
        const char = text[index];
        if (quoted) {
            if (char === '"' && text[index + 1] === '"') {
                field += char;
                index++;
            } else if (char === '"') {
                quoted = false;
                closed = true;
            } else {
                field += char;
            }
        } else if (char === '"' && !started) {
            quoted = started = true;
        } else if (char === delimiter) {
            fieldEnd();
        } else if (char === "\n" || char === "\r") {
            if (char === "\r" && text[index + 1] === "\n") index++;
            if (started || record.length) fieldEnd();
            records.push(record);
            record = [];
        } else {
            if (strict && closed) throw new Error("INVALID_CSV");
            field += char;
            started = true;
        }
    }
    if (strict && quoted) throw new Error("INVALID_CSV");
    if (started || record.length) {
        fieldEnd();
        records.push(record);
    }
    return records;
}

function columnLabel(index) {
    let label = "";
    for (let number = index + 1; number > 0; number = Math.floor((number - 1) / 26)) {
        label = String.fromCharCode(65 + (number - 1) % 26) + label;
    }
    return label;
}


  function toLinks(report,module) {
    validate(report);
    const L=global.EDWallLinks;
    const links=[];
    for (const d of report.documents) for(const item of d.items) {

      // Preserve the original text. A proposed correction never changes the source.
      const note=item.classes.map(c=>c.code+" "+c.expression).join(" / ").slice(0,4096);
      const id=JSON.stringify([d.origin,d.sha256,d.name,d.revision,d.standard.package,item.page,item.offset]);
      const fields={tag:item.tag,document:d.name,revision:d.revision,origin:"mention",module:d.origin || module,
        sha256:d.sha256,page:item.page,fragment:item.fragment,locator:String(item.offset),note};
      links.push({...fields,id:"pdf:"+id});
    }
    const state=L.addMany(L.empty(report.project),links);
    let i=0;
    for(const d of report.documents)for(const item of d.items) {
      let prior=state.events[i++];
      for(const [j,r] of item.reviews.entries()) {
        if(!["confirm","reject"].includes(r.action))continue;
        const next={...prior,id:links[i-1].id+"#"+j,parent:prior.id,module:"Audit",action:r.action,author:r.author,at:r.at,note:r.note};
        state.events.push(next);
        prior=next;
      }
    }
    return L.validate(state);
  }
  // Offline Open XML and CSV readers from EDWall Audit. Only the three
  // Standard tables used for tag recognition are consumed here.
  async function publication(file) {
    ok(file && file.size<=32*1024*1024 && /\.(zip|xlsx)$/i.test(file.name),"standard");
    const bytes=new Uint8Array(await file.arrayBuffer()), tables={};
    const zip=readZip(bytes);
    const normal=v=>v===null || v==="\\N"?"":String(v);
    for(const name of ["Manifest","Classes","ClassRules"]) {
      if (/\.xlsx$/i.test(file.name)) {
        const table=await readWorksheet(bytes,file.name,name);
        tables[name]=table.rows.map(r=>Object.fromEntries(table.columns.map(c=>[c,normal(r.cells.get(c).value)])));
      } else {
        const [head,...rows]=csvRecords(decoder.decode(await zip(name+".csv")),true);
        validateColumns(head);
        tables[name]=rows.map(r=>{
          ok(head.length===r.length,"standard");
          return Object.fromEntries(head.map((c,i)=>[c,normal(r[i])]));
        });
      }
    }
    const meta=tables.Manifest.find(r=>r.table_name==="Manifest");
    ok(meta && ((meta.profile==="Synapse" && meta.schema_version==="1.0.0") ||
      (meta.profile==="EDWall-3D" && meta.schema_version==="1.1.0")),"standard");
    for(const [name,rows] of Object.entries(tables)) {
      const refs=tables.Manifest.filter(r=>r.table_name===name);
      ok(refs.length===1 && Number(refs[0].row_count)===rows.length &&
        ["package_id","project_id","revision","schema_version","profile"].every(k=>refs[0][k]===meta[k]) &&
        rows.every(r=>r.package_id===meta.package_id),"standard");
    }
    const ids=new Set(tables.Classes.map(c=>c.id));
    ok(ids.size===tables.Classes.length && tables.ClassRules.every(r=>ids.has(r.class_id)),"standard");
    prepare(tables);
    return tables;
  }
  async function pack(report) {
    validate(report);
    const bytes=new TextEncoder().encode(JSON.stringify(report));
    ok(bytes.length<=128*1024*1024,"limit");
    return {report,sha256:await hash(bytes)};
  }
  async function unpack(envelope) {
    ok(exact(envelope,["report","sha256"]));
    const result=await pack(envelope.report);
    ok(result.sha256===envelope.sha256,"digest");
    return result.report;
  }
  function review(report,docIndex,rowIndex,event) {
    validate(report);
    const doc=report.documents[docIndex], item=doc?.items[rowIndex];
    ok(item);
    if (event.action==="correct") {
      ok(event.suggestion!==item.tag && item.classes.some(c=>{
        const m=compile(c);
        return m && distance([...event.suggestion],m,0)===0;
      }),"correction");
    }
    const documents=report.documents.slice(),items=doc.items.slice();
    items[rowIndex]={...item,reviews:[...item.reviews,event]};
    documents[docIndex]={...doc,items};
    return validate({...report,documents});
  }
  function csv(state,ru) {
    const rows=[ru ? ["Документ","Редакция","SHA-256","Проект","Редакция Standard","Страница","Тег","Проверка","Классы","Маски","Фрагмент","Решение","Предложение","Проверяющий","Комментарий","Дата"] :
      ["Document","Revision","SHA-256","Project","Standard revision","Page","Tag","Check","Classes","Masks","Excerpt","Decision","Suggestion","Reviewer","Comment","Date"]];
    for (const doc of state.documents) {
      const base=[doc.name,doc.revision,doc.sha256,state.project,doc.standard.revision];
      for(const n of doc.unreadable)rows.push([...base,n,"",ru?"Нет текстового слоя":"No text layer"]);
      for(const code of doc.unsupported)rows.push([...base,"","",ru?"Маска не проверена":"Mask not evaluated",code]);
      for (const item of doc.items) {
        const fields=[...base,item.page,item.tag,word(ru,item.kind),item.classes.map(c=>c.code).join(" / "),
          item.classes.map(c=>c.expression).join(" / "),item.fragment];
        if (!item.reviews.length) rows.push(fields);
        for(const r of item.reviews)rows.push([...fields,word(ru,r.action),r.suggestion,r.author,r.note,r.at]);
      }
    }
    const quote=v=>'"'+String(v).replace(/^(?=\s*[=+\-@])/, "'").replaceAll('"','""')+'"';
    return "\uFEFF"+rows.map(r=>Array.from({length:16},(_,i)=>quote(r[i]??"")).join(",")).join("\r\n");
  }


  const wording={
    title:["PDF tag check","Теги в PDF"],report:["Draft document and tag report","Черновой отчёт по документам и тегам"],
    standard:["Load Standard rules","Загрузить правила Standard"],pdf:["Add PDF files","Добавить PDF"],
    directory:["Choose folder","Выбрать папку"],again:["Check now","Проверить сейчас"],schedule:["Start schedule","Включить расписание"],
    minutes:["Interval in minutes","Интервал в минутах"],stop:["Stop schedule","Остановить расписание"],
    running:["Automatic checks while this tab is open","Автопроверка, пока открыта вкладка"],
    next:["Next check","Следующая проверка"],scan:["Files checked","Проверено файлов"],
    failed:["Files requiring attention","Файлы, требующие внимания"],waiting:["Waiting for Standard rules","Ожидают правил Standard"],
    conflict:["Different histories for the same source. Check the revisions.","История одного источника расходится. Проверьте редакции."],
    project:["Project","Проект"],projectError:["Different project. Open the matching project.","Другой проект. Откройте соответствующий проект."],
    close:["Close","Закрыть"],export:["Save report for Audit","Сохранить отчёт для Audit"],import:["Open report","Открыть отчёт"],
    csv:["Export table","Выгрузить таблицу"],links:["Add to document links","Добавить в связи с документами"],
    noRules:["Choose a Standard publication in Excel or a ZIP of CSV tables. Files wait in this tab until rules are available.",
      "Выберите публикацию Standard в Excel или ZIP с таблицами CSV. До загрузки правил файлы ожидают в этой вкладке."],
    page:["Page","Страница"],view:["Show in PDF","Показать в PDF"],all:["All findings","Все находки"],
    exact:["Matches the mask","Соответствует маске"],near:["Tag does not match the naming rules for the listed classes","Тег не соответствует правилам именования для указанных классов"],
    filter:["Tag, document or class","Тег, документ или класс"],more:["Next","Далее"],back:["Previous","Назад"],review:["Review","Проверить"],
    confirm:["Confirm link","Подтвердить связь"],reject:["Reject link","Отклонить связь"],correct:["Suggest a correction","Предложить исправление"],
    suggestion:["Proposed tag","Предложенный тег"],comment:["Comment","Замечание"],author:["Reviewer","Проверяющий"],save:["Record","Записать"],
    linkSaved:["Added to the register. Review the links there.","Добавлено в реестр. Проверьте связи в нём."],
    source:["Choose the original PDF to highlight the tag","Выберите исходный PDF для подсветки тега"],
    zoom:["Zoom in","Увеличить"],fit:["Fit page","Вписать страницу"],empty:["No findings","Нет находок"],
    digest:["Checksum mismatch. Select the correct revision.","Не совпала контрольная сумма. Выберите нужную редакцию."],
    invalid:["Check the file format and fields.","Проверьте формат файла и заполнение полей."],
    standardError:["Check the Standard publication and its class rules.","Проверьте публикацию Standard и правила классов."],
    complex:["Too many comparisons. Reduce the number of rules or split the PDF.","Слишком много сравнений. Сократите число правил или разделите PDF."],
    correction:["The proposed tag must match one of the listed masks.","Предложенный тег должен соответствовать одной из указанных масок."],
    limit:["Size or processing limit reached. Split the input.","Превышен предел размера или обработки. Разделите исходные данные."],
    unreadable:["Pages without readable text. OCR or manual review needed","Страницы без читаемого текста. Нужно распознавание или ручная проверка"],
    unsupported:["Unsupported masks. Review these classes manually","Неподдерживаемые маски. Проверьте классы вручную"],
    changed:["The source changed. Reopen the report.","Источник изменился. Откройте отчёт заново."],
    reading:["Checking","Проверка"],password:["Password-protected PDF","PDF защищён паролем"],
    pdfError:["Could not read this PDF","Не удалось прочитать PDF"],timeout:["Processing timed out","Истекло время обработки"],
    done:["Updated","Обновлено"],openAudit:["Open this report in Audit to add comments and decisions.","Для замечаний и решений откройте этот отчёт в Audit."],
    local:["Save the report to retain findings and comments. The original PDFs are separate.","Сохраните отчёт с находками и замечаниями. Исходные PDF хранятся отдельно."],
    folderHelp:["Subfolders included. Unchanged files are skipped. Deleted files stay in the history.",
      "Включая подпапки. Неизменённые файлы пропускаются. Удалённые остаются в истории."],
    status:["Open findings","Без решения"],class:["Class and mask","Класс и маска"],document:["Document","Документ"],
    paused:["Folder access lost. Select it again.","Доступ к папке потерян. Выберите её снова."],
    checkRead:["Some sources cannot be checked. See the report.","Часть источников не проверена. Откройте отчёт."],
    processing:["Processing files…","Обработка файлов…"],reviewed:["With decisions","С решениями"],
    matches:["Exact","Точные"],deviations:["Review spelling","Проверить написание"],unmatched:["No tags found for these masks","Тегов по этим маскам не найдено"]
  };
  function word(ru,key){return (wording[key]||wording.invalid)[ru?1:0];}
  function mount(opts) {
    const displayProject=s=>/^[a-f0-9]{32,64}$/i.test(s) ? (ru()?"По идентификатору публикации":"Publication identifier") : s;
    const ru=()=>opts.language?.()==="ru",t=k=>word(ru(),k);
    const readOnly=()=>typeof opts.readOnly==="function" ? opts.readOnly() : !!opts.readOnly;
    const el=(name,text,cls)=>{
      const e=document.createElement(name);if(text!=null)e.textContent=text;if(cls)e.className=cls;return e;
    };
    const button=(key,fn,cls)=>{
      const b=el("button",t(key),cls);b.type="button";b.onclick=fn;return b;
    };
    const bar=(...children)=>{const div=el("div",null,"bar");div.append(...children);return div;};
    const shell=el("div");
    shell.dataset.pdfReview=opts.module;
    const shadow=shell.attachShadow({mode:"open"});
    const css=`
      *{box-sizing:border-box}
      dialog{--bg:#fbfbf8;--ink:#182d29;--soft:#e9f3ef;--accent:#04614e;--rule:#c7d5ce;--warn:#944919;--dim:#485f58;
        background:var(--bg);color:var(--ink);width:min(1100px,96vw);max-width:96vw;max-height:94dvh;
        padding:0;border:1px solid var(--rule);border-radius:8px;font:15px/1.45 system-ui,sans-serif;overflow:auto;overflow-wrap:anywhere}
      dialog.dark{--bg:#14231f;--ink:#eff7f3;--soft:#203a31;--accent:#90dec1;--rule:#47655c;--warn:#ffbe86;--dim:#b3cfc4;color-scheme:dark}
      dialog::backdrop{background:#061f19ae}
      header,main,footer,[role=status]{padding:12px clamp(12px,2vw,24px)}
      header button{flex-shrink:0} header{position:sticky;top:0;background:var(--bg);border-bottom:1px solid var(--rule);display:flex;align-items:center;gap:10px;justify-content:space-between;z-index:1}
      footer,[role=status]{background:var(--soft)} [role=status]:empty{display:none}
      h2,h3,p,form{margin:0} h2{font-size:19px} h3{font-size:16px} p,small,footer{font-size:14px;color:var(--dim)}
      .bar{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin-block:9px}
      button,input,textarea,select{max-width:100%;min-height:36px;min-width:0;font:inherit;color:inherit;background:var(--bg);border:1px solid var(--rule);border-radius:5px;padding:6px 10px}
      button,summary{color:var(--accent);cursor:pointer;font-weight:600}
      button:hover,summary:hover{background:var(--soft)} button.active{color:var(--bg);background:var(--accent)}
      :focus-visible{outline:3px solid var(--accent);outline-offset:2px}
      input[type=search]{width:min(320px,100%)} input[type=number]{width:6em}
      summary{padding:6px 0} details,article{border-top:1px solid var(--rule);padding-block:10px}
      article{display:grid;grid-template-columns:minmax(140px,1.2fr) minmax(180px,2fr) minmax(150px,1.2fr);gap:12px}
      article .bar{margin:0;align-content:start} strong{font-size:16px}
      .warn{color:var(--warn);font-weight:600} .ok{color:var(--accent)}
      label{display:grid;gap:4px;margin-block:10px} textarea{min-height:76px}
      .sheet{max-height:66dvh;overflow:auto;background:#d3dbd8} canvas{display:block;width:100%;margin:auto} canvas.zoom{width:auto}
      @media(max-width:620px){article{grid-template-columns:1fr;gap:6px}h2{font-size:16px}button{min-height:40px}}
    `;
    if(typeof CSSStyleSheet!=="undefined" && CSSStyleSheet.prototype.replaceSync && "adoptedStyleSheets" in shadow) {
      const sheet=new CSSStyleSheet();sheet.replaceSync(css);shadow.adoptedStyleSheets=[sheet];
    } else shadow.append(el("style",css));
    const dialog=el("dialog"),header=el("header"),status=el("div"),content=el("main"),footer=el("footer");
    status.setAttribute("role","status");
    dialog.append(header,status,content,footer);
    shadow.append(dialog);document.body.append(shell);
    let loaded=null,report=null,version=0,queue=Promise.resolve(),folder=null,timer=null,next=0,minutes=15;
    let query="",filter="all",start=0,issues=[],lastCount=0,viewing=false,generation=0;
    const pending=new Map(),originals=new Map(),known=new Map();
    const current=()=>opts.get ? opts.get() : report;
    const app=()=>opts.project?.() || "";
    const launcher=button("title",show);
    launcher.dataset.pdfTags=opts.module;
    opts.host?.append(launcher);
    function label() {
      const docs=current()?.documents || [];
      const count=docs.reduce((n,d)=>n+d.items.length,0);
      const warn=issues.length || docs.some(d=>d.unreadable.length || d.unsupported.length);
      launcher.textContent=t("title")+(pending.size?" · "+t("waiting")+": "+pending.size:docs.length?" · "+count:"")+(warn?" ⚠":"");
      launcher.title=warn?t("checkRead"):t("report");
    }
    function announce(text,error=false){
      status.textContent=text;status.className=error?"warn":"";
    }
    const errorText=e=>t(({standard:"standardError",project:"projectError",pdf:"pdfError"})[e?.message] || e?.message);
    const epoch=()=>[version,app()];
    const fresh=([id,scope])=>ok(version===id && scope===app(),"changed");
    function enqueue(fn) {
      const token=epoch();

      const run=queue.then(async()=>{fresh(token);return fn(token);});
      queue=run.catch(()=>{});
      return run;
    }
    const normalize=async()=>loaded || await opts.standard?.();
    async function store(nextReport,token){
      fresh(token);ok(!readOnly(),"changed");
      if(app())ok(nextReport.project===app(),"project");
      await opts.set?.(validate(nextReport));fresh(token);report=nextReport;label();
    }
    function cache(doc,src) {
      if(src.bytes || src.file) {
        originals.set(doc.sha256,src.file || src.bytes);
        let size=0;
        for(const [digest,value] of [...originals].reverse()){
          if(!(value instanceof Blob))size+=value.byteLength;
          if(size>192*1024*1024)originals.delete(digest);
        }
      }
    }
    async function ingest(input,token,profile) {
      fresh(token);ok(!readOnly(),"changed");
      const src={...input};
      if(src.file) {
        ok(src.file.size<=128*1024*1024,"limit");
        src.bytes=new Uint8Array(await src.file.arrayBuffer());
      }
      if(src.bytes) {
        src.bytes=new Uint8Array(src.bytes);
        ok(src.bytes.length<=128*1024*1024,"limit");
        const digest=await hash(src.bytes);
        ok(!src.sha256 || src.sha256===digest,"digest");
        src.sha256=digest;
      }
      ok(digest(src.sha256));
      const signature=JSON.stringify([src.name,src.revision || "",src.sha256]);
      const data=profile || await normalize();
      fresh(token);
      if(!data || !(data.ClassRules?.length || data.masks?.size)) {
        if(src.file)delete src.bytes;
        ok(pending.size<2000 || pending.has(signature),"limit");
        const total=[...pending.values()].reduce((n,r)=>n+(r.bytes?.byteLength || 0),0);
        ok(total+(src.bytes?.byteLength || 0)<=256*1024*1024,"limit");
        pending.set(signature,src);label();announce(t("noRules"),true);
        return current();
      }
      const standard=prepare(data).standard;
      const existing=current()?.documents.find(d=>key(d)===key({...src,revision:String(src.revision||""),standard}));
      if(existing){cache(existing,src);pending.delete(signature);label();return current();}
      if(!src.locations)src.locations=await (opts.extract || global.EDWallReadPDF)(src.bytes);
      fresh(token);
      const nextReport=scan({...src,origin:opts.module,project:app() || current()?.project || standard.project,standard:data});
      await store(combine(current(),nextReport),token);
      cache(nextReport.documents[0],src);
      pending.delete(signature);label();
      if(dialog.open && !viewing)list();
      return current();
    }


    async function processBatch(inputs,token,data) {
      fresh(token);
      issues=[];lastCount=0;
      for(const src of inputs){
        fresh(token);
        try {
          await ingest(src,token,data);lastCount++;
        } catch(error) {
          fresh(token);issues.push(src.name+" · "+errorText(error));
        }
        if(dialog.open)announce(t("reading")+" "+lastCount+" / "+inputs.length);
      }
      label();
      if(dialog.open && !viewing)list();
      return current();
    }
    function applyStandard(data) {
      return enqueue(async token=>{
        const info=prepare(data);
        fresh(token);
        loaded=data;
        // A fresh publication can complete pending documents. Prior issues
        // remain attached to the exact publication used for that revision.
        const batch=Array.from(pending.values());
        if(batch.length)await processBatch(batch,token,data);
        if(dialog.open && !viewing)list();
        return info.standard;
      });
    }
    function stop(){
      clearTimeout(timer);timer=null;next=0;
    }
    async function collect(handle,prefix,files,depth=0) {
      ok(depth<40 && files.length<=2000,"limit");
      for await (const entry of handle.values()){
        ok(files.length<2000,"limit");
        const name=prefix+entry.name;
        if(entry.kind==="directory")await collect(entry,name+"/",files,depth+1);
        else if(/\.pdf$/i.test(name))files.push({name,handle:entry});
      }
    }
    function checkFolder() {
      const dir=folder;
      return enqueue(async token=>{
        ok(dir && dir===folder,"changed");
        const files=[];
        await collect(dir,dir.name+"/",files);
        fresh(token);ok(dir===folder,"changed");
        const data=await normalize();
        const publication=data && (data.ClassRules || data.masks) ? prepare(data).standard.package:"";
        lastCount=0;issues=[];
        for (const entry of files){
          fresh(token);ok(dir===folder,"changed");
          try {
            const file=await entry.handle.getFile();
            // Read the content, not just the timestamp. A replaced drawing
            // can keep both the old length and modification time.
            ok(file.size<=128*1024*1024,"limit");
            const bytes=new Uint8Array(await file.arrayBuffer());
            const sha256=await hash(bytes);
            fresh(token);
            if(known.get(entry.name)!==sha256+":"+publication) {
              await ingest({name:entry.name,sha256,revision:"",bytes},token,data);
              known.set(entry.name,sha256+":"+publication);
            }
            lastCount++;
          }catch(e){fresh(token);issues.push(entry.name+" · "+errorText(e));}
        }
        fresh(token);label();
        if(dialog.open && !viewing)list();
        return lastCount;
      });
    }
    function schedule(){
      stop();
      const delay=minutes*60000;
      next=Date.now()+delay;
      const token=epoch();
      timer=setTimeout(async()=>{
        const id=timer;
        try {
          fresh(token);
          await checkFolder();
          if(timer===id){ schedule(); if(dialog.open && !viewing)list(); }
        } catch {
          if(timer===id){stop();issues=[t("paused")];label();announce(t("paused"),true);}
        }
      },delay);
    }
    function clear(){
      version++;generation++;stop();
      folder=null;loaded=null;report=null;query="";filter="all";start=lastCount=0;
      issues=[];known.clear();pending.clear();originals.clear();
      dialog.close();content.replaceChildren();announce("");label();
    }
    function task(fn) {
      return async()=>{
        const id=version;
        try {
          announce(t("processing"));
          await fn();
          if(id===version && !viewing)list();
        } catch(e){
          if(id===version && e.name!=="AbortError")announce(errorText(e),true);
          else if(id===version)announce("");
        }
      };
    }
    function choose(key,accept,multiple,fn,cls) {
      const input=el("input");input.type="file";input.hidden=true;
      input.accept=accept;input.multiple=multiple;
      const picker=button(key,()=>input.click(),cls);
      input.onchange=()=>{
        const files=Array.from(input.files);input.value="";
        if(files.length)task(()=>fn(files))();
      };
      const span=el("span");span.append(picker,input);
      return span;
    }
    function download(name,value) {
      const a=el("a");
      a.download=name;
      a.href=URL.createObjectURL(new Blob([value],{type:name.endsWith(".csv")?"text/csv;charset=utf-8":"application/json"}));
      shadow.append(a);a.click();a.remove();
      setTimeout(()=>URL.revokeObjectURL(a.href),30000);
    }
    function reviewForm(d,i){
      viewing=true;
      const snapshot=current();
      const doc=snapshot.documents[d],item=doc.items[i];
      const form=el("form");
      function field(name,type,cap) {
        const label=el("label",t(name)),input=el(type);
        input.maxLength=cap;label.append(input);form.append(label);
        return input;
      }
      content.replaceChildren(button("back",list),el("h3",item.tag+" · "+doc.name+" · "+t("page")+" "+item.page),
        el("p",t(item.kind),item.kind==="near"?"warn":"ok"),el("p",item.fragment));
      for (const c of item.classes)content.append(el("p",c.code+" · "+c.name+" · "+c.expression));
      for(const r of item.reviews)content.append(el("h3",t(r.action)+" · "+r.author+" · "+r.at),el("p",[r.note,r.suggestion].filter(Boolean).join(" → ")));
      if(opts.module==="Audit" && !readOnly()){
        const action=field("review","select",0);
        for(const code of ["comment","correct","confirm","reject"]){
          const option=el("option",t(code));option.value=code;action.append(option);
        }
        const author=field("author","input",512),note=field("comment","textarea",4096),suggestion=field("suggestion","input",128);
        author.required=note.required=true;
        suggestion.parentElement.hidden=true;
        action.onchange=()=>{suggestion.required=action.value==="correct";suggestion.parentElement.hidden=!suggestion.required;};
        const submit=el("button",t("save"),"active");submit.type="submit";form.append(submit);
        form.onsubmit=e=>{
          e.preventDefault();
          task(async()=>{
            const record={action:action.value,at:new Date().toISOString(),author:author.value.trim(),
              note:note.value.trim(),suggestion:suggestion.required?suggestion.value.trim():""};
            await enqueue(async token=>{
              ok(JSON.stringify(snapshot)===JSON.stringify(current()),"changed");
              await store(review(snapshot,d,i,record),token);
            });
            list();
          })();
        };
        content.append(form);
      }else content.append(el("p",t("openAudit")));
      dialog.scrollTop=0;
    }
    async function preview(doc,item){
      const token=epoch(),turn=++generation;
      viewing=true;
      const original=originals.get(doc.sha256);
      content.replaceChildren(button("back",list),el("h3",doc.name+" · "+t("page")+" "+item.page+" · "+item.tag));
      dialog.scrollTop=0;
      if(!original) {
        announce("");
        content.append(choose("source",".pdf",false,async([file])=>{
          ok(file.size<=128*1024*1024,"limit");
          const sha=await hash(await file.arrayBuffer());
          fresh(token);ok(sha===doc.sha256,"digest");
          originals.set(sha,file);
          await preview(doc,item);
        }));
        return;
      }
      const bytes=original instanceof Blob ? new Uint8Array(await original.arrayBuffer()) : original;
      ok(await hash(bytes)===doc.sha256,"digest");
      const {image,marks,text}=await global.EDWallReadPDF(bytes,item.page);
      if(turn!==generation || !dialog.open){image.close();return;}
      fresh(token);
      const canvas=el("canvas");
      canvas.width=image.width;canvas.height=image.height;
      const ctx=canvas.getContext("2d",{willReadFrequently:true});
      ctx.fillStyle="#fff";
      ctx.fillRect(0,0,canvas.width,canvas.height);
      ctx.drawImage(image,0,0);
      // Flush the transferred bitmap before releasing the worker resource.
      ctx.getImageData(0,0,1,1);
      image.close();
      const sheet=el("div",null,"sheet");sheet.tabIndex=0;sheet.append(canvas);
      const onPage=doc.items.filter(row=>row.page===item.page);
      const targets=[];
      let cursor=0;
      for(const m of marks){
        while(cursor<onPage.length && onPage[cursor].offset+onPage[cursor].tag.length<=m.at)cursor++;
        for(let i=cursor;i<onPage.length && onPage[i].offset<m.at+m.length;i++){
          const r=onPage[i],end=r.offset+r.tag.length;
          if(end<=m.at || text.slice(r.offset,end)!==r.tag)continue;
          const x=Math.max(0,r.offset-m.at),len=Math.min(m.length,end-m.at)-x;
          // Use proportional advances calibrated to the PDF run width.
          // This also works for rotated labels and multi-run matches.
          ctx.font="100px Arial, sans-serif";
          const line=text.slice(m.at,m.at+m.length);
          const total=ctx.measureText(line).width;
          const pos=k=>total?ctx.measureText(line.slice(0,k)).width*m.width/total:k*m.width/m.length;
          const left=pos(x),width=Math.max(3,pos(x+len)-left);
          const top=-m.height*m.ascent;
          ctx.save();ctx.translate(m.x,m.y);ctx.rotate(m.angle);
          ctx.fillStyle=r===item?"#ffbd0080":r.kind==="exact"?"#26b78c52":"#ef695857";
          ctx.fillRect(left-1,top-1,width+2,m.height+2);
          if(r===item){
            ctx.strokeStyle="#a04004";ctx.lineWidth=2;ctx.strokeRect(left-2,top-2,width+4,m.height+4);
            targets.push({x:m.x+(left+width/2)*Math.cos(m.angle),y:m.y+(left+width/2)*Math.sin(m.angle)});
          }
          ctx.restore();
        }
      }
      ok(targets.length,"changed");
      canvas.setAttribute("aria-label",item.fragment);
      const focus=()=>{const hit=targets[0];sheet.scrollLeft=hit.x*canvas.clientWidth/canvas.width-sheet.clientWidth/2;
        sheet.scrollTop=hit.y*canvas.clientHeight/canvas.height-sheet.clientHeight/2;};
      content.append(bar(button("zoom",()=>{canvas.classList.add("zoom");focus();}),
        button("fit",()=>{canvas.classList.remove("zoom");focus();}),el("span",t(item.kind))),
        sheet,el("p",item.fragment));
      announce("");focus();
    }


    function list(){
      generation++;viewing=false;dialog.scrollTop=0;
      const state=current();
      announce(issues.length?t("failed")+": "+issues.length:pending.size?t("noRules"):"",!!issues.length);
      const tools=bar();
      content.replaceChildren(tools);
      if(!readOnly()){
        tools.append(choose("standard",".xlsx,.zip",false,async([file])=>applyStandard(await publication(file))),
          choose("pdf",".pdf",true,files=>enqueue(token=>processBatch(files.map(file=>({file,name:file.name})),token)),"active"),
          choose("import",".json",false,([file])=>enqueue(async token=>{
            ok(file.size<=128*1024*1024,"limit");
            const data=await unpack(JSON.parse(await file.text()));
            fresh(token);await store(combine(current(),data),token);
          })));
        if(global.showDirectoryPicker){
          tools.append(button("directory",task(async()=>{
            const token=epoch(),dir=await global.showDirectoryPicker({mode:"read"});
            fresh(token);stop();folder=dir;known.clear();await checkFolder();
          })));
        } else {
          const dir=choose("directory",".pdf",true,files=>enqueue(token=>processBatch(
            files.filter(f=>/\.pdf$/i.test(f.name)).map(file=>({file,name:file.webkitRelativePath || file.name})),token)));
          dir.querySelector("input").webkitdirectory=true;tools.append(dir);
        }
      }
      if(loaded){
        const data=prepare(loaded).standard;
        const caption=el("p","Standard · "+data.revision);
        caption.title=data.project;content.append(caption);
      } else if(!state && !pending.size)content.append(el("p",t("noRules")));
      if(folder){
        const interval=el("input");
        interval.type="number";interval.min="1";interval.max="1440";interval.value=minutes;interval.disabled=!!timer;
        interval.setAttribute("aria-label",t("minutes"));
        content.append(el("strong",folder.name+" · "+t("scan")+": "+lastCount),el("p",t("folderHelp")),
          bar(button("again",task(checkFolder)),el("span",t("minutes")),interval,
            button(timer?"stop":"schedule",()=>{
              if(timer)stop();
              else {if(!interval.reportValidity() || !interval.value)return;minutes=Number(interval.value);schedule();}
              list();
            })));
        if(timer)content.append(el("p",t("running")+" · "+t("next")+" "+new Date(next).toLocaleTimeString()));
      }
      for (const issue of issues)content.append(el("p",issue,"warn"));
      if(!state?.documents.length)return;
      content.append(el("h3",t("project")+" · "+displayProject(state.project)));
      const actions=bar(button("export",task(async()=>{
        const token=epoch(),body=await pack(state);
        fresh(token);download(ru()?"Проверка тегов PDF.json":"PDF tag review.json",JSON.stringify(body));
      })),button("csv",()=>download(ru()?"Проверка тегов PDF.csv":"PDF tag review.csv",csv(state,ru()))));
      if(opts.onLinks && !readOnly())actions.append(button("links",async()=>{
        try {await opts.onLinks(toLinks(state,opts.module));announce(t("linkSaved"));}
        catch(e){announce(errorText(e),true);}
      }));
      content.append(actions);
      const documents=el("details");
      documents.append(el("summary",t("document")+" · "+state.documents.length));
      let count=0,near=0;
      const all=[];
      state.documents.forEach((doc,d)=>{
        const warnings=[];
        if (doc.unreadable.length)warnings.push(t("unreadable")+": "+doc.unreadable.join(", "));
        if (doc.unsupported.length)warnings.push(t("unsupported")+": "+doc.unsupported.join(", "));
        if(warnings.length)content.append(el("p",doc.name+" · "+warnings.join(" · "),"warn"));
        const stats=[doc.name,doc.revision,"Standard "+doc.standard.revision,
          doc.items.length || (warnings.length?"—":t("unmatched")),doc.sha256];
        documents.append(el("p",stats.filter(Boolean).join(" · ")));
        doc.items.forEach((row,i)=>{all.push({doc,row,d,i});count++;if(row.kind==="near")near++;});
      });
      content.append(documents,el("strong",t("matches")+": "+(count-near)+" · "+t("deviations")+": "+near));
      const input=el("input");input.type="search";input.placeholder=t("filter");input.value=query;
      input.setAttribute("aria-label",t("filter"));
      const chooseStatus=el("select");chooseStatus.setAttribute("aria-label",t("review"));
      for(const [id,title] of [["all","all"],["exact","matches"],["near","deviations"],["status","status"],["reviewed","reviewed"]]){
        const option=el("option",t(title));option.value=id;chooseStatus.append(option);
      }
      chooseStatus.value=filter;
      const pager=bar(),entries=el("div");
      content.append(bar(input,chooseStatus),pager,entries);
      function draw() {
        const value=query.toLowerCase();
        const found=all.filter(({doc,row})=>{
          const decided=row.reviews.some(r=>r.action!=="comment");
          return (filter==="all" || row.kind===filter || (filter==="status" && !decided) ||
            (filter==="reviewed" && decided)) && (!value || [doc.name,row.tag,...row.classes.flatMap(c=>[c.code,c.name])]
              .some(v=>v.toLowerCase().includes(value)));
        });
        if(start>=found.length)start=0;
        pager.replaceChildren(el("small",found.length?(start+1)+"–"+Math.min(start+25,found.length)+" / "+found.length:t("empty")));
        if(start>0)pager.append(button("back",()=>{start-=25;draw();}));
        if(start+25<found.length)pager.append(button("more",()=>{start+=25;draw();}));
        entries.replaceChildren();
        for(const {doc,row,d,i} of found.slice(start,start+25)) {
          const article=el("article"),name=el("div"),rule=el("div");
          name.append(el("strong",row.tag),el("p",[doc.name,doc.revision,t("page")+" "+row.page].filter(Boolean).join(" · ")));
          rule.append(el("p",t(row.kind),row.kind==="near"?"warn":"ok"));
          for(const c of row.classes)rule.append(el("p",c.code+" · "+c.name+" · "+c.expression));
          const last=row.reviews.at(-1);
          if(last)rule.append(el("strong",t(last.action)+" · "+last.author),el("p",last.note),el("p",last.suggestion));
          article.append(name,rule,bar(button("view",task(()=>preview(doc,row))),button("review",()=>reviewForm(d,i))));
          entries.append(article);
        }
      }
      input.oninput=()=>{query=input.value;start=0;draw();};
      chooseStatus.onchange=()=>{filter=chooseStatus.value;start=0;draw();};
      draw();
    }
    function show() {
      dialog.setAttribute("aria-label",t("report"));
      dialog.lang=ru()?"ru":"en";
      dialog.classList.toggle("dark",document.documentElement.dataset.theme==="dark" ||
        document.documentElement.classList.contains("dark"));
      header.replaceChildren(el("h2",t("report")),button("close",()=>dialog.close()));
      footer.textContent=(opts.module==="Audit"?"":t("openAudit")+" ")+t("local");
      if(!dialog.open)dialog.showModal();
      list();
    }
    dialog.addEventListener("close",()=>{if(!dialog.open){generation++;viewing=false;content.replaceChildren();}});
    function refresh(){label();if(dialog.open)show();}
    function destroy(){clear();launcher.remove();shell.remove();}
    label();
    return {show,refresh,destroy,applyStandard,clear,current,checkFolder,scan:src=>enqueue(token=>ingest(src,token))};
  }
  global.EDWallPDF=Object.freeze({scan,prepare,validate,combine,review,pack,unpack,toLinks,publication,csv,mount});
})(globalThis);
