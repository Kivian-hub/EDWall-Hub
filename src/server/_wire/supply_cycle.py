# EDWall contributors, Apache-2.0. Adapted for in-package exchange.
"""Typed reply, recheck and preparation for Audit. No approval of commissioning or DS."""
from collections import Counter
from importlib.util import find_spec
from pathlib import Path
import shutil,datetime,subprocess,json,sys
from uuid import uuid4
from .supply_store import raw,emit,read,sha,digest,ContractError
from .supply_dossier import inputs,prepare,package,resolve_key,writecsv
from .supply_source import csvrows,PdfReader
from .registers import screen_asset,check_obligation
def local_books():
    return find_spec("xlsxwriter") is not None


def spreadsheet(node, *args):
    """The host can own a blocking shutdown reader. Never share that pipe with Node."""
    program = ([sys.executable, "-B", str(Path(__file__).with_name("supply_xlsx.py"))]
               if local_books() else [str(node), str(Path(__file__).with_name("supply_books.mjs"))])
    try:
        return subprocess.run(
            [*program, *args],
            stdin=subprocess.DEVNULL, capture_output=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            timeout=25 if args == ("--check",) else 180)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("The local spreadsheet operation timed out") from exc


def must(test,code='ACCESS_DENIED'):
    if not test:raise ContractError(code,'supply.cycle','authorized stage and bound evidence')
def checked(work,f,expected):
    path=(work/f).resolve()
    must(path.is_relative_to(work.resolve()) and path.is_file() and sha(path)==expected,'DIGEST_MISMATCH')
    return path
