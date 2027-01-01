"""Manifest-bound primary files for Hub training, with a per-installation page cache."""

import csv
import hashlib
import json

from openpyxl import load_workbook
from pypdf import PdfReader
from read_supply import read

from server.assignment_inventory import PROFILES, digest, require, resource
from server.supply import day

from .ifc import parse

# Baseline training assignments. Source-specific scope overrides are applied before staging.
AREAS = {
    "R01": "EPC VA 8101 draft",
    "R02": "EPC VA 8101 review",
    "R03": "A ME DS review",
    "R04": "EPC ME IFC review",
    "R05": "EPC IM DS review",
    "R06": "A ME TD review",
    "R07": "EPC IM RDL approved",
    "R08": "EPC IM KPI approved",
    "R09": "V01 ME PO issued",
    "R10": "V01 ME PO issued",
    "R11": "A ME DS draft",
    "R12": "EPC ME SITE issued",
    "R13": "EPC ME SYS review",
    "R14": "A ME DS issued",
    "R15": "OWNER ME EAM accepted",
    "R16": "EPC IM CT approved",
    "R17": "IT IT OPS active",
}


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def table(p):
    with p.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.reader(stream, delimiter=";"))[1:]


def book(path):
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        return {s.title: list(s.values) for s in wb}
    finally:
        wb.close()


def sheet(path, title):
    return book(path)[title][1:]


def checked(folder, name):
    path = folder / name
    require(path.resolve() == path and path.is_relative_to(folder) and path.is_file())
    return path


def validate(folder, expected):
    manifest = checked(folder, "SHA256SUMS.txt")
    require(sha(manifest) == expected)
    files = set()
    for line in manifest.read_text("utf-8-sig").splitlines():
        pin, name = line.split(maxsplit=1)
        require(name not in files and sha(checked(folder, name)) == pin)
        files.add(name)
    require(
        files == {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file() and p != manifest}
    )
    return files


class Sources:
    dates = ("2026-09-30", "2026-10-31", "2026-11-30")
    cut = dates[-1]

    def __init__(self, folder, manifest):
        self.files = validate(folder, manifest)
        self.pr = folder.name
        self.root = folder / "11_Roles"
        self.data = []
        self.pages = {}
        self.pdf = {}
        self.preview = folder / "07_3D/Module-01.png"
        self.locations = {r[0]: r for r in table(self.root / "DS/Documents.csv")}
        self.registry = {r[0]: r for r in table(folder / "03_Input/CSV/Tags.csv")}
        self.details = {(r[0], r[1]): r for r in table(self.root / "History/Snapshots.csv")}
        self.workbook = self.w = book(self.root / "Supply/Supply.xlsx")
        self.supply = read(folder, self.pr, "01")
        self.paths = {"V1": folder / "07_3D" / (self.pr + ".ifc"), "V2": self.root / "Model/V2.ifc"}
        self.models = {key: parse(path, self.pr) for key, path in self.paths.items()}

    def scope(self, role):
        org, disc, group, status = AREAS[role].split()
        service = role == "R17"
        return dict(
            project=self.pr,
            organization=org,
            contract="service-plan" if service else "CT-01",
            discipline=disc,
            module="HOST" if service else "M01",
            package=self.pr + "-" + group,
            revision="01",
            status=status,
            object_type=PROFILES[role][0],
        )

    def put(self, role, source, key, date, values, **dimensions):
        sc = dict(self.scope(role), object_id=key, **dimensions)
        fields = dict(id=key, source=source, asOf=day(date), status=sc["status"], revision=sc["revision"])
        fields.update(values)
        fields = {k: v if v is not None else "" for k, v in fields.items()}
        if role == "R17":
            fields = {
                "event": source + " " + json.dumps(dict(values, date=day(date)), ensure_ascii=False, default=str)
            }
        resource(sc, fields)
        self.data.append((dict(scope=sc, fields=fields), [role]))

    def add(self, role, source, key, date, values, **dimensions):
        ident = role + "-" + digest([source, key, str(date), values, dimensions])[:32]
        self.put(role, source, ident, date, dict(values, originalId=key), **dimensions)

    def subset(self, source, role=None):
        return [
            r["fields"]
            for r, roles in self.data
            if r["fields"].get("source") == source and (not role or role in roles)
        ]

    def page(self, doc, page):
        rec = self.locations[doc]
        require(rec[6] in self.files)
        if doc not in self.pdf:
            path = checked(self.root.parent, rec[6])
            self.pdf[doc] = PdfReader(path), sha(path)
        if (doc, page) not in self.pages:
            reader, pin = self.pdf[doc]
            require(0 < int(page) <= len(reader.pages))
            self.pages[doc, page] = dict(
                sha256=pin, page=page, revision=rec[1], text=reader.pages[int(page) - 1].extract_text()
            )
        return self.pages[doc, page]
