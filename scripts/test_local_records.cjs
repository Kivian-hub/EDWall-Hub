const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const source = ["project.js","local_records.js"]
  .map(f=>fs.readFileSync(path.join(__dirname,"../src/portable",f),"utf8")).join("\n");
const records = vm.runInNewContext(source + "\nLocalRecords;");
const data={project:{id:"Station",revision:"R1"}};
const initial=records.create(data);
const at="2026-01-01T12:00:00.000Z";
const transfer={id:"a".repeat(32),sha256:"b".repeat(64),at,size:81,filename:"Export.json",
    from:"Audit",to:"Handover",owner:"Engineer",version:"R2",note:"Review properties",response:null};
const first=records.add(initial,data,transfer);
assert.throws(()=>records.add(first,data,{...transfer,id:"c".repeat(32)}),/duplicateTransfer/);
const pending=records.snapshot(first,data,"Sent",at);
const receipt={format:"edwall.hub.receipt.v1",project:"Station",revision:"R1",operation:transfer.id,from:"Audit",
    to:"Handover",version:"R2",sha256:transfer.sha256,status:"received",person:"Reviewer",reply:"File checked",at};
for(const field of ["project","revision","operation","version","sha256","from","to","status"]) {
    assert.throws(()=>records.respond(pending,data,transfer,{...receipt,[field]:"changed"}),/wrongReceipt/);
}
const received=records.respond(pending,data,transfer,receipt);
const final=records.snapshot(received,data,"Received",at);
assert.equal(initial.entries.length,0);
assert.equal(pending.entries[0].response,null);
assert.equal(final.baselines[0].items[0].status,"pending");
assert.equal(final.baselines[1].items[0].status,"received");
assert.throws(()=>records.respond(received,data,received.entries[0],{...receipt,status:"returned"}),/conflict/);
assert.throws(()=>records.verify(final,{project:{...data.project,revision:"R2"}}),/invalid/);
const saved=JSON.parse(JSON.stringify(final));
records.verify(saved,data);
saved.baselines[1].items[0].version="R3";
assert.throws(()=>records.verify(saved,data),/invalid/);
console.log("Journal isolation, duplicate transfers, snapshots and receipt validation passed.");
