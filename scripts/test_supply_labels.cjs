"use strict";
const fs = require("node:fs"), assert = require("node:assert/strict");
const vm = require("node:vm");
const source = fs.readFileSync(require.resolve("../src/server/supply_portal.js"), "utf8");
for (const language of ["ru","en"]) {
  const tr = (en,ru) => language==="ru"?ru:en;
  const labels = source.slice(source.indexOf("const names ="), source.indexOf("const metadata ="));
  const {term,displayCell} = vm.runInNewContext(labels+"\n({term,displayCell})", {tr});
  for (const key of ["projectId","hubRequired","packageId","recipientId","slot","vendorHistory","fromEvent",
    "openApproval","dsIssued","officialDSApproval","line","dsHistory","customerRelease","manifest"])
    assert.notEqual(term(key),key);
  assert.equal(displayCell("action","receive-owner-review"),tr("Receive owner decisions","Получить решения владельца"));
  assert.equal(displayCell("status","issued"),tr("Issued","Выдано"));
  for (const key of ["serial","tag","projectId","recipientId","password","comment",undefined]) {
    for (const text of ["vendor","issue","asset","issued","review","toString"]) assert.equal(displayCell(key,text),text);
  }
  assert.equal(displayCell("row","vendorHistory"),tr("Passport history","История паспорта"));
  assert.equal(displayCell("row","vendor"),"vendor");
}
