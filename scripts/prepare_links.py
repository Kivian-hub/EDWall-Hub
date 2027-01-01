"""Prepare per-account link proposals from released training artifacts. Does not write the database."""
from hashlib import sha256
from pathlib import Path
import json
import re
import sys

from prepare_sources import binder, csv_rows, require


def pin(path, expected):
    require(path.resolve() == path.absolute() and not path.is_symlink())
    raw = path.read_bytes()
    require(sha256(raw).hexdigest() == expected)
    return raw


def prepare(project, approved, registry, incoming, supply, journal, originals, dest, accounts):
    dest.mkdir(parents=True)
    registry = registry.resolve()
    control = json.loads(pin(journal, approved["control"]))
    sums = pin(supply / "SHA256SUMS.txt", approved["supply"])
    files = {n: h for h, n in (v.split("  ") for v in sums.decode("utf-8-sig").splitlines())}
    positions = json.loads(pin(supply / "supply.json", files["supply.json"]))
    events = {v["id"]: v for v in json.loads(pin(supply / "events.json", files["events.json"]))}
    manifest = pin(registry / "SHA256SUMS.txt", approved["registryPin"])
    indexes = {n: h for h, n in (v.split("  ") for v in manifest.decode("utf-8-sig").splitlines())}
    for name in ("Tags.csv", "Links.csv", "Documents.csv", "proof.json", "manifest.json", "R05.json", "History/Snapshots.csv"):
        pin(registry / name, indexes[name])
    sources = json.loads((registry / "manifest.json").read_bytes())
    release = json.loads((registry / "R05.json").read_bytes())
    require(sources["projectCode"] == project and sources["complete"] is True and release["actor"] == project+"-R05"
            and release["status"] == "issued")
    tags = {v[1]: v for v in csv_rows(registry / "Tags.csv")}
    links = csv_rows(registry / "Links.csv")
    snapshots = {v[1]: v for v in csv_rows(registry / "History/Snapshots.csv")}
    evidence = json.loads((registry / "proof.json").read_bytes())
    docs = {v[6]: v for v in csv_rows(registry / "Documents.csv")}
    attachments = {}
    design = binder(incoming, dest, sources["inputs"], attachments, {})
    passport = binder(supply, dest, files, attachments, {})
    originals_by_hash = {e["number"] + "_R" + e["revision"] + ".pdf": e["sourceSha256"] for e in control}
    schedule = binder(originals, dest, originals_by_hash, attachments, {})
    records, routes = [], {}

    def add(key, title, source, axis, scope, detail, files_key):
        role = key[:3]
        fields = dict(detail, originalId=detail.get("originalId", scope["object_id"]), id=scope["object_id"],
                      status=scope["status"], revision=scope["revision"], source=source,
                      sourceFiles=json.dumps(attachments[files_key], ensure_ascii=False, separators=(",", ":")))
        records.append(dict(scope=scope, fields=fields))
        report = dict(name=title, kind="report", group=axis, date="2026-12-31", filters=dict(source=source), query="")
        route = routes.setdefault(key, dict(account=accounts[key], role=role, reports=[report], grants=[]))
        route["grants"].append(dict(scope=scope, fields=sorted(fields),
                                    actions=["card", "link", "snapshot", "attachment", "export", "search", "filter"]))

    def label(key, kind, edition, discipline, module, package, organization="EPC", contract="CT-01"):
        return dict(project=project, organization=organization, contract=contract, discipline=discipline,
                    module=module, package=package, revision=edition, status="issued", object_type=kind, object_id=key)

    for item in positions:
        line, vendor, tag = item["rowId"], item["supplier"], item["tag"]
        author = events[item["events"]["vendor"]]
        signoff = item["approval"]
        require(item["training"] is True and item["project"] == project and line.startswith(project + "-S")
                and item["revision"] == "02" and author["actor"] == item["author"]
                and author["details"]["row"] == line and author["action"] == "vendor"
                and author["details"]["after"][item["passport"]] == item["passportSha256"] == files[item["passport"]]
                and signoff["eventId"] == item["events"]["engineering"] and signoff["role"] == "R06"
                and signoff["actor"] != author["actor"] and item["accepted02"])
        passport(line, item["passport"], "02", 1, "passport", [line, tag, item["eq"], item["serial"]], "original")
        for role, kind in (("R09", "supply"), ("R10", "passport")):
            if role == "R10" and vendor != "V01":
                continue
            scope = label(line, kind, "02", item["discipline"], item["module"], item["package"], vendor, item["contract"])
            add(role, role + "-PS02 · Паспорта поставок R02", "Supply / Current", "module", scope,
                dict(tag=tag, equipment=item["eq"], currentSerial=item["serial"], module=item["module"],
                     passportRevision="02", author=item["author"], submissionId=author["id"], reviewId=signoff["eventId"],
                     reviewer=signoff["actor"], accepted=item["accepted02"], document=Path(item["passport"]).name,
                     supplier=vendor, page=1), line)
    item = next(v for v in positions if v["rowId"] == project+"-S008")
    tag, origin, line = item["tag"], item["id"], item["rowId"]
    require(origin == project+"-T000005" and tags[tag][0] == origin and tags[tag][8:10] == ["M01", "VA"]
            and item["eq"] == "EQ-000005" and snapshots[origin][28] == item["globalId"])
    drawing = next(v for v in docs.values() if v[2] == "PX2365")
    design(line, drawing[6], drawing[1], 1, "PID", [tag, "M01", "P&ID"], "sheet")
    name, page = evidence[origin]["Tags"]
    require(docs[name][2] == "MP4368")
    design(line, name, docs[name][1], page, "MP4368", [tag], "row")
    from pypdf import PdfReader
    text = PdfReader(supply / item["passport"]).pages[0].extract_text()
    reference = re.search(re.escape(name) + r"\s+•\s+лист\s+(\d+)", text)
    require(reference)
    cited = int(reference.group(1))
    info = dict(tag=tag, equipment=item["eq"], originalId=origin, lineId=line, author=item["author"],
                submissionId=item["events"]["vendor"], guid=item["globalId"], section="VA", module="M01",
                passportRevision="02", document=drawing[0], documentRevision=drawing[1], release=release["id"],
                passportPage=cited, auditPage=page, pageMismatch=cited != page)
    add("R01", "R01-VA · MOV-0001 · M01", "Audit / VA", "tag",
        label(origin, "document", approved["revision"], "VA", "M01", project+"-VA"), info, line)
    for code, category in (("CB", "EA4308"), ("PI", "MP4338")):
        rows = [r for r in links if r[1] == project and r[3:] == ["Конец", tag, "M01"]
                and tags.get(r[2], [""]*10)[8:10] == ["M01", code]]
        require(len(rows) == 1)
        link = rows[0]
        start = tags[link[2]]
        name, page = evidence[start[0]]["Tags"]
        require(docs[name][2] == category)
        design(link[0], name, docs[name][1], page, category, [start[1]], "row")
        add("R01-"+code, "R01-"+code+" · M01 · "+link[0], "Endpoint / "+code, "connection",
            label(link[0], "document", approved["revision"], code, "M01", project+"-"+code),
            dict(tag=start[1], sourceId=start[0], section=code, connection=link[3], endpoint=tag, module="M01",
                 document=docs[name][0], documentRevision=docs[name][1], page=page, release=release["id"],
                 manifest=indexes["Links.csv"]), link[0])

    sequence = ["submit", "review", "receive"]*2 + ["submit", "review", "accept_review", "approve", "release", "receive_release"]
    require([e["action"] for e in control] == sequence)
    parent = None
    for e in control:
        role = "R01" if e["action"] in ("submit", "receive", "receive_release") else "R02" if e["action"] == "review" else "R05"
        require(e["project"] == project and e["parent"] == parent and e["actor"] == project+"-"+role
                and e["number"].endswith("-8101") and e["author"] == project+"-R01")
        parent = e["id"]
    for i in (0, 3, 6):
        request, review = control[i:i+2]
        revision, number = request["revision"], request["number"]
        require(review["revision"] == revision and review["sourceSha256"] == request["sourceSha256"])
        file = number + "_R" + revision + ".pdf"
        schedule(file, file, revision, 1, "control", [project, "8101"], "original")
        lines = {v["line"]: v for v in request["lines"]}
        require(len(lines) == len(review["lines"]) == 16)
        for row in review["lines"]:
            source = lines[row["line"]]
            require(row["document"] == number and row["documentRevision"] == revision and row["projectId"] == project
                    and row["delivery"] == source["delivery"] and row["tag"] == source["tag"]
                    and row["sourceSha256"] == request["sourceSha256"])
            code = number + "-" + row["line"]
            details = dict(originalId=row["line"], tag=row["tag"], previousTag=row["previousTag"] or "",
                           document=number, documentRevision=revision, delivery=row["delivery"], page=row["page"],
                           newErrors=", ".join(row["new"]), repeatedErrors=", ".join(row["repeated"]),
                           resolvedErrors=", ".join(row["resolved"]), repeated=len(row["repeated"]),
                           newCount=len(row["new"]), resolved=len(row["resolved"]), author=request["actor"],
                           reviewer=review["actor"], reviewId=review["id"], submissionId=request["id"],
                           receivedId=control[i+2 if i<6 else -1]["id"], responseText=request["reason"],
                           asOf=row["date"], state=review["status"], release=control[-2]["id"] if i == 6 else "")
            add("R02", "R02-8101 · Подачи R01 и повторная проверка", "Audit / 8101", "revision",
                label(code, "finding", revision, "VA", "M01", project+"-8101"), details, file)
    return dict(project=project, authorities=[], records=records, proposals=list(routes.values()))


if __name__ == "__main__":
    config = json.loads(Path(sys.argv[1]).read_bytes())
    project, dest = config["project"], Path(config["dest"])
    args = [Path(config[k]).resolve() for k in ("registry", "incoming", "supply", "journal", "originals")]
    result = prepare(project, config["pins"], *args, dest, config["accounts"])
    (dest / "catalog.json").write_text(json.dumps(result, ensure_ascii=False), encoding="utf8")
    print(project, len(result["records"]), len(result["proposals"]))
