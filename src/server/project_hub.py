"""Local server exchange. Each publisher owns one immutable sequence per project."""
import argparse
import base64
from contextlib import closing
from .document_editions import check_editions
from datetime import datetime, timezone
from hashlib import sha256
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3

MODULES = ("Audit", "3D", "Handover", "Standard")
READS = {"Audit": ("3D", "Standard", "Handover"), "Handover": ("Audit", "Standard", "3D"),
         "3D": ("Audit", "Standard", "Handover"), "Standard": ("Audit","3D","Handover")}
LIMIT = 64 * 1024 * 1024


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def digest(value):
    return sha256(value.encode("utf8")).hexdigest()


def unique(pairs):
    data = dict(pairs)
    require(len(data) == len(pairs))
    return data


def name(value):
    return isinstance(value, str) and value.strip() and len(value) <= 512 and value.isprintable()


def provision(folder, project, scope, port, organization=None, standard=None, model=None):
    """Write individual private configuration files. Never overwrite a live installation."""
    if not name(project) or not name(scope) or not 1 <= port <= 65535:
        raise ValueError("Choose an exact project, scope and Hub port.")
    folder = Path(folder)
    folder.mkdir(mode=0o700, parents=True)
    common = dict(installation=secrets.token_hex(16), project=project, scope=scope, port=port)
    def save(module, data):
        dest = folder/module
        dest.mkdir(mode=0o700)
        with (dest/"connection.json").open("x", encoding="utf8") as stream:
            os.chmod(stream.name, 0o600)
            stream.write(encode(dict(common, module=module, **data)))
    proofs = {}
    for module in MODULES:
        key = secrets.token_hex(32)
        proofs[module] = digest(key)
        extra = {"standard": standard or project} if module == "Standard" else {}
        if module == "3D":
            extra["workspace"] = model
        save(module, dict(key=key, **extra))
    save("Hub", dict(proofs=proofs, organization=organization))


SCHEMA = "edwall.document-links.v1"
WIDTH = {"id": 1024, "parent": 1024, "tag": 512, "document": 512, "revision": 512,
         "locator": 512, "author": 512, "fragment": 4096, "note": 4096, "at": 64, "sha256": 64}
FIXED = ("tag", "document", "revision", "origin", "sha256", "page", "fragment", "locator")
FIELDS = set(WIDTH) | {"page", "origin", "module", "action"}


def require(test):
    if not test:
        raise ValueError("INVALID_DOCUMENT_LINKS")


def validate(row, previous):
    require(isinstance(row, dict) and row.keys() == FIELDS)
    for key, size in WIDTH.items():
        value = row[key]
        require(isinstance(value, str) and not re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ud800-\udfff]", value))
        require(len(value.encode("utf-16-le")) <= 2 * size)
        if key not in ("fragment", "note"):
            require(not re.search(r"[\r\n\t]", value))
    require(all(row[k].strip() for k in ("id", "tag", "document")))
    require(row["sha256"] == "" or re.fullmatch("[a-f0-9]{64}", row["sha256"]))
    require(row["page"] is None or (type(row["page"]) is int and 0 < row["page"] <= 2**53 - 1))
    require(row["module"] in ("Audit", "3D", "Hub", "Handover"))
    require(row["origin"] in ("mention", "manual"))
    if row["at"]:
        require(re.match(r"^\d{4}-\d{2}-\d{2}T", row["at"]))
        try:
            datetime.fromisoformat(row["at"])
        except ValueError:
            raise ValueError("INVALID_DOCUMENT_LINKS") from None
    if row["parent"]:
        prior = previous.get(row["parent"])
        require(prior and row["author"].strip() and row["at"])
        require(all(row[k] == prior[k] for k in FIXED) and row["action"] in ("confirm", "reject", "remove"))
    else:
        require(row["action"] == ("found" if row["origin"] == "mention" else "linked"))


def validate_editions(items):
    check_editions(items, require)


