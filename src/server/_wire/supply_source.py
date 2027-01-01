# EDWall contributors, Apache-2.0. Adapted for in-package exchange.
"""Read-only native data adapter for verified training inputs. PDF support is optional."""
from pathlib import Path
import json, csv,zipfile,xml.etree.ElementTree as ET
def PdfReader(path):
    from pypdf import PdfReader as Reader
    return Reader(path)
def book(path):
    result={}
    with zipfile.ZipFile(path) as z:
        ss=[''.join(t.text or '' for t in x.iterfind('.//{*}t')) for x in ET.fromstring(z.read('xl/sharedStrings.xml'))] if 'xl/sharedStrings.xml' in z.namelist() else []
        for i,item in enumerate(ET.fromstring(z.read('xl/workbook.xml')).findall('.//{*}sheet'),1):
            sh=ET.fromstring(z.read(f'xl/worksheets/sheet{i}.xml'))
            data=[]
            for row in sh.findall('.//{*}row'):
                rec=[]
                for c in row.findall('{*}c'):
                    k=c.get('t');v=c.findtext('{*}v','')
                    idx=0
                    for ch in c.get('r'):
                        if ch.isdigit():break
                        idx=idx*26+ord(ch)-64
                    while len(rec)<idx-1:rec.append('')
                    rec.append(''.join(t.text or '' for t in c.iterfind('.//{*}t')) if k=='inlineStr' else ss[int(v)] if k=='s' else v)
                data.append(rec)
            result[item.get('name')]=data
    return result

import re,hashlib,datetime,collections
from .supply_store import sha, read, region
from .registers import check_obligation, screen_asset
def records(t):return [dict(zip(t[0],r)) for r in t[1:]]
def csvrows(f):
    with f.open(encoding='utf-8-sig')as file:return list(csv.DictReader(file,delimiter=';'))
def iso(v):
    return (datetime.date(1899,12,30)+datetime.timedelta(days=int(v))).isoformat() if v else None
def placements(root,p,w):
    model=root/'07_3D'/(p+'.ifc')
    data=model.read_text('utf8')
    entities={k:v for k,v in re.findall(r'^#([0-9]+)=(.*?);\s*$',data,flags=re.M)}
    def position(ref):
        place=entities[ref]
        parent,orientation=re.fullmatch(r'IFCLOCALPLACEMENT\((\$|#\d+),#(\d+)\)',place).groups()
        point=re.fullmatch(r'IFCAXIS2PLACEMENT3D\(#(\d+),#2,#3\)',entities[orientation]).group(1)
        origin=[float(num)for num in entities[point].split('((')[1].split('))')[0].split(',')]
        if parent=='$':return origin
        return [round(x+y,8) for x,y in zip(origin,position(parent[1:]))]
    byguid=collections.defaultdict(list)
    for key,val in entities.items():
        if "('" in val:byguid[val.split("('",1)[1].split("'",1)[0]].append(key)
    tags={r['ID']:r for r in csvrows(root/'03_Input/CSV/Tags.csv')}
    eqs={r['ID']:r for r in csvrows(root/'03_Input/CSV/Equipment.csv')}
    readers={};facts=[];differences=[]
    for idx,s in enumerate(w['Поставки'][1:],1):
        rid,v,rq,pack,ct,module,oid,tag,eq,typ,order=s[:11]
        tagrec=tags[oid];eqrec=eqs[oid]
        assert tagrec['Тег']==eqrec['Тег']==tag and eqrec['Изделие']==eq and eqrec['Модуль']==tagrec['Модуль']==module
        assets=w['Активы'][idx];site=w['Площадка'][idx]
        assert assets[0]==site[0]==rid and assets[2]==site[2]==tag and assets[3]==eq and assets[4]==eqrec['Класс']
        docs=[r for r in w['Источники'][1:] if r[0]==rid]
        assert len(docs)==3 and all(t[:4]==[rid,oid,tag,eq]for t in docs)
        guid,={t[7]for t in docs}
        entity,=byguid[guid]
        e=entities[entity]
        assert "'"+tag+"'" in e
        loc=re.search(r',#(\d+),#\d+,',e).group(1)
        xyz=position(loc)
        if any(abs(x-float(y))>0.00001 for x,y in zip(xyz,site[3:6])):differences.append((rid,xyz,site[3:6]))
        facts.append(dict(rowId=rid,tagId=oid,tag=tag,equipment=eq,globalId=guid,entity='#'+entity,placement='#'+loc,
            xyz=xyz,discipline=tagrec['Раздел'],tagClass=tagrec['Класс'],sources={}))
        for t in docs:
            name=t[5];n=int(t[6])
            if name not in readers:readers[name]=PdfReader(root/name)
            page=readers[name].pages[n-1].extract_text()
            found=tag in page
            record=dict(file=name,page=n,sha256=sha(root/name),tagLiteral=found,eqLiteral=eq in page,
                        serialLiteral=assets[7] in page,modelLiteral=assets[6] in page)
            facts[-1]['sources'][t[4]]=record
            if not found:
                raise ValueError("Missing tag at the expected document locator")
    assert not differences and len(facts)==48 and all(q['tagLiteral'] for r in facts for q in r['sources'].values())
    return dict(modelSha256=sha(model),source='07_3D/'+p+'.ifc',rows=facts)
