# EDWall contributors, Apache-2.0. Adapted for in-package exchange.
"""Dated contract history and native registers; no change to the contractual schedule."""
from .supply_source import book,records,iso
from .supply_store import read, emit as save
from .supply_dossier import writecsv
import datetime
import shutil
D=datetime.date
def day(n):return str((D(2026,12,n)-D(1899,12,30)).days)
def difference(u,v):return (D.fromisoformat(u)-D.fromisoformat(v)).days
def compile_project(p,a,source):
    base=a/p/'Supply';assert not (base.parent/'SHA256SUMS.txt').exists()
    orig=source/'11_Roles/Supply'
    rows=read(a/p/'supply.json')
    by={r['row']:r for r in rows}
    w=book(orig/'Supply.xlsx')
    w['Выпуск 02']=[['Строка','Поставщик','Пакет','Изделие','Тег','Заводской номер','Модель','Редакция','Получено','Проверено','Принято','Владелец','Исполнительный лист','Учебные дополнения']]
    requests=[];obligations=[];site=[];events=[]
    for i,r in enumerate(rows,1):
        rid=r['row'];v=r['supplier'];s=w['Поставки'][i];t=w['Передача'][i];b=w['Активы'][i];z=w['Площадка'][i]
        assert t[0]==z[0]==rid
        for j,d in enumerate([5,8,10],14):s[j]=s[j] or day(d)
        b[8:10]=[str(r['period']),r['criticality']]
        t[7]=s[16];t[8]=t[8] or day(11);t[9]=t[9] or '1';t[10]=t[10] or day(17);t[11]=t[11] or day(20);t[12:14]=[b[8],r['owner']]
        old=z[6:14]
        if not z[6]:z[6:11]=[day(18),r['tag'],*z[3:6]]
        if not z[12] and old[0]:z[11]=day(18)
        z[12:14]=[t[11],t[10]]
        site.append(dict(row=rid,module=r['module'],original=r['history']['site'],verifiedTag=r['tag'],xyz=r['xyz'],
                    siteAuthor=r['inspector'],request=r['approval']['request'],discipline=r['discipline'],approval=r['approval'],file=r['asBuilt'],sha256=r['asBuiltSha256']))
        for code,key,received,accepted in [('PS','passport',5,10),('OP','operating',11,12),('EX','asBuilt',20,20)]:
            w['Ревизии'].append([rid,v,r['tag'],r['eq'],r['package'],code,'02',day(received),r[key].split('/',2)[2],'1',r['serial'],r['model'],day(accepted),'Принято • учебное'])
        w['Выпуск 02'].append([rid,v,r['package'],r['eq'],r['tag'],r['serial'],r['model'],'02',day(5),day(8),day(10),r['owner'],r['asBuilt'][7:],', '.join(r['provenance']['trainingFields']) or 'Нет'])
    for x in w['Запросы'][1:]:
        r=by[x[0]]
        original=x.copy()
        if not x[10]:x[8:11]=[day(5),r['response'][7:],day(10)]
        requests.append(dict(row=x[0],supplier=x[1],id=x[2],package=x[3],tag=x[4],reason=x[5],opened=iso(x[6]),due=iso(x[7]),answer=iso(x[8]),closed=iso(x[10]),
            engineer=r['engineer'],owner=r['author'],history=original,answerFile=r['response'],sha256=r['responseSha256'],daysLate=max(0,int(x[8])-int(x[7]))))
    for x in w['Обязательства'][1:]:
        rid,v,ct,pk,code,rev,due,first,done,source=x
        r=by[rid]
        key,got,ok={'PS':('passport',5,10),'OP':('operating',11,12),'EX':('asBuilt',17,20)}[code]
        assert rev==('01' if code=='OP' and iso(due)>='2026-10-01' else '00')
        x[7:]=[first or day(got),done or day(ok),r[key][7:]]
        assert int(x[8])>=int(x[7])
        obligations.append(dict(id=rid+'-'+code,row=rid,contract=ct,package=pk,supplier=v,code=code,revision=rev,due=iso(due),received=iso(x[7]),fulfilled=iso(x[8]),
            receivedLate=max(0,int(x[7])-int(due)),daysLate=max(0,int(x[8])-int(due)),original=dict(received=iso(first),fulfilled=iso(done),evidence=source),
            evidence=r[key],sha256=r[key+'Sha256'],owner=r['inspector'] if code=='EX' else r['author'],checkedBy=r['engineer'] if code=='PS' else r['owner'] if code=='OP' else r['inspector'],trainingCorrection=not done))
    for x in w['Подрядчик'][1:]:
        if not x[5]:x[5]=day(22)
    assert len(obligations)==len(set(x['id'] for x in obligations))==144
    for date in ['2026-09-30','2026-10-31','2026-11-30','2026-12-27']:
        detail=[];totals=[]
        for o in obligations:
            done=o['fulfilled']<=date
            got=o['received']<=date
            late=max(0,difference(min(o['fulfilled'],date),o['due']))
            detail.append(dict(id=o['id'],supplier=o['supplier'],code=o['code'],due=o['due'],contract=o['contract'],received=o['received'] if got else None,
                fulfilled=o['fulfilled'] if done else None,lateDays=late,overdue=late>0 and not done,
                status=('Исполнено поздно' if late else 'Исполнено в срок') if done else ('Просрочено' if late else 'Получено' if got else 'Ожидается'),
                source=o['evidence'] if date=='2026-12-27' else (o['original']['evidence'] if got else None)))
        opened=[dict(id=q['id'],supplier=q['supplier'],owner=q['owner'],opened=q['opened'],age=difference(date,q['opened']),due=q['due'],late=date>q['due'] and q['answer']>date)for q in requests if q['opened']<=date<q['closed']]
        for v in ('V01','V02'):
            for code in ['PS','OP','EX']:
                items=[x for x in detail if x['supplier']==v and x['code']==code]
                count=len(items);done=sum(bool(x['fulfilled'])for x in items)
                assert count==24
                totals.append(dict(date=date,contract=items[0]['contract'],vendor=v,code=code,total=count,received=sum(bool(x['received'])for x in items),done=done,incomplete=count-done,
                    overdue=sum(x['overdue']for x in items),lateDone=sum(x['status']=='Исполнено поздно'for x in items),fraction=done/count if count else None))
        event=dict(date=date,totals=totals,openRequests=opened,items=detail)
        save(base/'Snapshots'/(date+'.json'),event)
        events+=totals
    w['Срезы']=[['Срез','Договор','Поставщик','Код','Всего','Получено','Исполнено','Не исполнено','Просрочено','Исполнено поздно','Доля исполнения']]+[list(s.values())for s in events]
    w['Осмотры 02']=[['Строка','Модуль','Заявитель','Запрос','Дисциплина','Ответственный','Решение','Основание','X, м','Y, м','Z, м','Лист']]+[[x['row'],x['module'],x['siteAuthor'],x['request'] or 'Нет',x['discipline'],x['approval']['actor'],x['approval']['id'],x['approval']['reason'],*x['xyz'],x['file'][7:]]for x in site]
    save(base/'obligations.json',obligations);save(base/'requests.json',requests);save(base/'site.json',site)
    writecsv(base/'Obligations.csv',records(w['Обязательства']))
    writecsv(base/'Contract.csv',records(w['Требования']))
    for v in ('V01','V02'):
        xlsx={name:[w[name][0]]+[x for x in w[name][1:] if x[w[name][0].index('Поставщик')]==v] for name in ['Заявки','Требования','Поставки','Ревизии','Запросы','Выпуск 02','Срезы']}
        for row in xlsx['Запросы'][1:]:row[9]=row[9].removeprefix(v+'/')
        save(a/(p+'-'+v+'-register.json'),xlsx)
        writecsv(base/v/'Responses.csv',[{k:val for k,val in x.items()if k!='history'}for x in requests if x['supplier']==v])
    save(a/(p+'-current.json'),w)
