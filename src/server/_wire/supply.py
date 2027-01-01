# EDWall contributors, Apache-2.0. Adapted for in-package exchange.
"""Embedded Supply operations. One trusted host owns this workspace and serializes commands."""
from pathlib import Path
import datetime, secrets, json, os, hashlib, copy, threading
from .supply_store import (SQLiteTransferStore,parse,ContractError,grant,region,auth,transact,
                           sha,raw,digest,emit,read,role,require)
from .supply_source import scan,iso,navigate_to_current_sheet,navigate_sheet_bundle

REFS={'NPS':'a0c7ecfc44720461f7379f20fce05b6eefdedbf5d0d78c615028c3fc6aab46a9',
      'KOT':'4cb10b3aa5cfb0e3b64d3728f8a0aec8c5efbed2edd12df5887d0504509e7418'}
OWNER='R05-grants'
ADMIN='R17'
PRIMARY=['R09','R10','R11','R12','R16']
def check(ok,code='ACCESS_DENIED'):
    if not ok:raise ContractError(code,'supply','active named assignment and permitted operation')
def now():return datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
def _secret(secret,salt):
    return hashlib.pbkdf2_hmac('sha256',secret.encode(),bytes.fromhex(salt),180000).hex()
def _user(key,active):
    salt=secrets.token_hex(16)
    return dict(salt=salt,hash=_secret(key,salt),epoch=1,active=active)
def _check_file(root,item):
    f=(root/item['path']).resolve()
    return f.is_relative_to(root.resolve()) and f.is_file() and sha(f)==item['sha256']

def returns(root,p,orig,materials,queue,*,approved_return=None):
    index=root/'SHA256SUMS.txt'
    check(sha(index)==(REFS[p] if approved_return is None else approved_return),'DIGEST_MISMATCH')
    expected_names={step+suffix+'.json' for step in ('inspect','refer') for suffix in ('','Key')}
    for line in index.read_text('utf8').splitlines():
        expected,name=line.split('  ')
        check(name in expected_names,'DIGEST_MISMATCH')
        expected_names.remove(name)
        check(sha(root/name)==expected,'DIGEST_MISMATCH')
    check(not expected_names,'DIGEST_MISMATCH')
    data={}
    for kind,who,size in [('','R13',32),('Key','R15',1)]:
        name='refer'+kind
        r=parse((root/(name+'.json')).read_bytes())
        i=parse((root/('inspect'+kind+'.json')).read_bytes())
        check(r['actor']==i['actor']==p+'-'+who and r['subject']==i['subject']==r['request']['subject'] and
            r['subject']['project']==p and r['subject']['edition']=='2026-11-30' and r['training'] is True
            and r['status']=='open' and 'R09'in r['to'] and i['status']=='checked' and r['action']==name
            and r['sourceSha256']==i['sourceSha256']==sha(orig/'11_Roles/Supply/Supply.xlsx')
            and len(r['rows'])==size and r['rows']==i['rows'] and len({z['rowId'] for z in r['rows']})==size,
            'PROJECT_MISMATCH')
        for z in r['rows']:
            row,=[x for x in materials['supplier']if x['row']==z['rowId']]
            check(z['objectId']==row['objectId'],'PROJECT_MISMATCH')
            if kind:
                check(z['rowId']==p+'-S001' and z['reported']==p+'-A001-R' and z['expected']==p+'-A001')
            else:check(all(row[k]==z[k]for k in ('eq','supplier','tag')))
            hits=[t[0] for t in queue.values()if t[0].get('row')==z['rowId'] and (not kind or t[0]['kind']=='EAM')]
            check(bool(hits),'REVISION_UNAVAILABLE')
            for task in hits:
                task.setdefault('returns',[]).append(dict(id=r['id'],actor=r['actor'],at=r['at'],rowId=z['rowId'],
                    action=name,sha256=sha(root/(name+'.json')),inspect=i['id'],source=r['sourceSha256']))
        data[name]=r
    return data