# Implementation
def scan(orig,p):
    if not __debug__:raise ValueError("Optimized validation disabled")
    roleDir=orig/'11_Roles'
    base=roleDir/'Supply'
    contract=base/'Supply.xlsx'
    w=book(contract)
    facts=placements(orig,p,w)
    sheets={f.relative_to(base).as_posix():[x.extract_text() for x in PdfReader(f).pages]for f in base.rglob('*.pdf')}
    supply=w['Поставки'][1:]
    asset={r[0]:r for r in w['Активы'][1:]}
    eam={x['Строка']:x for x in csvrows(base/'EAM.csv')}
    roles={r[0]:r for r in book(roleDir/'Roles.xlsx')['Участники'][1:] if r and r[0] in ['R09','R10','R11','R12','R16']}
    assert len(roles)==5 and all(r[2]==p+'-'+k for k,r in roles.items())
    assert len(supply)==48 and len(asset)==48 and len(eam)==46
    pending={}
    terms=[dict(projectId=p,contract=x[0],vendor=x[1],code=x[3],revision=x[4],effective=iso(x[5]),format=x[7],criterion=x[8])for x in w['Требования'][1:]]
    screenings=[]
    def pin(file):return dict(path=file.relative_to(orig).as_posix(),sha256=sha(file))
    def who(role):return p+'-'+role
    results=[];findings=[];review=[];releases=[];registry=[];op=[]
    def issue(kind,detector,author,reviewer,actual,expected,sources,prior=None,due='2026-12-05'):
        assert detector!=author and author!=reviewer
        case=p+'-CT17-'+rid[-4:]+'-'+kind
        ticket=dict(id=case,row=rid,objectId=oid,tag=tag,equipment=eq,package=pack,contract=ct,supplier=v,module=m,
            kind=kind,detectedBy=who(detector),assignedTo=who(author),reviewer=who(reviewer),observed=actual,expected=expected,
            before=[pin(x) for x in sources],originalIssue=prior,due=due,phase='issued',acceptance=False)
        for source in ticket['before']:assert sha(orig/source['path'])==source['sha256']
        area=region(p,case,kind,v,ct,m,disc,pack)
        pending[case]=(ticket,area,who(detector),who(author))
        return case
    for i,s in enumerate(supply,1):
        rid,v,rq,pack,ct,m,oid,tag,eq,typ,order=s[:11]
        fact=facts['rows'][i-1];disc=fact['discipline'];b=asset[rid];z=w['Площадка'][i];t=w['Передача'][i]
        engineer='R06'+('' if disc=='ME' else '-'+disc)
        vendor='R10'+('' if v=='V01' else '-V02')
        site='R12'+('' if m=='M01' else '-'+m)
        assert fact['rowId']==rid==z[0]==t[0] and fact['tagId']==oid and fact['tag']==tag==b[2] and eq==b[3]==fact['equipment']
        assert len([r for r in w['Заявки'] if r[:5]==[rq,pack,ct,v,m]])==1
        src=fact['sources'];primary=src['05']
        ps=[r for r in w['Ревизии'][1:]if r[0]==rid and r[5]=='PS']
        checked=[]
        for rev in ps:
            text=sheets[v+'/'+rev[8]][int(rev[9])-1]
            assert all(x in text.splitlines() for x in [tag,eq,order,b[6],rev[10]]) and rid in text
            checked.append(dict(revision=rev[6],file=v+'/'+rev[8],page=int(rev[9]),digest=sha(base/v/rev[8]),actual=rev[10],wanted=b[7],matches=rev[10]==b[7],received=iso(rev[7]),status=rev[-1]))
        assert bool(s[16])==bool(checked and checked[-1]['matches'] and checked[-1]['status']=='Принято')
        q=next((x for x in w['Запросы']if x[0]==rid),None)
        if not s[16]:
            assert q and not q[10]
            source=[base/v/'Register.xlsx']+([base/v/ps[-1][8]]if ps else [])
            number=issue('PS','R09',vendor,engineer,checked[-1] if checked else 'Паспорт не получен',
                dict(serial=b[7],model=b[6],order=order,action=q[5]),source,q[2])
            issue('TECH','R09',engineer,'R09',dict(request=number,received=iso(s[14]),check=iso(s[15])),
                'Сверить номер и модель после возврата по исходнику 05. Нужен отдельный ответ инженера.',[contract,orig/primary['file']],q[2],'2026-12-10')
        if i==1:
            drawing=sheets['V01/Outline.pdf'][0]
            assert tag in drawing and eq in drawing and b[4] in drawing
        registry.append(dict(row=rid,objectId=oid,tag=tag,eq=eq,supplier=v,order=order,contract=ct,request=rq,package=pack,serial=b[7],model=b[6],
            due=iso(s[13]),received=iso(s[14]),checked=iso(s[15]),accepted=iso(s[16]),passports=checked,question=q,outline=i==1))
        missing=[c for c,val in [('лист OP',t[8]),('ТО, мес.',b[8]),('критичность',b[9]),('владелец',t[13])] if not val]
        if missing:
            issue('OP','R09',vendor,'R15',dict(missing=missing,period=t[12],criticality=b[9],owner=t[13]),
                  'Указать вид ТО, актив, положительный период, критичность, владельца. Отдельная сверка владельцем.',[base/v/'Register.xlsx',base/v/'Operating.pdf'],due='2026-12-11')
