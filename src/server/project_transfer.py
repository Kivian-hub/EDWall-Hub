"""Bounded, resumable transfers. Ordinary requests retain their v1 shape."""
import base64
from contextlib import closing
from hashlib import sha256
import json
import re

PART = 4 * 1024 * 1024
MAX_BYTES = 512 * 1024 * 1024


def require(condition):
    if not condition:
        raise ValueError("Invalid transfer")


def store(db):
    db.execute("""CREATE TABLE IF NOT EXISTS transfer_parts(
        peer TEXT, direction TEXT, token TEXT, part INTEGER, body BLOB,
        PRIMARY KEY(peer,direction,part))""")


def exchange(project, module, data):
    from .project_hub import unique, encode
    require(isinstance(data, dict))
    if "transfer" not in data:
        return project.sync(module, data)
    binding = {k:project.config[k] for k in ("installation", "scope", "project")}
    require(all(data.get(k)==v for k,v in binding.items()))
    mode = data["transfer"]
    if mode == "stream":
        data = {k:v for k,v in data.items() if k != "transfer"}
    else:
        require(data.keys()==set(binding)|{"transfer","token","part","payload"})
        token, index, payload = data["token"], data["part"], data["payload"]
        require(isinstance(token,str) and re.fullmatch("[a-f0-9]{64}",token))
        require(type(index) is int and 0 <= index <= MAX_BYTES // PART)
        with closing(project.db()) as db, db:
            store(db)
            db.execute("BEGIN IMMEDIATE")
            if mode=="read":
                require(payload=="")
                row=db.execute("SELECT body FROM transfer_parts WHERE peer=? AND direction='out' AND token=? AND part=?",
                               (module,token,index)).fetchone()
                require(row)
                return dict(token=token,part=index,payload=base64.b64encode(row[0]).decode())
            n=db.execute("SELECT count(*) FROM transfer_parts WHERE peer=? AND direction='in' AND token=?",
                         (module,token)).fetchone()[0]
            if mode=="position":
                require(payload=="" and index==0)
                return dict(token=token,position=n)
            require(n==index)
            if mode=="write":
                require(isinstance(payload,str) and len(payload)<=4*((PART+2)//3))
                body=base64.b64decode(payload,validate=True)
                require(0<len(body)<=PART and index < MAX_BYTES//PART)
                if index==0:
                    db.execute("DELETE FROM transfer_parts WHERE peer=? AND direction='in'",(module,))
                db.execute("INSERT INTO transfer_parts VALUES(?,?,?,?,?)",(module,"in",token,index,body))
                return dict(token=token,position=index+1)
            require(mode=="finish" and payload=="" and n>0)
            body=b"".join(r[0] for r in db.execute(
                "SELECT body FROM transfer_parts WHERE peer=? AND direction='in' AND token=? ORDER BY part",(module,token)))
            require(sha256(body).hexdigest()==token)
            data=json.loads(body.decode("utf8"),object_pairs_hook=unique)
            db.execute("DELETE FROM transfer_parts WHERE peer=? AND direction='in' AND token=?",(module,token))
    result=project.sync(module,data)
    raw=encode(result).encode()
    if len(raw)<=PART:
        return result
    require(len(raw)<=MAX_BYTES)
    token=sha256(raw).hexdigest()
    with closing(project.db()) as db, db:
        store(db)
        db.execute("DELETE FROM transfer_parts WHERE peer=? AND direction='out'",(module,))
        db.executemany("INSERT INTO transfer_parts VALUES(?,?,?,?,?)",(
            (module,"out",token,i//PART,raw[i:i+PART]) for i in range(0,len(raw),PART)))
    return dict(token=token,parts=(len(raw)+PART-1)//PART,size=len(raw))