def audit(data, project):
    require(isinstance(data, dict) and data.keys()-{"editions"} == {"schema", "project", "events"})
    validate_editions(data.get("editions",[]))
    require(data["project"] == project and data["schema"] == SCHEMA)
    require(isinstance(data["events"], list) and len(data["events"]) <= 150000)
    previous, roots, tips = {}, {}, set()
    for row in data["events"]:
        validate(row, previous)
        key, parent = row["id"], row["parent"]
        require(row["module"] == "Audit" and key not in previous)
        previous[key] = row
        roots[key] = roots[parent] if parent else key
        require(not roots[key].startswith("pdf:"))
        tips.discard(parent)
        tips.add(key)
    by_root = {}
    for key in tips:
        if previous[key]["action"] != "remove":
            by_root.setdefault(roots[key], []).append(key)
    accepted = set()
    for root, leaves in by_root.items():
        if len(leaves) != 1:
            continue
        key = leaves[0]
        if previous[key]["action"] != "confirm":
            continue
        if root.startswith("review-pdf:") and not key.startswith("checked:" + root + "#"):
            continue
        while key:
            accepted.add(key)
            key = previous[key]["parent"]
    return dict(data, events=[r for r in data["events"] if r["id"] in accepted])


def properties(items):
    require(isinstance(items,list) and len(items)<=100000)
    for item in items:
        require(isinstance(item,dict) and item.keys()=={"attributeId","value","unit"} and name(item["attributeId"]))
        require(all(isinstance(v,str) and len(v)<=4096 for v in item.values()))


def validate_source(module, data, project):
    require(isinstance(data, dict))
    if module == "Audit":
        return audit(data, project)
    if module == "Standard":
        if "rules" in data:
            rules=data["rules"]
            require(isinstance(rules,dict) and rules.keys()=={"classes","required","masks","publication"} and name(rules["publication"]))
            for kind,keys in [("classes",{"id","name","code"}),("required",{"id","classId","name","stage"}),
                              ("masks",{"classId","expression","case_sensitive"})]:
                require(isinstance(rules[kind],list) and len(rules[kind])<=100000)
                for r in rules[kind]:
                    require(isinstance(r,dict) and r.keys()==keys and all(v is None or isinstance(v,(str,bool)) for v in r.values()))
        require(data.keys()-{"rules"} == {"revision", "workbook", "sha256"} and name(data["revision"]))
        raw = base64.b64decode(data["workbook"], validate=True)
        require(raw.startswith(b"PK\x03\x04") and len(raw) <= 32*1024*1024 and sha256(raw).hexdigest() == data["sha256"])
    elif module == "3D":
        require(data.keys() == {"records"} and isinstance(data["records"], list) and len(data["records"]) <= 100000)
        seen = set()
        for row in data["records"]:
            require(isinstance(row, dict) and row.keys()-{"system","properties"} == {"tag","name","class","storey","ids"})
            properties(row.get("properties",[]))
            require("system" not in row or name(row["system"]))
            require(name(row["tag"]) and row["tag"] not in seen)
            seen.add(row["tag"])
            require(all(row[k] == "" or name(row[k]) for k in ("name","class","storey")))
            require(isinstance(row["ids"],list) and row["ids"] and all(name(v) for v in row["ids"]))
    else:
        require(module == "Handover" and data.keys()-{"entries"} == {"revision", "tags"} and name(data["revision"]))
        require(isinstance(data["tags"], list) and len(data["tags"]) <= 150000 and all(name(k) for k in data["tags"]))
        allowed=set(data["tags"])
        require(len(allowed)==len(data["tags"]) and isinstance(data.get("entries",[]),list))
        for e in data.get("entries",[]):
            require(isinstance(e,dict) and e.keys()=={"tag","classId","properties","retired"} and e["tag"] in allowed
                    and isinstance(e["classId"],str) and type(e["retired"]) is bool)
            properties(e["properties"])
    return data


class Conflict(Exception):
    pass