# Implementation
        measurement=list(map(float,z[8:11])) if z[6] else None
        siteRecord=dict(row=rid,module=m,actor=who(site),objectId=oid,eq=eq,serial=b[7],globalId=fact['globalId'],projectXYZ=fact['xyz'],
            measured=measurement,tag=tag,observed=z[7],inspection=iso(z[6]),remedied=iso(z[11]),confirmed=iso(z[12]),sheet=iso(z[13]),source=src['06'],
            unexpected=not measurement or measurement!=fact['xyz'] or tag!=z[7])
        review.append(siteRecord)
        if not z[12] or not z[13]:
            issue('EX','R09',site,engineer,siteRecord,'Предъявить лист, фактический замер и отдельное решение дисциплины.',[contract,orig/src['06']['file']],due='2026-12-20')
        if siteRecord['unexpected']:
            issue('SITE' if not z[12] else 'TRACE',site,engineer,'R09',siteRecord,
                'Сверить решение по отклонению. Сохранить исходный замер и дату устранения. Проект неизменен.',[contract,orig/src['06']['file']],due='2026-12-19')
        original=eam.get(rid)
        def asset_record(x):
            return dict(projectId=p,**dict(zip(['line','asset','tag','equipment','classId','subsystem','model','serial','interval','criticality'],x)))
        dossier=dict(projectId=p,line=rid,passport=iso(t[7]),operation=iso(t[8]),asBuilt=iso(t[10]),confirmed=iso(t[11]),interval=int(t[12]or 0),owner=t[13])
        match=screen_asset(dossier,asset_record(b),asset_record(original.values())if original else None,as_of='2026-11-30')
        screenings.append(dict(row=rid,**match))
        if match['differences']:
            diff={k:dict(active=value,seen=(original or {}).get(k))for k,value in zip(next(iter(eam.values())).keys(),b)if not value or value!=(original or {}).get(k)}
            issue('EAM','R09','R15','R13',dict(changes=diff,baseline='Активы!A'+str(i+1)+':J'+str(i+1)),
                'Сверить у владельца активов с карточкой и документами. Историю сохранить. Решение ожидается отдельно.',[contract,base/'EAM.csv'],due='2026-12-26')
        text=PdfReader(orig/primary['file']).pages[primary['page']-1].extract_text().splitlines()
        pos=text.index(tag)
        vals=text[pos+1:pos+10]
        assert vals[0]==eq and vals[3]==b[7] and vals[6]==b[6] and vals[7]==order
        if vals[1]!=iso(s[12]):
            issue('DATE','R09',engineer,'R02',dict(field='Монтаж',source=primary,actual=vals[1]),dict(reference=iso(s[12]),action='Передать автору закупочной ведомости через Audit'),[orig/primary['file'],contract,orig/'03_Input/CSV/Equipment.csv'])
        for line in [x for x in w['Обязательства'][1:] if x[0]==rid]:
            code,version,due,got,done,path=line[4:]
            assert version==('01' if code=='OP' and iso(due)>='2026-10-01' else '00')
            state=dict(row=rid,contract=ct,supplier=v,code=code,version=version,due=iso(due),received=iso(got),fulfilled=iso(done),evidence=path,
                       daysLate=max(0,int(done or '46356')-int(due)))
            linked=dict(projectId=p,line=rid,vendor=v,contract=ct,packageId=pack)
            checked=check_obligation(dict(projectId=p,line=line[0],vendor=line[1],contract=line[2],packageId=line[3],code=code,revision=version,due=iso(due),received=iso(got),fulfilled=iso(done),evidence=path),project_id=p,supply=linked,terms=terms)
            op.append(dict(**state,**checked))
            if not done:issue('CT-'+code,'R16','R09','R16',state,'Восстановить свидетельство и предъявить по прежнему сроку. Льгота не предоставлена.',[contract],due='2026-12-21')