from .supply_cycle import Cycle
class SupplyDesk(Cycle):
    """Typed server-side commands for a project-local embedded recipient, without a network listener."""
    def __init__(self,work,project,original,inbox,pins,*,bootstrap=None,approved_return=None):
        self.p=p=project
        self.work=work
        self.orig=original
        self.lock=threading.RLock()
        self.inbox=inbox
        self.sessions={}
        self.state=work/'private.json'
        self.pins={k[len(p)+1:]:v for k,v in pins.items() if k.startswith(p+'/')}
        check(p in REFS and len(self.pins)>100 and self._intact(),'DIGEST_MISMATCH')
        self.data,self.queue=scan(original,p)
        self.refs=returns(inbox,p,original,self.data,self.queue,approved_return=approved_return)
        self.returnLinks={key:record.pop('returns') for key,(record,_,_,_)in self.queue.items() if record.get('kind')=='EAM' and 'returns'in record}
        self.fingerprint=digest(raw([self.queue,self.data,self.refs]))
        self.accountNames={p+'-'+x for x in PRIMARY+[OWNER,ADMIN,'R03','R05','R08','R13','R15','R06','R10-V02','R02','R12-M02','R12-M04','R12-M05','R12-M07','R12-M08']}
        for item in self.queue.values():self.accountNames.update(item[2:])
        if bootstrap is not None:
            check(not work.exists()and set(bootstrap)=={p+'-'+OWNER,p+'-'+ADMIN} and len(set(bootstrap.values()))==2)
            work.mkdir(parents=True)
            self.info=dict(project=p,pin=self.fingerprint,users={k:_user(v,True)for k,v in bootstrap.items()},policy={},approvals={},ledger=[],sent={},reports={},received=[],changes={},opened=[])
            self._save()
        else:
            self.info=read(self.state)
            check(self.info['pin']==self.fingerprint and self.info['project']==p,'DIGEST_MISMATCH')
        self.db=SQLiteTransferStore(work/'operations.sqlite')
    def _intact(self):
        return all(_check_file(self.orig,dict(path=k,sha256=v))for k,v in self.pins.items())
    def _save(self):
        tmp=self.state.with_suffix('.tmp')
        tmp.write_bytes(json.dumps(self.info, ensure_ascii=False, allow_nan=False,
                                   separators=(",", ":")).encode("utf8"))
        os.replace(tmp,self.state)
    def _record(self,who,action,details):
        events=self.info['ledger']
        e=dict(id=f'{self.p}-ED-{len(events)+1:04}',actor=who,at=now(),action=action,
               previous=digest(raw(events[-1]))if events else self.fingerprint,details=details)
        events.append(e)
        self._save()
        return copy.deepcopy(e)
    def login(self,user,secret):
        current=self.info['users'].get(user)
        check(current is not None and current['active'] and secrets.compare_digest(current['hash'],_secret(secret,current['salt'])))
        token=secrets.token_urlsafe(32)
        self.sessions[token]=(user,current['epoch'])
        return token
    def _identity(self,token):
        check(token in self.sessions)
        who,epoch=self.sessions[token]
        account=self.info['users'][who]
        check(account['active'] and account['epoch']==epoch)
        return who
    def _tasks(self,who):
        return [name for name,(_,_,x,y) in self.queue.items() if who in (x,y)]
    def _panel(self,who):
        r=role(who);p=self.p
        if who==p+'-R09':return 'purchasing'
        if who==p+'-R10':return 'V01'
        if who==p+'-R10-V02':return 'V02'
        if who==p+'-R11':return 'A'
        if who==p+'-R16':return 'CT01-02'
        if r=='R12':return who.split('-')[2]if who.count('-')==2 else 'M01'
        return 'inbox'
    def _policy(self,who):
        panel = self._panel(who)
        return dict(project=self.p, account=who, panel=panel, objects=self._tasks(who),
                    role=role(who), outgoing=list(self.ROUTES.get(who[len(self.p) + 1:], ())))
    def authorize(self,token,user,mode):
        who=self._identity(token)
        check(who==self.p+'-'+OWNER and user in self.accountNames and user not in [who,self.p+'-'+ADMIN] and mode in ('grant','revoke'))
        check((mode=='grant')!=self.info['users'].get(user,{}).get('active',False))
        self.info['approvals'][user]=dict(mode=mode,policy=self._policy(user),approver=who)
        return self._record(who,'authorize-'+mode,self.info['approvals'][user])
    def provision(self,token,user,secret=None):
        who=self._identity(token)
        cmd=self.info['approvals'].get(user)
        check(who==self.p+'-'+ADMIN and cmd and cmd['approver']!=who and cmd['policy']==self._policy(user))
        u=self.info['users'].get(user)
        enable=cmd['mode']=='grant'
        if u is None:
            check(enable and isinstance(secret,str) and len(secret)>=24)
            u=_user(secret,True)
        else:
            if secret is not None:
                check(enable and isinstance(secret,str) and len(secret)>=24 and
                      not secrets.compare_digest(u['hash'],_secret(secret,u['salt'])))
                u.update(_user(secret,True)|{'epoch':u['epoch']})
            u.update(active=enable,epoch=u['epoch']+1)
        self.info['users'][user]=u
        self.info['policy'][user]=cmd['policy']
        del self.info['approvals'][user]
        return self._record(who,cmd['mode'],dict(user=user,epoch=u['epoch'],fromUser=cmd['approver'],credential='new' if secret is not None else ('restored' if enable else 'disabled'),policy=cmd['policy']))
    def _access(self,token):
        who=self._identity(token)
        check(self.info.get("moduleEnabled", True), "MODULE_DISABLED")
        check(self.info['policy'].get(who)==self._policy(who))
        return who

    def request_availability(self, token, enabled):
        """IM approval precedes technical application. No access is added on re-enable."""
        actor = self._identity(token)
        check(actor == self.p + "-R05" and type(enabled) is bool)
        check(self.info.get("moduleEnabled", True) != enabled and "moduleChange" not in self.info,
              "STATE_CONFLICT")
        self.info["moduleChange"] = {"actor": actor, "enabled": enabled}
        return self._record(actor, "request-availability", self.info["moduleChange"])

    def apply_availability(self, token):
        actor = self._identity(token)
        request = self.info.get("moduleChange")
        check(actor == self.p + "-R17" and request and request["actor"] == self.p + "-R05")
        self.info["moduleEnabled"] = request["enabled"]
        del self.info["moduleChange"]
        return self._record(actor, "apply-availability", request)

    def availability(self, token):
        actor = self._identity(token)
        check(actor in {self.p + "-" + r for r in ("R05", "R16", "R17")})
        return {"project": self.p, "actor": actor, "enabled": self.info.get("moduleEnabled", True)}