class Cycle:
    def _get(self,row):
        p=self.p
        must(isinstance(row,str)and row.startswith(p+'-S') and len(row)==8 and row[-3:].isdigit())
        i=int(row[-3:])
        must(1<=i<=48)
        s=self.data['supplier'][i-1];f=self.data['placements'][i-1];z=self.data['site'][i-1]
        must(s['row']==row==f['rowId']==z['row'])
        return i,s,f,z
    def _bundle(self,index,mode,events):
        if not hasattr(self,'_native'):
            self._native=inputs(self.orig,self.data['placements'],self.p,self.pins)
        packet = prepare(self.p,self.orig,self.work/'pending',index,mode,events,**self._native)
        if "engineering" in events:
            actual = self._past(events["engineering"])
            approval = packet["row"]["approval"]
            must(actual["action"]=="engineering" and actual["actor"]==approval["actor"]
                 and actual["details"]["row"]==packet["row"]["row"])
            # Keep the dated exercise timeline distinct from the operator's live event.
            approval["recordedAt"] = actual["at"]
        return packet
    def _event(self,who,row,action,detail):
        case=self.info['changes'].setdefault(row,{})
        must(action not in case,'STATE_CONFLICT')
        number=f"{self.p}-ED-{len(self.info['ledger'])+1:04}"
        case[action]=number
        return self._record(who,action,dict(row=row,**detail))
    def _past(self,key):
        event=self.info['ledger'][int(key.split('-')[-1])-1]
        must(event['id']==key,'DIGEST_MISMATCH')
        return event
    def asset_key(self, token, row):
        """Display the approved source key to the coordinator for a bound reconciliation."""
        who = self._access(token)
        must(who == self.p + "-R09" and "assetReview" in self.info)
        i, _, _, _ = self._get(row)
        must("engineering" in self.info["changes"].get(row, {}), "STATE_CONFLICT")
        return self._bundle(i, "review", self.info["changes"][row])["row"]["asset"]

    def revision(self,token,row,action,*,asset=None,design=None):
        with self.lock:
            who=self._access(token);p=self.p
            i,s,f,z=self._get(row)
            discipline=f['discipline']
            supplier=p+'-R10'+('' if s['supplier']=='V01'else '-V02')
            engineer=p+'-R06'+('' if discipline=='ME'else '-'+discipline)
            expected={'request':p+'-R09','vendor':supplier,'site':z['actor'],'engineering':engineer,
                'asset':p+'-R09','recheck':p+'-R09','terms':p+'-R16'}
            must(expected.get(action)==who and design is None and 'assetReview' in self.info)
            if action in ('site','vendor','request','terms','recheck'):must(who in self.info['reports'])
            case=self.info['changes'].get(row,{})
            required=dict(request=[],vendor=['request'],site=['request'],engineering=['vendor','site'],asset=['engineering'],recheck=['asset'],terms=['recheck'])
            must(action not in case and all(k in case for k in required[action]),'STATE_CONFLICT')
            tickets=[k for k,(r,_,_,_)in self.queue.items() if r.get('row')==row]
            must(all(x in self.info['received'] for x in tickets),'STATE_CONFLICT')
            for k in tickets:
                checked(self.work,'outbox/'+k+'.json',self.info['sent'][k]['reference']['manifestSha256'])
            basis=sha(self.orig/'11_Roles/Supply/Supply.xlsx')
            must(basis==self.pins['11_Roles/Supply/Supply.xlsx'],'DIGEST_MISMATCH')
            if action=='request':
                prior=[x for x in self.refs['refer']['rows'] if x['rowId']==row]
                detail=dict(issues=tickets,external=[self.refs['refer']['id']] if prior else [],revision='02',
                    intent='return'if tickets else 'carry-forward',target=[supplier,z['actor']],beforeSha256=basis,
                    original=[dict(path=x['file'],page=x['page'],sha256=x['digest'])for x in s['passports']])
            elif action in ('vendor','site'):
                packet=self._bundle(i,action,case)
                r=packet['row']
                keys=['asBuilt'] if action=='site' else ['passport','operating']+(['response'] if r['question']else [])
                files={r[x]:r[x+'Sha256']for x in keys}
                detail=dict(replyTo=case['request'],issues=[k for k in tickets if who in self.queue[k][2:]],beforeSha256=basis,
                            after=files,objectId=s['objectId'],target=engineer,revision='02',modelSha256=self._native['f']['modelSha256'])
                if action=='site':detail.update(original=z,observed=f['xyz'],synthetic=True,requestId=r['decisionId'])
            else:
                for prior in ('vendor','site'):
                    event=self._past(case[prior])
                    must(event['actor']==expected[prior] and event['actor']!=who and event['details']['row']==row)
                    for name,h in event['details']['after'].items():checked(self.work/'pending',name,h)
                packet=self._bundle(i,'review',case)
                r=packet['row']
                proof=self._verify(packet,s,f,z)
                detail=dict(basis=case.copy(),check=proof,objectId=s['objectId'],beforeSha256=basis,
                    after={r[k]:r[k+'Sha256'] for k in ('passport','operating','asBuilt','response')if k in r})
                if action=='engineering':
                    detail.update(decision=r['decisionId'],status='confirmed-training',discipline=discipline,projectChanged=False)
                if action=='asset':
                    must(asset==r['asset'],'SCOPE_MISMATCH')
                    if i==1:
                        key=self.p+'-CT17-S001-EAM'
                        call=self.queue[key][0]
                        must(key in tickets and self.refs['referKey']['id']in {x['id']for x in self.returnLinks[key]})
                        detail['resolution']=self.info['assetReview']['resolution']
                    detail['reviewedBy']=self.info['assetReview']['events'][-1]['actor']
                    detail['pendingR15']=row in self.info['assetReview']['limits']['held']
                    detail.update(asset=asset,beforeEAM=sha(self.orig/'11_Roles/Supply/EAM.csv'),candidateSha256=digest(raw(packet['eam'])),recipient=p+'-R13')
                if action=='recheck':
                    must(self._past(case['asset'])['details']['reviewedBy']!=who and self._past(case['vendor'])['actor']!=who and self._past(case['asset'])['details']['candidateSha256']==digest(raw(packet['eam'])),'DIGEST_MISMATCH')
                    must(self._past(case['engineering'])['details']['decision']==r['decisionId'],'REVISION_UNAVAILABLE')
                    detail['result']='ready-for-contract-review'
                if action=='terms':
                    must(self._past(case['recheck'])['actor']!=who)
                    detail['terms']=self._terms(r)
            return self._event(who,row,action,detail)
    def _verify(self,packet,s,f,z):
        r=packet['row'];a=packet['asset']
        must(r['objectId']==f['tagId']==s['objectId'] and r['tag']==f['tag']==s['tag'] and
            r['eq']==s['eq']==f['equipment']and r['serial']==s['serial']and r['model']==s['model'] and
            r['module']==z['module']and r['xyz']==z['projectXYZ'] and z['globalId']==r['globalId']==f['globalId'] and
            r['period']>0 and r['owner'] and r['criticality'] in ('A','B','C')and all(a.values()),'SCOPE_MISMATCH')
        checked(self.orig,self._native['f']['source'],self._native['f']['modelSha256'])
        for name,v in f['sources'].items():checked(self.orig,v['file'],v['sha256'])
        measured=packet['site']
        must(measured['initialXYZ']==z['measured'] and measured['initialTag']==(z['observed']or None))
        for code,fields in {'passport':['manufacturer','warranty'],'operating':['asset','owner','maintenance'],
                'asBuilt':['globalId','engineer','inspector','decisionId'],'response':['question']}.items():
            if code=='response' and not r['question']:continue
            path=checked(self.work/'pending',r[code],r[code+'Sha256'])
            pdf=PdfReader(path);must(len(pdf.pages)==1,'INVALID_PACKAGE')
            text=pdf.pages[0].extract_text()
            must(all(r[k]in text for k in ['row','serial','tag','eq','tagId','model','order','contract']+fields)and 'R02'in text,'INVALID_PACKAGE')
            if code=='passport':must(all(v in text for v in r['characteristics'].values()))
            if code=='operating':must(str(r['period'])in text.splitlines() and r['criticality']in text.splitlines())
        return dict(documents=4 if r['question']else 3,sourcePages={k:v['page']for k,v in f['sources'].items()},
                    originalXYZ=z['measured'],confirmedXYZ=f['xyz'],globalId=f['globalId'],serial=s['serial'],checks='PS OP EX ID IFC')
    def _terms(self,r):
        linked=dict(projectId=self.p,line=r['row'],vendor=r['supplier'],contract=r['contract'],packageId=r['package'])
        result=[]
        dates={'PS':('passport','05','10'),'OP':('operating','11','12'),'EX':('asBuilt','17','20')}
        for x in self.data['obligations']:
            if x['row']!=r['row']:continue
            field,got,done=dates[x['code']]
            record=dict(**linked,code=x['code'],revision=x['version'],due=x['due'],received=x['received']or '2026-12-'+got,
                fulfilled=x['fulfilled'] or '2026-12-'+done,evidence=r[field])
            outcome=check_obligation(record,project_id=self.p,supply=linked,terms=self.data['terms'])
            must(not outcome['open'] and (x['code']!='OP'or(r['period']>0 and r['criticality']and r['owner'])))
            result.append(dict(**record,**outcome,source=x,sha256=r[field+'Sha256']))
        must(len(result)==3)
        return result
