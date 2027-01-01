import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";
import vm from "node:vm";

const script = readFileSync(
  path.join(path.dirname(fileURLToPath(import.meta.url)), "../portable/local_records.js"), "utf8");
const start = script.indexOf("/* showcase-core-start");
const end = script.indexOf("/* showcase-core-end");
assert.ok(start >= 0 && end > start, "showcase-core markers");
const sandbox = { window: {}, module: { exports: {} } };
vm.createContext(sandbox);
vm.runInContext(script.slice(start, end), sandbox);
const core = sandbox.module.exports;

const real = JSON.parse(readFileSync(
  path.join(path.dirname(fileURLToPath(import.meta.url)), "fixtures/showcase-data.json"), "utf8"));
assert.equal(real.project, "NPS");
assert.ok(real.rows.length >= 1);
assert.ok(real.rows[0].fields.id);

function makeShowcase(id = "a".repeat(32)) {
  return core.createShowcase({
    id, kind: "view", name: "NPS risks by status", owner: "R05",
    spec: { project: "NPS", fields: ["id", "status", "risk", "openCount", "section", "supplier", "source", "asOf"] },
    data: { project: "NPS", rows: real.rows.map((r) => ({ ref: r.ref, fields: r.fields })) },
  });
}

test("create view from real NPS rows", () => {
  const v = makeShowcase();
  assert.equal(v.kind, "view"); assert.equal(v.owner, "R05");
  assert.equal(v.data.rows[0].fields.id, real.rows[0].fields.id);
  assert.equal(v.status, "active"); assert.equal(v.recipients.length, 0);
});
test("chart kind rejected", () => {
  assert.throws(() => core.createShowcase({ id: "a".repeat(32), kind: "chart", name: "x", owner: "R05" }), /kind 'view'/);
});
test("publish only to R08, only R05", () => {
  const v = makeShowcase();
  assert.throws(() => core.publish(v, "R05", "R10"), /agreed group/);
  assert.throws(() => core.publish(v, "R08", "R08"), /owner R05/);
  const pub = core.publish(v, "R05", "R08");
  assert.equal(pub.recipients.length, 1); assert.equal(pub.recipients[0], "R08"); assert.equal(pub.status, "active");
});
test("R08 opens, R10 and R17 denied", () => {
  const pub = core.publish(makeShowcase(), "R05", "R08");
  assert.equal(core.canOpen(pub, "R08"), true);
  assert.equal(core.canOpen(pub, "R10"), false);
  assert.equal(core.canOpen(pub, "R17"), false);
});
test("revoke blocks old id, re-issue gives new id", () => {
  const pub = core.publish(makeShowcase(), "R05", "R08");
  const revoked = core.revoke(pub, "R05");
  assert.equal(revoked.status, "revoked");
  assert.equal(core.canOpen(revoked, "R08"), false);
  const reissued = core.reissue(revoked, "b".repeat(32), "R05");
  assert.notEqual(reissued.id, revoked.id);
  assert.equal(core.canOpen(reissued, "R08"), true);
});
test("non-owner cannot create, revoke, re-issue, or list others showcases", () => {
  assert.throws(() => core.createShowcase({ id: "a".repeat(32), kind: "view", name: "x", owner: "R10" }), /Only R05/);
  assert.throws(() => core.createShowcase({ id: "a".repeat(32), kind: "view", name: "x", owner: null }), /Only R05/);
  const pub = core.publish(makeShowcase(), "R05", "R08");
  assert.throws(() => core.revoke(pub, "R10"), /Only the owner/);
  assert.throws(() => core.revoke(pub, null), /Only the owner/);
  assert.throws(() => core.reissue(pub, "b".repeat(32), "R10"), /Only the owner/);
  assert.throws(() => core.reissue(pub, "b".repeat(32), null), /Only the owner/);
  assert.equal(core.canList(pub, "R05"), true);
  assert.equal(core.canList(pub, "R08"), true);
  assert.equal(core.canList(pub, "R10"), false);
  assert.equal(core.canList(pub, "R17"), false);
  assert.equal(core.canList(pub, null), false);
});
test("configurable agreed group allows custom recipients", () => {
  const v = core.createShowcase({
    id: "c".repeat(32), kind: "view", name: "Custom group", owner: "R05",
    allowedRecipients: ["R08", "R13"]
  });
  const pub = core.publish(v, "R05", "R13");
  assert.equal(core.canOpen(pub, "R13"), true);
  assert.equal(core.canOpen(pub, "R10"), false);
});
