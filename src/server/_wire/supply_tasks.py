# EDWall contributors, Apache-2.0. Adapted for in-package exchange.
"""Project and person filtered actions for an embedded Contracts workspace."""
from .supply import check
from .supply_store import raw,sha
from .supply_office import create_archive,download,packed,INDEX


def assignments(d,who):
    p=d.p
    rows=[]
    if "assetReview" not in d.info:
        return rows
    for source in d.data["supplier"]:
        key=source["row"]
        i,s,f,z=d._get(key)
        people=dict(request=p+"-R09",vendor=p+"-R10"+("" if s["supplier"]=="V01" else "-V02"),
                    site=z["actor"],engineering=p+"-R06"+("" if f["discipline"]=="ME" else "-"+f["discipline"]),
                    asset=p+"-R09",recheck=p+"-R09",terms=p+"-R16")
        case=d.info["changes"].get(key,{})
        if who not in people.values():
            continue
        if who not in (p+"-R09",p+"-R16") and not case:
            continue
        if who==people["engineering"] and not {"vendor","site"}.issubset(case):
            continue
        stages={"request":(),"vendor":("request",),"site":("request",),"engineering":("vendor","site"),
                "asset":("engineering",),"recheck":("asset",),"terms":("recheck",)}
        allowed=[s for s,r in people.items() if r==who and s not in case and all(a in case for a in stages[s])]
        visible={s:event for s,event in case.items() if people[s]==who or who==p+"-R09"
                 or s in {a for stage,need in stages.items() if people[stage]==who for a in need}}
        record=dict(row=key,tag=source["tag"],equipment=source["eq"],actions=allowed,steps=visible)
        if who==people["terms"]:
            record.update(contract=source["contract"],supplier=source["supplier"],
                          obligations=[x for x in d.data["obligations"] if x["row"]==key])
        else:
            record.update(serial=source["serial"],model=source["model"])
        if who==people["site"]:
            record["measurements"]=z
        if who==people["engineering"] or who==p+"-R09":
            record["files"]={s:d._past(case[s])["details"]["after"] for s in ("vendor","site") if s in case}
            record["discipline"]=f["discipline"]
        rows.append(record)
    return rows


def queue(d,who):
    issued=[]
    received=[]
    available=[]
    for key in sorted(d._tasks(who)):
        ticket,_,sender,target=d._case(who,key)
        sent=d.info["sent"].get(key)
        if who==sender:
            issued.append(dict(key=key,recipient=target,record=ticket,event=sent,read=key in d.info["received"]))
        elif sent and key in d.info["received"]:
            received.append(dict(key=key,sender=sender,event=sent,record=ticket))
        elif sent:
            available.append(dict(key=key,sender=sender))
    report=who in d.info["reports"]
    suffix=who[len(d.p)+1:]
    return dict(project=d.p,actor=who,panel=d._panel(who),report=report,issued=issued,received=received,
                available=available,positions=assignments(d,who),owner=bool(d.info.get("assetReview")),
                archive=list(d.info["changes"].get("vendorHistory",{})) if suffix in ("R09","R10") else [],
                contractor=list(d.info["changes"].get("contractor",{})) if suffix in ("R09","R11") else [],
                outgoing=list(d.ROUTES.get(suffix,[])),incoming=[r for r,v in d.ROUTES.items() if suffix in v],
                operations="op" in d.info if suffix=="R09" else False,
                assembled=any(e["action"]=="prepare-for-audit" for e in d.info["ledger"]) if suffix=="R09" else False)


def cases(d,token,who):
    check(who==d.p+"-R15")
    events=[]
    files={}
    for key in sorted(d._tasks(who)):
        item,_,actor,target=d._case(who,key)
        if item["kind"]!="EAM":
            continue
        check(key in d.info["received"] and target==who and actor==d.p+"-R09")
        check(d.receive(token,key)==item)
        receipt=d.info["sent"][key]
        path=d.work/"outbox"/(key+".json")
        check(sha(path)==receipt["reference"]["manifestSha256"],"DIGEST_MISMATCH")
        name="objects/"+key+".json"
        files[name]=path.read_bytes()
        events.append(dict(id=key,target=who,actor=actor,artifact=name,receipt=receipt,receiverRead=True,sha256=sha(path)))
    check(len(events)==19,"STATE_CONFLICT")
    files["events.json"]=raw(events)
    return download(d.p+"-EAM.zip",create_archive(files))


