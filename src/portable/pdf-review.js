// Offline text, scanned drawings and engineering review. Nothing in a Standard export is executable.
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
      ok(exact(doc,["name","revision","sha256","standard","pages","unreadable","unsupported","items","origin",...(doc.inspection?["inspection"]:[])]));
      ok(["Audit","Handover","Hub"].includes(doc.origin));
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
        ok(exact(row,["tag","kind","page","offset","fragment","classes","reviews",...(row.box?["box","method"]:[]),...(row.recognition?["recognition"]:[]),...(row.alternative?["alternative"]:[]),...(row.literal?["literal"]:[]),...(row.bounds?["bounds"]:[]),...(row.rescan?["rescan"]:[])]));
        ok(field(row.tag,128) && ["exact","near"].includes(row.kind) && Number.isInteger(row.page) &&
          row.page>=1 && row.page<=doc.pages && Number.isInteger(row.offset) && row.offset>=0 && row.offset<=2000000 &&
          field(row.fragment,400) && row.fragment.includes(row.tag));
        if(row.alternative)ok(!row.box&&field(row.alternative,128)&&row.alternative!==row.tag);
        if(row.bounds)ok(!row.box&&!row.method&&validRect(row.bounds));
        if(row.literal)ok(row.method==="ocr"&&field(row.literal,128)&&row.tag!==row.literal&&
          row.fragment.includes(row.literal)&&row.tag===latinTag(row.literal));
        if(row.rescan){
          const r=row.rescan;
          ok(row.method==="ocr"&&row.recognition&&row.kind==="exact"&&!row.literal&&
            exact(r,["first","value","readings"])&&field(r.first,128)&&r.first!==row.tag&&
            row.fragment.includes(r.first)&&r.value===row.tag&&Array.isArray(r.readings)&&r.readings.length===2&&
            r.readings[0]?.height!==r.readings[1]?.height&&r.readings.every(x=>
              exact(x,["height","score"])&&[20,24,28].includes(x.height)&&Number.isInteger(x.score)&&x.score>=0&&x.score<=100));
        }
        if(row.recognition){
          const rec=row.recognition;
          ok(row.method==="ocr"&&exact(rec,["score","turn","joined","hybrid"])&&[0,90,270].includes(rec.turn)&&
            typeof rec.joined==="boolean"&&typeof rec.hybrid==="boolean"&&
            (rec.score===null||Number.isInteger(rec.score)&&rec.score>=0&&rec.score<=100));
        }
        if(row.box)ok(validRect(row.box)&&["manual","ocr"].includes(row.method));
        const where = row.page+":"+row.offset;
        ok(!places.has(where));places.add(where);
        ok(Array.isArray(row.classes) && row.classes.length && row.classes.length<=5000 &&
          row.classes.every(c=>exact(c,["id","code","name","expression","case_sensitive"]) && Object.values(c).every(v=>field(v))));
        ok(Array.isArray(row.reviews) && row.reviews.length<=1000 && row.reviews.every(r=>
          exact(r,["author","at","action","note","suggestion"]) && ["comment","confirm","reject","correct"].includes(r.action) &&
          field(r.author) && field(r.note,4096) && field(r.suggestion,128,r.action!=="correct") &&
          field(r.at,64) && Number.isFinite(Date.parse(r.at))));
      }
      if(doc.inspection)validateInspection(doc);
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
      const facts=d=>JSON.stringify({...d,origin:null,inspection:null,items:d.items.filter(r=>r.method!=="manual").map(({reviews,...r})=>r)});
      const longer=prior.items.length>=doc.items.length?prior:doc;
      ok(facts(doc)===facts(prior),"conflict");
      const leftMeta=prior.inspection,rightMeta=doc.inspection;
      for(const k of ["number","issue","sequence"])
        ok(!leftMeta?.[k]||!rightMeta?.[k]||leftMeta[k]===rightMeta[k],"conflict");
      if(prior.inspection?.at||doc.inspection?.at){
        const locked=prior.inspection?.at?prior:doc,other=locked===prior?doc:prior;
        ok(other.items.length<=locked.items.length&&(!other.inspection?.at||JSON.stringify(locked)===JSON.stringify(other)),"conflict");
        ok(other.items.every((r,i)=>r.tag===locked.items[i].tag&&r.reviews.every((v,j)=>JSON.stringify(v)===JSON.stringify(locked.items[i].reviews[j]))),"conflict");
        docs.set(key(doc),locked);continue;
      }
      const items=longer.items.map((row,i)=>{
        if(!prior.items[i]||!doc.items[i])return row;
        ok(prior.items[i].tag===doc.items[i].tag&&JSON.stringify(prior.items[i].box)===JSON.stringify(doc.items[i].box),"conflict");
        const left=prior.items[i].reviews,right=doc.items[i].reviews;
        ok(left.slice(0,right.length).every((r,j)=>JSON.stringify(right[j])===JSON.stringify(r)),"conflict");
        return left.length>=right.length ? prior.items[i] : doc.items[i];
      });
      const meta=prior.inspection&&doc.inspection?{inspection:{...longer.inspection,
        ...(leftMeta.number||rightMeta.number?{number:leftMeta.number||rightMeta.number,
          issue:leftMeta.issue||rightMeta.issue||""}:{}),
        ...(leftMeta.sequence||rightMeta.sequence?{sequence:leftMeta.sequence||rightMeta.sequence}:{}),
        seen:[...new Set([...prior.inspection.seen,...doc.inspection.seen])],
        masks:[...new Set([...prior.inspection.masks,...doc.inspection.masks])],
        reviewer:doc.inspection.reviewer||prior.inspection.reviewer,comment:doc.inspection.comment||prior.inspection.comment}}:{};
      docs.set(key(doc),{...longer,items,...meta});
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
    const fixed=sequence.findIndex(step=>step.optional);
    return {min,max:sequence.length,sequence,
      tailOnly:fixed===-1 || sequence.slice(fixed).every(step=>step.optional)&&
        sequence.slice(fixed).every(step=>step.re===sequence[fixed].re)};
  }
  function exactWord(word,machine) {
    if(word.length<machine.min||word.length>machine.max)return false;
    if(!machine.tailOnly)return distance(word,machine,0)===0;
    return word.every((c,i)=>machine.sequence[i].re.test(c));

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
  // Extraction patterns only identify candidates. They never grant Standard compliance.
  const finalDecision = row => row.reviews.findLast(r=>r.action!=="comment");
  const conforms = (tag,ref) => {
    const machine=compile(ref);
    return !!machine && distance([...tag],machine,0)===0;
  };
  function pattern(tag) {
    return [...tag].map(c=>/\d/.test(c)?"[0-9]":/[A-Z]/.test(c)?"[A-Z]":
      /[a-z]/.test(c)?"[a-z]":/[А-ЯЁ]/.test(c)?"[А-ЯЁ]":/[а-яё]/.test(c)?"[а-яё]":c==="."?"\\.":c)
      .join("").replace(/(\[[^\]]+\])(?:\1)+/g,(s,a)=>a+"{"+s.length/a.length+"}");
  }
  function learnedRef(expression) {
    return {id:"candidate",code:"—",name:"—",expression,case_sensitive:"true"};
  }
  const pageSet=(arr,d)=>Array.isArray(arr)&&arr.length<=d.pages&&new Set(arr).size===arr.length&&
    arr.every(n=>Number.isInteger(n)&&n>=1&&n<=d.pages);
  const validRect = rect => Array.isArray(rect) && rect.length===4 &&
    rect.every(v=>Number.isFinite(v) && v>=0 && v<=1) && rect[2]>0 && rect[3]>0 &&
    rect[0]+rect[2]<=1.00001 && rect[1]+rect[3]<=1.00001;
  // Coordinates are fractions of the unrotated sheet, measured from top left.
  // Preserve the text layer and the actual OCR token independently of the mask.
  function readingRisks(row,tr){
    const token=row.rescan?.first||row.literal||row.tag, rect=row.box||row.bounds, rec=row.recognition;
    const risks=[];
    if(/\p{Script=Cyrillic}/u.test(token)&&/\p{Script=Latin}/u.test(token))
      risks.push(tr("Mixed Cyrillic and Latin","Смешение кириллицы и латиницы"));
    else if(row.literal)risks.push(tr("Converted to Latin","Перевод в латиницу"));
    if(row.rescan)risks.push(tr("OCR readings differ","Чтения OCR различаются"));
    if(row.method==="ocr"&&row.kind==="near")
      risks.push(tr("Uncertain OCR reading","Спорное чтение OCR"));
    if(rec?.joined||/-[ \t]+\d/.test(token))risks.push(tr("Split label","Разрыв обозначения"));
    if(rect && (rect[0]<.001||rect[1]<.001||rect[0]+rect[2]>.999||rect[1]+rect[3]>.999))
      risks.push(tr("Check sheet edge","Проверить край листа"));
    if(rec&&(rec.score===null||rec.score<70))risks.push(tr("Low confidence","Низкая уверенность"));
    if(row.alternative)risks.push(tr("Different OCR reading","Расхождение с OCR"));
    return risks;
  }
  const needsOriginal=row=>readingRisks(row,en=>en).length>0;
  function positionNote(row,tr){
    const rect=row.box||row.bounds;
    const parts=rect?rect.map(n=>(100*n).toFixed(2)+"%"):[];
    const place=rect?"X "+parts[0]+"  Y "+parts[1]+"  "+parts[2]+" × "+parts[3]:
      tr("Text offset ","Смещение в тексте ")+row.offset;
    const first=row.rescan?.first||row.literal;
    return [place,first?first+" → "+row.tag:"",...readingRisks(row,tr)].filter(Boolean).join(" · ");
  }
  function validateInspection(d) {
    const a=d.inspection;
    ok(exact(a,["reviewer","comment","at","seen","ocr","masks","rules",...("number" in a?["number","issue"]:[]),...("sequence" in a?["sequence"]:[]),...("extraction" in a?["extraction"]:[])]));
    if("sequence" in a)ok(typeof a.sequence==="string"&&(!a.sequence||/^[1-9][0-9]{0,8}$/.test(a.sequence)),"orderError");
    if("number" in a)ok(field(a.number)&&field(a.issue,512,true)&&!/[\t\r\n]/.test(a.issue+a.number));
    ok(field(a.reviewer,512,true) && field(a.comment,4096,true) &&
      (a.at==="" || (field(a.at,64)&&Number.isFinite(Date.parse(a.at)))) &&
      pageSet(a.seen,d) && pageSet(a.ocr,d));
    ok(Array.isArray(a.rules) && a.rules.length<=5000 && a.rules.every(c=>
      exact(c,["id","code","name","expression","case_sensitive"])&&Object.values(c).every(v=>field(v))&&compile(c)));
    ok(Array.isArray(a.masks)&&a.masks.length<=150000 && a.masks.every(s=>!!compile(learnedRef(s))));
    if("extraction" in a){
      ok(exact(a.extraction,["applied","pending","skipped"]));
      const distinct=new Set();
      for(const list of Object.values(a.extraction)){
        ok(Array.isArray(list)&&list.length<=150000);
        for(const expr of list){
          ok(field(expr,240)&&!distinct.has(expr));
          distinct.add(expr);
        }
      }
    }
    if(a.at) ok(a.reviewer.trim() && a.seen.length===d.pages && d.items.every(resolved),"unfinished");
  }
  function resolved(row) {
    const decision=finalDecision(row);
    if(!decision || !decision.note.trim() || !decision.author.trim()) return false;
    if(decision.action==="reject")return true;
    if(decision.action==="correct")return decision.suggestion!==row.tag &&
      row.classes.some(c=>c.id!=="candidate" && conforms(decision.suggestion,c));
    return row.kind==="exact" && row.classes.some(c=>c.id!=="candidate" && conforms(row.tag,c));
  }
  function checkedRegistry(report,module="Audit"){
    validate(report);
    const docs=report.documents.filter(d=>d.inspection?.at).map(d=>({...d,items:d.items.filter(
      r=>resolved(r)&&finalDecision(r).action==="confirm"&&r.kind==="exact")}));
    return toLinks({...report,documents:docs},module);
  }
  function identify(tag,refs,expression) {
    const valid=refs.filter(c=>conforms(tag,c));
    if(valid.length)return {kind:"exact",classes:valid};
    let best=Infinity,classes=[];
    for(const ref of refs) {
      const score=distance([...tag],compile(ref),Math.min(5,best));
      if(score>5 || score>best)continue;
      if(score<best){classes=[];best=score;}
      classes.push(ref);
    }
    return {kind:"near",classes:classes.length?classes:[learnedRef(expression)]};
  }
  function manual(report,index,page,box,tag,mask) {
    const d=report.documents[index], a=d.inspection;
    ok(!a.at && validRect(box) && /^[\p{N}\p{L}_.:\/-]{1,128}$/u.test(tag),"invalid");
    ok(conforms(tag,learnedRef(mask)),"badMask");
    const candidates=identify(tag,a.rules,mask);
    const offset=2000000-d.items.filter(r=>r.method==="manual").length;
    const items=d.items.concat({tag,page,offset,fragment:tag,box,method:"manual",...candidates,reviews:[]});
    const masks=[...new Set([...a.masks,mask])];
    return replaceDoc(report,index,{...d,items,inspection:{...a,masks,seen:a.seen.filter(p=>p!==page)}});
  }
  function replaceDoc(report,index,doc){
    const documents=report.documents.slice();
    documents[index]=doc;
    return validate({...report,documents});
  }
  function update(report,index,fields){
    const doc=report.documents[index];
    ok(doc.inspection && !doc.inspection.at,"changed");
    if(doc.items.some(r=>r.reviews.length)){
      for(const name of ["issue","number"])if(doc.inspection[name] && Object.hasOwn(fields,name))
        ok(fields[name]===doc.inspection[name],"conflict");
    }
    return replaceDoc(report,index,{...doc,inspection:{...doc.inspection,...fields}});
  }
  // Dated rules apply only to the exact document revision selected by the reviewer.
  function rangeReview(policy,rows,project) {
    const day=s=>typeof s==="string" && /^\d{4}-\d\d-\d\d$/.test(s) &&
      Number.isFinite(Date.parse(s)) && new Date(s).toISOString().slice(0,10)===s;
    ok(policy?.schema==="edwall.standard.range/1" && policy.purpose==="E02" &&
      policy.recipient==="Audit" && policy.projectId===project && project &&
      Number.isInteger(policy.digits) && policy.digits>=1 && policy.digits<=12 &&
      Object.keys(policy.sources).length && Object.values(policy.sources).every(h=>/^[a-f0-9]{64}$/.test(h)) &&
      Array.isArray(rows) && rows.length && rows.length<=100000,"standard");
    const ranges=new Map(), dates=new Set(), revisions=new Set(), collisions=[];
    ok(policy.ranges.length && policy.ranges.length<=1000 && policy.versions.length,"standard");
    for (const r of policy.ranges) {
      ok(!ranges.has(r.id) && r.id && r.recipient && r.decision && r.code && day(r.effective) &&
        ["issued","requested"].includes(r.status) && Object.hasOwn(policy.pbs,r.prefix) &&
        policy.pbs[r.prefix].join("-")===r.prefix && Number.isInteger(r.start) && Number.isInteger(r.end) &&
        r.start>0 && r.end>=r.start && r.end<10**policy.digits,"standard");
      for(const other of ranges.values()){
        const start=Math.max(other.start,r.start),end=Math.min(other.end,r.end);
        if(r.code===other.code&&r.prefix===other.prefix&&end>=start)
          collisions.push({left:other.id,right:r.id,start,end,count:end-start+1});
      }
      ranges.set(r.id,r);
    }
    const versions=policy.versions.slice().sort((a,b)=>b.effective.localeCompare(a.effective));
    for(const rule of versions){
      ok(day(rule.effective)&&!dates.has(rule.effective)&&rule.revision&&!revisions.has(rule.revision)&&
         rule.dn.length&&rule.classId&&rule.propertyId&&rule.unit&&rule.ranges.length&&rule.ranges.every(id=>{
           const r=ranges.get(id);
           return r?.status==="issued"&&r.code===rule.code&&r.effective<=rule.effective;
         }),"standard");
      dates.add(rule.effective);revisions.add(rule.revision);
    }
    const count=new Map(), ids=new Set();
    const key=r=>JSON.stringify([r.projectId,r.document,r.documentRevision,r.tag]);
    for(const r of rows){
      const id=JSON.stringify([r.projectId,r.document,r.documentRevision,r.line]);
      ok(!ids.has(id)&&day(r.date)&&field(r.document)&&field(r.documentRevision)&&field(r.line)&&
        field(r.tag)&&field(r.source)&&field(r.delivery),"standard");
      ids.add(id);count.set(key(r),(count.get(key(r))||0)+1);
    }
    const results=rows.map(row=>{
      const rule=versions.find(v=>v.effective<=row.date), errors=[];
      if(row.projectId!==project)errors.push("PROJECT");
      if(!rule)errors.push("NO_RULE");
      else {
        for(const k of ["revision","classId","code","unit","propertyId"])if(row[k]!==rule[k])errors.push(k);
        if(!rule.dn.includes(String(row.dn)))errors.push("DN");
        const mark="-"+rule.code+"-", pos=row.tag.lastIndexOf(mark);
        const prefix=row.tag.slice(0,pos), suffix=row.tag.slice(pos+mark.length);
        if(pos<=0||suffix.length!==policy.digits||!/^[0-9]+$/.test(suffix)||!Number(suffix))errors.push("MASK");
        else {
          if(prefix!==row.pbs||!Object.hasOwn(policy.pbs,prefix)||policy.pbs[prefix].join("-")!==prefix)errors.push("PBS");
          const found=rule.ranges.map(id=>ranges.get(id)).filter(r=>r.prefix===prefix&&
            r.start<=Number(suffix)&&r.end>=Number(suffix)&&r.effective<=row.date);
          if(found.length!==1)errors.push("RANGE");
          else if(found[0].recipient!==row.recipient)errors.push("RECIPIENT");
        }
      }
      if(count.get(key(row))>1)errors.push("DUPLICATE");
      return {...row,errors,status:errors.length?"hold":"candidate"};
    });
    return {project,results,collisions};
  }
  function accept(report,index,author,note,check=null) {
    const d=report.documents[index];
    ok(!d.inspection.at && author.trim(),"authorNeeded");
    const at=new Date().toISOString();
    const evidence=new Map();
    if(check){
      ok(check.project===report.project,"project");
      for(const row of check.results)if(row.document===docNumber(d)&&row.documentRevision===issue(d)){
        evidence.set(row.tag,evidence.has(row.tag)?null:row);
      }
      ok(evidence.size,"standard");
    }
    const allowed=r=>!check||evidence.get(r.tag)?.status==="candidate";
    const basis=r=>{
      const row=evidence.get(r.tag);
      return row?[note,"Standard",row.revision,row.date,row.line,row.source,row.recipient].join(" · "):note;
    };
    return replaceDoc(report,index,{...d,items:d.items.map(r=>
      allowed(r)&&r.kind==="exact"&&!needsOriginal(r)&&!r.reviews.length&&r.classes.some(c=>c.id!=="candidate"&&conforms(r.tag,c)) ?
      {...r,reviews:[...r.reviews,{action:"confirm",author,note:basis(r),at,suggestion:""}]}:r)});
  }
  // Additional patterns are extraction hints, never a Standard approval.
  // Folder and interactive review use the same selection and ordering.
  function extractionPlan(project,standard,history=[],masks=[]){
    const checked=new Set(masks),drafts=new Set();
    for(const source of history){
      if(source.project!==project || source.origin!=="Audit" ||
          source.standard?.project!==standard.project ||
          source.standard.package!==standard.package ||
          source.standard.revision!==standard.revision)continue;
      const target=source.checked?checked:drafts;
      for(const expression of source.masks)target.add(expression);
    }
    const applied=[],skipped=[],pending=[...drafts].filter(s=>!checked.has(s)).sort();
    const batches=[],ordered=[...checked].sort();
    ok(ordered.length+pending.length<=150000,"limit");
    for(let i=0;i<ordered.length;i+=200){
      const batch=[];
      for(const expression of ordered.slice(i,i+200)){
        ok(field(expression,240),"badMask");
        const machine=compile(learnedRef(expression));
        if(!machine){skipped.push(expression);continue;}
        applied.push(expression);
        batch.push({expression,machine});
      }
      if(batch.length)batches.push(batch);
    }
    return {batches,usage:{applied,pending,skipped}};
  }
  function maskHistory(report){
    return (report?.documents||[]).filter(d=>d.inspection?.masks.length).map(d=>({
      project:report.project,origin:d.origin,standard:d.standard,masks:d.inspection.masks,checked:!!d.inspection.at
    }));
  }
  function maskGroups(a){
    const {applied=[],pending=[],skipped=[]}=a?.extraction||{};
    return [["patternsUsed",applied],["patternsPending",pending],["patternsSkipped",skipped],
      [a?.at?"patternsSaved":"patternsDraft",a?.masks||[]]].filter(([,list])=>list.length);
  }
  function renderMaskGroups(box,a,t,el){
    for(const [code,patterns] of maskGroups(a)){
      const details=el("details");
      details.append(el("summary",t(code)+" · "+patterns.length));
      details.ontoggle=()=>{
        if(details.open && details.childElementCount===1)details.append(el("p",patterns.join(" · ")));
      };
      box.append(details);
    }
  }
  function unionRect(a,b){
    const x=Math.min(a[0],b[0]),y=Math.min(a[1],b[1]);
    return [x,y,Math.min(1,Math.max(a[0]+a[2],b[0]+b[2]))-x,Math.min(1,Math.max(a[1]+a[3],b[1]+b[3]))-y];
  }
  function rectOverlap(a,b){
    const axis=i=>Math.max(0,Math.min(a[i]+a[i+2],b[i]+b[i+2])-Math.max(a[i],b[i]));
    return axis(0)*axis(1)/Math.max(1e-12,Math.min(a[2]*a[3],b[2]*b[3]));
  }
  function wordBox(bitmap,word,turn){
    const x=Math.max(0,word.x/bitmap.width),y=Math.max(0,word.y/bitmap.height);
    const w=Math.min(1-x,word.width/bitmap.width),h=Math.min(1-y,word.height/bitmap.height);
    if(turn===90)return [y,Math.max(0,1-x-w),h,w];
    if(turn===270)return [Math.max(0,1-y-h),x,h,w];
    return [x,y,w,h];
  }
  // Page OCR can locate a label accurately even when it confuses the glyphs.
  // Reread the pixels as one line at two distinct x-heights. No characters
  // are supplied by the profile, neighbouring rows or a previous document.
  function retryable(word,value){
    return word.confidence<70 && word.height>=10 && word.width>=3*word.height &&
      word.width<=48*word.height && value.length>=6 && value.length<=128 &&
      /\d/u.test(value) && /\p{L}/u.test(value) && !/\s/u.test(value) &&
      value.split(/[-~=:_.\/\u2010-\u2015]+/u).filter(Boolean).length>=3;
  }
  function joinedLine(bitmap,left,right){
    // An OCR word can include a cloud of white pixels above/below its
    // neighbour. Measure the ink span on their common line before scaling.
    const x=Math.floor(left.x),y=Math.floor(Math.min(left.y,right.y));
    const width=Math.ceil(right.x+right.width)-x;
    const height=Math.ceil(Math.max(left.y+left.height,right.y+right.height))-y;
    if(width<1||height<1||width*height>1500000)return null;
    const canvas=document.createElement("canvas");
    canvas.width=width;canvas.height=height;
    try{
      const ctx=canvas.getContext("2d",{willReadFrequently:true});
      ctx.drawImage(bitmap,x,y,width,height,0,0,width,height);
      const pixels=ctx.getImageData(0,0,width,height).data;
      let first=height,last=-1;
      for(let row=0;row<height;row++){
        let ink=0;
        for(let i=row*width*4,end=i+width*4;i<end;i+=4){
          if(pixels[i]+2*pixels[i+1]+pixels[i+2]<4*160)ink++;
        }
        if(ink>=Math.max(2,width*.015)){
          first=Math.min(first,row);
          last=row;
        }
      }
      if(last-first+1<Math.min(left.height,right.height)*.65)return null;
      return {x,y:y+first,width,height:last-first+1,confidence:Math.min(left.confidence,right.confidence)};
    }finally{canvas.width=canvas.height=0;}
  }
  async function readLabel(bitmap,word,first){
    const votes=new Map(),pad=Math.min(9,word.height/6);
    for(const height of [20,28,24]){
      const factor=height/word.height;
      const canvas=document.createElement("canvas");
      canvas.width=Math.ceil(word.width*factor)+24;
      canvas.height=120;
      try{
        const ctx=canvas.getContext("2d",{willReadFrequently:true});
        ctx.fillStyle="white";ctx.fillRect(0,0,canvas.width,canvas.height);
        ctx.imageSmoothingQuality="high";
        ctx.drawImage(bitmap,word.x-pad,word.y-pad,word.width+2*pad,word.height+2*pad,
          12-factor*pad,(120-height)/2-factor*pad,factor*(word.width+2*pad),factor*(word.height+2*pad));
        const words=await global.EDWallOCR(canvas,{language:"eng",single:true});
        if(words.length!==1)continue;
        const {text,confidence}=words[0],value=clean(text).trim();
        if(!/^[A-Za-z0-9_.:\/-]{3,128}$/.test(value)||!/[A-Za-z]/.test(value)||!/\d/.test(value)||
            !Number.isFinite(confidence)||confidence<0||confidence>100)continue;
        const readings=votes.get(value)||[];
        readings.push({height,score:Math.round(confidence)});
        if(readings.length===2)return value===first?null:{first,value,readings};
        votes.set(value,readings);
      }finally{canvas.width=canvas.height=0;}
    }
    return null;
  }
  async function recognize(bytes,locations,progress=()=>{},language="eng+rus",textOnly=false) {
    const result=[];
    for(const block of locations) {
      if(!bytes || !global.EDWallOCR) {result.push(block);continue;}
      const page=block.page || result.length+1;
      progress(page,locations.length);
      if(textOnly && block.text?.trim()){
        result.push(block);
        if(page%5===0)await new Promise(resolve=>setTimeout(resolve,0));
        continue;
      }
      const {image,marks=[]}=await global.EDWallReadPDF(bytes,page);
      const boxes=[],native=clean(block.text||"");
      let retries=4; // cap extra OCR workers per page across all orientations
      let text=native;
      const add=(value,box,confidence,turn,parts=null)=>{
        if(!validRect(box)||!value||value.length>128)return;
        if(text)text+=" ";
        const score=Number.isFinite(confidence)?Math.max(0,Math.min(100,Math.round(confidence))):null;
        boxes.push({at:text.length,length:value.length,box,score,turn,joined:!!parts,parts});
        text+=value;
      };
      try{
        for(const turn of [0,90,270]){
          let bitmap=image;
          if(turn){
            bitmap=document.createElement("canvas");bitmap.width=image.height;bitmap.height=image.width;
            const ctx=bitmap.getContext("2d");
            ctx.translate(turn===90?bitmap.width:0,turn===90?0:bitmap.height);
            ctx.rotate(turn*Math.PI/180);ctx.drawImage(image,0,0);
          }
          const words=await global.EDWallOCR(bitmap,{language});
          const nearby=[];
          for(const word of words){
            const value=clean(word.text).trim(),box=wordBox(bitmap,word,turn);
            if(!value||!validRect(box))continue;
            const count=boxes.length;
            add(value,box,word.confidence,turn);
            if(boxes.length>count && retries>0 && language.includes("eng") && retryable(word,value)){
              retries--;
              const retry=await readLabel(bitmap,word,value);
              if(retry)boxes[count].retry=retry;
            }
            const token=value.replace(/^[([{\s]+|[)\]}\s]+$/g,"");
            // Join neighbours on adjacent lines or within a split instrument bubble.
            for(const other of nearby){
              const a=other.word,b=word,h=Math.max(a.height,b.height);
              const stacked=b.y>a.y+h*.4&&b.y-a.y<h*2.8&&Math.abs((b.x+b.width/2)-(a.x+a.width/2))<Math.max(h,a.width*.55,b.width*.55);
              const inline=Math.abs(b.y-a.y)<h*.6&&b.x>=a.x+a.width-h*.2&&b.x-a.x-a.width<h*.9;
              if(!stacked&&!inline)continue;
              if(!/[0-9]/.test(other.token+token)||!/[A-Za-zА-Яа-я]/.test(other.token+token))continue;
              const score=Math.min(word.confidence,other.word.confidence);
              const merged=unionRect(other.box,box);
              const parts=[other.token,token];
              const joined=other.token+token,index=boxes.length;
              add(joined,merged,score,turn,parts);
              if(inline&&boxes.length>index&&retries>0&&language.includes("eng")&&
                  Math.max(a.confidence,b.confidence)<70&&
                  (/[-~=:_.\/]$/.test(other.token)||/^[-~=:_.\/]/.test(token))&&
                  retryable({width:b.x+b.width-a.x,height:h,confidence:score},joined)){
                const line=joinedLine(bitmap,a,b);
                if(line&&retryable(line,joined)){
                  retries--;
                  const retry=await readLabel(bitmap,line,joined);
                  if(retry){
                    boxes[index].retry=retry;
                    boxes[index].box=wordBox(bitmap,line,turn);
                  }
                }
              }
              if(stacked&&!other.token.endsWith("-")&&!token.startsWith("-"))add(other.token+"-"+token,merged,score,turn,parts);
            }
            nearby.push({word,box,token});
            if(nearby.length>12)nearby.shift();
          }
          if(turn)bitmap.width=bitmap.height=0;
        }
        result.push({page,text,boxes,native:native.length,marks,width:image.width,height:image.height});
      } finally {image.close();}
    }
    return result;
  }
  function nativeRect(block,index,count){
    if(!block.marks?.length)return null;
    let merged=null;
    for(const m of block.marks){
      if(m.at>=index+count)break;
      if(index>=m.at+m.length)continue;
      const cos=Math.cos(m.angle),sin=Math.sin(m.angle);
      for(const i of [Math.max(0,index-m.at),Math.min(m.length,index+count-m.at)])
        for(const j of [-m.height*m.ascent,m.height*(1-m.ascent)]){
          const x=m.width*i/m.length;
          const point=[(m.x+x*cos-j*sin)/block.width,(m.y+x*sin+j*cos)/block.height,0,0];
          merged=merged?unionRect(merged,point):point;
        }
    }
    return merged;
  }

  // OCR only. Preserve the original token and coordinates in the review.
  const glyphs = Object.freeze({
    А:"A",Б:"B",В:"B",Г:"G",Д:"D",Е:"E",Ё:"E",Ж:"ZH",З:"Z",И:"I",Й:"Y",К:"K",
    Л:"L",М:"M",Н:"H",О:"O",П:"P",Р:"P",С:"C",Т:"T",У:"Y",Ф:"F",Х:"X",Ц:"TS",
    Ч:"CH",Ш:"SH",Щ:"SHCH",Ъ:"",Ы:"Y",Ь:"",Э:"E",Ю:"YU",Я:"YA",І:"I",Ї:"I",Є:"E",
    Ґ:"G",Ў:"Y",Ј:"J",Ѕ:"S",Ә:"A",Ғ:"G",Қ:"K",Ң:"N",Ө:"O",Ұ:"U",Ү:"Y",Һ:"H"
  });
  function latinTag(value) {
    return value.replace(/\p{Script=Cyrillic}/gu,c => {
      const upper = c.toUpperCase(), mapped = glyphs[upper];
      if (mapped === undefined) return c;
      return c === upper ? mapped : mapped.toLowerCase();
    });
  }
  async function inspectPDF({name,revision="",bytes,standard,project,origin="Audit",masks=[],history=[]}) {
    const sha256=await hash(bytes);
    const locations=await recognize(bytes,await global.EDWallReadPDF(bytes));
    return scan({name,revision,sha256,locations,project,origin,standard,masks,history});
  }
  // Self-contained Open XML workbook. All user input is inline text, never a formula.
  function workbook(doc,project,ru) {
    const tr=(en,rus)=>ru?rus:en, a=doc.inspection;
    const sheets=[
      [tr("Summary","Сводка"),[30,92],[
        [tr("Tag review","Нормоконтроль тегов"),docTitle(doc)],
        [tr("Project","Проект"),project],[tr("Revision","Редакция"),issue(doc)],
        ...(a?.sequence?[[word(ru,"order"),a.sequence]]:[]),
        ["SHA-256",doc.sha256],["Standard",doc.standard.revision],
        [tr("Source revision","Версия поставки"),doc.revision||"—"],
        [tr("Report format","Формат отчёта"),"PDF · 1"],[tr("Language","Язык"),ru?"RU":"EN"],
        [tr("Status","Статус"),word(ru,a?.at?"checked":"working")],
        [word(ru,"author"),a?.reviewer],[tr("Checked on","Дата проверки"),a?.at],
        [word(ru,"seen"),(a?.seen.length||0)+" / "+doc.pages],
        [word(ru,"matches"),doc.items.filter(r=>r.kind==="exact").length],
        [word(ru,"deviations"),doc.items.filter(r=>r.kind==="near").length],
        [word(ru,"status"),doc.items.filter(r=>!resolved(r)).length],
        [word(ru,"documentNote"),a?.comment],["OCR",a?.ocr.join(", ")],
        [tr("Unreadable pages","Нечитаемые страницы"),doc.unreadable.join(", ")],
        ...doc.unsupported.map(s=>[tr("Check rule manually","Проверить правило вручную"),s]),
        ...maskGroups(a).flatMap(([code,list])=>list.map(s=>[word(ru,code),s]))
      ]],
      [tr("Findings","Все находки"),[9,12,23,24,36,25,36,25,24,45,23,29,57,21,21,50,62],[
        ru?["№","Страница","Тег","Источник","Проверка","Класс","Маска","Решение","Предложение","Замечание","Проверяющий","Дата","Фрагмент","Подтверждено","Есть замечание","Комментарии","Место и признаки"]:
        ["No.","Page","Tag","Source","Check","Class","Pattern","Decision","Suggestion","Comment","Reviewer","Date","Excerpt","Confirmed","Has comment","Comments","Location and checks"]
      ]],
      [tr("Remarks","Замечания"),[9,12,23,27,23,62,22,29],[
        ru?["№","Страница","Тег","Решение","Предложение","Замечание","Проверяющий","Дата"]:
        ["No.","Page","Tag","Decision","Suggestion","Comment","Reviewer","Date"]
      ]]
    ];
    for(const [i,r] of doc.items.entries()){
      const last=finalDecision(r)||r.reviews.at(-1);
      const record=e=>e?[word(ru,e.action),e.suggestion,e.note,e.author,e.at]:[word(ru,"status"),"","","",""];
      const source=r.method==="manual"?word(ru,"manual"):r.method==="ocr"?"OCR":tr("Text layer","Текстовый слой");
      const id=[i+1,r.page,r.tag];
      const comments=r.reviews.filter(e=>e.action==="comment");
      const flag=value=>value?tr("Yes","Да"):tr("No","Нет");
      const messages=comments.map(e=>[e.author,e.note,e.suggestion].filter(Boolean).join(" · ")).join("\n");
      for(const c of r.classes)sheets[1][2].push([...id,source,word(ru,r.kind),c.code+" · "+c.name,c.expression,
        ...record(last),r.fragment,flag(last?.action==="confirm"),flag(comments.length),
        messages.length>32767?tr("See Remarks","См. лист Замечания"):messages,positionNote(r,tr)]);
      if(!r.reviews.length && r.kind==="near")sheets[2][2].push([...id,word(ru,"status"),"",word(ru,"near"),"",""]);
      for(const decision of r.reviews)if(decision.action!=="confirm")
        sheets[2][2].push([...id,...record(decision)]);
    }
    const xml=v=>String(v??"").replace(/_x[0-9a-f]{4}_/gi,m=>"_x005F_"+m.slice(1))
      .replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll("\r","&#13;");
    const ns="http://schemas.openxmlformats.org/spreadsheetml/2006/main";
    const rel="http://schemas.openxmlformats.org/officeDocument/2006/relationships";
    const pkg="http://schemas.openxmlformats.org/package/2006/relationships";
    const zip=[],directory=[],encoder=new TextEncoder();
    let pos=0;
    function header(...numbers){
      const b=new Uint8Array(numbers.reduce((sum,n)=>sum+(Array.isArray(n)?4:2),0));
      const view=new DataView(b.buffer);let off=0;
      for(const n of numbers)if(Array.isArray(n)){view.setUint32(off,n[0],true);off+=4;}
      else{view.setUint16(off,n,true);off+=2;}
      return b;
    }
    const table=Array.from({length:256},(_,n)=>{
      for(let k=0;k<8;k++)n=(n>>>1)^((n&1)?0xedb88320:0);
      return n;
    });
    function add(path,content){
      const name=encoder.encode(path),body=encoder.encode('<?xml version="1.0" encoding="UTF-8"?>'+content);
      let crc=-1;
      for(const b of body)crc=table[(crc^b)&255]^(crc>>>8);
      const common=[20,0,0,0,33,[~crc],[body.length],[body.length],name.length,0];
      const local=header([0x04034b50],...common);
      zip.push(local,name,body);
      directory.push(header([0x02014b50],20,...common,0,0,0,[0],[pos]),name);
      pos+=local.length+name.length+body.length;
      ok(pos<=536870912,"limit");
    }
    const override=(file,type)=>'<Override PartName="/xl/'+file+'.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.'+type+'+xml"/>';
    add("[Content_Types].xml",'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'+
      override("workbook","sheet.main")+override("styles","styles")+sheets.map((_,i)=>override("worksheets/sheet"+(i+1),"worksheet")).join("")+'<\/Types>');
    const link=(id,kind,file)=>'<Relationship Id="r'+id+'" Type="'+rel+'/'+kind+'" Target="'+file+'.xml"/>';
    add("_rels/.rels",'<Relationships xmlns="'+pkg+'">'+link(1,"officeDocument","xl/workbook")+'<\/Relationships>');
    add("xl/workbook.xml",'<workbook xmlns="'+ns+'" xmlns:r="'+rel+'"><sheets>'+
      sheets.map(([name],i)=>'<sheet name="'+name+'" sheetId="'+(i+1)+'" r:id="r'+(i+1)+'"/>').join("")+'<\/sheets><\/workbook>');
    add("xl/_rels/workbook.xml.rels",'<Relationships xmlns="'+pkg+'">'+sheets.map((_,i)=>link(i+1,"worksheet","worksheets/sheet"+(i+1))).join("")+link(4,"styles","styles")+'<\/Relationships>');
    add("xl/styles.xml",'<styleSheet xmlns="'+ns+'"><fonts count="2"><font><sz val="11"/><name val="Calibri"/><\/font><font><b/><color rgb="FFFFFFFF"/><sz val="11"/><name val="Calibri"/><\/font><\/fonts>'+
      '<fills count="3"><fill><patternFill patternType="none"/><\/fill><fill><patternFill patternType="gray125"/><\/fill><fill><patternFill patternType="solid"><fgColor rgb="FF075949"/><bgColor indexed="64"/><\/patternFill><\/fill><\/fills>'+
      '<borders count="1"><border/><\/borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/><\/cellStyleXfs><cellXfs count="2">'+
      [0,1].map(i=>'<xf numFmtId="0" fontId="'+i+'" fillId="'+i*2+'" borderId="0" xfId="0" applyFont="1" applyFill="1" applyAlignment="1"><alignment vertical="center" wrapText="1"/><\/xf>').join("")+
      '<\/cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/><\/cellStyles><\/styleSheet>');
    const col=i=>String.fromCharCode(65+i);
    sheets.forEach(([,widths,rows],num)=>{
      ok(rows.length<=1048576,"limit");
      const range="A1:"+col(widths.length-1)+rows.length;
      add("xl/worksheets/sheet"+(num+1)+".xml",'<worksheet xmlns="'+ns+'"><dimension ref="'+range+'"/><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/><\/sheetView><\/sheetViews><cols>'+
        widths.map((w,j)=>'<col min="'+(j+1)+'" max="'+(j+1)+'" width="'+w+'" customWidth="1"/>').join("")+'<\/cols><sheetData>'+
        rows.map((row,i)=>{
          const lines=Math.max(...row.map((v,j)=>String(v??"").split("\n").reduce((sum,s)=>sum+Math.max(1,Math.ceil(s.length*1.18/widths[j])),0)));
          return '<row r="'+(i+1)+'" ht="'+Math.min(400,Math.max(26,16*lines+8))+'" customHeight="1">'+
            row.map((v,j)=>'<c r="'+col(j)+(i+1)+'" s="'+(i?0:1)+'" '+(typeof v==="number"?'t="n"><v>'+v+'<\/v>':'t="inlineStr"><is><t xml:space="preserve">'+xml(v)+'<\/t><\/is>')+'<\/c>').join("")+'<\/row>';
        }).join("")+'<\/sheetData>'+(num?'<autoFilter ref="'+range+'"/>':"")+'<\/worksheet>');
    });
    const count=directory.length/2,bytes=directory.reduce((sum,e)=>sum+e.length,0);
    return new Blob([...zip,...directory,header([0x06054b50],0,0,count,count,[bytes],[pos],0)],
      {type:"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"});
  }
  // A small invisible Type 3 font maps each printed character back to Unicode.
  // The page image remains authoritative for print, including arbitrary scripts.
  function searchableText() {
    const glyphs=new Map(),fonts=[],pages=[];
    const hex=(n,len)=>n.toString(16).padStart(len,"0");
    function line(page,ctx,value,x,y){
      if(!value)return;
      const stream=pages[page]??=[];
      let current=null,chars="",start=0;
      const flush=()=>{
        if(!current)return;
        const left=x+ctx.measureText(value.slice(0,start)).width;
        stream.push("BT /F"+current.index+" 12 Tf 3 Tr 1 0 0 1 "+(left*595/1240).toFixed(2)+" "+
          (842-y*842/1754).toFixed(2)+" Tm <"+chars+"> Tj ET\n");
      };
      let offset=0;
      for(const ch of value){
        if(!glyphs.has(ch)){
          let font=fonts.at(-1);
          if(!font||font.widths.length===250){
            font={index:fonts.length,widths:[],map:[]};fonts.push(font);
          }
          const code=hex(font.widths.length+1,2);
          const unicode=ch.split("").map(c=>hex(c.charCodeAt(0),4)).join("");
          font.map.push("<"+code+"> <"+unicode+">");
          font.widths.push(Math.round(ctx.measureText(ch).width*40));
          glyphs.set(ch,{font,code});
        }
        const {font,code}=glyphs.get(ch);
        if(current!==font){flush();current=font;start=offset;chars="";}
        chars+=code;offset+=ch.length;
      }
      flush();
    }
    function write(first,object,encode){
      let id=first;
      return fonts.map(f=>{
        const codes=f.widths.map((_,i)=>"/g"+(i+1));
        const procs=f.widths.map((width,i)=>{
          const bytes=encode(width+" 0 d0");
          object(id,"<< /Length "+bytes.length+" >>",bytes);
          return codes[i]+" "+(id++)+" 0 R";
        });
        const cmap=["/CIDInit /ProcSet findresource begin","12 dict begin","begincmap",
          "/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def",
          "/CMapName /EDWall"+f.index+" def","/CMapType 2 def","1 begincodespacerange","<00> <ff>","endcodespacerange"];
        for(let i=0;i<f.map.length;i+=100){
          const chunk=f.map.slice(i,i+100);
          cmap.push(chunk.length+" beginbfchar",...chunk,"endbfchar");
        }
        cmap.push("endcmap","CMapName currentdict /CMap defineresource pop","end","end","");
        const bytes=encode(cmap.join("\n"));
        object(id,"<< /Length "+bytes.length+" >>",bytes);
        const mapping=id++;
        object(id,"<< /Type /Font /Subtype /Type3 /FontBBox [0 -250 1600 1000] /FontMatrix [0.001 0 0 0.001 0 0] "+
          "/Resources << >> /CharProcs << "+procs.join(" ")+" >> /FirstChar 1 /LastChar "+codes.length+
          " /Widths ["+f.widths.join(" ")+"] /Encoding << /Type /Encoding /Differences [1 "+codes.join(" ")+"] >> "+
          "/ToUnicode "+mapping+" 0 R >>");
        return "/F"+f.index+" "+(id++)+" 0 R";
      }).join(" ");
    }
    return {line,write,page:i=>(pages[i]||[]).join("")};
  }
  // A locally generated PDF attachment. Rasterized lines keep Cyrillic names
  // printable without requiring embedded third-party fonts or network access.
  async function attachment(doc,project,ru){
    const tr=(en,rus)=>ru?rus:en, pageWidth=1240,pageHeight=1754;
    const layer=searchableText();
    let canvas,ctx,y,number=0;
    const output=[];
    const sheet=()=>{
      canvas=document.createElement("canvas");canvas.width=pageWidth;canvas.height=pageHeight;
      ctx=canvas.getContext("2d");ctx.fillStyle="#fff";ctx.fillRect(0,0,pageWidth,pageHeight);
      ctx.fillStyle="#045344";ctx.fillRect(0,0,pageWidth,88);ctx.fillStyle="#fff";ctx.font="bold 32px Arial";
      ctx.fillText("EDWall   /   "+tr("Tag review","Нормоконтроль тегов"),64,56);
      ctx.font="22px Arial";ctx.fillText(String(++number),1140,56);
      ctx.fillStyle="#36504a";ctx.fillText(doc.name,64,1710,1112);
      y=143;
    };
    const flush=async()=>{
      const data=canvas.toDataURL("image/jpeg",0.92).split(",")[1];
      ok(data,"limit");
      output.push(Uint8Array.fromBase64?Uint8Array.fromBase64(data):Uint8Array.from(atob(data),ch=>ch.charCodeAt(0)));
      ok(output.length<1500,"limit");
    };
    async function line(value,bold=false,color="#213936"){
      const font=(bold?"bold ":"")+"25px Arial";
      ctx.font=font;
      for(const paragraph of String(value).split(/\r?\n/)){
        let rest=Array.from(paragraph);
        do{
          let end=Math.min(rest.length,120);
          while(end>1 && ctx.measureText(rest.slice(0,end).join("")).width>1108)end--;
          if(y>1645){await flush();sheet();ctx.font=font;}
          const printed=rest.splice(0,end).join("");
          ctx.fillStyle=color;ctx.fillText(printed,64,y);
          layer.line(number-1,ctx,printed,64,y);y+=35;
        }while(rest.length);
      }
    }
    sheet();
    const a=doc.inspection;
    await line(docTitle(doc)+"   "+issue(doc),true);
    if(a?.sequence)await line(word(ru,"order")+" · "+a.sequence);
    await line(tr("Project","Проект")+" · "+project+"   /   Standard "+doc.standard.revision);
    await line(tr("Report format","Формат отчёта")+" · PDF 1"+"   /   "+tr("Language","Язык")+" · "+(ru?"RU":"EN"));
    await line(tr("Source revision","Версия поставки")+" · "+(doc.revision||"—"));
    await line("SHA-256 · "+doc.sha256);
    await line([a?.at?tr("Checked","Проверен"):tr("In progress","В работе"),a?.reviewer,a?.at || new Date().toISOString()].filter(Boolean).join(" · "));
    const good=doc.items.filter(i=>i.kind==="exact").length;
    await line(tr("Exact","Точные")+" · "+good+"     "+tr("Deviations","Отклонения")+" · "+(doc.items.length-good)+
      "     "+tr("Pages reviewed","Просмотрено страниц")+" · "+(a?.seen.length||0)+"/"+doc.pages,true);
    if(a?.comment)await line(tr("Comment","Комментарий")+" · "+a.comment);
    if(a?.ocr.length)await line(tr("OCR pages","Страницы с распознаванием")+" · "+a.ocr.join(", "));
    if(doc.unreadable.length)await line(tr("Pages without readable text","Страницы без читаемого текста")+" · "+doc.unreadable.join(", "));
    if(doc.unsupported.length)await line(tr("Check rules manually","Правила для ручной проверки")+" · "+doc.unsupported.join(", "));
    for(const [code,patterns] of maskGroups(a)){
      await line(word(ru,code)+" · "+patterns.length,true);
      for(const pattern of patterns)await line(pattern);
    }
    for(const [i,row] of doc.items.entries()){
      if(y>1500){await flush();sheet();}
      y+=17;ctx.fillStyle="#cadad3";ctx.fillRect(64,y-11,1112,2);y+=24;
      await line((i+1)+".  "+row.tag+"     ·     "+tr("Page ","Стр. ")+row.page+"    "+(row.method==="ocr"?"OCR":
        row.method==="manual"?tr("Manual selection","Выделено вручную"):""),true,row.kind==="exact"?"#065748":"#953011");
      await line(word(ru,row.kind));
      await line(positionNote(row,tr));
      for(const c of row.classes)await line(c.code+" · "+c.name+" · "+c.expression);
      for(const r of row.reviews){
        await line(word(ru,r.action)+" · "+r.author+" · "+r.at,true);
        await line([r.note,r.suggestion].filter(Boolean).join(" → "));
      }
    }
    await flush();
    const parts=[],offsets=[0],encode=s=>new TextEncoder().encode(s);
    let size=0;
    function append(value){const data=typeof value==="string"?encode(value):value;parts.push(data);size+=data.length;}
    function object(id,body,stream){
      offsets[id]=size;
      append(id+" 0 obj\n"+body);
      if(stream){append("\nstream\n");append(stream);append("\nendstream");}
      append("\nendobj\n");
    }
    append("%PDF-1.4\n");
    object(1,"<< /Type /Catalog /Pages 2 0 R >>");
    object(2,"<< /Type /Pages /Count "+number+" /Kids ["+output.map((_,i)=>(3+3*i)+" 0 R").join(" ")+"] >>");
    const fonts=layer.write(3+3*number,object,encode);
    output.forEach((data,i)=>{
      const id=3+3*i,stream=encode("q 595 0 0 842 0 0 cm /Sheet Do Q\n"+layer.page(i));
      object(id,"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << "+fonts+" >> /XObject << /Sheet "+(id+1)+" 0 R >> >> /Contents "+(id+2)+" 0 R >>");
      object(id+1,"<< /Type /XObject /Subtype /Image /Width 1240 /Height 1754 /BitsPerComponent 8 /ColorSpace /DeviceRGB /Filter /DCTDecode /Length "+data.length+" >>",data);
      object(id+2,"<< /Length "+stream.length+" >>",stream);
    });
    const xref=size;
    append("xref\n0 "+offsets.length+"\n0000000000 65535 f \n");
    for(const pos of offsets.slice(1))append(String(pos).padStart(10,"0")+" 00000 n \n");
    append("trailer\n<< /Size "+offsets.length+" /Root 1 0 R >>\nstartxref\n"+xref+"\n%%EOF\n");
    return new Blob(parts,{type:"application/pdf"});
  }
  function scan({name,revision="",sha256,locations,project,standard,origin="Audit",masks=[],history=[]}) {
    const profile=prepare(standard);
    ok(Array.isArray(locations) && locations.length && locations.length<=500,"limit");
    const result=blank(project || profile.standard.project);
    const doc={name,origin,revision:String(revision ?? ""),sha256,standard:profile.standard,
      pages:locations.length,unreadable:[],unsupported:profile.unsupported,items:[]};
    doc.inspection={reviewer:"",comment:"",at:"",seen:[],ocr:[],masks:[],
      rules:profile.supported.map(entry=>entry.ref)};
    const {batches,usage}=extractionPlan(result.project,profile.standard,history,masks);
    if(Object.values(usage).some(list=>list.length))doc.inspection.extraction=usage;
    const cache=new Map();
    let budget=85000000, length=0;
    function classify(tag) {
      if(cache.has(tag))return cache.get(tag);
      const word=[...tag], candidates=[];
      // Require evidence of a designation before allowing edits to English or Russian prose.
      const cap=word.length>=3 && /\d/u.test(tag) && /[\p{L}_.:/\-]/u.test(tag) ?
        (word.length>=10 ? 2 : 1) : 0;
      // Exact matches outrank every fuzzy match. Avoid building edit matrices for them.
      for(const {machine,ref} of profile.supported){
        if(word.length<machine.min||word.length>machine.max)continue;
        budget-=machine.tailOnly ? word.length : machine.max*word.length;
        ok(budget>=0,"complex");
        if(exactWord(word,machine))candidates.push(ref);
      }
      if(candidates.length){
        const value={kind:"exact",classes:candidates};
        cache.set(tag,value);return value;
      }
      let best=cap+1;
      for(const {machine,ref} of profile.supported) {
        if(!cap||word.length<machine.min-cap || word.length>machine.max+cap)continue;
        budget-=machine.max*word.length;
        ok(budget>=0,"complex");
        const edits=distance(word,machine,cap);
        if(edits>cap || edits>best)continue;
        if(edits<best){candidates.length=0;best=edits;}
        candidates.push(ref);
      }
      // Classify each token once, even when several batches match the same position.
      if(!candidates.length) search: for(const batch of batches)for(const {machine,expression} of batch){
        if(word.length<machine.min || word.length>machine.max)continue;
        if(!machine.sequence[0].optional && !machine.sequence[0].re.test(word[0]))continue;
        budget-=machine.max*word.length;ok(budget>=0,"complex");
        if(distance(word,machine,0)===0){candidates.push(learnedRef(expression));best=1;break search;}
      }
      const value=candidates.length ? {kind:best===0 ? "exact":"near",classes:candidates} : null;
      cache.set(tag,value);
      return value;
    }
    for(const [idx,block] of locations.entries()) {
      const page=block.page ?? idx+1;
      if(block.boxes)doc.inspection.ocr.push(page);
      const candidates=[],regions=new Map();
      let nextBox=0;
      const region=(box,item,find)=>{
        const x=Math.floor((box[0]+box[2]/2)*32),y=Math.floor((box[1]+box[3]/2)*32);
        if(find){
          for(let i=x-1;i<=x+1;i++)for(let j=y-1;j<=y+1;j++){
            for(const other of regions.get(i*64+j)||[]){
              if(rectOverlap(box,other.box)<=.57)continue;
              if(item.tag===other.item.tag||item.recognition?.joined||other.item.recognition?.joined)return true;
              if(!other.item.box){
                // Keep the literal PDF text. A competing OCR spelling at
                // this position is evidence for the reviewer, not a new tag.
                other.item.alternative=item.tag;
                return true;
              }
            }
          }
        }
        const key=x*64+y;
        if(!regions.has(key))regions.set(key,[]);
        regions.get(key).push({box,item});
        return false;
      };
      const content=clean(block.text);
      ok((length+=content.length)<=2000000,"limit");
      if(!content.trim()){doc.unreadable.push(page);continue;}
      const tokens=/[\p{L}\p{N}]+(?:-[\p{L}\p{N}]+){2,}-[ \t]{1,3}\d+[A-Za-z]?(?![\p{L}\p{N}-])|[\p{L}\p{N}]+(?:[_.:\/\-\u2010-\u2015\u2212]+[\p{L}\p{N}]+)*/gu;
      // A second reading may replace a failed tokenization, never another
      // exact designation or the native text layer. Retain the primary box,
      // confidence and reading, and require a human check in either case.
      const recovered=new Set();
      for(const b of block.boxes||[]){
        if(!b.retry||b.at<(block.native||0))continue;
        if(b.joined&&b.parts.some(part=>classify(latinTag(part))?.kind==="exact"))continue;
        const {first,value}=b.retry;
        if(content.slice(b.at,b.at+b.length)!==first||classify(latinTag(first))?.kind==="exact")continue;
        const match=classify(value);
        if(match?.kind!=="exact"||!match.classes.some(c=>c.id!=="candidate"&&conforms(value,c)))continue;
        ok(doc.items.length+candidates.length<150000,"limit");
        const context=content.slice(Math.max(0,b.at-60),b.at+b.length+60).trim();
        candidates.push({tag:value,...match,page,offset:b.at,fragment:context+" → "+value,reviews:[],
          method:"ocr",box:b.box,rescan:b.retry,
          recognition:{score:b.score,turn:b.turn,joined:b.joined,hybrid:!!block.native}});
        recovered.add(b);
      }
      for(const m of content.matchAll(tokens)) {
        const raw=m[0];
        if(raw.length>128)continue;
        while(block.boxes?.[nextBox]&&block.boxes[nextBox].at+block.boxes[nextBox].length<=m.index)nextBox++;
        const b=block.boxes?.[nextBox];
        const location=b&&m.index>=b.at && m.index+raw.length<=b.at+b.length?b:null;
        if(recovered.has(location))continue;
        const fromImage=block.boxes&&(block.native===undefined||m.index>=block.native);
        const tag=fromImage ? latinTag(raw) : raw;
        if(!tag || tag.length>128)continue;
        let match=classify(tag);
        if(!fromImage && !match && /\p{Script=Cyrillic}/u.test(raw) && /\p{Script=Latin}/u.test(raw)){
          const candidate=classify(latinTag(raw));
          if(candidate)match={kind:"near",classes:candidate.classes};
        }
        if(fromImage && raw!==tag) {
          // Raw matches can identify a class, never approve a Latin
          // spelling that does not itself satisfy the published rule.
          const original=classify(raw);
          if(original && (!match || (match.kind==="near" && original.kind==="exact")))
            match={kind:"near",classes:original.classes};
          if(match && /[ъь]/iu.test(raw))match={...match,kind:"near"};
        }
        if(!fromImage && (!match || match.kind==="near") && /(?:-[ \t]+\d+|\d+\/\d+)$/.test(raw)){
          const primary=raw.replace(/-[ \t]+/g,"-").replace(/\/\d+$/,"");
          const candidate=classify(primary);
          if(candidate?.kind==="exact")match={kind:"near",classes:candidate.classes};
        }
        if(!match)continue;
        ok(doc.items.length<150000,"limit");
        const context=clean(content.slice(Math.max(0,m.index-60),m.index+raw.length+60)).trim();
        const fragment=raw===tag ? context : context+" → "+tag;
        const where=location?{method:"ocr",box:location.box}:{};
        if(location&&"turn" in location){
          where.recognition={score:location.score,turn:location.turn,joined:location.joined,hybrid:!!block.native};
          if(location.joined&&(raw.length!==location.length||match.kind!=="exact"||location.parts.some(v=>classify(latinTag(v))?.kind==="exact")))continue;
        }
        const item={tag,...match,page,offset:m.index,fragment,reviews:[],...where};
        if(location){
          if(raw!==tag)item.literal=raw;
          candidates.push(item);
        }
        else{
          const rect=nativeRect(block,m.index,raw.length);
          if(validRect(rect)){
            item.bounds=rect;
            region(rect,item,false);
          }
          doc.items.push(item);
        }
      }
      for(const item of candidates.sort((a,b)=>Number(a.kind==="near")-Number(b.kind==="near")||
            (b.recognition?.score||0)-(a.recognition?.score||0))){
        if(region(item.box,item,true))continue;
        doc.items.push(item);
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

  const docNumber=d=>d.inspection?.number||d.name;
  // Source delivery revision is immutable. A document may have its own issue.
  const issue=d=>d.inspection?.issue||d.revision;
  const docTitle=d=>[docNumber(d)!==d.name?docNumber(d):"",d.name].filter(Boolean).join(" · ");
  function revisionDiff(oldDoc,doc){
    const group=d=>{
      const map=new Map();
      for(const item of d.items){
        if(!map.has(item.tag))map.set(item.tag,[]);
        map.get(item.tag).push(item);
      }
      return map;
    };
    const before=group(oldDoc),after=group(doc);
    const diff={same:[],added:[],removed:[],changed:[],closed:[],remaining:[],fresh:[],recheck:[]};
    const problem=items=>items?.some(e=>e.kind!=="exact"||["reject","correct"].includes(finalDecision(e)?.action));
    const sign=items=>JSON.stringify(items.map(r=>[r.page,r.kind,r.classes.map(c=>c.code).sort()]).sort());
    for(const tag of new Set([...before.keys(),...after.keys()])){
      const a=before.get(tag),b=after.get(tag);
      diff[!a?"added":!b?"removed":sign(a)===sign(b)?"same":"changed"].push(tag);
      if(problem(a))diff[problem(b)?"remaining":"closed"].push(tag);
      else if(problem(b))diff.fresh.push(tag);
      if(b&&a&&oldDoc.standard.package!==doc.standard.package)diff.recheck.push(tag);
    }
    return diff;
  }
  function edition(d){
    return {document:d.name,revision:issue(d),sha256:d.sha256,publication:d.standard.package,
      at:d.inspection.at,author:d.inspection.reviewer,number:docNumber(d),
      ...(d.inspection.sequence?{sequence:d.inspection.sequence}:{})};
  }
  function comparePrior(a,b,byDate){
    const sequence=Number(a.sequence||0)-Number(b.sequence||0);
    if(sequence)return sequence;
    if(!byDate){
      const parts=entry=>entry.revision.toLowerCase().match(/[0-9]+|[^0-9]+/g)||[];
      const left=parts(a),right=parts(b);
      for(let i=0;i<Math.min(left.length,right.length);i++){
        const x=left[i],y=right[i],nx=/^[0-9]/.test(x),ny=/^[0-9]/.test(y);
        if(nx!==ny)return nx?-1:1;
        const l=nx?BigInt(x):x,r=ny?BigInt(y):y;
        if(l!==r)return l<r?-1:1;
      }
      if(left.length!==right.length)return left.length-right.length;
    }
    const id=e=>JSON.stringify([e.document,e.revision,e.sha256,e.publication]);
    return Date.parse(a.at)-Date.parse(b.at)||(id(a)===id(b)?0:id(a)<id(b)?-1:1);
  }
  function priorReview(state,doc){
    const others=state.documents.filter(other=>docNumber(other)===docNumber(doc)&&
      key(other)!==key(doc)&&other.inspection?.at);
    const current=doc.inspection?.at?edition(doc):null;
    const entries=others.map(d=>({doc:d,entry:edition(d)}));
    const byDate=[...entries.map(row=>row.entry),current].some(e=>e&&(!e.revision||e.revision===e.sha256.slice(0,12)));
    const compare=global.EDWallLinks?.compareEditions||comparePrior;
    return entries.filter(({entry})=>!current||compare(entry,current,byDate)<0)
      .sort((a,b)=>compare(b.entry,a.entry,byDate))[0]?.doc;
  }
  function revisionLinks(state,doc,prior){
    const L=global.EDWallLinks;
    const current=toLinks({...state,documents:[doc]},"Audit");
    if(!prior)return current;
    const previous=toLinks({...state,documents:[prior]},"Audit");
    return L.merge(previous,current);
  }

  function toLinks(report,module) {
    validate(report);
    const L=global.EDWallLinks;
    const links=[];
    for (const d of report.documents) for(const item of d.items) {

      // Preserve the original text. A proposed correction never changes the source.
      const suggested=item.method==="manual"?d.inspection.masks.filter(mask=>conforms(item.tag,learnedRef(mask))):[];
      const note=[...suggested.map(mask=>"Audit · "+mask),item.classes.map(c=>c.code+" "+c.expression).join(" / ")].join("\n").slice(0,4096);
      const id=JSON.stringify([d.origin,d.sha256,d.name,issue(d),d.standard.package,item.page,item.offset]);
      const fields={at:d.inspection?.at||"",tag:item.tag,document:d.name,revision:issue(d),origin:"mention",module:d.origin || module,
        sha256:d.sha256,page:item.page,fragment:d.inspection?item.tag:item.fragment,locator:String(item.offset),note};
      links.push({...fields,id:(d.inspection?"review-pdf:":"pdf:")+id});
    }
    const state=L.addMany(L.empty(report.project),links);
    let i=0;
    for(const d of report.documents)for(const item of d.items) {
      let prior=state.events[i++];
      for(const [j,r] of item.reviews.entries()) {
        if(!["confirm","reject"].includes(r.action))continue;
        const next={...prior,id:links[i-1].id+"#"+j,parent:prior.id,module:"Audit",action:r.action,author:r.author,at:r.at,note:r.note};
        if(d.inspection?.at && r===finalDecision(item)&&r.action==="confirm"&&resolved(item))next.id="checked:"+next.id;
        state.events.push(next);
        prior=next;
      }
    }
    const editions=report.documents.filter(d=>d.inspection?.at&&d.origin==="Audit").map(edition);
    if(editions.length)state.editions=editions;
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
    ok(item && !doc.inspection?.at);
    if(["correct","confirm"].includes(event.action)&&needsOriginal(item))
      ok(doc.inspection?.seen.includes(item.page),"pagesLeft");
    if(event.action==="confirm")ok(item.kind==="exact"&&item.classes.some(c=>c.id!=="candidate"&&conforms(item.tag,c)),"unfinished");
    if (event.action==="correct") {
      ok(event.suggestion!==item.tag && item.classes.some(c=>{
        const m=compile(c);
        return c.id!=="candidate" && m && distance([...event.suggestion],m,0)===0;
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
      const base=[docTitle(doc),issue(doc),doc.sha256,state.project,doc.standard.revision];
      for(const n of doc.unreadable)rows.push([...base,n,"",ru?"Нет текстового слоя":"No text layer"]);
      for(const code of doc.unsupported)rows.push([...base,"","",ru?"Маска не проверена":"Mask not evaluated",code]);
      for (const item of doc.items) {
        const fields=[...base,item.page,item.tag,word(ru,item.kind),item.classes.map(c=>c.code).join(" / "),
          item.classes.map(c=>c.expression).join(" / "),item.fragment+" · "+positionNote(item,(en,rus)=>ru?rus:en)];
        if (!item.reviews.length) rows.push(fields);
        for(const r of item.reviews)rows.push([...fields,word(ru,r.action),r.suggestion,r.author,r.note,r.at]);
      }
    }
    const quote=v=>'"'+String(v).replace(/^(?=\s*[=+\-@])/, "'").replaceAll('"','""')+'"';
    return "\uFEFF"+rows.map(r=>Array.from({length:16},(_,i)=>quote(r[i]??"")).join(",")).join("\r\n");
  }

  const wording={
    working:["In progress","В работе"],checked:["Checked","Проверен"],
    authorNeeded:["Enter the reviewer's name.","Укажите имя проверяющего."],
    seen:["Pages reviewed","Просмотрено страниц"],documentNote:["Document comment","Комментарий к документу"],
    draw:["Draw a box","Обвести тег"],cancelDraw:["Cancel selection","Отменить выделение"],
    drawHelp:["Drag across one tag on the page.","Выделите рамкой одно обозначение на странице."],
    tag:["Tag as printed","Тег как в документе"],mask:["Extraction pattern","Маска извлечения"],
    maskHelp:["Verify the spelling and extraction pattern. The pattern finds similar labels in this publication and cannot override Standard.",
      "Сверьте текст и маску извлечения. Маска помогает находить похожие обозначения в этой публикации. Правила Standard остаются в силе."],
    badMask:["Check the pattern against the selected text.","Проверьте соответствие маски выделенному тексту."],
    order:["Issue order","Порядок выпуска"],
    orderError:["Use a positive whole number up to nine digits or leave the order blank.","Введите целое положительное число до девяти цифр или оставьте порядок пустым."],
    patternsUsed:["Additional patterns used","Применённые дополнительные маски"],
    patternsPending:["Not used · awaiting document review","Не применены · ожидают проверки документа"],
    patternsSkipped:["Not used · unsupported pattern","Не применены · неподдерживаемые маски"],
    patternsDraft:["Draft patterns for this document","Черновые маски этого документа"],
    patternsSaved:["Patterns saved for subsequent checks","Маски для следующих проверок"],
    pagesLeft:["Review every page, including scans.","Просмотрите и отметьте все страницы, включая сканы."],
    unfinished:["Record a decision and comment for every unresolved tag.","Примите решение и запишите замечание для каждого необработанного тега."],
    describe:["Describe your manual check in the document comment.","Опишите ручную проверку в комментарии к документу."],
    finishHelp:["Review every page and decide on each tag. Checking locks this revision. Only accepted matches go to Handover.",
      "Просмотрите все страницы и примите решения по тегам. После проверки редакция блокируется. В Handover попадут только принятые совпадения."],
    legend:["Green — matches Standard. Red — check spelling. Yellow — current selection.",
      "Зелёный — соответствует Standard. Красный — проверьте написание. Жёлтый — выбранный тег."],
    ocrHelp:["Verify recognized text against the drawing. Similar characters such as O and 0 may be confused.",
      "Сверьте распознанный текст с чертежом. Похожие знаки, например O и 0, могут быть перепутаны."],
    ocr:["Recognizing a scanned page","Распознавание скана"],
    compareReading:["Alternative reading for comparison","Вариант чтения для сверки"],
    manual:["Manual selection","Выделено вручную"],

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
  function reviewSurface(opts,t){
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
      .surface{position:relative;width:100%;min-width:100%;line-height:0}
      .surface:has(.zoom){width:max-content}
      .frame{position:absolute;pointer-events:none;border:2px solid #125cbc;background:#5d9de52b}
      .inspector{background:var(--soft);padding:12px 16px;margin:12px 0;border:1px solid var(--rule);border-radius:6px}
      .inspector select{width:100%;margin:0 0 10px}.inspector textarea{flex:1 1 280px;min-height:48px}
      .inspector input,.bar input{max-width:100%}
      dialog:has(.desk){width:98vw;max-width:98vw;height:97dvh;max-height:97dvh;overflow:hidden}
      dialog[open]:has(.desk){display:flex;flex-direction:column}
      dialog:has(.desk) header,dialog:has(.desk) footer,dialog:has(.desk) [role=status]{padding:7px 16px}
      main:has(.desk){min-height:0;flex:1;padding:0}
      .desk{display:grid;grid-template-columns:clamp(272px,22vw,354px) minmax(0,1fr);height:100%}
      .desk aside,.worklist{min-width:0;overflow:auto;scrollbar-gutter:stable;overscroll-behavior:contain}
      .desk aside{border-right:1px solid var(--rule);padding:12px 0 16px 14px}
      .desk .inspector{margin:0 0 10px;padding:12px;border:0}
      .desk .inspector p{margin:5px 0;line-height:1.35}
      .desk .bar{gap:5px;margin:6px 0}
      .desk button,.desk select,.desk input{font-size:14px;min-height:32px;padding:4px 8px}
      .desk aside .bar>*{flex:auto}
      .desk aside .bar span button,.desk aside input:not([type=number]){width:100%}
      .desk aside .inspector .bar input{flex-basis:100%}
      .desk aside details{padding-block:3px}
      .desk aside details .bar{margin:3px 0}
      .worklist{padding:0 0 12px 16px}
      .filters{background:var(--bg);position:sticky;top:0;padding:9px 0 0;z-index:1}
      .filters>.bar{margin:0 0 8px;gap:8px}
      .filters input{flex:1 1 165px}
      .filters strong{margin-right:auto}
      .columnHeads,.worklist article{display:grid;grid-template-columns:minmax(128px,1fr) minmax(192px,1.45fr) minmax(118px,1fr) 218px;align-items:center;gap:12px;padding:5px 8px}
      .columnHeads{color:var(--dim);background:var(--soft);font-weight:600;font-size:14px;padding:7px 8px}
      .worklist article{font-size:14px;scroll-margin-top:96px}
      .worklist article:hover,.worklist article:focus-within{background:var(--soft)}
      .worklist article>div{min-width:0}
      .worklist article .bar{margin:0;justify-content:flex-end}
      .worklist article strong{font-size:15px}
      .worklist article summary{display:block;cursor:pointer;padding:0;font-size:14px}
      .worklist article summary::before{content:"▸ ";color:var(--dim)}
      .worklist article details[open] summary::before{content:"▾ "}
      .worklist article details{padding:0;border:0}
      .worklist article p,.worklist article summary{line-height:1.4}
      .worklist article details:not([open]) summary,.worklist .where{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
      .worklist article details p{margin:5px 0}
      .worklist .where{font-size:13px}
      .worklist article .method{font-size:12px;color:var(--dim);margin-left:6px}
      .worklist article .decision{font-size:14px}
      .worklist article .pending{color:var(--dim)}
      .worklist article.near{border-left:3px solid var(--warn);padding-left:5px}
      .worklist article:has(details[open]) .where{white-space:normal}
      .worklist article:has(details[open]){align-items:start}
      @media(max-width:1050px){
        .worklist{padding-left:8px}
        .columnHeads,.worklist article{grid-template-columns:minmax(118px,1fr) minmax(140px,1.5fr) minmax(90px,1fr) 125px;gap:6px}
        .worklist article .bar{display:grid;gap:3px}
        .worklist article button{min-height:28px;padding:3px 5px}
      }
      @media(max-width:850px){
        dialog[open]:has(.desk){display:block;overflow:auto}
        .desk{display:flex;flex-direction:column;height:auto}
        .desk aside,.worklist{padding:8px 12px;overflow:visible;border:0;scrollbar-gutter:auto}
        .worklist .filters{position:static}
        .desk .inspector{padding:9px}
        .desk aside .inspector .bar input{flex-basis:160px}
        .desk .inspector textarea{flex-basis:210px}
      }
      @media(max-width:620px){
        .columnHeads{display:none}
        .worklist article{grid-template-columns:minmax(112px,1fr) minmax(120px,1.25fr);gap:5px}
        .worklist article .bar{display:flex;grid-column:1/-1;justify-content:start}
        .worklist article .decision,.worklist article>.pending{grid-column:1/-1}
        .worklist article button,.desk button{min-height:38px}
      }
      @media(max-width:620px){article{grid-template-columns:1fr;gap:6px}h2{font-size:16px}button{min-height:40px}}
    `;
    if(typeof CSSStyleSheet!=="undefined" && CSSStyleSheet.prototype.replaceSync && "adoptedStyleSheets" in shadow) {
      const sheet=new CSSStyleSheet();sheet.replaceSync(css);shadow.adoptedStyleSheets=[sheet];
    } else shadow.append(el("style",css));
    const dialog=el("dialog"),header=el("header"),status=el("div"),content=el("main"),footer=el("footer");
    status.setAttribute("role","status");
    dialog.append(header,status,content,footer);
    shadow.append(dialog);document.body.append(shell);
    return {el,button,bar,shell,shadow,dialog,header,status,content,footer};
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

  function pageControls({current,opts,readOnly,el,t,task,ui,bar,change,preview,list,content},
                        doc,page,canvas,sheet,controls) {
    const state=current(),index=state.documents.indexOf(doc);
    const a=doc.inspection;
    const edit=opts.module==="Audit" && a && !a.at && !readOnly();
    const go=n=>preview(doc,null,n);
    const entry=el("input");
    entry.type="number";entry.min=1;entry.max=doc.pages;entry.value=page;entry.style.width="78px";
    entry.setAttribute("aria-label",t("page"));
    entry.onchange=task(()=>entry.value && entry.reportValidity() && go(+entry.value));
    const back=ui("Previous page","Предыдущая страница",()=>go(page-1));
    const next=ui("Next page","Следующая страница",()=>go(page+1));
    back.disabled=page===1;next.disabled=page===doc.pages;
    const nav=bar(back,entry,el("span"," / "+doc.pages),next);
    if(edit) {
      const seen=a.seen.includes(page);
      const confirm=ui("Page reviewed","Страница просмотрена",async()=>{
        await change(state,()=>update(state,index,{seen:[...new Set([...a.seen,page])]}));
        const saved=current().documents[index];
        const missing=Array.from({length:doc.pages},(_,i)=>i+1).find(n=>!saved.inspection.seen.includes(n));
        if(missing)await preview(saved,null,missing);else list();
      },"active");
      if(seen)confirm.textContent="✓ "+t("seen");
      nav.append(confirm);
    }
    if(a?.ocr.includes(page))nav.append(el("strong","OCR"));
    content.insertBefore(nav,sheet);
    const help=el("p",t("legend"));content.insertBefore(help,sheet);
    if(!edit)return;
    const tray=el("div");content.insertBefore(tray,sheet);
    let drawing=false,origin,rect;
    const mark=el("div",null,"frame");mark.hidden=true;
    const frame=el("div",null,"surface");
    sheet.replaceChildren(frame);frame.append(canvas,mark);
    const toggle=ui("Draw a box","Обвести тег",async()=>{
      drawing=!drawing;
      canvas.style.touchAction=drawing?"none":"auto";canvas.style.cursor=drawing?"crosshair":"";
      toggle.textContent=drawing?t("cancelDraw"):t("draw");
      tray.replaceChildren(el("p",drawing?t("drawHelp"):""));mark.hidden=true;
    });
    controls.append(toggle);
    const coord=e=>{
      const b=canvas.getBoundingClientRect(),bound=v=>Math.max(0,Math.min(1,v));
      return [bound((e.clientX-b.left)/b.width),bound((e.clientY-b.top)/b.height)];
    };
    canvas.onpointerdown=e=>{
      if(!drawing || e.button!==0)return;
      origin=coord(e);canvas.setPointerCapture(e.pointerId);e.preventDefault();
    };
    function move(e){
      if(!origin)return;
      const [x,y]=coord(e);
      rect=[Math.min(origin[0],x),Math.min(origin[1],y),Math.abs(x-origin[0]),Math.abs(y-origin[1])];
      mark.hidden=false;
      ["left","top","width","height"].forEach((name,i)=>mark.style[name]=(rect[i]*100)+"%");
    }
    canvas.onpointermove=move;
    canvas.onpointercancel=()=>{origin=null;mark.hidden=true;};
    canvas.onpointerup=e=>{
      if(!origin)return;
      move(e);origin=null;
      if(rect[2]*canvas.width<5 || rect[3]*canvas.height<4){mark.hidden=true;return;}
      drawing=false;canvas.style.cursor="";canvas.style.touchAction="auto";toggle.textContent=t("draw");
      const text=el("input"),mask=el("input");
      text.placeholder=t("tag");text.maxLength=128;text.setAttribute("aria-label",t("tag"));
      mask.placeholder=t("mask");mask.maxLength=240;mask.setAttribute("aria-label",t("mask"));
      text.oninput=()=>{mask.value="^"+pattern(text.value.trim())+"$";};
      const save=ui("Add to report","Добавить в отчёт",async()=>{
        await change(state,()=>manual(state,index,page,rect,text.value.trim(),mask.value.trim()));
        const saved=current().documents[index];
        await preview(saved,saved.items.at(-1));
      },"active");
      tray.replaceChildren(el("p",t("maskHelp")),bar(text,mask,save));
      text.focus();
      const clip=document.createElement("canvas");
      clip.width=Math.ceil(rect[2]*canvas.width);clip.height=Math.ceil(rect[3]*canvas.height);
      clip.getContext("2d").drawImage(canvas,-rect[0]*canvas.width,-rect[1]*canvas.height);
      global.EDWallOCR?.(clip,{single:true,language:"eng+rus"}).then(words=>{
        if(!text.value && text.isConnected){text.value=latinTag(words.map(w=>w.text).join("").trim());text.oninput();}
      }).catch(()=>{});
    };
  }

  function showDecisionForm({snapshot,el,t,content,dialog,button,list,opts,readOnly,reviewer,task,submitRecord},d,i){
    const doc=snapshot.documents[d],item=doc.items[i];
    const form=el("form");
    function field(name,type,cap) {
      const label=el("label",t(name)),input=el(type);
      input.maxLength=cap;label.append(input);form.append(label);
      return input;
    }
    content.replaceChildren(button("back",list),el("h3",item.tag+" · "+doc.name+" · "+t("page")+" "+item.page),
      el("p",t(item.kind),item.kind==="near"?"warn":"ok"),el("p",item.fragment));
    const tr=(en,ru)=>opts.language?.()==="ru"?ru:en;
    content.append(el("p",positionNote(item,tr)));
    if(needsOriginal(item)&&!doc.inspection?.seen.includes(item.page))
      content.append(el("p",tr("Open the original and mark the page reviewed first.",
        "Откройте оригинал и отметьте лист как просмотренный."),"warn"));
    for (const c of item.classes)content.append(el("p",c.code+" · "+c.name+" · "+c.expression));
    for(const r of item.reviews)content.append(el("h3",t(r.action)+" · "+r.author+" · "+r.at),el("p",[r.note,r.suggestion].filter(Boolean).join(" → ")));
    if(opts.module==="Audit" && !readOnly() && !doc.inspection?.at){
      const action=field("review","select",0);
      for(const code of ["comment","correct","confirm","reject"]){
        if(code==="confirm"&&item.kind!=="exact")continue;
        if(["confirm","correct"].includes(code)&&needsOriginal(item)&&!doc.inspection?.seen.includes(item.page))continue;
        const option=el("option",t(code));option.value=code;action.append(option);
      }
      const author=field("author","input",512),note=field("comment","textarea",4096),suggestion=field("suggestion","input",128);
      author.value=opts.user||reviewer||doc.inspection?.reviewer||"";author.readOnly=!!opts.user;
      author.required=note.required=true;
      const caption=suggestion.parentElement.firstChild;
      action.onchange=()=>{
        suggestion.required=action.value==="correct";
        const compare=action.value==="comment"&&item.method==="ocr";
        suggestion.parentElement.hidden=!suggestion.required&&!compare;
        caption.textContent=compare?t("compareReading"):t("suggestion");
      };
      action.onchange();
      const submit=el("button",t("save"),"active");submit.type="submit";form.append(submit);
      form.onsubmit=e=>{
        e.preventDefault();
        task(async()=>{
          const record={action:action.value,at:new Date().toISOString(),author:author.value.trim(),
            note:note.value.trim(),suggestion:suggestion.parentElement.hidden?"":suggestion.value.trim()};
          await submitRecord(record);
          list();
        })();
      };
      content.append(form);
    }else content.append(el("p",doc.inspection?.at?t("checked"):t("openAudit")));
    dialog.scrollTop=0;
  }

  async function readSource(input) {
    const src={...input};
    if(src.file) {
      ok(src.file.size<=128*1024*1024,"limit");
      src.bytes=await src.file.arrayBuffer();
    }
    if(src.bytes) {
      src.bytes=new Uint8Array(src.bytes);
      ok(src.bytes.length<=128*1024*1024,"limit");
      const digest=await hash(src.bytes);
      ok(!src.sha256 || src.sha256===digest,"digest");
      src.sha256=digest;
    }
    ok(digest(src.sha256));
    return src;
  }

  function markPage(ctx,canvas,doc,item,page,marks,text) {
    const onPage=doc.items.filter(row=>row.page===page&&!row.box);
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
    for(const r of doc.items.filter(r=>r.page===page&&r.box)) {
      const [x,y,w,h]=r.box.map((v,i)=>v*(i%2?canvas.height:canvas.width));
      ctx.fillStyle=r===item?"#ffbd0080":r.kind==="exact"?"#26b78c52":"#ef695857";
      ctx.fillRect(x,y,w,h);
      ctx.strokeStyle=r===item?"#a04004":r.kind==="exact"?"#136545":"#b44331";
      ctx.lineWidth=2;ctx.strokeRect(x,y,w,h);
      if(r===item)targets.push({x:x+w/2,y:y+h/2});
    }
    if(!item)targets.push({x:0,y:0});
    ok(targets.length,"changed");
    return targets;
  }

  function reportDownloads({tr,bar,ui,download,ru},doc,withFields,project) {
    const exportName=doc.name.split(/[\\/]/).pop().replace(/\.pdf$/i,"").replace(/[<>:"|?*]/g,"_").slice(0,80)+tr(" - tag review"," - проверка тегов");
    return bar(ui("Download report (PDF)","Скачать отчёт (PDF)",async()=>{
      const body=await attachment(withFields(),project(),ru());
      download(exportName+".pdf",body);
    }),ui("Download report (Excel)","Скачать отчёт (Excel)",()=>{
      download(exportName+".xlsx",workbook(withFields(),project(),ru()));
    }));
  }

  function reviewRow({el,t,tr,bar,button,task,preview,reviewForm},doc,row,d,i) {
    const article=el("article",null,row.kind),name=el("div"),rule=el("details");
    const location=[t("page")+" "+row.page,doc.name,doc.revision].filter(Boolean).join(" · ");
    const where=el("p",location,"where");where.title=location;
    name.append(el("strong",row.tag));
    if(row.alternative)name.append(el("span",tr("Check against OCR","Сверить с OCR")+" · "+row.alternative,"method"));
    if(row.method)name.append(el("span",row.method==="ocr"?"OCR":t("manual"),"method"));
    if(row.recognition){
      const r=row.recognition;
      name.append(el("span",[r.score!==null?r.score+"%":"",r.turn?r.turn+"°":"",
        r.joined?tr("Joined","Составной"):"",r.hybrid?tr("Image only","Только на изображении"):"",
        r.score!==null&&r.score<70?tr("Check reading","Проверьте чтение"):""].filter(Boolean).join(" · "),"method"));
    }
    name.append(where,el("p",positionNote(row,tr),"where"));
    if(needsOriginal(row)&&!doc.inspection?.seen.includes(row.page))
      name.append(el("p",tr("Check the original page before deciding","Сверьте оригинал листа перед решением"),"warn"));
    const summary=el("summary",row.kind==="near"?tr("Check spelling","Проверить написание"):t("exact"),row.kind==="near"?"warn":"ok");
    summary.title=t(row.kind);
    rule.append(summary);
    if(row.kind==="near")rule.append(el("p",t("near"),"warn"));
    rule.append(el("span",row.classes.map(c=>c.code).join(" · ")));
    for(const c of row.classes)rule.append(el("p",c.code+" · "+c.name+" · "+c.expression));
    const last=row.reviews.at(-1),decision=last?el("details",null,"decision"):el("span",t("status"),"pending");
    if(last){
      const verdict=last.action==="confirm"?tr("Accepted","Принят"):last.action==="reject"?tr("Rejected","Отклонён"):
        last.action==="correct"?tr("Correction","Исправление"):t("comment");
      decision.append(el("summary",verdict,last.action==="confirm"?"ok":"warn"),
        el("p",t(last.action)+" · "+last.author),el("p",last.note));
      if(last.suggestion)decision.append(el("p","→ "+last.suggestion));
    }
    article.append(name,rule,decision,bar(button("view",task(()=>preview(doc,row))),button("review",()=>reviewForm(d,i))));
    return article;
  }

  function matchingRows(rows,filter,query) {
    const value=query.toLowerCase(),matches=text=>text.toLowerCase().includes(value);
    if(filter==="all" && !value)return rows;
    return rows.filter(({doc,row})=>{
      if(filter==="status" || filter==="reviewed"){
        if(resolved(row)!==(filter==="reviewed"))return false;
      } else if(filter!=="all" && row.kind!==filter)return false;
      return !value || matches(doc.name) || matches(row.tag) ||
        row.classes.some(c=>matches(c.code)||matches(c.name));
    });
  }

  function documentCards(state) {
    const cards=[], byNumber=new Map();
    state.documents.forEach((doc,index)=>{
      const number=docNumber(doc);
      let card=byNumber.get(number);
      if(!card){card={number,docs:[]};byNumber.set(number,card);cards.push(card);}
      card.docs.push({doc,index});
    });
    return cards;
  }
  function buildDocumentCards({el,t,tr,revisionLabel,onSelect}, state, selectedDoc) {
    const documents=el("details");documents.open=true;
    const cards=documentCards(state);
    documents.append(el("summary",t("document")+" · "+cards.length+(state.documents.length!==cards.length?" · "+tr("Editions","Редакции")+" · "+state.documents.length:"")));
    let near=0;const all=[];
    for(const card of cards){
      const block=el("section",null,"documentCard");
      block.append(el("h4",[card.number,card.docs.length>1?tr("Editions","Редакции")+" · "+card.docs.length:""].filter(Boolean).join(" · ")));
      for(const {doc,index:d} of card.docs){
        const warnings=[];
        if (doc.unreadable.length)warnings.push(t("unreadable")+": "+doc.unreadable.join(", "));
        if (doc.unsupported.length)warnings.push(t("unsupported")+": "+doc.unsupported.join(", "));
        if(warnings.length)block.append(el("p",doc.name+" · "+warnings.join(" · "),"warn"));
        const open=el("button",doc.name);open.type="button";open.onclick=()=>onSelect(doc);
        const stats=[revisionLabel(doc),doc.inspection?.at?t("checked"):t("working"),"Standard "+doc.standard.revision,doc.items.length||(warnings.length?"—":t("unmatched"))];
        const line=el("p");line.append(open," · "+stats.filter(Boolean).join(" · "));block.append(line);
        if(!selectedDoc||key(doc)===selectedDoc)doc.items.forEach((row,i)=>{all.push({doc,row,d,i});if(row.kind==="near")near++;});
      }
      documents.append(block);
    }
    return {documents,all,near};
  }
  function mount(opts) {
    let registerFormat="json";
    const displayProject=s=>/^[a-f0-9]{32,64}$/i.test(s) ? (ru()?"По идентификатору публикации":"Publication identifier") : s;
    const ru=()=>opts.language?.()==="ru",t=k=>word(ru(),k);
    const readOnly=()=>typeof opts.readOnly==="function" ? opts.readOnly() : !!opts.readOnly;
    const {el,button,bar,shell,shadow,dialog,header,status,content,footer}=reviewSurface(opts,t);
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
      if(dirtyComment) {
        const i=nextReport.documents.findIndex(d=>key(d)===dirtyComment.doc);
        const a=nextReport.documents[i]?.inspection;
        if(a && !a.at)nextReport=update(nextReport,i,{comment:dirtyComment.value});
      }
      await opts.set?.(validate(nextReport));fresh(token);report=nextReport;label();
    }
    function cache(doc,src) {
      if(!src.bytes && !src.file)return;
      originals.set(doc.sha256,src.file || src.bytes);
      let size=0;
      for(const [digest,value] of [...originals].reverse()){
        if(!(value instanceof Blob))size+=value.byteLength;
        if(size>192*1024*1024)originals.delete(digest);
      }
    }
    async function ingest(input,token,profile) {
      fresh(token);ok(!readOnly(),"changed");
      return processSource(await readSource(input),token,profile);
    }
    async function processSource(src,token,profile) {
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
      const identity=key({...src,revision:String(src.revision||""),standard});
      const existing=current()?.documents.find(d=>key(d)===identity);
      if(existing){cache(existing,src);pending.delete(signature);selectedDoc=key(existing);label();return current();}
      const context=src.name+" · "+standard.package+" · ";
      announce(context+t("processing"));
      if(!src.locations?.length)src.locations=await (opts.extract || global.EDWallReadPDF)(src.bytes);
      fresh(token);
      ok(src.locations.length<=500&&src.locations.reduce((n,b)=>n+(b.text?.length||0),0)<=2000000,"limit");
      if(src.locations.length>10){
        // Reject excessive native work before rendering pages or starting OCR.
        announce(context+tr("Checking limits","Проверка ограничений")+" · "+src.locations.length);
        await new Promise(resolve=>setTimeout(resolve,0));
        scan({...src,origin:opts.module,project:app()||standard.project,standard:data});
      }
      src.locations=await recognize(src.bytes,src.locations,(i,n)=>{
        fresh(token);
        announce(context+(src.textOnly?tr("Text layer","Текстовый слой"):t("ocr"))+" "+i+" / "+n);
      },"eng+rus",src.textOnly);
      src.history=maskHistory(current());
      fresh(token);
      const nextReport=scan({...src,origin:opts.module,project:app() || current()?.project || standard.project,standard:data});
      // Text-only mode skips rasterization. Resolve sheet geometry only for
      // affected pages, without running OCR or changing the original text.
      if(src.textOnly&&src.bytes&&global.EDWallReadPDF){
        const byPage=new Map();
        for(const row of nextReport.documents[0].items){
          if(row.method||row.bounds||!(row.kind==="near"||needsOriginal(row)))continue;
          if(!byPage.has(row.page))byPage.set(row.page,[]);
          byPage.get(row.page).push(row);
        }
        for(const [page,items] of byPage){
          fresh(token);
          const {image,marks,text}=await global.EDWallReadPDF(src.bytes,page);
          try{
            const block={marks,width:image.width,height:image.height};
            for(const item of items){
              if(text.slice(item.offset,item.offset+item.tag.length)!==item.tag)continue;
              const rect=nativeRect(block,item.offset,item.tag.length);
              if(validRect(rect))item.bounds=rect;
            }
          }finally{image.close();}
        }
      }
      await store(combine(current(),nextReport),token);
      selectedDoc=key(nextReport.documents[0]);
      cache(nextReport.documents[0],src);
      pending.delete(signature);label();
      if(dialog.open && !viewing)list();
      return current();
    }

    async function processBatch(inputs,token,data,dir=null) {
      fresh(token);
      const publication=dir && (data?.ClassRules || data?.masks) ? prepare(data).standard.package:"";
      issues=[];lastCount=0;
      for(const src of inputs){
        fresh(token);
        if(dir)ok(dir===folder,"changed");
        try {
          if(dir)await processEntry(src,token,data,publication);
          else {
            await ingest(src,token,data);
            const match=[...(current()?.documents||[])].reverse().find(d=>d.name===src.name);
            if(match)selectedDoc=key(match);
          }
          lastCount++;
        } catch(error) {
          fresh(token);issues.push(src.name+" · "+errorText(error));
        }
        if(!dir && dialog.open)announce(t("reading")+" "+lastCount+" / "+inputs.length);
      }
      fresh(token);label();
      if(dialog.open && !viewing)list();
      return dir?lastCount:current();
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
    async function processEntry({handle,name},token,data,publication) {
      // Compare content even when a replacement keeps the old size and timestamp.
      const src=await readSource({file:await handle.getFile(),name,revision:""});
      fresh(token);
      const signature=src.sha256+":"+publication;
      if(known.get(name)===signature)return;
      ok(!readOnly(),"changed");
      delete src.file; // Keep the exact bytes even if the file is replaced.
      await processSource(src,token,data);
      known.set(name,signature);
    }
    function checkFolder() {
      const dir=folder;
      return enqueue(async token=>{
        ok(dir && dir===folder,"changed");
        const files=[];
        await collect(dir,dir.name+"/",files);
        fresh(token);ok(dir===folder,"changed");
        return processBatch(files,token,await normalize(),dir);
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
      selectedDoc=reviewer="";dirtyComment=null;checks.clear();views.clear();textLayerOnly=false;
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
      a.href=URL.createObjectURL(value instanceof Blob?value:new Blob([value],{type:name.endsWith(".csv")?"text/csv;charset=utf-8":"application/json"}));
      shadow.append(a);a.click();a.remove();
      setTimeout(()=>URL.revokeObjectURL(a.href),30000);
    }
    let selectedDoc="", reviewer="", dirtyComment=null;
    const checks=new Map(), views=new Map();
    let textLayerOnly=false;
    const tr=(en,rus)=>ru()?rus:en;
    const ui=(en,rus,fn,style)=>{
      const control=el("button",tr(en,rus),style);control.type="button";
      control.onclick=task(fn);return control;
    };
    function change(snapshot,fn){
      return enqueue(async token=>{
        ok(current()===snapshot,"changed");
        const next=fn();
        await store(next,token);
      });
    }
    const selectedIndex=s=>Math.max(0,s.documents.findIndex(d=>key(d)===selectedDoc));
    function revisionLabel(doc){
      const value=issue(doc);
      const label=value&&value!==doc.sha256.slice(0,12)?tr("Revision ","Редакция ")+value:tr("Unnumbered revision","Редакция без номера");
      return doc.inspection?.sequence?label+" · "+t("order")+" "+doc.inspection.sequence:label;
    }
    function docTools(state){
      const index=selectedIndex(state), doc=state.documents[index], a=doc.inspection;
      const audit=opts.module==="Audit"&&!readOnly();
      const box=el("section",null,"inspector");
      const choice=el("select");choice.setAttribute("aria-label",t("document"));
      if(state.documents.length>1){
        choice.append(new Option(t("all"),""));
        for(const card of documentCards(state)) {
          const options=card.docs.map(({doc})=>new Option([doc.inspection?.at?t("checked"):t("working"),revisionLabel(doc),doc.name].join(" · "),key(doc)));
          if(card.docs.length>1){
            const group=el("optgroup");group.label=card.number+" · "+tr("Editions","Редакции")+" · "+card.docs.length;
            options.forEach(o=>group.append(o));choice.append(group);
          }else options.forEach(o=>choice.append(o));
        }
        choice.value=selectedDoc;
        choice.onchange=()=>{selectedDoc=choice.value;start=0;query="";filter="all";dirtyComment=null;list();};
        box.append(choice);
      }
      box.append(el("h3",docTitle(doc)+" · "+revisionLabel(doc)+" · "+(a?.at?t("checked"):t("working")),a?.at?"ok":""));
      box.append(el("small",["Standard "+doc.standard.revision,doc.standard.package,
        tr("Source revision","Версия поставки")+" · "+(doc.revision||"—"),
        tr("Report format","Формат отчёта")+" · PDF 1"].join("  /  ")));
      const prior=opts.previousReview?.() || opts.previous || priorReview(state,doc);
      if(prior){
        const diff=revisionDiff(prior,doc);
        const changes=el("details");
        changes.append(el("summary",tr("Compare with checked revision","Сравнение с проверенной редакцией")+" · "+revisionLabel(prior)+" · Standard "+prior.standard.revision));
        const labels=ru()?["Без изменений","Добавлены","Удалены","Изменены","Устранены","Не устранены","Новые замечания","Перепроверить по Standard"]:["Unchanged","Added","Removed","Changed","Resolved","Outstanding","New issues","Recheck against Standard"];
        Object.values(diff).forEach((tags,i)=>{
          const line=el("p",labels[i]+" · "+tags.length);
          for(const tag of tags.slice(0,60)){
            const find=el("button",tag);find.type="button";
            find.onclick=()=>{query=tag;start=0;filter="all";list();};
            line.append(" ",find);
          }
          changes.append(line);
        });
        const saveChanges=el("button",tr("Download differences (CSV)","Скачать изменения (CSV)"));
        saveChanges.type="button";
        saveChanges.onclick=()=>{
          const line=values=>values.map(v=>'"'+(/^(?:[\s\uFEFF]*[=+@-]|[ \uFEFF]*[\t\r\n])/.test(v)?"'":"")+String(v).replaceAll('"','""')+'"').join(",");
          const rows=[line([tr("Change","Изменение"),tr("Tag","Тег")])];
          Object.values(diff).forEach((tags,i)=>tags.forEach(tag=>rows.push(line([labels[i],tag]))));
          download(tr("Changes.csv","Изменения.csv"),new Blob(["\uFEFF"+rows.join("\r\n")],{type:"text/csv;charset=utf-8"}));
        };
        changes.append(saveChanges);
        box.append(changes);
        if(!a?.at)box.append(el("p",tr("Links belong to each revision. Earlier decisions are retained.","У каждой редакции свои связи. Решения по прежним редакциям сохранятся.")));
      }
      if(a) {
        const pending=doc.items.filter(r=>!resolved(r)).length;
        box.append(el("p",t("seen")+" "+a.seen.length+" / "+doc.pages+"     ·     "+t("status")+" "+pending+
          (a.ocr.length?"     ·     OCR "+a.ocr.join(", "):"")));
        if(a.ocr.length)box.append(el("p",t("ocrHelp")));
        renderMaskGroups(box,a,t,el);
      }
      const actions=bar(ui("Review pages","Просмотреть страницы",()=>preview(doc,null,
        Array.from({length:doc.pages},(_,i)=>i+1).find(n=>!a?.seen.includes(n))||1),"active"));
      box.append(actions);
      const number=el("input"),revision=el("input"),sequence=el("input");
      number.value=docNumber(doc);revision.value=issue(doc);
      sequence.value=a?.sequence||"";sequence.inputMode="numeric";
      sequence.placeholder=tr("Automatic","Автоматически");
      const identification=()=>{
        const order=sequence.value.trim();
        ok(!order||/^[1-9][0-9]{0,8}$/.test(order),"orderError");
        const proposed=revision.value.trim(),num=number.value.trim()||doc.name;
        if(doc.items.some(r=>r.reviews.length))
          ok((!a.issue||a.issue===proposed)&&(!a.number||a.number===num),"conflict");
        return {number:num,issue:proposed,sequence:order};
      };
      const fields=()=>({...identification(),reviewer:opts.user || reviewer.trim(),comment:dirtyComment?.doc===key(doc)?dirtyComment.value:a?.comment||""});
      const withFields=()=>a&&!a.at?{...doc,inspection:{...a,...fields()}}:doc;
      if(a && audit && !a.at){
        const author=el("input"),comment=el("textarea");
        author.placeholder=t("author");author.setAttribute("aria-label",t("author"));
        author.value=opts.user||reviewer||a.reviewer;author.maxLength=512;author.readOnly=!!opts.user;
        reviewer=author.value;
        author.oninput=()=>{reviewer=author.value;};
        comment.value=fields().comment;
        comment.rows=2;comment.maxLength=4096;comment.placeholder=t("documentNote");
        comment.setAttribute("aria-label",t("documentNote"));
        comment.oninput=()=>{dirtyComment={doc:key(doc),value:comment.value};};
        const persist=()=>change(state,()=>update(state,index,fields()));
        const ruleFiles=el("input");
        ruleFiles.type="file";ruleFiles.multiple=true;ruleFiles.accept=".json";ruleFiles.hidden=true;
        const checked=checks.get(doc.sha256);
        const load=ui("Load issued ranges and register","Загрузить выданные диапазоны и ведомость",()=>ruleFiles.click());
        ruleFiles.onchange=task(async()=>{
          const files=Array.from(ruleFiles.files);
          ok(files.length===2&&files.every(f=>f.size<=16*1024*1024),"standard");
          const inputs=await Promise.all(files.map(async file=>JSON.parse(await file.text())));
          const result=rangeReview(inputs.find(v=>v?.purpose==="E02"),inputs.find(Array.isArray),state.project);
          const match=result.results.filter(r=>r.document===number.value.trim()&&r.documentRevision===revision.value.trim());
          ok(current()===state&&match.length&&result.results.every(r=>r.projectId===state.project),"standard");
          checks.set(doc.sha256,result);show();
        });
        actions.append(load,ruleFiles);
        if(checked){
          const held=checked.results.filter(r=>r.document===docNumber(doc)&&r.documentRevision===issue(doc)&&r.errors.length);
          box.append(el("p",tr("Held for review","Требуют проверки")+" · "+held.map(r=>r.line+" "+r.tag).join(", ")));
        }
        const bulk=ui("Confirm matching tags","Подтвердить совпавшие теги",()=>change(state,()=>{
          const who=fields().reviewer;
          const note=checked?tr("Matches Standard","Соответствует Standard"):
            tr("Mask checked without range rules","Проверена маска без проверки диапазона");
          return accept(update(state,index,fields()),index,who,note,checked);
        }));
        if(!checked){
          const consent=el("label"),tick=el("input");
          tick.type="checkbox";bulk.disabled=true;
          tick.onchange=()=>{bulk.disabled=!tick.checked;};
          consent.append(tick,el("span",tr("Check masks only, without number ranges",
            "Проверить только маски, без диапазонов номеров")));
          actions.append(consent);
        }
        actions.append(bulk);
        const identity=bar();
        for(const [input,title] of [[number,tr("Document number","Номер документа")],[revision,tr("Document revision","Ревизия документа")],[sequence,t("order")]]){
          const label=el("label",title+" ");
          input.maxLength=input===sequence?9:512;input.setAttribute("aria-label",title);
          label.append(input);identity.append(label);
        }
        identity.append(ui("Save revision","Сохранить ревизию",persist));
        box.append(identity,el("small",tr("A higher order takes priority. Leave blank for automatic ordering.",
          "Больший номер имеет приоритет. Оставьте поле пустым для автоматического выбора.")));
        box.append(bar(author,comment,ui("Save note","Сохранить комментарий",persist)));
      }else if(a){
        box.append(el("p",[a.reviewer,a.at,a.comment].filter(Boolean).join(" · ")));
      }
      const delivery=reportDownloads({tr,bar,ui,download,ru},doc,withFields,()=>displayProject(state.project));
      if(a && audit && !a.at){
        delivery.append(ui("Mark as checked","Проверен",async()=>{
          const info=fields();
          ok(info.reviewer,"authorNeeded");
          ok(a.seen.length===doc.pages,"pagesLeft");
          ok(doc.items.every(resolved),"unfinished");
          if(doc.unsupported.length||doc.unreadable.length)ok(info.comment.trim(),"describe");
          await enqueue(async token=>{
            ok(state===current(),"changed");
            const next=update(state,index,{...info,at:new Date().toISOString()});
            const one={...next,documents:[next.documents[index]]};
            const all=revisionLinks(next,next.documents[index],prior&&docNumber(prior)===info.number?prior:null),approved=checkedRegistry(one);
            if(opts.finish)await opts.finish(one,all,approved);
            else if(opts.onLinks && (all.events.length||all.editions?.length))await opts.onLinks(all);
            fresh(token);
            await store(next,token);
            dirtyComment=null;
          });
        },"active"));
        box.append(el("p",t("finishHelp")));
      }
      if(a?.at){
        const one={...state,documents:[doc]},approved=checkedRegistry(one);
        const amount=global.EDWallLinks.rows(approved).length;
        box.append(el("p",tr("Approved links for Handover","Проверенные связи для Handover")+" · "+amount,"ok"));
        if(opts.connected){
          box.append(el("p",tr("Audit synchronizes reviewed links through Hub.","Audit синхронизирует проверенные связи через Hub.")));
        }else{
          const format=global.EDWallLinks.formatPicker(ru());
          format.value=registerFormat;
          format.onchange=()=>{registerFormat=format.value;};
          delivery.append(format);
          async function saveRegister(name,registry){
            const ext=format.value;
            download(name+"."+ext,await global.EDWallLinks.exchangeFile(registry,ext,ru()));
          }
          if(amount||approved.editions?.length)delivery.append(ui("Save for Handover","Сохранить для Handover",()=>
            saveRegister("Handover - "+tr("approved links","проверенные связи"),approved)));
          delivery.append(ui("Save links for Audit, Hub and 3D","Сохранить связи для Audit, Hub и 3D",()=>
            saveRegister(tr("Document links","Связи с документами"),revisionLinks(state,doc,prior))));
        }
      }
      box.append(delivery);content.append(box);
    }
    function navigation(doc,item,page,canvas,sheet,controls){
      pageControls({current,opts,readOnly,el,t,task,ui,bar,change,preview,list,content},doc,page,canvas,sheet,controls);
    }
    function reviewForm(d,i){
      viewing=true;
      const snapshot=current();
      async function submitRecord(record){
        await enqueue(async token=>{
          ok(JSON.stringify(snapshot)===JSON.stringify(current()),"changed");
          reviewer=record.author;
          const reviewed=review(snapshot,d,i,record);
          await store(snapshot.documents[d].inspection?update(reviewed,d,{reviewer}):reviewed,token);
        });
      }
      showDecisionForm({snapshot,el,t,content,dialog,button,list,opts,readOnly,reviewer,task,submitRecord},d,i);
    }
    async function preview(doc,item,page=item?.page||1){
      const token=epoch(),turn=++generation;
      const location=key(doc)+":"+page;
      const prior=views.get(location);
      if(!item&&prior?.selection)item=doc.items.find(row=>row.page===page&&
        row.offset===prior.selection.offset&&row.tag===prior.selection.tag)||null;
      const restore=prior&&prior.selection?.offset===item?.offset&&prior.selection?.tag===item?.tag;
      viewing=true;
      const original=originals.get(doc.sha256);
      content.replaceChildren(button("back",list),el("h3",doc.name+" · "+t("page")+" "+page+(item?" · "+item.tag:"")));
      if(item){
        const alternatives=new Set([item.alternative,...item.reviews.filter(r=>r.action==="comment").map(r=>r.suggestion)]);
        for(const other of alternatives)if(other&&other!==item.tag)
          content.append(el("p",t("compareReading")+" · "+other+" ↔ "+item.tag,"warn"));
      }
      dialog.scrollTop=0;
      if(!original) {
        announce("");
        content.append(choose("source",".pdf",false,async([file])=>{
          ok(file.size<=128*1024*1024,"limit");
          const sha=await hash(await file.arrayBuffer());
          fresh(token);ok(sha===doc.sha256,"digest");
          originals.set(sha,file);
          await preview(doc,item,page);
        }));
        return;
      }
      const bytes=original instanceof Blob ? new Uint8Array(await original.arrayBuffer()) : original;
      ok(await hash(bytes)===doc.sha256,"digest");
      const {image,marks,text}=await global.EDWallReadPDF(bytes,page);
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
      const targets=markPage(ctx,canvas,doc,item,page,marks,text);
      canvas.setAttribute("aria-label",item?.fragment||doc.name);
      const focus=()=>{const hit=targets[0];if(!hit)return;sheet.scrollLeft=hit.x*canvas.clientWidth/canvas.width-sheet.clientWidth/2;
        sheet.scrollTop=hit.y*canvas.clientHeight/canvas.height-sheet.clientHeight/2;};
      const saveView=()=>{
        if(turn===generation)views.set(location,{selection:item?{tag:item.tag,offset:item.offset}:null,
          zoom:canvas.classList.contains("zoom"),x:sheet.scrollLeft,y:sheet.scrollTop});
      };
      sheet.addEventListener("scroll",saveView);
      const controls=bar(button("zoom",()=>{canvas.classList.add("zoom");focus();saveView();}),
        button("fit",()=>{canvas.classList.remove("zoom");focus();saveView();}),el("span",item?t(item.kind):""));
      content.append(controls,sheet,el("p",item?.fragment||""));
      navigation(doc,item,page,canvas,sheet,controls);
      announce("");
      if(restore){
        canvas.classList.toggle("zoom",prior.zoom);
        sheet.scrollLeft=prior.x;sheet.scrollTop=prior.y;
      }else focus();
      saveView();sheet.focus({preventScroll:true});
    }

    function list(){
      generation++;viewing=false;dialog.scrollTop=0;
      const state=current();
      announce(issues.length?t("failed")+": "+issues.length:pending.size?t("noRules"):"",!!issues.length);
      const tools=bar();
      content.replaceChildren(tools);
      if(!readOnly()&&!opts.isolated){
        const layer=el("input"),layerLabel=el("label");
        layer.type="checkbox";layer.checked=textLayerOnly;
        layer.onchange=()=>{textLayerOnly=layer.checked;};
        layerLabel.append(layer,el("span",tr("Digital registers only · skip images on pages with text",
          "Только для электронных ведомостей · пропускать изображения на листах с текстом")));
        tools.append(layerLabel);
        tools.append(choose("standard",".xlsx,.zip",false,async([file])=>applyStandard(await publication(file))),
          choose("pdf",".pdf",true,files=>enqueue(token=>processBatch(files.map(file=>({file,name:file.name,textOnly:textLayerOnly})),token)),"active"),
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
        const caption=el("p","Standard · "+data.package+" · "+data.revision);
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
      docTools(state);
      const actions=bar(button("export",task(async()=>{
        const token=epoch(),body=await pack(state);
        fresh(token);download(ru()?"Проверка тегов PDF.json":"PDF tag review.json",JSON.stringify(body));
      })),button("csv",()=>download(ru()?"Проверка тегов PDF.csv":"PDF tag review.csv",csv(state,ru()))));
      if(opts.onLinks && !readOnly() && opts.module!=="Handover" && !opts.isolated && state.documents.some(d=>!d.inspection))actions.append(button("links",async()=>{
        try {await opts.onLinks(toLinks({...state,documents:state.documents.filter(d=>!d.inspection)},opts.module));announce(t("linkSaved"));}
        catch(e){announce(errorText(e),true);}
      }));
      content.append(actions);
      const {documents,all,near}=buildDocumentCards(
        {el,t,tr,revisionLabel,onSelect:doc=>{selectedDoc=key(doc);start=0;query="";filter="all";dirtyComment=null;list();}},
        state,selectedDoc);
      const input=el("input");input.type="search";input.placeholder=t("filter");input.value=query;
      input.setAttribute("aria-label",t("filter"));
      const chooseStatus=el("select");chooseStatus.setAttribute("aria-label",t("review"));
      for(const [id,title] of [["all","all"],["exact","matches"],["near","deviations"],["status","status"],["reviewed","reviewed"]]){
        const option=el("option",t(title));option.value=id;chooseStatus.append(option);
      }
      chooseStatus.value=filter;
      const pager=bar(),entries=el("div");
      const desk=el("div",null,"desk"),side=el("aside"),work=el("section",null,"worklist");
      const controls=el("div",null,"filters"),columns=el("div",null,"columnHeads");
      columns.append(el("span",tr("Tag / page","Тег / страница")),el("span",tr("Standard / class","Standard / класс")),
        el("span",tr("Decision","Решение")),el("span",tr("Actions","Действия")));
      const files=el("details");
      files.append(el("summary",tr("Files and rules","Файлы и правила")),tools);
      files.open=true;
      const inspector=content.querySelector(".inspector");
      const other=Array.from(content.children).filter(node=>node!==inspector && node!==actions);
      side.append(inspector);
      if(tools.children.length)side.append(files);
      side.append(...other,actions,documents);
      const legend=el("strong",tr("Exact","Точные")+" · "+(all.length-near)+"    "+tr("Review","Проверить")+" · "+near);
      controls.append(bar(legend,input,chooseStatus,pager),columns);
      work.append(controls,entries);desk.append(side,work);content.replaceChildren(desk);

      function draw(found=matchingRows(all,filter,query)) {
        if(start>=found.length)start=0;
        pager.replaceChildren(el("small",found.length?(start+1)+"–"+Math.min(start+25,found.length)+" / "+found.length:t("empty")));
        if(start>0)pager.append(button("back",()=>{start-=25;draw(found);}));
        if(start+25<found.length)pager.append(button("more",()=>{start+=25;draw(found);}));
        work.scrollTop=0;entries.replaceChildren();
        for(const {doc,row,d,i} of found.slice(start,start+25)) {
          entries.append(reviewRow({el,t,tr,bar,button,task,preview,reviewForm},doc,row,d,i));
        }
      }
      input.oninput=()=>{query=input.value;start=0;draw();};
      chooseStatus.onchange=()=>{filter=chooseStatus.value;start=0;draw();};
      draw();
    }
    function show() {
      const heading=opts.module==="Audit"?tr("PDF tag review","Нормоконтроль тегов PDF"):t("report");dialog.setAttribute("aria-label",heading);
      dialog.lang=ru()?"ru":"en";
      dialog.classList.toggle("dark",document.documentElement.dataset.theme==="dark" ||
        document.documentElement.classList.contains("dark"));
      header.replaceChildren(el("h2",heading),button("close",()=>dialog.close()));
      footer.textContent=(opts.module==="Audit"?"":t("openAudit")+" ")+t("local");
      if(!dialog.open)dialog.showModal();
      list();
    }
    dialog.addEventListener("close",()=>{if(!dialog.open){generation++;viewing=false;content.replaceChildren();}});
    function refresh(){label();if(dialog.open)show();}
    function destroy(){clear();launcher.remove();shell.remove();}
    label();
    return {show,refresh,destroy,openLink(row){
      const doc=current()?.documents.find(d=>d.sha256===row.sha256&&d.name===row.document&&issue(d)===row.revision);
      if(!doc)return false;
      const item=doc.items.find(r=>r.tag===row.tag&&r.page===row.page&&String(r.offset)===row.locator);
      if(!item)return false;
      selectedDoc=key(doc);show();preview(doc,item);return true;
    },load(next,file){
      clear();validate(next);
      if(app())ok(next.project===app(),"project");
      if(file)originals.set(next.documents[0].sha256,file);
      report=next;label();
    },applyStandard,clear,current,checkFolder,scan:src=>enqueue(token=>ingest(src,token))};
  }
  global.EDWallPDF=Object.freeze({rangeReview,priorReview,maskHistory,wordBox,recognize,revisionDiff,revisionLinks,scan,prepare,validate,combine,review,pack,unpack,toLinks,checkedRegistry,inspectPDF,manual,update,accept,attachment,workbook,publication,csv,mount});
})(globalThis);