# Contractor and contract manager remain separate.
    for rev in ('00','01'):
        path=base/'Contractor'/('Release_'+rev+'.csv')
        for row in csvrows(path):
            rid=row['Строка'];i=int(rid[-3:])
            _,v,rq,pack,ct,m,oid,tag,eq=supply[i-1][:9]
            f=facts['rows'][i-1];disc=f['discipline']
            assert v=='V01' and row['ID']==oid
            doc=f['sources']['04'];source=orig/doc['file']
            txt=PdfReader(source).pages[doc['page']-1].extract_text()
            errors=[k for k,val in [('Тег',tag),('Изделие',eq),('Класс тега',f['tagClass']),('GlobalId',f['globalId']),('Документ',doc['file']),('Лист',str(doc['page']))]if row[k]!=val]
            if not row['Значение'] or row['Значение'] not in txt:errors.append('Значение')
            if [float(row[k])for k in 'XYZ']!=f['xyz']:errors.append('Координаты')
            note=next((r for r in w['Подрядчик'][1:] if r[0]==rid),None)
            releases.append(dict(revision=rev,row=rid,errors=errors,issue=note,submitted=row,sha256=sha(path),source=doc))
            if rev=='01' and errors:
                issue('EPC','R09','R11','R03',dict(errors=errors,submission=row),dict(globalId=f['globalId'],action='Переиздать выделенную строку в составе выпуска подрядчика'),[path,source],note[1] if note else None,'2026-12-21')
    assert len(op)==144
    ds=roleDir/'DS/R11/A';documents=csvrows(ds/'Documents.csv')
    verdict,=csvrows(ds/'Decisions.csv')
    dsResults=[]
    for cal in csvrows(ds/'Calendar.csv'):
        name=cal['Срез на'];folder=ds/name
        tabs={z.stem:csvrows(z)for z in sorted(folder.glob('*.csv'))}
        assert len(tabs)==7 and all(row['Пакет']==cal['Пакет'] and row['Подрядчик']=='A'for tab in tabs.values()for row in tab)
        ids={r['ID']:r for r in tabs['Tags']}
        assert len(ids)==20 and all(v['Модуль']=='M01' and v['GlobalId'] in (ds/'Scope.ifc').read_text()for v in ids.values())
        assert all(x['ID'] in ids and x['Тег']==ids[x['ID']]['Тег'] for x in tabs['Equipment']+tabs['DocTag'])
        assert all(t['ID отправителя'] in ids for t in tabs['TagTag'])
        selected,=[x for x in tabs['TagProps'] if x['Тег']==verdict['Тег'] and x['Поле']==verdict['Поле']]
        links=[x for x in tabs['DocDoc']if x['Вид связи']=='Заменяет']
        for fn in ['TagProps','EqProps']:
            assert all({x['Поле'] for x in tabs[fn] if x['ID']==oid}=={'A'+str(i) for i in range(1,9)} for oid in ids)
        dsResults.append(dict(calendar=cal,sources=[pin(z) for z in sorted(folder.glob('*.csv'))],counts={k:len(v)for k,v in tabs.items()},
            decisionField=selected,matches=selected['Значение']==verdict['Принятое значение'],replacements=links))
    assert [x['matches']for x in dsResults]==[False,True,True] and [len(x['replacements'])for x in dsResults]==[0,0,1]
    assert len(documents)>0 and all((orig/x['Файл']).is_file() for x in documents)
    answers=csvrows(ds/'Responses.csv')
    for item in csvrows(ds/'Comments.csv'):
        resp,=[x for x in answers if x['Замечание']==item['ID']]
        assert resp['Дата']<=item['Срок'] and resp['Решение получателя']=='Принят'
    materials={'DS':dict(items=dsResults,decision=verdict,documents=documents,comments=csvrows(ds/'Comments.csv'),responses=answers,model=pin(ds/'Scope.ifc')),
         'contractor':releases,'supplier':registry,'obligations':op,'site':review,'placements':facts['rows']}

    for rec in ['R05','R08']:
        target=who(rec)
        case=p+'-CT17-NOTICE-'+rec
        data=dict(id=case,asOf='2026-11-30',contracts=[p+'-CT-01',p+'-CT-02'],open=[o for o in op if not o['fulfilled']],
            dueDatesChanged=False,source=pin(contract),decisionRequested=False)
        if rec=='R08':
            data['open']=[dict(contract=k,code=c,incomplete=sum(1 for x in op if x['contract']==k and x['code']==c and not x['fulfilled'])) for k in data['contracts'] for c in ('PS','OP','EX')]
        pending[case]=(data,region(p,case,'notice','EPC','CT01-02','supply','IM','exceptions'),who('R16'),target)
    materials.update(screenings=screenings,terms=terms,roles=roles,requests=records(w['Запросы']),packages=records(w['Заявки']),criteria=csvrows(roleDir/'DS/Checks.csv'))
    return materials,pending


