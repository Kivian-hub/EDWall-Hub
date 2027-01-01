import { pathToFileURL } from "node:url";
import { createRequire } from "node:module";
import os from 'node:os';
import { existsSync } from 'node:fs';
// Try the selected Node runtime and the local desktop runtime. Never run a package manager.
const desktop = path.join(os.homedir(), '.cache', 'codex-runtimes',
    'codex-primary-runtime', 'dependencies', 'node', 'bin', process.platform === 'win32' ? 'node.exe' : 'node');
function resolveBooks() {
  for (const anchor of [process.execPath, desktop]) {
    if (!existsSync(anchor)) continue;
    try {
      return createRequire(pathToFileURL(anchor)).resolve('@oai/artifact-tool');
    } catch (error) {
      if (error.code !== 'MODULE_NOT_FOUND') throw error;
    }
  }
  throw new Error('The local spreadsheet runtime was not found. Select an existing Node runtime with @oai/artifact-tool using EDWALL_NODE.');
}
const { Workbook,SpreadsheetFile,FileBlob }=await import(pathToFileURL(resolveBooks()));
if (process.argv[2] === '--check') {
  Workbook.create();
  process.stdout.write('Local Excel export is available.\n');
  process.exit(0);
}
import { readFile,writeFile,mkdir,access } from 'node:fs/promises';

import path from 'node:path';
const here=path.resolve(process.argv[2]);
const dates=new Set("Выдана|План передачи|Действует с|Покупка|Монтаж|План паспорта|Получен|Проверен|Принят|Выдан|Дата решения|Открыт|Срок ответа|Ответ|Закрыт|Получено|Исполнено|Открыто|Закрыто|Осмотр|Устранено|Подтверждено|Лист получен|План|Паспорт принят|Лист OP|Исп. лист|Факт подтвержден|Проверено|Принято".split('|'));
const numbers=new Set("Изделий|Лист|Страница|X, м|Y, м|Z, м|X факт, м|Y факт, м|Z факт, м|ТО, мес.|Страница OP".split('|'));
const prev=path.join(here,'previews');await mkdir(prev,{recursive:true});
for(const p of [process.argv[3]]){
 const d=path.join(here,p,'Supply');
 try { await access(path.join(here,p,'SHA256SUMS.txt')); throw new Error("sealed"); } catch(err) { if(err.code!=='ENOENT')throw err; }
 for(const vendor of ['all','V01','V02']){
  const input=vendor==='all'?p+'-current.json':p+'-'+vendor+'-register.json';
  const dest=vendor==='all'?path.join(d,'Supply.xlsx'):path.join(d,vendor,'Register.xlsx');
  const tabs=JSON.parse(await readFile(path.join(here,input),'utf8'));
  const wb=Workbook.create({defaultFont:"Calibri"});
  let idx=0;
  for(const [name,rows] of Object.entries(tabs)){
    let sh=wb.worksheets.add(name);
    const h=rows[0],n=rows.length,m=h.length;
    const date=c=>name!=='Срезы' && (dates.has(h[c]) || h[c]==='Срок'&&name!=='Требования');
    const mapped=rows.map((r,i)=>r.map((v,c)=>i===0?v:v===''?null:date(c)||(numbers.has(h[c])&&name!=='Осмотры 02') ? Number(v):v));
    if(mapped.some(r=>r.length!==m||r.some(v=>Number.isNaN(v))))throw Error(name+' wrong data');
    const range=sh.getRangeByIndexes(0,0,n,m);
    range.values=mapped;
    const table=sh.tables.add(range,true,'SheetData'+(++idx));
    table.style='TableStyleLight9';table.showFilterButton=true;
    range.format.rowHeight=22;
    range.format.font={name:'Calibri',size:11,color:'#16334A'};
    range.format.verticalAlignment="center";
    for(let j=0;j<m;j++){
      const col=sh.getRangeByIndexes(1,j,n-1,1);
      const length=Math.max(h[j].length+5,...rows.slice(1).map(r=>String(r[j]).length+3));
      col.format.columnWidth=date(j)?Math.max(16,h[j].length+6):Math.max(13,Math.min(63,length*1.15));
      if(date(j))col.setNumberFormat("yyyy-mm-dd");
      if(length>57){col.format.wrapText=true;range.format.rowHeight=45}
    }
    if(name==='Срезы'){
       const ratio=sh.getRangeByIndexes(1,10,n-1,1);
       ratio.formulas=rows.slice(1).map((_,j)=>['=IF(E'+(j+2)+'=0,"",G'+(j+2)+'/E'+(j+2)+')']);
       ratio.setNumberFormat("0.0%");
    }
    const top=sh.getRangeByIndexes(0,0,1,m);
    top.format.fill='#15425A';top.format.font={name:'Calibri',bold:true,color:'#FFFFFF',size:11};
    top.format.rowHeight=30;
    sh.freezePanes.freezeRows(1);
    sh.freezePanes.freezeColumns(1);
  }
  wb.recalculate();
  await (await SpreadsheetFile.exportXlsx(wb)).save(dest);
  // On Linux the host reads the saved XML and renders each preview from the verified rows.
  if(process.platform==="linux")continue;
  const back=await SpreadsheetFile.importXlsx(await FileBlob.load(dest));
  console.log(p,vendor,back.worksheets.items.length,back.worksheets.getItem("Поставки").getRange("A2:B2").values);
  for(const [name,rows]of Object.entries(tabs)){
    const view=await wb.render({sheetName:name,range:'A1:E'+Math.min(5,rows.length),scale:0.6,format:'png'});
    await writeFile(path.join(prev,p+'-'+vendor+'-'+name+'.png'),new Uint8Array(await view.arrayBuffer()));
  }
 }
}