# Implementation
    def archive_trial(self,token,stage):
        who=self._access(token)
        chain=['submit','return','correct','check']
        account=[self.p+'-'+r for r in ('R10','R09','R10','R09')]
        must(stage in chain and account[chain.index(stage)]==who and who in self.info['reports'])
        row=self.data['supplier'][1]
        q=row['question'];index=chain.index(stage)
        saved=self.info['changes'].get('vendorHistory',{})
        must(list(saved)==chain[:index],'STATE_CONFLICT')
        old,new=row['passports']
        ref=old if index<2 else new
        path=checked(self.orig/'11_Roles/Supply',ref['file'],ref['digest'])
        text=PdfReader(path).pages[ref['page']-1].extract_text().splitlines()
        must(ref['actual']in text and row['tag']in text and ref['matches']==(index>=2) and row['supplier']=='V01')
        must(q[2] and q[8] and q[10] and old['actual']!=new['actual']==row['serial'])
        file='offline/'+stage+'/'+path.name
        (self.work/file).parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(path,self.work/file)
        return self._event(who,'vendorHistory',stage,dict(original=row['row'],request=q[2],fromEvent=saved.get(chain[index-1]),
            actor=who,to=account[(index+1)%4],leaf=ref,attachment=file,hub=False,originalDates=q[6:11],trainingReplay=True))
    def contractor(self,token,stage,contractor='A'):
        must(contractor=='A')
        who=self._access(token)
        must(stage in ['submit','recheck']and who==self.p+('-R11'if stage=='submit'else '-R09') and who in self.info['reports'])
        case=self.p+'-CT17-S039-EPC'
        must(case in self.info['received'],'STATE_CONFLICT')
        d=self.work/'pending/Supply/Contractor'
        source=self.orig/'11_Roles/Supply/Contractor'
        prior=self.info['changes'].get('contractor',{})
        must(stage not in prior and (stage=='submit'or 'submit'in prior),'STATE_CONFLICT')
        if stage=='submit':
            d.mkdir(parents=True)
            for n in ['Release_00.csv','Release_01.csv']:shutil.copyfile(source/n,d/n)
            rows=csvrows(d/'Release_01.csv')
            for x in rows:
                i,s,f,z=self._get(x['Строка'])
                must(s['supplier']=='V01' and x['ID']==s['objectId'])
                x.update(GlobalId=f['globalId'],Редакция='02',Выпуск='2026-12-21')
            writecsv(d/'Release_02.csv',rows)
        else:checked(d,'Release_02.csv',self._past(prior['submit'])['details']['after'])
        revised=csvrows(d/'Release_02.csv')
        must(len({r['Строка']for r in revised})==len(revised)==24)
        for row,old in zip(revised,csvrows(source/'Release_01.csv')):
            i,s,f,z=self._get(row['Строка'])
            must(row==dict(old,GlobalId=f['globalId'],Редакция='02',Выпуск='2026-12-21') and row['Тег']==f['tag'] and row['ID']==s['objectId']
                 and row['Класс тега']==f['tagClass'] and row['Изделие']==s['eq'] and s['supplier']=='V01' and [float(row[k]) for k in 'XYZ']==f['xyz'])
            must(not [x for x in self.data['contractor'] if x['revision']=='01' and x['row']==s['row'] and set(x['errors'])-{'GlobalId'}])
        return self._event(who,'contractor',stage,dict(issue=case,before=sha(source/'Release_01.csv'),after=sha(d/'Release_02.csv'),rows=len(revised),
                dsIssued=False,dsHistory=self.data['DS']['responses'],officialDSApproval=False))
    def assemble(self,token,node):
        from .supply_ledger import compile_project
        from .supply_source import book
        import os
        who=self._access(token)
        must(who==self.p+'-R09' and 'recheck' in self.info['changes'].get('contractor',{}) and 'check' in self.info['changes'].get('vendorHistory',{}))
        must(self._intact() and len(self.info['received'])==len(self.queue),'DIGEST_MISMATCH')
        test = spreadsheet(node, "--check")
        if test.returncode:
            raise RuntimeError("Install the spreadsheet libraries listed in requirements-supply.txt and try again.")
        published=self.work/'review'
        must(not published.exists(),'STATE_CONFLICT')
        root=self.work/("assembly-"+uuid4().hex)
        dest=root/self.p
        must(not root.exists(),'STATE_CONFLICT')
        packets=[]
        for i,s in enumerate(self.data['supplier'],1):
            row=s['row'];case=self.info['changes'].get(row,{})
            must(list(case)==['request','vendor','site','engineering','asset','recheck','terms'],'STATE_CONFLICT')
            packet=self._bundle(i,'read',case)
            for stage in ['terms','recheck','engineering','asset']:
                rec=self._past(case[stage])['details']
                must(rec['row']==row and all(packet['row'][k+'Sha256']==rec['after'][packet['row'][k]] for k in ['passport','operating','asBuilt']),'DIGEST_MISMATCH')
            self._verify(packet,s,self.data['placements'][i-1],self.data['site'][i-1])
            must(self._terms(packet['row'])==self._past(case['terms'])['details']['terms'],'DIGEST_MISMATCH')
            packets.append(packet)
        resolution=self._past(packets[0]['row']['events']['asset'])['details']['resolution']
        must(resolution['actor']==self.p+'-R15')
        checked(self.work/'pending/Supply/Contractor','Release_02.csv',self._past(self.info['changes']['contractor']['recheck'])['details']['after'])
        shutil.copytree(self.work/'pending',dest)
        package(self.p,self.orig,dest,packets,resolution)
        compile_project(self.p,root,self.orig)
        proc=spreadsheet(node, str(root), self.p)
        (root/'xlsx.stdout').write_bytes(proc.stdout);(root/'xlsx.stderr').write_bytes(proc.stderr)
        must(proc.returncode==0,'INVALID_PACKAGE')
        for v,path in [('current','Supply.xlsx'),('V01-register','V01/Register.xlsx'),('V02-register','V02/Register.xlsx')]:
            expected=read(root/(self.p+'-'+v+'.json'))
            actual=book(dest/'Supply'/path)
            must(list(expected)==list(actual),'INVALID_PACKAGE')
            for name,rows in expected.items():
                observed=actual[name]
                must(len(rows)==len(observed),'INVALID_PACKAGE')
                for y,(ar,br) in enumerate(zip(rows,observed)):
                    br=br+['']*(len(ar)-len(br))
                    for x,(cell,value)in enumerate(zip(ar,br)):
                        if str(cell)==value:continue
                        if name=='Срезы' and x==10 and y and value=='':continue
                        if not (isinstance(cell,(float,int)) and abs(float(value)-cell)<1e-8):
                            raise ValueError((path,name,y,x,cell,value))
                if local_books() or sys.platform.startswith("linux"):
                    from .supply_preview import preview
                    vendor = "all" if v == "current" else v.split("-")[0]
                    preview(root / "previews" / f"{self.p}-{vendor}-{name}.png", observed)
        for meta in dest.rglob('*.inspect.ndjson'):
            meta.rename(root/(meta.parent.name+'-inspection.ndjson'))
        h=sha(dest/'supply.json')
        self._record(who,'prepare-for-audit',dict(count=len(packets),sha256=h,recipient=self.p+'-R02',productionApproval=False))
        emit(dest/'events.json',self.info['ledger'])
        emit(dest/'returns.json',self.refs)
        emit(dest/'OP.json',dict(project=self.p,training=True,actor=who,receiver=self.p+'-R15',items=self.info['op']))
        emit(dest/'owner-review.json',self.info['assetReview'])
        emit(dest/'issues.json',[read(x)for x in sorted((self.work/'outbox').glob('*.json'))])
        from .supply_store import seal
        seal(dest)
        manifest=sha(dest/'SHA256SUMS.txt')
        root.rename(published)
        return dict(project=self.p,manifest=manifest,supply=h,stage='for-audit')