class Project:
    def __init__(self, folder, config):
        self.config = config
        self.path = folder/"project.sqlite3"
        with closing(self.db()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS binding(id INTEGER PRIMARY KEY, identity TEXT NOT NULL)")
            identity = encode([config[k] for k in ("installation","project","scope","organization")])
            db.execute("INSERT OR IGNORE INTO binding VALUES(1,?)", (identity,))
            require(db.execute("SELECT identity FROM binding").fetchone()[0] == identity)
            db.execute("""CREATE TABLE IF NOT EXISTS versions(
                seq INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT NOT NULL, recorded TEXT NOT NULL,
                digest TEXT NOT NULL, payload TEXT NOT NULL, approved TEXT)""")
            db.execute("CREATE INDEX IF NOT EXISTS source_versions ON versions(source,seq)")
            from . import audit_history
            audit_history.initialize(db)
            db.execute("CREATE TABLE IF NOT EXISTS peers(module TEXT PRIMARY KEY, last TEXT, received TEXT, conflict INTEGER)")
            db.execute("CREATE TABLE IF NOT EXISTS receipts(module TEXT, source TEXT, seq INTEGER, stamp TEXT, PRIMARY KEY(module,source,seq))")
            # Legacy unqualified reader grants remain archived, never silently widen access.
            db.execute("CREATE TABLE IF NOT EXISTS readers(user TEXT PRIMARY KEY)")
            db.execute("CREATE TABLE IF NOT EXISTS full_readers(user TEXT PRIMARY KEY, account TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS endpoints(module TEXT PRIMARY KEY,url TEXT NOT NULL)")

    def db(self):
        return sqlite3.connect(self.path, timeout=4)

    def authenticate(self, request):
        if (request.headers.get_all("Origin") or request.headers.get_all("Cookie") or
                len(request.headers.get_all("Authorization", [])) != 1 or request.client_address[0] != "127.0.0.1"):
            return None
        value = request.headers["Authorization"]
        if not re.fullmatch(r"Bearer [a-f0-9]{64}", value):
            return None
        fingerprint = digest(value[7:])
        return next((m for m in MODULES if hmac.compare_digest(self.config["proofs"][m], fingerprint)), None)

    def handle(self, request):
        module = self.authenticate(request)
        if not module:
            return request.error(403, "forbidden")
        try:
            require(request.headers.get_content_type() == "application/json")
            require(len(request.headers.get_all("Content-Length", [])) == 1 and "Transfer-Encoding" not in request.headers)
            length = int(request.headers["Content-Length"])
            require(0 < length <= LIMIT)
            body = request.rfile.read(length)
            require(len(body) == length)
            data = json.loads(body.decode("utf8"), object_pairs_hook=unique)
            from .project_transfer import exchange
            result = exchange(self, module, data)
            if hasattr(self,"destinations"):
                result["projects"]=self.destinations(module)
        except Conflict:
            with closing(self.db()) as db, db:
                db.execute("INSERT INTO peers VALUES(?,?,?,1) ON CONFLICT(module) DO UPDATE SET conflict=1,last=excluded.last",
                           (module,datetime.now(timezone.utc).isoformat(),"{}"))
            return request.error(409, "revision_conflict")
        except (TypeError, ValueError, OverflowError, KeyError, RecursionError):
            return request.error(400, "invalid_request")
        except (sqlite3.Error, OSError):
            return request.error(503,"workspace_unavailable")
        request.reply(200, encode(result))

    @staticmethod
    def _latest(db, source, since=0):
        # Audit uses checkpoint replay. Do not transfer its large payload twice.
        return db.execute("""SELECT seq, recorded, CASE WHEN source != 'Audit' THEN payload END
                             FROM versions WHERE source=? AND seq>? ORDER BY seq DESC LIMIT 1""",
                          (source, since)).fetchone()

    def sync(self, module, data):
        require(module in MODULES and isinstance(data,dict))
        require(data.keys()-{"incremental"} == {"installation","project","scope","base","seen","publish"})
        require(type(data.get("incremental",False)) is bool)
        require(all(data[k] == self.config[k] for k in ("installation","project","scope")))
        require(type(data["base"]) is int and data["base"] >= 0 and isinstance(data["seen"],dict))
        require(all(k in READS[module] and type(v) is int and v >= 0 for k,v in data["seen"].items()))
        item = data["publish"]
        from . import audit_history
        if item is not None and module != "Audit":
            validate_source(module, item, self.config["project"])
            raw = encode(item)
            token = digest(raw)
        with closing(self.db()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            prior = db.execute("SELECT seq,digest FROM versions WHERE source=? ORDER BY seq DESC LIMIT 1",(module,)).fetchone()
            seq, known = prior or (0,None)
            stamp = datetime.now(timezone.utc).isoformat()
            if item is not None and module == "Audit":
                seq = audit_history.publish(db, self.config["project"], item, data["base"], seq, stamp)
            elif item is not None and known != token:
                if data["base"] != seq:
                    raise Conflict()
                seq = db.execute("INSERT INTO versions(source,recorded,digest,payload) VALUES(?,?,?,?)",
                                 (module, stamp, token, raw)).lastrowid
            for source,version in data["seen"].items():
                if version:
                    require(db.execute("SELECT 1 FROM versions WHERE source=? AND seq=?",(source,version)).fetchone())
                    db.execute("INSERT OR IGNORE INTO receipts VALUES(?,?,?,?)",(module,source,version,stamp))
            db.execute("INSERT OR REPLACE INTO peers VALUES(?,?,?,0)",(module,stamp,encode(data["seen"])))
            incoming = {}
            for source in READS[module]:
                since = data["seen"].get(source, 0)
                row = self._latest(db, source, since)
                if row:
                    if source == "Audit":
                        ancestor = since if data.get("incremental") else 0
                        entry = audit_history.receive(db, row[0], ancestor, module == "Handover")
                    else:
                        entry = json.loads(row[2])
                    incoming[source] = dict(version=row[0], at=row[1], data=entry)
            return dict(version=seq, incoming=incoming, installation=self.config["installation"])

    def view(self, since):
        with closing(self.db()) as db:
            db.execute("BEGIN")
            revision = db.execute("SELECT coalesce(max(seq),0) FROM versions").fetchone()[0]
            result = dict(project=self.config["project"],scope=self.config["scope"],revision=revision)
            result["peers"]={m:dict(last=t,received=json.loads(seen),conflict=bool(c))
                             for m,t,seen,c in db.execute("SELECT * FROM peers")}
            result["receipts"]=db.execute("SELECT * FROM receipts ORDER BY rowid DESC LIMIT 100").fetchall()
            if str(revision) == since:
                return result
            result["sources"] = {}
            for source in MODULES:
                row = self._latest(db, source)
                if row:
                    from . import audit_history
                    item = audit_history.read(db, row[0]) if source == "Audit" else json.loads(row[2])
                    item.pop("workbook",None)
                    result["sources"][source] = dict(version=row[0],at=row[1],data=item)
            result["history"] = db.execute("SELECT source,seq,recorded FROM versions ORDER BY seq DESC LIMIT 50").fetchall()
            return result



def service_origin(url):
    """Return a normalized service origin. Local HTTP must be literal loopback."""
    from urllib.parse import urlsplit
    if not name(url) or any(c in url for c in "\\@?#") or any(c.isspace() for c in url):
        return None
    try:
        parsed = urlsplit(url)
        host, port = parsed.hostname, parsed.port
    except ValueError:
        return None
    if not host or port == 0 or not re.fullmatch(r"[a-zA-Z0-9.-]+(?::[0-9]{1,5})?", parsed.netloc):
        return None
    if parsed.scheme == "http" and host == "127.0.0.1":
        return ("http", host, port or 80)
    if parsed.scheme == "https":
        return ("https", host, port or 443)
    return None


def service_allowed(url, origins):
    origin = service_origin(url)
    return bool(origin and (origin[1] == "127.0.0.1" or origin in origins))


class Portfolio:
    """Only the project selected by an authenticated user can supply a view.
    Connection keys route background messages independently of browser sessions.
    """
    def __init__(self,folder,config):
        from threading import RLock
        self.lock=RLock()
        self.config=config
        self.path=folder/"projects"
        self.path.mkdir(exist_ok=True,mode=0o700)
        configured = os.environ.get("EDWALL_HUB_SERVICE_ORIGINS", "").split(",")
        self.origins = frozenset(origin for item in configured if item.strip()
                                 and (origin := service_origin(item.strip())) and origin[0] == "https")
        self.primary=config["installation"]
        self.items={self.primary:Project(folder,config)}
        for path in self.path.glob("*/Hub/connection.json"):
            if not re.fullmatch("[0-9a-f]{32}",path.parents[1].name):
                continue
            conf=json.loads(path.read_bytes())
            require(conf["installation"]==path.parents[1].name and conf["organization"]==config["organization"]
                    and conf["port"]==config["port"] and conf["installation"] not in self.items)
            self.items[conf["installation"]]=Project(path.parent,conf)

    def destinations(self,module):
        with self.lock:
            projects=list(self.items.values())
        result=[]
        for project in projects:
            with closing(project.db()) as db:
                row=db.execute("SELECT url FROM endpoints WHERE module=?",(module,)).fetchone()
            if row and service_allowed(row[0], self.origins):
                result.append(dict(project=project.config["project"],scope=project.config["scope"],
                                   id=project.config["installation"],url=row[0]))
        return result

    def handle(self,request):
        with self.lock:
            projects=list(self.items.values())
        for project in projects:
            if project.authenticate(request):
                project.destinations=self.destinations
                return project.handle(request)
        request.error(403,"forbidden")

    def accessible(self,user,role,account=None):
        with self.lock:
            items=list(self.items.items())
        for key,project in items:
            if role=="coordinator":
                yield key,project
            elif role=="reader" and account:
                with closing(project.db()) as db:
                    if db.execute("SELECT 1 FROM full_readers WHERE user=? AND account=?",(user,account)).fetchone():
                        yield key,project

    def view(self,since,user="",role="reader",key="",account=None):
        projects=dict(self.accessible(user,role,account))
        key=key or next(iter(projects), None)
        if key not in projects:
            return None
        result=projects[key].view(since)
        result.update(id=key,catalog=[dict(id=k,project=p.config["project"],scope=p.config["scope"])
                                     for k,p in projects.items()])
        if role=="coordinator":
            with closing(projects[key].db()) as db:
                result["endpoints"]=dict(db.execute("SELECT module,url FROM endpoints"))
        if role=="coordinator":
            result["primary"] = key == self.primary
            with closing(projects[key].db()) as db:
                result["readers"]=[row[0] for row in db.execute("SELECT user FROM full_readers ORDER BY user")]
        return result

    def manage(self,body,store):
        require(isinstance(body,dict))
        with self.lock:
            op=body.get("action")
            if op=="create":
                require(body.keys()=={"action","project","scope","model","standard","host","port"})
                project=body["project"]
                scope=body["scope"]
                require(name(project) and name(scope) and not any(p.config["project"]==project and p.config["scope"]==scope
                                                                for p in self.items.values()))
                require(all(v=="" or name(v) for v in (body["model"],body["standard"])))
                host=body["host"]
                require(isinstance(host,str) and (not host or re.fullmatch(r"[a-zA-Z0-9.-]{1,253}",host)))
                require(type(body["port"]) is int and 1<=body["port"]<=65535)
                temp=self.path/("setup-"+secrets.token_hex(16))
                provision(temp,project,scope,self.config["port"],self.config["organization"],
                          body["standard"] or None,body["model"] or None)
                if host:
                    for module in MODULES:
                        target=temp/module/"connection.json"
                        config=json.loads(target.read_bytes())
                        config.update(host=host,port=body["port"])
                        target.write_text(encode(config),encoding="utf8")
                config=json.loads((temp/"Hub"/"connection.json").read_bytes())
                key=config["installation"]
                target=self.path/key
                temp.rename(target)
                self.items[key]=Project(target/"Hub",config)
                return dict(id=key)
            key=body.get("id")
            require(isinstance(key,str) and key in self.items)
            project=self.items[key]
            if op in ("grant","revoke"):
                require(name(body.get("user")))
                account = store.full_reader_key(body["user"])
                require(op == "revoke" or (body.get("entireProject") is True and account))
                with closing(project.db()) as db,db:
                    if op == "grant":
                        db.execute("INSERT OR REPLACE INTO full_readers VALUES(?,?)", (body["user"], account))
                    else:
                        db.execute("DELETE FROM full_readers WHERE user=?", (body["user"],))
                return dict(id=key)
            if op=="endpoint":
                require(body.get("module") in MODULES and isinstance(body.get("url"),str))
                url=body["url"]
                with closing(project.db()) as db,db:
                    if not url:
                        db.execute("DELETE FROM endpoints WHERE module=?",(body["module"],))
                    else:
                        require(service_allowed(url, self.origins))
                        db.execute("INSERT OR REPLACE INTO endpoints VALUES(?,?)",(body["module"],url))
                return dict(id=key)
            if op=="backup":
                return self.backup(project)
            require(op=="connection" and key!=self.primary and body.get("module") in MODULES)
            path=self.path/key/body["module"]/"connection.json"
            config=json.loads(path.read_bytes())
            require(config["installation"]==key and config["module"]==body["module"])
            return config

    def backup(self,project):
        # Capture the complete Hub exchange log at one committed transaction.
        # The installation keys and module-owned originals are not exports.
        base=project.path.parent/"backups"
        base.mkdir(exist_ok=True,mode=0o700)
        name=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        dest=base/(name+".sqlite3")
        with closing(project.db()) as source, closing(sqlite3.connect(dest)) as target:
            source.backup(target)
            require(target.execute("PRAGMA integrity_check").fetchone()==("ok",))
            revision=target.execute("SELECT coalesce(max(seq),0) FROM versions").fetchone()[0]
        with dest.open("rb") as stream:
            import hashlib
            checksum=hashlib.file_digest(stream,"sha256").hexdigest()
        info=dict(filename=dest.name,revision=revision,sha256=checksum)
        (base/(name+".json")).write_text(encode(info),encoding="utf8")
        return info



def configured(organization, port):
    path = os.environ.get("EDWALL_HUB_CONFIG")
    if not path:
        return None
    p = Path(path).resolve(strict=True)
    conf = json.loads(p.read_bytes())
    if conf["module"]!="Hub" or conf["organization"]!=organization or conf["port"]!=port:
        raise ValueError("Check the Hub configuration, organization and port.")
    return Portfolio(p.parent,conf)



def preserve(target, folders, project, scope=None, installation=None):
    from .project_copy import preserve as write_copy
    return write_copy(target, folders, project, scope, installation)


def recover(source, target, project, scope=None, installation=None, *, legacy=False):
    from .project_copy import recover as read_copy
    return read_copy(source, target, project, scope, installation, legacy=legacy)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Create private connection files for one Hub project.")
    parser.add_argument("folder", type=Path)
    parser.add_argument("--project", required=True)
    parser.add_argument("--scope", required=True)
    parser.add_argument("--port", type=int, default=8768)
    parser.add_argument("--organization")
    parser.add_argument("--standard", help="Exact Standard project key")
    parser.add_argument("--model", help="Exact 3D workspace ID. Omit only for the default workspace.")
    parser.add_argument("--installation", help="Expected installation ID, required for legacy recovery")
    parser.add_argument("--legacy", action="store_true", help="Permit a previously unversioned cold copy after binding checks")
    modes=parser.add_mutually_exclusive_group()
    modes.add_argument("--backup",type=Path,help="JSON file mapping the five services to stopped, project-specific data directories")
    modes.add_argument("--restore",type=Path,help="Private backup directory to validate and restore into a new folder")
    modes.add_argument("--export-history", type=Path, help="Source Hub project.sqlite3 to export as a legacy snapshot database")
    options=vars(parser.parse_args())
    history = options.pop("export_history")
    backup=options.pop("backup")
    restore=options.pop("restore")
    installation = options.pop("installation")
    legacy = options.pop("legacy")
    if legacy and not restore:
        parser.error("--legacy requires --restore.")
    if history:
        from .audit_history import export_snapshots
        if not installation:
            parser.error("--export-history requires --installation.")
        export_snapshots(history.resolve(strict=True), options["folder"], options["project"], options["scope"], installation)
    elif backup:
        preserve(options["folder"],json.loads(backup.read_bytes(),object_pairs_hook=unique),options["project"],options["scope"],installation)
    elif restore:
        recover(restore,options["folder"],options["project"],options["scope"],installation,legacy=legacy)
    else:
        provision(**options)
