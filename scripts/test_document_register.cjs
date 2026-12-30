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

// Exercise the same drawing in every input order, including a revision with no tags.
function testRevisionOrder(L) {
  const project = "[N-01] Station";
  const orders = [[0,1,2],[0,2,1],[1,0,2],[1,2,0],[2,0,1],[2,1,0]];
  for (const indices of orders) {
    for (const numbered of [false, true]) {
      const editions = indices.map(i => ({
        document:"Sheet"+i+".pdf", revision:["A9","A10","A11"][i], number:"D-100",
        publication:"a".repeat(64), at:"2030-01-01T00:00:00Z", author:"Engineer",
        sha256:String(i+1).repeat(64), ...(numbered ? {sequence:String(3-i)} : {})
      }));
      const events = editions.map(({document,revision,sha256,at,publication}) => ({
        id:"review-pdf:"+JSON.stringify(["Audit",sha256,document,revision,publication,1,27]),
        parent:"", tag:"P-101", document, revision, origin:"mention", module:"Audit",
        sha256, page:1, locator:"27", fragment:"P-101", author:"", at, note:"", action:"found"
      }));
      const packet = {...L.empty(project), editions, events};
      const state = L.merge(L.empty("[N-01] Renamed"),packet);
      const current = L.rows(state).filter(row => !row.historic);
      assert.equal(current.length,1);
      assert.equal(current[0].revision,numbered ? "A9" : "A11");
      const unchanged = L.empty("[N-02] Station");
      assert.throws(() => L.merge(unchanged,packet));
      assert.equal(unchanged.events.length,0);
      const older = events.filter(e => e.revision!==current[0].revision);
      const rows = L.rows(L.merge(L.empty(project),{...packet,events:older}));
      assert.equal(rows.length,2);
      assert(rows.every(row => row.historic));
    }
  }
}
testRevisionOrder(L);
