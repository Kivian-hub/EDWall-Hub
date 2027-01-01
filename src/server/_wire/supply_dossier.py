# EDWall contributors, Apache-2.0. Adapted for in-package exchange.
"""Native dossier assembly. Called only by the supply recipient after scope checks."""
import shutil
from .supply_source import book,csvrows,iso,records,PdfReader
from .supply_store import ContractError,emit as save,sha
import csv
def xyz(x):return '   /   '.join(f'{v:.2f}'for v in x) if x else 'Не измерено'
def ref(s):return s['file']+'   •   лист '+str(s['page'])
def writecsv(f,rows):
    f.parent.mkdir(parents=True,exist_ok=True)
    with f.open('x',encoding='utf-8-sig',newline='')as file:
        out=csv.DictWriter(file,delimiter=';',fieldnames=list(rows[0]))
        out.writeheader()
        out.writerows(rows)
def model_reference(root, project, pins):
    """The directory name is not a project identifier."""
    if project not in ("NPS", "KOT"):
        raise ContractError("PROJECT_MISMATCH", "model", "registered project")
    name = "07_3D/"+project+".ifc"
    path = (root/name).resolve()
    if (name not in pins or not path.is_relative_to(root.resolve()) or not path.is_file()
            or sha(path) != pins[name]):
        raise ContractError("DIGEST_MISMATCH", "model", "original IFC")
    return name, pins[name]


def inputs(root, facts, project, pins):
    orig=root/'11_Roles/Supply'
    source, model_hash = model_reference(root, project, pins)
    return dict(w=book(orig/'Supply.xlsx'),pdf={f.relative_to(orig).as_posix():[x.extract_text() for x in PdfReader(f).pages]for f in orig.rglob('*.pdf')},
        old={r['Строка']:r for r in csvrows(orig/'EAM.csv')},basis=sha(orig/'Supply.xlsx'),
        f=dict(rows=facts,source=source,modelSha256=model_hash),reader={})
def prepare(p,root,dest,index,mode,events,*,w,f,pdf,basis,old,reader):
        i=index
        entry=f['rows'][i-1]
        orig=root/'11_Roles/Supply'
        ex=[];assets=[];corrections=[];eam=[]
        s=w['Поставки'][i];t=w['Передача'][i];b=w['Активы'][i];site=w['Площадка'][i]
        rid,v,rq,pack,ct,m,oid,tag,eq,typ,order=s[:11]
        assert rid==t[0]==entry['rowId'] and b[5]==t[2]
        item=rid.split('-')[1];folder='Supply/'+v+'/'+item+'/'
        sn=b[7];disc=entry['discipline'];src=entry['sources'];guid=entry['globalId']
        period=int(b[8] or t[12] or {'A':3,'B':6,'C':12}[b[9]])
        crit=b[9] or {3:'A',6:'B',12:'C'}[period]
        owner=t[13] or 'Группа '+disc
        ops=[txt for txt in pdf[v+'/Operating.pdf'] if rid in txt]
        treatment=ops[0].split('Тип обслуживания\n')[1].splitlines()[0] if ops else 'Плановый осмотр'
        added=[key for key,val in [('period',b[8]),('criticality',b[9]),('owner',t[13]),('maintenance',ops),('passportAccepted',s[16]),('siteConfirmed',site[12]),('sheetReceived',site[13])]if not val]
        file=src['05']['file']
        if file not in reader:reader[file]=PdfReader(root/file)
        lines=reader[file].pages[src['05']['page']-1].extract_text().splitlines()
        k=lines.index(tag);eq05,install,purchase,sn05,warranty,maker,model,po,company=lines[k+1:k+10]
        if install!=iso(s[12]):
            check,=[x for x in csvrows(root/'03_Input/CSV/Equipment.csv') if x['ID']==oid]
            assert install==check['A1']+'-X' and check['A1']==iso(s[12])
            histIssue=dict(field='Монтаж',original=install,source=src['05'],value=check['A1'],basis='03_Input/CSV/Equipment.csv A1 + Поставки',basisSha256=sha(root/'03_Input/CSV/Equipment.csv'))
            install=check['A1']
        else:histIssue=None
        assert [eq05,sn05,model,po,install,purchase]==[eq,sn,b[6],order,iso(s[12]),iso(s[11])],(rid,lines[k:k+10],s)
        ps=[txt for key in ('00','01')for txt in pdf[v+'/Passport_R'+key+'.pdf'] if rid in txt]
        chars=[]
        if ps:
            vals=ps[-1].split('Дата окончания гарантии\n')[1].split('\nОснование')[0].splitlines()[1:]
            if len(vals)==4:chars=list(zip(vals[::2],vals[1::2]))
        if not chars:
            txt=PdfReader(root/src['04']['file']).pages[src['04']['page']-1].extract_text().splitlines()
            j=txt.index(tag)
            assert item in ['S037','S046'] and txt[j+1]==m
            labels=('Шкала','Вид сигнала') if item=='S037' else ('Порт','Скорость порта · Мбит/с')
            chars=list(zip(labels,txt[j+2:j+4]))
        revisions=[x for x in records(w['Ревизии']) if x['Строка']==rid]
        qs=[x for x in records(w['Запросы']) if x['Строка']==rid]
        req=qs[0]['Запрос'] if qs else None
        akey=b[1]
        hist=dict(sourceDifference=histIssue,revisions=revisions,requests=qs,site=dict(zip(w['Площадка'][0],site)),eam=old.get(rid),asset=dict(zip(w['Активы'][0],b)),base='Supply/History/Supply.xlsx')
        actor=p+'-R12'+('' if m=='M01' else '-'+m)
        eng=p+'-R06'+('' if disc=='ME' else '-'+disc)
        supplier=p+'-R10'+('' if v=='V01' else '-V02')
        decision=p+'-EX-'+item+'-02'
        r=dict(projectCode=p,project=p,training=True,edition='02',revision='02',rowId=rid,row=rid,line=rid,tagId=oid,id=oid,objectId=oid,
            tag=tag,eq=eq,equipment=eq,type=typ,serial=sn,model=model,manufacturer=maker,warranty=warranty,characteristics=dict(chars),
            supplier=v,company=company,request=rq,order=order,contract=ct,package=pack,module=m,discipline=disc,system=t[1],subsystem=t[2],
            classId=b[4],equipmentClass=b[4],tagClass=entry['tagClass'],asset=akey,owner=owner,period=period,criticality=crit,maintenance=treatment,
            globalId=guid,elementId=entry['entity'],xyz=entry['xyz'],confirmed=True,status='Проверено в учебной поставке',page=1,
            decisionId=decision,history=hist,sourceSha256=basis,provenance=dict(sources=src,source='11_Roles/Supply/Supply.xlsx',
            trainingFields=added,trainingRevision=True,modelSha256=f['modelSha256']),author=supplier,inspector=actor,engineer=eng,
            received=iso(s[14]) or '2026-12-05',checked=iso(s[15]) or '2026-12-08',accepted=iso(s[16]) or '2026-12-10',
            received02='2026-12-05',checked02='2026-12-08',accepted02='2026-12-10',due=iso(s[13]),question=req)
