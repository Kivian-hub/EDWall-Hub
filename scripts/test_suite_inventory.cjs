"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {createHash} = require("node:crypto");
const {verifySuite, readInventory} = require("./suite_inventory.cjs");
const hash = data => createHash("sha256").update(data).digest("hex");
const dir = fs.mkdtempSync(path.join(require("node:os").tmpdir(), "suite-test-"));
const write = (name, value) => fs.writeFileSync(path.join(dir, name), value);
try {
  const index = hash("page") + "  EDWall.html\n";
  write("FILES.sha256", index);
  const read = () => readInventory(dir, {[hash(index)]: "Test"});
  assert.throws(read, /Missing/);
  write("Wrong.html", "page");
  assert.throws(read, /Unexpected/);
  fs.renameSync(path.join(dir, "Wrong.html"), path.join(dir, "EDWall.html"));
  assert.equal(read().files.size, 1);
  assert.throws(() => verifySuite(dir), /Unrecognized/);
  write("EDWall.html", "changed");
  assert.throws(read, /Digest mismatch/);
  for (const bad of [index + index, hash("x") + "  ../example.html\n", "bad"]) {
    write("FILES.sha256", bad);
    assert.throws(() => readInventory(dir, {[hash(bad)]: "Test"}), /Invalid|Duplicate/);
  }
  console.log("Suite inventory rejection tests passed");
} finally {
  fs.rmSync(dir, {recursive: true, force: true});
}
