# EDWall contributors, Apache-2.0. Adapted for in-package exchange.
"""Persistence boundary for the embedded recipient, with fresh authorization on every use."""
import hashlib,json
from .scope import check_access
from .transfer import SQLiteTransferStore,execute
from .validation import ContractError,parse
digest=lambda b:hashlib.sha256(b).hexdigest()
sha=lambda f:digest(f.read_bytes())
def require(ok,msg):
    if not ok:raise ValueError(msg)
def raw(x):return (json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode()
def read(f):return json.loads(f.read_bytes())
def emit(f,data):
    f.parent.mkdir(parents=True,exist_ok=True)
    with f.open('xb') as out:out.write(raw(data))
def seal(d):
    paths=sorted(x for x in d.rglob('*') if x.is_file())
    with (d/'SHA256SUMS.txt').open('xb')as fp:
        for f in paths:fp.write((sha(f)+'  '+f.relative_to(d).as_posix()+'\n').encode())
def role(name):return name.split('-')[1]
def grant(actor,area,actions,epoch):
    p=area['project']
    return dict(account=actor,role=role(actor),scope=area,actions=actions,fields=['record'],epoch=epoch,approved_by=p+'-R05-grants',applied_by=p+'-R17')
def region(p,item,kind,org,contract,mod,disc,pkg,rev='00',state='open'):
    return dict(project=p,organization=org,contract=contract,discipline=disc,module=mod,package=pkg,revision=rev,status=state,object_type=kind,object_id=item)
def auth(who,area,action,grants,epoch=1,hint_epoch=None):
    hint=dict(version='scope-1',epoch=epoch if hint_epoch is None else hint_epoch,scope=area,action=action,fields=['record'])
    check_access(hint,account=who,epoch=epoch,grants=grants,current=area,action=action,fields=['record'])
def transact(db,ref,actor,target,area,acl,kind='stage',checker=lambda:True,clock='2026-12-01T12:00:00Z',revision=0,epoch=1):
    def permission(req,who,candidate):
        auth(who,area,kind,acl,epoch)
        return (who==actor and req['recipientId']==target and req['projectId']==area['project'] and
            candidate==ref and req['slot']==area['object_id'] and actor!=target if kind not in ('status','resume','resolve') else
            who==target and candidate==ref and req['projectId']==area['project'] and req['slot']==area['object_id'])
    rid=ref['packageId']+'-'+ref['revision']
    req=dict(action=kind,projectId=ref['projectId'],recipientId=target,slot=area['object_id'],transferId=rid)
    if kind=='stage':req.update(reference=ref)
    if kind=='activate':req.update(expectedGeneration=revision,requestId='apply-'+rid,idempotencyKey='op-'+rid)
    if kind=='decide':req.update(decision='accepted',requestId='accept-'+rid,idempotencyKey='decision-'+rid)
    if kind=='resolve':del req['transferId']
    require(checker(),'artifact changed')
    return execute(db,req,actor=actor,authorize=permission,verify=lambda req,who,obj:obj==ref and checker(),clock=lambda:clock,expected_reference=ref)
