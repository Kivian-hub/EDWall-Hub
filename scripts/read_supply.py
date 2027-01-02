"""Convert an operator-reviewed Supply 1.1 workbook to inactive Hub records (optional openpyxl)."""
import argparse
import csv
from hashlib import sha256
import io
import re
import json
from pathlib import Path
from server.supply import records, index
from server.assignment_inventory import resource, require


def draft(project, entries, modules, pbs_hash):
    """Create inactive, per-recipient proposals for a training register."""
    data, rights = [], {}
    people = {project+"-"+k:k[:3] for k in ("R05", "R05-Access", "R17", "R17-Ops")}

    def add(record, person, actions):
        name = project+"-"+person
        if "sourceFiles" in record["fields"]:
            require(person == "R09" or person == "R10-" + record["scope"]["organization"])
            actions += " attachment"
        people[name] = person[:3]
        data.append(record)
        rights.setdefault(name, []).append(dict(scope=record["scope"], fields=sorted(record["fields"]),
                                                 actions=actions.split()))

    for entry in entries:
        scope, f = entry["scope"], entry["fields"]
        require(scope["project"] == project and scope["module"] in modules)
        ref = resource(scope, f)
        if scope["object_type"] == "supply":
            require(scope["organization"] == f["supplier"])
            add(entry, "R09", "card link request track search filter export")
            key = f["line"]+"-PS"
            add(dict(scope=dict(scope, object_type="passport", object_id=key),
                     fields=dict(f, id=key, originRef=ref, notice="yes")),
                "R10-"+f["supplier"], "card link reply search filter export")
            if scope["discipline"] == "ME":
                key = f["line"]+"-ME"
                engineer = {k:f[k] for k in ("tag","line","equipment","serial","currentSerial",
                                             "sourceId","document","revision","status") if k in f}
                add(dict(scope=dict(scope, object_type="property",object_id=key),
                         fields=dict(engineer, id=key,originRef=ref,notice="yes")),
                    "R06","card link search")
        else:
            require(scope["object_type"] == "obligation")
            add(entry, "R16", "card link notify track search filter export")
            for role, kind in (("R05", "publication"), ("R08", "dashboard")):
                key = f["id"]+"-notice"
                add(dict(scope=dict(scope, object_type=kind, object_id=key, status="approved"),
                         fields=dict(id=key, status="approved", source="Supply / Notice",
                                     originRef=ref, line=f["line"], notice="yes")), role, "card link search")

    def local(mod, kind, key, status):
        return dict(project=project, organization="IM", contract="OPS", discipline="IM", module=mod,
                    package="PBS", revision="01", status=status, object_type=kind, object_id=key)

    for module, description in modules.items():
        key = project+"-PBS-"+module
        fields = dict(id=key, status="approved", source="PBS", sha256=pbs_hash, module=module,
                      description=description)
        add(dict(scope=local(module,"publication",key,"approved"), fields=fields), "R05", "card link search")
    add(dict(scope=local(next(iter(modules)),"service",project+"-intake","active"),
             fields=dict(event="PBS "+pbs_hash)), "R17", "diagnose")
    requests = [dict(account=n, role=people[n], grants=grants) for n,grants in rights.items()]
    return dict(project=project, startup=True, authorities=[k for k,v in people.items() if v in ("R05","R17")],
                records=data, proposals=requests), people


def first_issue(fields, row):
    """Do not propagate the result of a later review into a new request."""
    return dict(fields, document=row[8] if row else "", page=row[9] if row else "",
                passportRevision=row[6] if row else "", currentSerial=row[10] if row else "",
                accepted="", reviewed="", status="open", editions="", queries="")


def verify_passport_page(text, f):
    tokens = set(text.split())
    require("Ред. 00" in text and all(f[k] in tokens for k in
            ("line", "tag", "equipment", "contract", "package", "request", "sourceId", "order")))
    require([v for v in text.split() if re.fullmatch(r"[A-Za-z0-9-]+-S[0-9]{3,}", v)] == [f["line"]])


