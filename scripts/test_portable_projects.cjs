// Exercise the same project parser and exact search used in the Portable catalog.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const read = (...parts) => fs.readFileSync(path.join(__dirname, "..", ...parts), "utf8");
const source = read("src", "portable", "project.js");
const html = read("portable", "EDWall.html");
assert(html.includes(source));
const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)];
assert.equal(scripts.length, 1);
new vm.Script(scripts[0][1]);
const {readProjectFile, searchRecords, suggestRecords, validate, boundedStructure} = vm.runInNewContext(
  source + "\n({readProjectFile, searchRecords, suggestRecords, validate, boundedStructure})", {TextDecoder});
const fixture = JSON.parse(read("fixtures", "hub-project.json"));
const file = (content) => new Blob([content]);

async function testCatalog() {
  const receiver = read("src", "portable", "receive.js");
  assert(html.includes(receiver));
  const {decodeCatalog:decode,rememberCatalog,sourceReference,searchRecords:find} = vm.runInNewContext(source + "\n" + receiver + "\n({decodeCatalog,rememberCatalog,sourceReference,searchRecords})", {
    fixture, TextDecoder, ArrayBuffer, crypto: require("node:crypto").webcrypto, location: {hash: ""}
  });
  const nonce = "ab".repeat(16);
  const body = {schema: "edwall.handover.catalog.v1", scope: "Test", asOf: "2026-12-26T08:01:05.020Z",
    sha256: "c0".repeat(32), tags: ["001", "тег-2"]};
  function message(changes = {}) {
    const bytes = new TextEncoder().encode(JSON.stringify({...body, ...changes})).buffer;
    return {type: "edwall.portable.send.v1", sender: "Handover", receiver: "Hub", nonce, standard: null,
      count: 2, bytes, sha256: require("node:crypto").createHash("sha256").update(new Uint8Array(bytes)).digest("hex")};
  }
  // An invalid identifier cannot survive a save/download cycle unchanged.
  for (const value of ["broken\ud800", "\udc00tail", "end\0hidden"]) {
    await assert.rejects(decode(message({tags:["001",value]}),nonce));
  }
  const scope = "N".repeat(238)+"🚢"+"W".repeat(31);
  const long = await decode(message({scope}), nonce);
  assert.equal(long.scope,scope);
  assert.equal(long.data.project.scope.en,"N".repeat(238)+"…");
  const first = await decode(message(), nonce);
  const {data, packet, provenance} = first;
  assert.equal(provenance.asOf,body.asOf);
  assert.equal(provenance.engineeringRevision,null);
  assert.equal(provenance.catalogDigest,message().sha256);
  const entries=[{data:fixture}];
  assert.equal(rememberCatalog(entries,first),first);
  first.query="тег-2";
  assert.equal(rememberCatalog(entries,await decode(message(),nonce)).query,"тег-2");
  const conflict=await decode(message({tags:["001","other"]}),nonce);
  assert.throws(()=>rememberCatalog(entries,conflict),/Conflicting register/);
  assert.equal(entries.length,2);
  const standard = {revision:"R02",publicationSha256:"ab".repeat(32),stageId:"stage-1",
    classId:"class-1",propertyId:"property-1",requirementId:"rule-1"};
  const anchor = {project:"Project-A",site:"North",position:"Pump-001",instance:"M010",
    revision:"R04",document:"Motors.csv",tag:"M-102",cell:"A2",source:"ef".repeat(32),standard};
  const linked = {schema:"edwall.handover.catalog.v2", anchors:[anchor,
    {...anchor,site:"South",instance:"M020",cell:"A3",standard:null}]};
  const second = await decode(message(linked), nonce);
  const rows = second.data.records;
  const search = q => find(rows,q).map(r=>r.tag);
  const ref = sourceReference(second,rows[1],"Audit");
  assert.deepEqual([...search("M-102")],body.tags);
  assert.deepEqual([...search("M020")],[body.tags[1]]);
  assert.deepEqual([...search("M-010")],[]);
  assert.deepEqual([...search("Motors.csv")],body.tags);
  assert.deepEqual(JSON.parse(JSON.stringify(ref)),{schema:"edwall.source.v1",module:"Audit",
    packet:body.sha256,position:2,tag:body.tags[1],anchor:linked.anchors[1]});
  assert.equal(second.provenance.engineeringRevision,null);
  assert.equal(second.provenance.linked,true);
  assert.equal(rows[0].revision,body.asOf);
  assert.equal(rows[0].tag,body.tags[0]);
  assert.equal((await decode(message({...linked,anchors:[null,null]}),nonce)).provenance.linked,false);
  for (const anchors of [[],[anchor],{},[anchor,anchor,null],[true,null],
      ...[{source:null},{source:"ff"},{tag:" "},{document:"\u0000"},{project:"X".repeat(241)},
          {revision:""},{comments:"private"},{standard:{...standard,secret:1}},{standard:{...standard,publicationSha256:"0"}}]
        .map(change=>[{...anchor,...change},null])]) {
    await assert.rejects(decode(message({...linked,anchors}),nonce));
  }
  assert.deepEqual(Object.keys(data.records[0]).sort(),["attribute","document","evidence","module","name","revision","tag"]);
  assert.equal(packet, body.sha256);
  assert.equal(searchRecords(data.records, body.tags[1])[0].evidence, "Handover #2");
  assert(data.modules.every(row => !row.demoEntry));
  assert.equal(data.routes.length, 0);
  for (const change of [{count: 1}, {count: 100001}, {sender: "Audit"}, {receiver: "Audit"}, {nonce: "bad"},
    {sha256: "0".repeat(64)}, {standard: {}}, {bytes: new ArrayBuffer(32 * 1024 * 1024 + 1)}]) {
    await assert.rejects(decode({...message(), ...change}, nonce));
  }
  for (const change of [{scope: ""}, {tags: ["a", "a"]}, {tags: ["a", " "]}, {tags: ["a", "x".repeat(241)]},
    {asOf: "2026-02-29T00:00:00Z"}, {sha256: "invalid"}, {schema: "unknown"}, {url: "unknown"}]) {
    await assert.rejects(decode(message(change), nonce));
  }
  console.log("Handover catalog, digest, routing, limits and rejected payloads passed");
}

