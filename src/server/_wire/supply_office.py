# EDWall contributors, Apache-2.0. Adapted for in-package exchange.
"""Embedded, project-bound receiving desk. The host supplies the approved pins and serves the UI."""
from base64 import b64decode, b64encode
from io import BytesIO
from pathlib import Path, PurePosixPath
import re
import secrets
from threading import RLock
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from .supply import SupplyDesk, check, ADMIN, OWNER, ContractError
from .supply_store import digest, read

FORMS = {a+b+".json" for a in ("inspect","refer") for b in ("","Key")}
REVIEW = {"decisions.json","eam-reviewed.csv","events.json","resolution.json","restrictions.json"}
INDEX = "SHA256SUMS.txt"


def create_archive(entries):
    check(entries and INDEX not in entries)
    files=dict(entries)
    files[INDEX]="".join(digest(v)+"  "+k+"\n" for k,v in sorted(files.items())).encode()
    return packed(files)


def packed(files):
    out=BytesIO()
    with ZipFile(out,"w") as z:
        for n,data in sorted(files.items()):
            path=PurePosixPath(n)
            check(n and not path.is_absolute() and not any(k in ("..",".") for k in path.parts)
                  and str(path)==n and not set(n).intersection("\\:\r\n"))
            z.writestr(ZipInfo(n),data,compress_type=ZIP_DEFLATED)
    return out.getvalue()


def verified(data,approved,names):
    check(digest(data)==approved,"DIGEST_MISMATCH")
    with ZipFile(BytesIO(data)) as z:
        check(set(z.namelist())==names|{INDEX} and len(z.infolist())==len(names)+1)
        check(all(i.filename==i.orig_filename and i.file_size<=8*1024*1024 and not i.flag_bits&1
                  and i.external_attr>>28!=10 for i in z.infolist()))
        result={n:z.read(n) for n in z.namelist()}
    lines=result[INDEX].decode("utf-8-sig").splitlines()
    check(len(lines)==len(names))
    pending=set(names)
    for line in lines:
        pin,_,name=line.partition("  ")
        check(name in pending and digest(result[name])==pin,"DIGEST_MISMATCH")
        pending.remove(name)
    check(not pending)
    return result


def put(folder,files):
    folder.mkdir(parents=True,exist_ok=True)
    for key,data in files.items():
        dst=folder/key
        check(dst.resolve().parent==folder.resolve())
        if dst.exists():
            check(dst.is_file() and dst.read_bytes()==data,"DIGEST_MISMATCH")
        else:
            with dst.open("xb") as f:
                f.write(data)


def download(name,data):
    return dict(file=name,sha256=digest(data),content=b64encode(data).decode())