# Implementation
        def doc(key,name,code,title,extra,footer,day):
            path=folder+name+'_R02.pdf'
            if mode==('site' if code=='EX' else 'vendor'):
                assert not (dest/path).exists()
                from .supply_pages import leaf
                leaf(dest/path,r,code,title,extra,footer,day)
            r[key]=path
            r[key+'Sha256']=sha(dest/path) if (dest/path).is_file() else None
        doc('passport','Passport','PS','Паспорт изделия',[('Изготовитель',maker),('Гарантия до',warranty),*chars,('Раздел',disc),('Закупка',ref(src['05'])),('Проект',ref(src['04'])),('Выдал',supplier)],
            ['Данные сверены по закупочной ведомости и реестру активов.', 'Передано на сверку редакции 02. Решение инженера хранится отдельно.', 'Ранее полученные листы сохранены в истории.'], '05')
        r.update(document=r['passport'],documentSha256=r['passportSha256'])
        doc('operating','Operating','OP','Эксплуатационные сведения',[('Карточка ТОиР',akey),('Подсистема',t[2]),('Тип обслуживания',treatment),('Интервал проверки, мес.',period),('Критичность',crit),('Владелец данных',owner),('Гарантия до',warranty)],
            ['Интервал и критичность сверяются с текущей записью EAM.', 'Учебные дополнения перечислены в реестре происхождения.', 'Данные для тренировки. Регламент эксплуатации устанавливает владелец.'],'11')
        measured=list(map(float,site[8:11])) if site[6] else None
        deviation=(measured!=entry['xyz'] or site[7]!=tag) if measured else None
        reason=('Осмотр добавлен в учебном сценарии' if measured is None else
                'Устранение подтверждено ранее' if site[11] else
                'Учебный повторный осмотр после устранения' if deviation else 'Расхождений нет')
        issue=p+'-SITE-'+item if deviation or measured is None else None
        approval=dict(id=decision,decision='Согласовано по проектному положению',actor=eng,role='R06',discipline=disc,
            time='2026-12-19T10:00:00Z',reason=reason,training=True,changedDesign=False,request=issue,sourceSha256=basis)
        doc('asBuilt','AsBuilt','EX','Исполнительный лист',[('GlobalId',guid),('IFC и размещение',entry['entity']+'   /   '+entry['placement']),('Проект X, Y, Z • м',xyz(entry['xyz'])),('Первый осмотр',iso(site[6]) or 'В источнике отсутствует'),('Исходное обозначение',site[7] or 'Не записано'),('Исходный замер • м',xyz(measured)),('Сверка 18.12 • м',xyz(entry['xyz'])),('Исполнительный источник',ref(src['06'])),('На решение 19.12',decision+'   /   '+eng),('Исполнитель',actor)],
            [reason+'.', 'Запрос на сверку по проектному положению без изменения проекта.', 'Исходный осмотр сохранён. Сверка декабря является учебной.'],'20')
        r.update(approval=approval,asBuiltDecision=decision,asBuiltConfirmed=True)
        ex.append(dict(project=p,row=rid,rowId=rid,objectId=oid,tagId=oid,tag=tag,equipment=eq,serial=sn,module=m,
            globalId=guid,element=entry['entity'],placement=entry['placement'],revision='02',training=True,model=f['source'],
            modelSha256=f['modelSha256'],source=src['06'],design=src['04'],procurement=src['05'],basisSha256=basis,
            original=hist['site'],initialXYZ=measured,initialTag=site[7] or None,initialDeviation=deviation,projectXYZ=entry['xyz'],
            confirmationXYZ=entry['xyz'],unit='m',inspectionDate='2026-12-18',syntheticInspection=True,request=issue,
            decision=approval,confirmed=True,confirmedBy=actor,confirmedAt='2026-12-20T11:00:00Z',document=r['asBuilt'],page=1,documentSha256=r['asBuiltSha256']))
        if qs:
            q=qs[0]
            doc('response','Response','Q','Ответ поставщика',[('Запрос',req),('Требование',q['Требование']),('Открыт',iso(q['Открыт'])),('Срок',iso(q['Срок ответа'])),('Первый ответ',iso(q['Ответ']) or '05.12.2026 • учебное дополнение'),('Предъявлен лист','Passport_R02.pdf   /   1'),('Основание',ref(src['05'])),('Ответил',supplier),('Проверяет',eng)],
                ['Передаём паспорт с подтверждённым заводским номером '+sn+'.','Прежние возвраты и сроки сохранены. Решение принимает инженер дисциплины.', 'Ответ на запрос не даёт поставщику права принять свой паспорт.'],'05')
        assetrow=dict(zip(next(iter(old.values())).keys(),b[:8]+[str(period),crit]))
        assets.append(assetrow)
        changes={k:dict(previous=(old.get(rid) or {}).get(k),current=value)for k,value in assetrow.items() if (old.get(rid) or {}).get(k)!=value}
        if changes or added:corrections.append(dict(row=rid,changed=changes,trainingFields=added,source=src['05']))
        eam.append(dict(row=rid,rowId=rid,objectId=oid,tag=tag,equipment=eq,asset=akey,serial=sn,model=model,classId=b[4],
            subsystem=t[2],period=period,criticality=crit,owner=owner,revision='02',sourceSha256=basis,project=p))
        r['events']=events
        r['approval']['eventId']=events.get('engineering')
        ex[0]['events']=events
        return dict(row=r,site=ex[0],asset=assets[0],eam=eam[0],corrections=corrections)
