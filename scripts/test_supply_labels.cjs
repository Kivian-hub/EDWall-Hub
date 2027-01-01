"use strict";
const fs = require("node:fs"), assert = require("node:assert/strict");
const vm = require("node:vm");
const source = fs.readFileSync(require.resolve("../src/server/supply_portal.js"), "utf8");
for (const language of ["ru","en"]) {
  const tr = (en,ru) => language==="ru"?ru:en;
  const labels = source.slice(source.indexOf("const names ="), source.indexOf("const metadata ="));
  const staff = source.slice(source.indexOf("function employeeTitle"), source.indexOf("function participant"));
  const {term,displayCell} = vm.runInNewContext(labels+staff+"\n({term,displayCell})", {tr,document:{documentElement:{lang:language}}});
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
  const receipt="NPS-HO-referKey-a67bf92be3ae-v2";
  assert.equal(displayCell("id",receipt),"NPS · "+term("referKey")+" · a67bf92be3ae-v2");
  assert.equal(displayCell("tag",receipt),receipt);
  assert.notEqual(displayCell("to","R13"),"R13");
  assert.equal(displayCell("tag","R13"),"R13");
  for(const field of ["sourceSha256","scopeSha256","originalSha256","manifestSha256","reference","leaf","r13"])
    assert.notEqual(term(field),field);
  const item=Object.freeze({"Срок ответа":46035,"Ответ":"46035","Тег":46035});
  assert.equal(displayCell("Срок ответа",item["Срок ответа"],item),tr("2026-01-13","13.01.2026"));
  assert.equal(displayCell("Ответ",item["Ответ"],item),tr("2026-01-13","13.01.2026"));
  assert.equal(displayCell("Тег",item["Тег"],item),46035);
  assert.equal(displayCell("Ответ","46035",{}),"46035");
}
