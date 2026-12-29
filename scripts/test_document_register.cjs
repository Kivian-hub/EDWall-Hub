// The same scripts run inside the self-contained Hub and in a local server tab.
const assert = require("node:assert/strict");
const {createHash, webcrypto} = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const read = file => fs.readFileSync(path.join(__dirname, "..", file), "utf8");
const fixture = JSON.parse(read("fixtures/hub-project.json"));
const hash = buffer => createHash("sha256").update(buffer).digest("hex");
const scripts = ["document-register", "pdf-review", "project", "receive"]
  .map(name => read("src/portable/" + name + ".js"));
const html = read("portable/EDWall.html");
for (const script of scripts) assert(html.includes(script));
const {L, P, decode} = vm.runInNewContext(scripts.join("\n") +
  "\n({L:EDWallLinks,P:EDWallPDF,decode:decodeCatalog})", {
  fixture, TextDecoder, TextEncoder, ArrayBuffer, crypto:webcrypto, location:{hash:""}
});

async function run() {
  const scope = "North", asOf = "2026-12-28T11:00:00.000Z";
  const standard = {
    Manifest: {project_id:scope,revision:2,package_id:"Issue-2"},
    Classes: [{id:"pump",name:"Pump"}],
    ClassRules: [{class_id:"pump",expression:"^P-[0-9]{3}$"}]
  };
  const draft = P.scan({origin:"Hub",standard,name:"A.pdf",revision:"2",
    sha256:"0".repeat(64),locations:[{text:"P-101 P-1O1"},{text:""},{text:"P-101"}]});
  const doc = draft.documents[0];
  assert.equal(doc.unreadable[0],2);
  assert.equal(doc.items.length,3);
  assert.equal(doc.items[0].kind,"exact");
  assert.equal(doc.items[1].kind,"near");
  assert.equal(doc.items[2].page,3);
  const decision = {action:"correct",author:"Reviewer",note:"Check the middle digit",at:asOf,suggestion:"P-101"};
  assert.throws(() => P.review(draft,0,1,{...decision,suggestion:"P-10O"}));
  const reviewed = P.review(draft,0,1,decision);
  const saved = await P.pack(reviewed);
  assert.equal(P.combine(await P.unpack(saved),draft).documents[0].items[1].reviews[0].author,"Reviewer");
  await assert.rejects(P.unpack({...saved,sha256:"f".repeat(64)}));
  const links = L.select(P.toLinks(draft,"Hub"),["P-101"]);
  assert.equal(L.rows(links).length,2);
  assert.equal(L.rows(L.merge(links,links)).length,2);
  assert.throws(() => L.merge(L.empty("South"),links));
  const documentLinks = await L.seal(links);
  const nonce = "ac".repeat(16);
  async function receive(tags,project=scope,seal=documentLinks) {
    const issue = {scope:project,asOf,tags,documentLinks:seal};
    const body = {schema:"edwall.handover.catalog.v3",source:"Handover",
      ...issue,sha256:hash(JSON.stringify(issue))};
    const bytes = new TextEncoder().encode(JSON.stringify(body)).buffer;
    return decode({type:"edwall.portable.send.v1",sender:"Handover",receiver:"Hub",
      nonce,count:tags.length,standard:null,bytes,sha256:hash(new Uint8Array(bytes))},nonce);
  }
  const received = await receive(["P-101"]);
  assert.equal(received.provenance.source,"Handover");
  assert.equal((await L.seal(received.documentLinks)).sha256,documentLinks.sha256);
  await assert.rejects(receive(["P-201"]));
  await assert.rejects(receive(["P-101"],"South"));
  await assert.rejects(receive(["P-101"],scope,{...documentLinks,sha256:"f".repeat(64)}));
}
run().then(() => console.log("PDF review and document register checks passed.")).catch(error => {
  console.error(error);
  process.exitCode = 1;
});