def resolve_key(p,orig,single,old,basis,case):
    first=single['row']
    alt=old[first['row']]['Актив']
    assert alt==first['asset']+'-R'
    resolution=dict(id=p+'-EAM-S001-R02',project=p,row=first['row'],objectId=first['objectId'],serial=first['serial'],
        actor=p+'-R15',role='R15',time='2026-12-26T09:00:00Z',training=True,accepted=first['asset'],rejected=alt,
        reason='Активы!B2 определяет основной ключ для исходной строки, тега, изделия и номера. Альтернатива остаётся в истории.',
        history=[dict(state='Отказ',asset=alt,source='Supply/History/EAM.csv',sha256=sha(orig/'EAM.csv'))],
        source='Supply/History/Supply.xlsx',sourceSha256=basis,assetSheet='Активы!A2:J2',productionApproval=False)
    return dict(**resolution,case=case['id'],returns=case['returns'])
def package(p,root,dest,reviewed,resolution):
    output=dest/'Supply'
    orig=root/'11_Roles/Supply'
    basis=sha(orig/'Supply.xlsx')
    assert not (dest/'SHA256SUMS.txt').exists()
    for v in ('V01','V02'):
        (output/v).mkdir(parents=True,exist_ok=True)
        for path in (orig/v).glob('*.pdf'):shutil.copyfile(path,output/v/path.name)
    for path in orig.rglob('*'):
        if path.is_file() and path.suffix!='.pdf':
            d=output/'History'/path.relative_to(orig)
            d.parent.mkdir(exist_ok=True,parents=True);shutil.copyfile(path,d)
    out=[x['row'] for x in reviewed]
    first=out[0]
    ex=[x['site'] for x in reviewed]
    assets=[x['asset'] for x in reviewed]
    eam=[x['eam'] for x in reviewed]
    corrections=[c for x in reviewed for c in x['corrections']]
    save(output/'resolution.json',resolution)
    first['resolution']=resolution
    save(output/'as-built.json',dict(schema='edwall.contracts.training.as-built/1',project=p,training=True,edition='02',rows=ex))
    save(output/'changes.json',corrections)
    writecsv(output/'EAM.csv',assets)
    save(dest/'supply.json',out)
    save(output/'transfer.json',dict(project=p,training=True,edition='02',asOf='2026-12-27',sourceSha256=basis,rows=out,eam=eam,
        resolution=resolution,resolutionSha256=sha(output/'resolution.json'),asBuiltSha256=sha(output/'as-built.json'),supplySha256=sha(dest/'supply.json')))
