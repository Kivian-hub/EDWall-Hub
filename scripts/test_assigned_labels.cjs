"use strict";
const fs=require("node:fs"),assert=require("node:assert/strict"),vm=require("node:vm");
const js=fs.readFileSync(require.resolve("../src/server/assigned.js"),"utf8");
for (const lang of ["ru","en"]) {
  const t=(en,ru)=>lang==="ru"?ru:en;
  const fieldLabel=vm.runInNewContext(js.slice(js.indexOf("function fieldLabel"),js.indexOf("function trainingBuilds"))+"\nfieldLabel",{t});
  assert.equal(fieldLabel("DN"),t("Nominal diameter (DN)","Номинальный диаметр (DN)"));
  assert.equal(fieldLabel("checkId"),t("Check number","Номер проверки"));
  const {displayValue}=vm.runInNewContext(js.slice(js.indexOf("function employeeTitle"),js.indexOf("function labels()"))+
    "\n({displayValue})",{document:{documentElement:{lang}},t});
  assert.equal(displayValue("notice","yes"),t("Yes","Да"));
  assert.equal(displayValue("tag","yes"),"yes");
  assert.equal(displayValue("sourceUnavailable","noPassport"),t("No passport in this revision","В этой редакции нет паспорта"));
  assert.equal(displayValue("status","active"),t("Active","Действует"));
  assert.equal(displayValue("object_type","service"),t("Service","Служба"));
  for (const key of ["document", "tag", "serial", "comment"]) {
    assert.equal(displayValue(key,"active"),"active");
    assert.equal(displayValue(key,"service"),"service");
  }
  assert.equal(displayValue("version","Build-A"),t("Original version","Исходная версия"));
  assert.equal(displayValue("version","Build-B"),t("New version","Новая версия"));
  assert.equal(displayValue("file","restore-tests/"+"a".repeat(64)+"/Config.csv"),t("Restored settings","Восстановленные настройки")+" · Config.csv");
  assert.equal(displayValue("file","drawings/Config.csv"),"drawings/Config.csv");
  assert.equal(displayValue("owner","R01-CV"),t("Designer","Проектировщик")+" · CV");
  assert.equal(displayValue("recipient","NPS-R19"),t("Construction contractor","Подрядчик по строительно-монтажным работам")+" · NPS");
  assert.equal(displayValue("registry","DocDoc"),t("Document links","Связи между документами"));
  for (const code of ["TagProps","DocTag","EqProps","TagTag"]) {
    assert.notEqual(displayValue("registry",code),code);
    assert.equal(displayValue("document",code),code);
  }
  assert.notEqual(displayValue("service","Contracts"),"Contracts");
  assert.equal(displayValue("comment","Contracts"),"Contracts");
  for(const key of ["tag","serial","comment","document","revision","id","service"])
    for(const item of ["R01","R01-CV","registryOnly","matched","fulfilled","toString"])assert.equal(displayValue(key,item),item);
  for(const item of ["registryOnly","modelOnly"])assert.notEqual(displayValue("direction",item),item);
  for(const item of ["parsed","matched","findings","repeat","new","clear","fulfilled","review"])assert.notEqual(displayValue("state",item),item);
}

// An inactive account can change the language without reloading project data.
{
  const language={value:"en"}, notice={};
  const context={
    language, stopped:true,
    t:(en,ru)=>language.value==="ru"?ru:en,
    localStorage:{setItem(){}}, saveAppearance(){}, labels(){},
    get(id){assert.equal(id,"notice");return notice;}
  };
  vm.runInNewContext(js.slice(js.indexOf("function accessNotice()"),js.indexOf("function end()"))+
    js.slice(js.indexOf("language.onchange ="),js.indexOf('get("logout").onclick =')),context);
  for (const value of ["ru","en"]) {
    language.value=value;
    language.onchange();
    assert.match(notice.textContent,value==="ru"?/^Нет доступа.*менеджера/:/^Access unavailable.*manager/);
  }
}

// Clearing the tools host triggers the same observer as a newly loaded project.
{
  const supply=fs.readFileSync(require.resolve("../src/server/supply_ui.js"),"utf8");
  const observers=[];
  const context={stopped:false, project:"A", get:()=>({}),
    MutationObserver:class { constructor(fn){observers.push(fn);} observe(){} },
    renderAvailabilityPanel(){calls.push("availability");},
    renderSupplyThreadPanel(){calls.push("thread");}
  };
  const calls=[];
  vm.runInNewContext(supply.slice(supply.indexOf("function enhanceSupplyTools()"),
    supply.indexOf("function addSupplyTools()")),context);
  assert.deepEqual(calls,["availability","thread"]);
  calls.length=0;
  context.stopped=true;
  observers[0]();
  context.stopped=false;
  context.project=null;
  observers[0]();
  assert.deepEqual(calls,[]);
}

for (const lang of ["ru", "en"]) {
  const t=(en,ru)=>lang==="ru"?ru:en;
  const supply=fs.readFileSync(require.resolve("../src/server/supply_ui.js"),"utf8");
  const body=js.slice(js.indexOf("function employeeTitle"),js.indexOf("function displayValue"))+
    supply.slice(supply.indexOf("function supplyParticipant"),supply.indexOf("function supplyUiAvailabilityRow"));
  const participant=vm.runInNewContext(body+"\nsupplyParticipant", {document:{documentElement:{lang}},t});
  assert.equal(participant({role:"R10",vendor:"V01"}), t("Equipment supplier · V01","Поставщик оборудования · V01"));
  assert.equal(participant({role:"R09"}),t("Procurement specialist","Специалист по закупкам"));
  for (const old of [null,undefined,{role:"R00"},{}]) {
    assert.equal(participant(old),t("Former participant","Прежний участник"));
  }
}