# Implementation
    def receive_review(self,token,folder):
        who=self._access(token)
        must(who==self.p+'-R09' and 'assetReview' not in self.info)
        pins={'NPS':'15a34d79e7714477a9770a6b6a84f0ac9c65cd5b0770de6da32481672b624c7e','KOT':'5485d4d5fed990b02c39b6c79f01f996715f1ae7f4ba06311c137698e4a60c6c'}
        approved=self.info.get("ownerReceipt")
        if approved:
            must(approved["approver"]==self.p+"-R05-grants" and approved["operator"]==self.p+"-R17")
            pins[self.p]=approved["manifest"]
        checked(folder,'SHA256SUMS.txt',pins[self.p])
        expected_names={"decisions.json","eam-reviewed.csv","events.json","resolution.json","restrictions.json"}
        for line in (folder/'SHA256SUMS.txt').read_text('utf8').splitlines():
            h,name=line.split('  ')
            must(name in expected_names)
            expected_names.remove(name)
            checked(folder,name,h)
        must(not expected_names)
        limits=read(folder/'restrictions.json')
        events=read(folder/'events.json')
        decisions=read(folder/'decisions.json')
        resolution=read(folder/'resolution.json')
        must(limits['source']==sha(self.orig/'11_Roles/Supply/Supply.xlsx')and limits['before']==sha(self.orig/'11_Roles/Supply/EAM.csv')
             and limits['after']==sha(folder/'eam-reviewed.csv')and limits['decisionsSha256']==sha(folder/'decisions.json')
             and limits['recipient']==who and limits['issueAllowed']is False and limits['eligible']==44 and limits['checked']==48)
        must(len(decisions)==19 and events[-1]['actor']==self.p+'-R13'and events[-1]['action']=='transmitCases')
        for x in decisions:
            k=x['caseId'];r=self.queue[k][0]
            receipt=events[0]['proof']['receipts'][k]
            must(k in self.info['received'] and self.info['sent'][k]['actorId']==receipt['actor']==who)
            must(receipt['sourceSha256']==sha(self.work/'outbox'/(k+'.json'))==self.info['sent'][k]['reference']['manifestSha256'],'DIGEST_MISMATCH')
            must(x['row']==r['row'] and x['tag']==r['tag']and x['objectId']==r['objectId'] and x['actor']==self.p+'-R15'
                 and x['sourceSha256']==limits['source']and x['before']==limits['before'] and x['after']==limits['after'])
        must(resolution==decisions[0] and resolution['accepted']==self.p+'-A001' and resolution['rejected']==self.p+'-A001-R')
        self.info['assetReview']=dict(source=pins[self.p],limits=limits,decisions=decisions,events=events,resolution=resolution)
        return self._record(who,'receive-owner-review',dict(source=pins[self.p],cases=[x['caseId']for x in decisions],r13=events[-1]['id'],held=limits['held']))
    def model(self,token,project,selection):
        who=self._access(token)
        must(who==self.p+'-R11' and project==self.p and selection=='A')
        blob=self.data['DS']['model']
        return checked(self.orig,blob['path'],blob['sha256']).read_bytes()
    def exception(self,token,key):
        who=self._access(token)
        must(who==self.p+'-R05' and key in self._tasks(who))
        must(self.queue[key][1]['object_type']=='exception','REVISION_UNAVAILABLE')
        return self.receive(token,key)
    def forward_operations(self,token):
        who=self._access(token)
        must(who==self.p+'-R09'and 'assetReview'in self.info)
        cases=[]
        for key,(ticket,area,sender,recipient) in self.queue.items():
            if ticket.get('kind')!='OP':continue
            case=self.info['changes'][ticket['row']]
            must('terms' in case)
            i,s,f,z=self._get(ticket['row'])
            r=self._bundle(i,'read',case)['row']
            sent=self._past(case['vendor'])
            decision=self._past(case['engineering'])
            recheck=self._past(case['recheck'])
            must(sent['actor']==recipient and sender==who==recheck['actor'] and decision['actor']!=recipient)
            must(key in sent['details']['issues'] and r['operatingSha256']==sent['details']['after'][r['operating']])
            linked=dict(caseId=key,id=case['vendor'],rowId=r['row'],objectId=r['tagId'],row=r['row'],tag=r['tag'],eq=r['eq'],equipment=r['eq'],serial=r['serial'],
                project=self.p,supplier=r['supplier'],actor=recipient,via=who,to=self.p+'-R15',period=r['period'],owner=r['owner'],asset=r['asset'],
                criticality=r['criticality'],maintenance=r['maintenance'],revision='02',file=r['operating'],sha256=r['operatingSha256'],page=1,
                before=ticket['before'],decision=decision['id'],reviewer=decision['actor'],recheck=recheck['id'],training=True)
            checked(self.work/'pending',linked['file'],linked['sha256'])
            cases.append(linked)
        must(len(cases)==6 and set(self.info['assetReview']['limits']['held'])<={x['rowId']for x in cases})
        self.info['op']=cases
        return self._record(who,'forward-OP',dict(items=cases,recipient=self.p+'-R15',issueAllowed=False))
