// A file journal belongs to one Hub project revision. It never changes a module database.
const LocalRecords = (() => {
  const digest = x => typeof x === "string" && /^[a-f0-9]{64}$/.test(x);
  const time = x => typeof x === "string" && Number.isFinite(Date.parse(x)) && new Date(x).toISOString() === x;
  const exact = (v, keys) => v && typeof v === "object" && !Array.isArray(v) &&
    Object.keys(v).length === keys.length && keys.every(k=>Object.hasOwn(v,k));
  function check(ok, code = "invalid") {
    if (!ok) throw new Error(code);
  }
  function create(data) {
    return {format:"edwall.hub.journal.v1",project:data.project.id,revision:data.project.revision,entries:[],baselines:[]};
  }
  function receipt(book,entry,r) {
    check(exact(r,["format","project","revision","operation","from","to","version","sha256","status","person","reply","at"]) &&
      r.format === "edwall.hub.receipt.v1" && r.project === book.project && r.revision === book.revision &&
      r.operation === entry.id && r.sha256 === entry.sha256 && r.version === entry.version &&
      r.from === entry.from && r.to === entry.to && validText(r.person) && validText(r.reply) &&
      ["received","returned"].includes(r.status) && time(r.at) && r.at >= entry.at, "wrongReceipt");
    check(!entry.response || Object.keys(r).every(k=>entry.response[k] === r[k]), "conflict");
  }
  function verify(book,data) {
    check(exact(book,["format","project","revision","entries","baselines"]) &&
      book.format === "edwall.hub.journal.v1" && book.project===data.project.id && book.revision===data.project.revision &&
      Array.isArray(book.entries) && book.entries.length<=1000 && Array.isArray(book.baselines) && book.baselines.length<=100);
    const entries = new Map(),versions = new Set(),names = new Set();
    for (const e of book.entries) {
      check(exact(e,["id","from","to","version","sha256","filename","size","owner","note","at","response"]) &&
        moduleIds.has(e.from) && moduleIds.has(e.to) && e.from !== e.to && digest(e.sha256) &&
        typeof e.id==="string" && /^[a-f0-9]{32}$/.test(e.id) && !entries.has(e.id) && time(e.at) &&
        Number.isSafeInteger(e.size) && e.size>0 && e.size<=128*1024*1024 &&
        [e.version,e.filename,e.owner,e.note].every(validText));
      const key=JSON.stringify([e.from,e.to,e.version,e.filename]);
      check(!versions.has(key),"duplicateTransfer");
      versions.add(key);entries.set(e.id,e);
      if (e.response!==null) receipt(book,e,e.response);
    }
    for(const s of book.baselines) {
      check(exact(s,["name","at","items"]) && validText(s.name) && !names.has(s.name) && time(s.at) &&
        Array.isArray(s.items) && s.items.length>0 && s.items.length<=1000);
      names.add(s.name);
      const ids=new Set();
      for(const item of s.items) {
        const e=entries.get(item.id);
        check(exact(item,["id","sha256","version","status"]) && e && !ids.has(item.id) &&
          e.sha256===item.sha256 && item.version===e.version && s.at>=e.at &&
          (item.status==="pending" ||
           (item.status===e.response?.status && e.response.at<=s.at)));
        ids.add(item.id);
      }
    }
    return book;
  }
  function add(book,data,entry) {
    return verify({...book,entries:[...book.entries,entry]},data);
  }
  function respond(book,data,entry,response) {
    check(book.entries.includes(entry),"changed");
    receipt(book,entry,response);
    return verify({...book,entries:book.entries.map(e=>e===entry ? {...e,response}:e)},data);
  }
  function snapshot(book,data,name,at) {
    check(validText(name) && book.entries.length && !book.baselines.some(b=>b.name===name),"nameSnapshot");
    const items=book.entries.map(({id,sha256,version,response})=>({id,sha256,version,status:response?.status||"pending"}));
    return verify({...book,baselines:[...book.baselines,{name,at,items}]},data);
  }
  return {create,verify,add,respond,snapshot,check};
})();
