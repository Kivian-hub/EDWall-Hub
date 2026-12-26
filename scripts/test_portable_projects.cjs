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
const {readProjectFile, searchRecords, validate, boundedStructure} = vm.runInNewContext(
  source + "\n({readProjectFile, searchRecords, validate, boundedStructure})", {TextDecoder});
const fixture = JSON.parse(read("fixtures", "hub-project.json"));
const file = (content) => new Blob([content]);

async function testCatalog() {
  const receiver = read("src", "portable", "receive.js");
  assert(html.includes(receiver));
  const decode = vm.runInNewContext(source + "\n" + receiver + "\ndecodeCatalog", {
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
  const {data, packet} = await decode(message(), nonce);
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
