// Exercise the exact receipt validator embedded in the shipping Portable HTML.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const read = (...parts) => fs.readFileSync(path.join(__dirname, "..", ...parts), "utf8");
const source = read("src", "portable", "exchange.js");
assert(read("portable", "EDWall.html").includes(source));
const api = vm.runInNewContext(source + "\n({matchesReceipt, makeReceipt, makePackage, addressedBranch})");
const data = JSON.parse(read("fixtures", "hub-project.json"));
const release = JSON.parse(read("fixtures", "hub-publications.json"));
const packet = api.makePackage(data, release.publications[0], [data.routes[0]], "demo");
const branch = api.addressedBranch(packet, "Audit", data, release);
const receipt = api.makeReceipt(packet, branch, "applied");
const accepts = changes => api.matchesReceipt(packet, branch, {...receipt, ...changes});
assert(accepts({}));
for (const at of ["2024-02-29T00:00:00Z", "2026-12-31T23:59:59.999Z"]) assert(accepts({at}));
for (const at of ["2026-02-29T00:00:00Z", "2026-02-30T00:00:00Z", "2026-04-31T00:00:00Z",
                  "2026-01-01T24:00:00Z", "2026-01-01", "12/31/2026", null]) assert(!accepts({at}));
for (const change of [{project: "foreign"}, {operation: "wrong"}, {applied: "STD-04"},
                      {receiver: "3D"}, {packet: "different"}, {extra: true}]) assert(!accepts(change));
console.log("Portable receipt checks passed");
