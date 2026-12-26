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

async function test() {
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