def _nav_require(ok, key):
    if not ok:
        raise ValueError(key)


def _nav_pair(value, key):
    _nav_require(isinstance(value, (list, tuple)) and len(value) == 2
                 and value[0] == "" and value[1] == "", key)


def navigate_to_current_sheet(row_id, *, history_op, edition_op, sheets_rows, links):
    """Resolve the current sheet for ``row_id`` from verified register data.

    History and edition O:P pairs must stay empty. The current page is
    resolved from the matching ``asBuilt`` link and ``sheets.csv`` row;
    no site, supplier, document, revision suffix or page is hard-coded
    and neither workbook is changed.
    """
    _nav_pair(history_op, "historyOP must stay empty")
    _nav_pair(edition_op, "editionOP must stay empty")
    found = [link for link in links if link.get("kind") == "asBuilt" and link.get("row") == row_id]
    _nav_require(len(found) == 1, f"{row_id}: exactly one asBuilt link")
    link = found[0]
    rows = [r for r in sheets_rows
            if r.get("Строка") == row_id and r.get("Источник") == link.get("source")]
    _nav_require(len(rows) == 1, f"{row_id}: exactly one matching AsBuilt sheets row")
    row = rows[0]
    _nav_require(row.get("Тег") == link.get("tag"), f"{row_id}: tag mismatch")
    _nav_require(row.get("Источник") == link.get("source"), f"{row_id}: source mismatch")
    _nav_require(str(link.get("sourcePage")) == row.get("Лист источника"), f"{row_id}: source page")
    _nav_require(link.get("sourceRevision") == row.get("Редакция поставки"), f"{row_id}: source revision")
    _nav_require(link.get("sourceSha256") == row.get("SHA256 источника"), f"{row_id}: source sha256")
    original, current = link.get("original") or {}, link.get("current") or {}
    _nav_require(original.get("document") == row.get("Документ"), f"{row_id}: original document")
    _nav_require(original.get("page") == int(row["Исходный лист"]), f"{row_id}: original page")
    _nav_require(original.get("revision") == row.get("Исходная редакция"), f"{row_id}: original revision")
    _nav_require(original.get("sha256") == row.get("Исходный SHA256"), f"{row_id}: original sha256")
    _nav_require(current.get("document") == row.get("Документ"), f"{row_id}: current document")
    _nav_require(current.get("page") == int(row["Текущий лист"]), f"{row_id}: current page")
    _nav_require(current.get("revision") == row.get("Текущая редакция"), f"{row_id}: current revision")
    _nav_require(current.get("sha256") == row.get("Текущий SHA256"), f"{row_id}: current sha256")
    _nav_require(current.get("file") == row.get("Текущий файл"), f"{row_id}: current file")
    moved = bool(link.get("moved"))
    _nav_require(moved == (original["page"] != current["page"]), f"{row_id}: moved flag")
    _nav_require(moved == (row.get("Смена листа") == "Да"), f"{row_id}: sheet change flag")
    return {
        "row": row_id, "tag": row["Тег"], "source": row["Источник"],
        "sourcePage": int(row["Лист источника"]), "sourceRevision": row["Редакция поставки"],
        "sourceSha256": row["SHA256 источника"],
        "historyOP": list(history_op), "editionOP": list(edition_op),
        "original": {"document": original["document"], "file": original["file"],
                     "page": original["page"], "revision": original["revision"],
                     "sha256": original["sha256"]},
        "current": {"document": current["document"], "file": current["file"],
                    "page": current["page"], "revision": current["revision"],
                    "sha256": current["sha256"]},
        "moved": moved,
    }


def navigate_sheet_bundle(payload, row_id):
    """Resolve ``row_id`` from a loaded JSON sheet-navigation payload."""
    cases = [c for c in (payload.get("cases") or []) if c.get("rowId") == row_id]
    _nav_require(len(cases) == 1, f"{row_id}: exactly one navigation case")
    case = cases[0]
    return navigate_to_current_sheet(
        row_id,
        history_op=case.get("historyOp"),
        edition_op=case.get("editionOp"),
        sheets_rows=payload.get("sheetsRows") or [],
        links=payload.get("links") or [],
    )


def _cli(argv=None):
    import argparse, json, sys
    parser = argparse.ArgumentParser(description="Resolve current sheet from a verified EDWall sheets JSON bundle.")
    parser.add_argument("bundle", type=Path, help="Path to sheets JSON bundle")
    parser.add_argument("row_id", help="Row identifier to resolve")
    args = parser.parse_args(argv)
    try:
        payload = json.loads(args.bundle.read_text(encoding="utf-8"))
        result = navigate_sheet_bundle(payload, args.row_id)
    except (OSError, ValueError, KeyError) as exc:
        print(f"Navigation rejected: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli())