def export_audit(d,who):
    check(who==d.p+"-R09")
    event=next((e for e in d.info["ledger"] if e["action"]=="prepare-for-audit" and e["actor"]==who),None)
    check(event and d.info.get("releasedInventory"))
    root=d.work/"review"/d.p
    files={n.relative_to(root).as_posix():n.read_bytes() for n in root.rglob("*") if n.is_file()}
    from .supply_store import digest
    check(digest(files[INDEX])==d.info["releasedInventory"] and digest(files["supply.json"])==event["details"]["sha256"])
    issued={line.split("  ",1)[1]:line.split("  ",1)[0] for line in files[INDEX].decode().splitlines()}
    check(issued=={k:digest(v) for k,v in files.items() if k!=INDEX},"DIGEST_MISMATCH")
    return download(d.p+"-for-audit.zip",packed(files))


def act(d,token,who,body,node):
    action=body["action"]
    if action=="queue":
        return queue(d,who)
    if action in ("open","inspect","reopen","search","export"):
        return d.report(token,body["project"],body["panel"],action,equipment=body.get("equipment"))
    if action in ("issue","receive"):
        keys=body["keys"]
        check(isinstance(keys,list) and keys and len(set(keys))==len(keys) and set(keys)<=set(d._tasks(who)))
        for key in keys:
            ticket,_,sender,target=d._case(who,key)
            check((action=="issue" and who==sender and key not in d.info["sent"] and d.info["users"].get(target,{}).get("active"))
                  or (action=="receive" and who==target and key in d.info["sent"] and key not in d.info["received"]))
        move=d.issue if action=="issue" else d.receive
        return dict(events=[move(token,key) for key in keys])
    if action=="cases":
        return cases(d,token,who)
    if action=="assetKeys":
        return {r["row"]:d.asset_key(token,r["row"]) for r in assignments(d,who) if "asset" in r["actions"]}
    if action=="reviewPosition":
        row = body.get("row")
        check(isinstance(row, str) and 0 < len(row) <= 160)
        check(any(entry["row"] == row and "engineering" in entry["actions"]
                  for entry in assignments(d, who)))
        return {"row": row}
    if action=="revision":
        op=body["step"]
        ids=body["rows"]
        check(isinstance(ids,list) and ids and len(ids)==len(set(ids)))
        allowed={r["row"] for r in assignments(d,who) if op in r["actions"]}
        check(set(ids)<=allowed)
        keys=body.get("asset",{})
        if op=="asset":
            check(set(keys)==set(ids) and all(d.asset_key(token,row)==keys[row] for row in ids),"SCOPE_MISMATCH")
        else:
            check(not keys)
        return dict(events=[d.revision(token,row,op,asset=keys.get(row)) for row in ids])
    if action=="history":
        return d.archive_trial(token,body["step"])
    if action=="contractor":
        return d.contractor(token,body["step"],body["contractor"])
    if action=="operations":
        check("op" not in d.info)
        return d.forward_operations(token)
    if action=="assemble":
        check("op" in d.info and d._identity(token)==d.p+"-R09")
        result=d.assemble(token,node)
        d.info["releasedInventory"]=result["manifest"]
        d._save()
        return result
    if action=="audit":
        return export_audit(d,who)
    if action=="result":
        return d.role_result(token)
    if action=="transfer":
        return d.send_result(token,body["recipient"])
    if action=="readResult":
        return d.open_result(token,body["sender"])
    if action=="document":
        row=next((r for r in assignments(d,who) if r["row"]==body["row"]),None)
        check(row and "files" in row)
        item=body["name"]
        hashes={k:v for doc in row["files"].values()for k,v in doc.items()}
        check(item in hashes)
        dest=(d.work/"pending"/item).resolve()
        check(dest.is_relative_to((d.work/"pending").resolve()) and sha(dest)==hashes[item],"DIGEST_MISMATCH")
        return download(dest.name,dest.read_bytes())
    check(False)