class Office:
    """Per-project adapter. All changes go through named SupplyDesk operations."""
    def __init__(self,work,project,original,pins,requests_sha256,node):
        self.work=Path(work)
        self.project=project
        self.original=Path(original)
        self.pins=pins
        self.approved=requests_sha256
        self.node=node
        self.lock=RLock()
        self.desk=None
        self.setup=None
        check(re.fullmatch(r"[0-9a-f]{64}",self.approved))
        if (self.work/"desk"/"private.json").is_file():
            self._open((self.work/"requests.zip").read_bytes())
        else:
            self.setup=secrets.token_urlsafe(24)

    def _open(self,archive,bootstrap=None):
        files=verified(archive,self.approved,FORMS)
        put(self.work,{"requests.zip":archive})
        put(self.work/"prior",files)
        self.desk=SupplyDesk(self.work/"desk",self.project,self.original,self.work/"prior",self.pins,
                             bootstrap=bootstrap,approved_return=digest(files[INDEX]))
        self.setup=None

    def enroll(self,code,file):
        with self.lock:
            check(self.setup and isinstance(code,str) and secrets.compare_digest(code,self.setup))
            keys={self.project+"-"+r:secrets.token_urlsafe(30) for r in (OWNER,ADMIN)}
            self._open(b64decode(file,validate=True),keys)
            return keys

    def login(self,name,password):
        with self.lock:
            check(self.desk is not None)
            return self.desk.login(name,password)

    def logout(self,token):
        with self.lock:
            if self.desk is not None:
                self.desk.sessions.pop(token,None)

    def identity(self,token):
        with self.lock:
            d=self.desk
            check(d is not None)
            who=d._identity(token)
            return dict(actor=who,project=self.project,enabled=d.info.get("moduleEnabled",True),
                        manager=who==self.project+"-"+OWNER,admin=who==self.project+"-"+ADMIN)

    def _roster(self,who):
        d=self.desk
        check(who in (self.project+"-"+r for r in (OWNER,ADMIN)))
        roster=[]
        for user in sorted(d.accountNames-{self.project+"-"+k for k in (OWNER,ADMIN)}):
            account=d.info["users"].get(user,{})
            policy=d._policy(user)
            roster.append(dict(name=user,scope=policy["panel"],tasks=len(policy["objects"]),
                               epoch=account.get("epoch",0),active=account.get("active",False),
                               request=d.info["approvals"].get(user,{}).get("mode")))
        return dict(roster=roster,pending=d.info.get("moduleChange"),registration=self.approved,
                    owner=d.info.get("ownerReceipt") or d.info.get("requestedOwner"))

    def _grant(self,token,who,cmd,body):
        d=self.desk
        rows={r["name"]:r for r in self._roster(who)["roster"]}
        people=body["people"]
        check(isinstance(people,list) and 0<len(people)<=len(rows) and len(set(people))==len(people))
        check(all(u in rows and rows[u]["epoch"]==body["epochs"][u] for u in people))
        if cmd in ("grant","revoke"):
            check(who==self.project+"-"+OWNER)
            check(all(not rows[u]["request"] and rows[u]["active"]==(cmd=="revoke") for u in people))
            return dict(events=[d.authorize(token,u,cmd) for u in people])
        check(who==self.project+"-"+ADMIN and all(rows[u]["request"] for u in people))
        keys={u:secrets.token_urlsafe(30) for u in people if not rows[u]["epoch"]}
        events=[d.provision(token,u,keys.get(u)) for u in people]
        return dict(events=events,accounts=keys)

    def _delivery(self,token,who,cmd,body):
        d=self.desk
        check(who in (self.project+"-"+r for r in (OWNER,ADMIN,"R09")))
        if cmd=="approveOwner":
            check(who==self.project+"-"+OWNER and "assetReview" not in d.info and "requestedOwner" not in d.info)
            blob=b64decode(body["file"],validate=True)
            files=verified(blob,body["digest"],REVIEW)
            folder=self.work/"incoming"/digest(blob)
            put(folder,files)
            check(read(folder/"restrictions.json")["source"]==d.pins["11_Roles/Supply/Supply.xlsx"])
            receipt=dict(sha256=digest(blob),manifest=digest(files[INDEX]),approver=who)
            d.info["requestedOwner"]=receipt
            return d._record(who,"approve-asset-review",dict(receipt))
        if cmd=="applyOwner":
            receipt=d.info.get("requestedOwner")
            check(who==self.project+"-"+ADMIN and receipt and receipt["sha256"]==body["digest"])
            d.info["ownerReceipt"]=dict(d.info.pop("requestedOwner"),operator=who)
            return d._record(who,"apply-asset-review",d.info["ownerReceipt"])
        check(who==self.project+"-R09" and "ownerReceipt" in d.info)
        pin=d.info["ownerReceipt"]["sha256"]
        blob=b64decode(body["file"],validate=True)
        verified(blob,pin,REVIEW)
        return d.receive_review(token,self.work/"incoming"/pin)

    def request(self,token,body):
        with self.lock:
            actor=self.identity(token)
            check(body["project"]==actor["project"],"PROJECT_MISMATCH")
            who=actor["actor"]
            cmd=body["action"]
            d=self.desk
            if cmd=="roster":
                return self._roster(who)
            if cmd in ("grant","revoke","apply"):
                return self._grant(token,who,cmd,body)
            if cmd=="applyAvailability":
                return d.apply_availability(token)
            if cmd=="availability":
                return d.request_availability(token,body["enabled"])
            check(actor["enabled"],"MODULE_DISABLED")
            if cmd in ("approveOwner","applyOwner","receiveOwner"):
                return self._delivery(token,who,cmd,body)
            check(who==d._access(token))
            from .supply_tasks import act
            return act(d,token,who,body,self.node)