# Implementation
    def _view(self,who):
        panel=self._panel(who);d=self.data
        if panel=='purchasing':
            return dict(packages=d['packages'],positions=d['supplier'],questions=d['requests'],incoming=self.refs)
        if panel in ('V01','V02'):
            return dict(supplier=panel,positions=[x for x in d['supplier'] if x['supplier']==panel],
                terms=[t for t in d['terms'] if t['vendor']==panel],
                questions=[x for x in d['requests']if x['Поставщик']==panel])
        if panel=='A':return dict(submission=d['DS'],contractor=d['contractor'])
        if panel.startswith('M'):
            return dict(module=panel,positions=[x for x in d['site'] if x['module']==panel])
        if panel=='CT01-02':return dict(terms=d['terms'],packages=d['packages'],criteria=d['criteria'],obligations=d['obligations'])
        return dict(inbox=[k for k,(_,_,_,y)in self.queue.items() if who==y])
    def _analytics(self,who):
        d=self.data;panel=self._panel(who)
        if panel=='CT01-02':
            result=[]
            for cut in ['2026-09-30','2026-10-31','2026-11-30']:
                for v in ['V01','V02']:
                    for code in ('PS','OP','EX'):
                        rows=[x for x in d['obligations']if x['supplier']==v and x['code']==code]
                        ok=[x for x in rows if x['fulfilled']and x['fulfilled']<=cut]
                        result.append(dict(date=cut,vendor=v,code=code,contract=rows[0]['contract'],base=len(rows),
                            received=sum(bool(x['received']and x['received']<=cut) for x in rows),completed=len(ok),
                            lateClosed=sum(x['lateCompletion'] for x in ok),lateOpen=sum(x not in ok and x['due']<cut for x in rows),
                            incomplete=len(rows)-len(ok),share=len(ok)/len(rows) if rows else None))
            return dict(snapshots=result,contractExceptions=[x for x in d['obligations']if x['open']])
        if panel in ('V01','V02','purchasing'):
            v=self._view(who)
            cuts=[]
            for cut in ['2026-09-30','2026-10-31','2026-11-30']:
                eligible=lambda x:bool(x and x<=cut)
                items=v['positions']
                cuts.append(dict(date=cut,base=len(items),received=sum(eligible(x['received'])for x in items),
                  checked=sum(eligible(x['checked'])for x in items),accepted=sum(eligible(x['accepted'])for x in items),
                  late=[dict(row=x['row'],owner=x['supplier'],due=x['due'])for x in items if x['due']<cut and not eligible(x['accepted'])],
                  questions=[dict(id=q['Запрос'],owner=q['Поставщик'],due=iso(q['Срок ответа']),age=(datetime.date.fromisoformat(cut)-datetime.date.fromisoformat(iso(q['Открыт']))).days) for q in v['questions']if eligible(iso(q['Открыт'])) and not eligible(iso(q['Закрыт']))]))
            return dict(snapshots=cuts,returnHistory=[x for x in v['positions']if x['question']],hubRequired=False)
        if panel=='A':
            return dict(releases=[dict(revision=r,findings=[x for x in d['contractor'] if x['revision']==r and x['errors']])for r in ['00','01']],
                monthly=d['DS']['items'],comments=d['DS']['comments'],responses=d['DS']['responses'])
        if panel.startswith('M'):
            return dict(unverified=[x for x in d['site']if x['module']==panel and not x['confirmed']],
                 deviations=[x for x in d['site']if x['module']==panel and x['unexpected']])
        return {}
    def report(self,token,project,panel,operation,*,equipment=None):
        who=self._access(token)
        check(project==self.p and panel==self._panel(who) and operation in ('open','link','search','filter','export','inspect','reopen'))
        check(panel!='inbox')
        source=self._view(who)
        if equipment:
            check(isinstance(equipment,str))
            source={'matches':[x for x in source.get('positions',[]) if x.get('eq')==equipment]}
        if operation=='reopen':
            check(who in self.info['reports'])
            f=self.work/self.info['reports'][who]['path']
            check(sha(f)==self.info['reports'][who]['sha256'],'DIGEST_MISMATCH')
            value=read(f)
            check(value['actor']==who and value['panel']==panel and value['input']==self.fingerprint,'PROJECT_MISMATCH')
            self._record(who,'reopen',self.info['reports'][who])
            return value
        result=dict(project=project,actor=who,edition='2026-11-30',panel=panel,input=self.fingerprint,
                    selection=source,analytics=self._analytics(who)if not equipment else {},training=True)
        if operation in ('inspect','export'):
            check(not equipment or operation=='export')
            file='reports/'+who+'-'+str(len(self.info['ledger']))+'.json'
            emit(self.work/file,result)
            locator=dict(path=file,sha256=sha(self.work/file))
            if operation=='inspect':self.info['reports'][who]=locator
            self._record(who,operation,locator)
        return copy.deepcopy(result)
    def issues(self,token):
        who=self._access(token)
        check(who in self.info['reports'])
        return [k for k,(_,_,x,y)in self.queue.items() if who==x and k not in self.info['sent']]
    def _case(self,who,key):
        check(key in self.info['policy'][who]['objects'])
        return self.queue[key]
    def _call(self,who,key,action):
        record,area,actor,target=self._case(who,key)
        write=action in ('stage','preview','activate')
        check((write and who==actor)or (not write and who==target))
        account=self.info['users'][who]
        permitted=['stage','preview','activate'] if who==actor else ['status','resume','resolve']
        g=grant(who,area,permitted,account['epoch'])
        def allowed():
            auth(who,area,action,[g],account['epoch'])
            return all(_check_file(self.orig,v)for v in record.get('before',[]))
        check(allowed(),'DIGEST_MISMATCH')
        material=dict(training=True,project=self.p,sender=actor,recipient=target,scope=area,record=record)
        f=self.work/'outbox'/(key+'.json')
        ref=dict(projectId=self.p,packageId=key,revision=area['revision'],kind='supply-case',manifestSha256=digest(raw(material)))
        if not f.exists() and action=='stage':emit(f,material)
        def check_bytes():return f.is_file() and sha(f)==ref['manifestSha256'] and allowed()
        check(check_bytes(),'DIGEST_MISMATCH')
        return transact(self.db,ref,who,target,area,[g],action,check_bytes,now(),epoch=account['epoch'])
    def issue(self,token,key):
        with self.lock:
            who=self._access(token)
            task,_,actor,target=self._case(who,key)
            check(who==actor and who in self.info['reports']and self.info['users'].get(target,{}).get('active'))
            check(self.info['reports'][who]['sha256']==sha(self.work/self.info['reports'][who]['path']),'DIGEST_MISMATCH')
            if key in self.info['sent']:return self._call(who,key,'activate')
            if self._call(who,key,'stage')['status']=='staged':self._call(who,key,'preview')
            response=self._call(who,key,'activate')
            self.info['sent'][key]=response
            self._record(who,'issue',dict(key=key,to=target,returns=self.returnLinks.get(key,[]),basis=self.info['reports'][who],receipt=response))
            return copy.deepcopy(response)
    def receive(self,token,key):
        who=self._access(token)
        check(key in self.info['sent'])
        check(self._call(who,key,'resume')['receipt']==self.info['sent'][key],'DIGEST_MISMATCH')
        if key not in self.info['received']:
            self.info['received'].append(key)
            self._record(who,'read',dict(key=key,manifest=self.info['sent'][key]['reference']))
        return copy.deepcopy(self.queue[key][0])
    def decision(self,token,key):
        who=self._access(token)
        check(key in self.info['sent'])
        return self._call(who,key,'decide')

    def role_result(self, token):
        """Reopen the original inspection and current actions for the named desk."""
        who = self._access(token)
        original = self.report(token, self.p, self._panel(who), "reopen")
        actions = []
        for event in self.info["ledger"]:
            if event["actor"] != who or event["action"] in ("reopen", "inspect"):
                continue
            detail = event["details"]
            item = {"event": event["id"], "action": event["action"], "at": event["at"]}
            for name in ("row", "key", "to", "target", "recipient", "original", "status", "result"):
                if name in detail:
                    item[name] = detail[name]
            actions.append(item)
        return {"project": self.p, "actor": who, "revision": "02", "inspection": original,
                "actions": actions, "result": self._result_for(who), "releaseAuthorized": False}

    def _result_for(self, who):
        """Rebuild a bounded result from completed cases, never from a report request."""
        profile = self._panel(who)
        if profile == "A":
            chain = self.info["changes"].get("contractor", {})
            return [self._past(key)["details"] for key in chain.values()]
        result = []
        for item in self.data["supplier"]:
            row = item["row"]
            chain = self.info["changes"].get(row, {})
            if "terms" not in chain:
                continue
            if profile == "CT01-02":
                result.extend(self._past(chain["terms"])["details"]["terms"])
                continue
            if profile == "purchasing":
                action = "recheck"
            elif profile in ("V01", "V02") and profile == item["supplier"]:
                action = "vendor"
            elif profile.startswith("M") and self._past(chain["site"])["actor"] == who:
                action = "site"
            else:
                continue
            entry = self._past(chain[action])
            result.append(dict(row=row, objectId=item["objectId"], tag=item["tag"],
                               issuer=entry["actor"], event=entry["id"], files=entry["details"]["after"],
                               verifiedBy=self._past(chain["engineering"])["actor"],
                               verifiedAt=self._past(chain["engineering"])["at"],
                               status="reviewed-for-audit", openApproval=True))
        return copy.deepcopy(result)

    ROUTES = {"R09": ("R02",), "R10": ("R09",), "R11": ("R03",),
              "R12": ("R09",), "R16": ("R05", "R08")}

    def _result_transfer(self, token, sender, target, *, receive):
        who = self._access(token)
        check(sender in self.ROUTES and target in self.ROUTES[sender])
        author, recipient = (self.p + "-" + ident for ident in (sender, target))
        check(who == (recipient if receive else author))
        check(self.info["users"][recipient]["active"] and self.info["users"][author]["active"])
        check(self.info["policy"][author] == self._policy(author))
        check(target in self.info["policy"][author]["outgoing"])
        key = self.p + "-result-" + sender + "-" + target
        items = self._result_for(author)
        check(len(items) == {"R09": 48, "R10": 24, "R11": 2, "R12": 8, "R16": 144}[sender],
              "STATE_CONFLICT")
        if target == "R08":
            items = [dict(contract=contract, code=code, total=len(rows),
                          late=sum(row["lateCompletion"] for row in rows),
                          corrected=sum(row["source"]["open"] for row in rows))
                     for contract in (self.p + "-CT-01", self.p + "-CT-02")
                     for code in ("PS", "OP", "EX")
                     for rows in [[x for x in items if x["contract"] == contract and x["code"] == code]]]
        data = dict(project=self.p, revision="02", actor=author, recipient=recipient, items=items,
                    purpose="review", customerRelease=False, training=True)
        path = self.work / "results" / (key + ".json")
        area = region(self.p, key, "result", "EPC", "Supply", self._panel(author), "IM",
                      key, rev="02", state="review")
        reference = dict(projectId=self.p, packageId=key, revision="02", kind="supply-result",
                         manifestSha256=digest(raw(data)))
        enabled = ["resume"] if receive else ["stage", "preview", "activate"]
        epoch = self.info["users"][who]["epoch"]
        acl = [grant(who, area, enabled, epoch)]

        def invoke(action):
            return transact(self.db, reference, who, recipient, area, acl, action,
                            lambda: path.is_file() and sha(path) == reference["manifestSha256"], now(), epoch=epoch)

        if receive:
            response = invoke("resume")
            check(response["status"] == "applied", "STATE_CONFLICT")
            self._record(who, "open-result", dict(key=key, receipt=response["receipt"]))
            return data
        if not path.exists():
            emit(path, data)
        if invoke("stage")["status"] == "staged":
            invoke("preview")
        receipt = invoke("activate")
        self._record(who, "send-result", dict(key=key, to=recipient, receipt=receipt))
        return receipt

    def send_result(self, token, target):
        return self._result_transfer(token, role(self._access(token)), target, receive=False)

    def open_result(self, token, sender):
        return self._result_transfer(token, sender, role(self._access(token)), receive=True)