async function test() {
  const sample = JSON.stringify(fixture);
  const field = /"tag":"/;
  assert(field.test(sample));
  for (const key of ['"tag"', '"t\\u0061g"']) {
    const ambiguous = sample.replace(field, key+':"007","tag":"');
    assert.equal((await readProjectFile(file(ambiguous))).error,"invalid");
  }
  for (const n of [7,8,9]) {
    const document = {...fixture,extra: JSON.parse("[".repeat(n-1)+"0"+"]".repeat(n-1))};
    const read = await readProjectFile(file(JSON.stringify(document)));
    assert.equal(Boolean(read.data),n<=8);
  }
  await testCatalog();
  const routes = Array.from({length: 1000}, (_, i) => ({...fixture.routes[0], operation: "OP-" + i}));
  const records = Array.from({length: 100000}, (_, i) => ({...fixture.records[0], tag: "T-" + i}));
  const catalog = {...fixture, records, routes};
  const text = JSON.stringify(catalog);
  const limit = 32 * 1024 * 1024;
  const filled = file(text + " ".repeat(limit - Buffer.byteLength(text)));
  assert.equal(filled.size, limit);
  const project = (await readProjectFile(filled)).data;
  assert.equal(project.records.length, 100000);
  assert.equal(project.routes.length, 1000);
  assert.equal(searchRecords(project.records, "T-99999")[0].tag, "T-99999");
  for (const q of ["T-100000", "t-99999", "T-99999 ", "Т-99999"]) {
    assert.equal(searchRecords(project.records, q).length, 0);
  }
  for (const q of ["", records[0].document, records[0].attribute]) {
    assert.equal(searchRecords(project.records, q).length, 100000);
  }
  assert.equal((await readProjectFile({size: limit + 1})).error, "tooLarge");
  for (const change of [{records: [...records, records[0]]}, {routes: [...routes, fixture.routes[0]]}]) {
    assert.equal(validate({...fixture, ...change}), false);
    assert.equal((await readProjectFile(file(JSON.stringify({...fixture, ...change})))).error, "tooLarge");
  }
  const special = '"\\[[]],}{'.repeat(26).padEnd(240, "Я");
  const valid = {...fixture, records: [{...records[0], tag: special}]};
  const restored = (await readProjectFile(file(JSON.stringify(valid)))).data;
  assert.equal(searchRecords(restored.records, special).length, 1);
  valid.records[0].tag += "X";
  assert.equal((await readProjectFile(file(JSON.stringify(valid)))).error, "invalid");
  assert(!boundedStructure("[".repeat(30000) + "]".repeat(30000)));
  assert(!boundedStructure("[" + "0,".repeat(1500001) + "0]"));
  await assert.rejects(readProjectFile(file(Uint8Array.of(0xff, 0x80))));
  await assert.rejects(readProjectFile(file('{"broken":1')));
  console.log("Portable project limits, malformed input and 100,000-record search passed");
}

test().catch(error => { console.error(error); process.exitCode = 1; });

const variants = ["M-102", "m-102", "P-001"].map(tag => ({
  tag, document: "Ref", attribute: "Name", name: {en: "Pump", ru: "Насос"}
}));
for (const term of ["M-10", " M - 1 0 2 ", "m-102"]) {
  assert.deepEqual([...suggestRecords(variants, term)], ["M-102", "m-102"]);
}
assert.equal(searchRecords(variants, "m-102").length, 1);
assert.equal(searchRecords(variants, "M-10").length, 0);
assert.equal(suggestRecords(variants, "   ").length, 0);

{
  const source = JSON.parse(fs.readFileSync(path.join(__dirname, "../fixtures/hub-project.json"), "utf8"));
  const [first, second] = source.records;
  first.aliases = ["Old-0007"];
  second.aliases = ["old-0007"];
  assert(validate(source));
  assert.deepEqual([...suggestRecords(source.records, "old- 0007")], [first.tag,second.tag]);
  assert.equal(searchRecords(source.records, "Old-0007").length, 0);
  assert.equal(searchRecords(source.records, first.tag)[0], first);
  first.aliases.push("Old-0007");
  assert(!validate(source));
  first.aliases = ["   "];
  assert(!validate(source));
}