def passport_sheets(folder, expected, entries, directory):
    """Bind only a matching initial page to each delivery. Never grant the combined PDF."""
    from pypdf import PdfReader, PdfWriter
    books, used = {}, set()
    for entry in entries:
        if entry["scope"]["object_type"] != "supply":
            continue
        f = entry["fields"]
        if not f["document"]:
            require(not f["page"] and not f["passportRevision"])
            f["sourceUnavailable"] = "noPassport"
            continue
        vendor, name, page = f["supplier"], f["document"], f["page"]
        require(re.fullmatch(r"V[0-9]{2}", vendor) and name == "Passport_R00.pdf")
        require(f["passportRevision"] == "00" and type(page) is int and page > 0)
        relative = f"11_Roles/Supply/{vendor}/{name}"
        if relative not in books:
            path = folder / relative
            require(path.resolve().is_relative_to(folder.resolve()) and path.stat().st_size <= 33554432)
            raw = path.read_bytes()
            require(sha256(raw).hexdigest() == expected.get(relative))
            books[relative] = PdfReader(io.BytesIO(raw))
        doc = books[relative]
        require(page <= len(doc.pages) and (relative, page) not in used)
        used.add((relative, page))
        sheet = doc.pages[page-1]
        require(not any(k in sheet for k in ("/Annots", "/AA", "/A", "/AF")))
        text = sheet.extract_text()
        verify_passport_page(text, f)
        writer = PdfWriter()
        writer.add_page(sheet)
        out = io.BytesIO()
        writer.write(out)
        data = out.getvalue()
        check = PdfReader(io.BytesIO(data))
        require(len(check.pages) == 1 and check.pages[0].extract_text() == text)
        pin = sha256(data).hexdigest()
        (directory / (pin + ".pdf")).write_bytes(data)
        link = dict(name=name, page=page, revision="00", category="passport",
                    mode="sheet", original=expected[relative], sha256=pin)
        f["sourceFiles"] = json.dumps([link], separators=(",", ":"))


def load_source(folder, project, previews=None):
    """Verify the register, PBS, tags and any initial passport sheets before preparing requests."""
    from openpyxl import load_workbook
    paths = ("02_PBS/PBS.xlsx", "11_Roles/Supply/Supply.xlsx", "03_Input/CSV/Tags.csv")
    expected = {}
    for row in (folder/"SHA256SUMS.txt").read_text(encoding="utf-8-sig").splitlines():
        digest, name = row.split(maxsplit=1)
        expected[name.replace("\\","/")] = digest
    for name in paths:
        require((folder/name).resolve().is_relative_to(folder.resolve()))
        require(sha256((folder/name).read_bytes()).hexdigest() == expected[name])
    book = load_workbook(folder/paths[0],read_only=True,data_only=True)
    try:
        rows = list(book["Модули"].values)[1:]
        modules = {row[0]:row[1] for row in rows}
        require(modules and len(modules)==len(rows))
    finally:
        book.close()
    entries = read(folder, project, "00", initial=True)
    if previews is not None:
        passport_sheets(folder, expected, entries, previews)
    return draft(project, entries, modules, expected[paths[0]])


def read(folder, project, edition, *, initial=False):
    from openpyxl import load_workbook
    book = load_workbook(folder / "11_Roles/Supply/Supply.xlsx", read_only=True, data_only=True)
    try:
        sheets = {sheet.title: list(sheet.values) for sheet in book}
    finally:
        book.close()
    with (folder / "03_Input/CSV/Tags.csv").open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.reader(stream, delimiter=";")
        next(rows)
        tags = {key[0]: value for key, value in index(rows, [0]).items()}
    entries = list(records(project, sheets, tags, edition))
    if initial:
        versions = index((r for r in sheets["Ревизии"][1:] if r[5]=="PS" and r[6]=="00"), [0])
        for record in entries:
            if record["scope"]["object_type"] == "supply":
                f = record["fields"]
                record["fields"] = first_issue(f,versions.get((f["line"],)))
                record["scope"]["status"] = "open"
    return entries


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("project")
    parser.add_argument("revision")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    catalog = dict(project=args.project, records=read(args.folder, args.project, args.revision),
                   authorities=[], proposals=[])
    with args.output.open("x", encoding="utf8") as stream:
        json.dump(catalog, stream, ensure_ascii=False, indent=2)
