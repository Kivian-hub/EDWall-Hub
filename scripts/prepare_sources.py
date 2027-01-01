"""Prepare a local, reviewable per-record source catalog from an EPC training project.

Uses original PDFs from the design, control and supplier registries. No 3D-local documents.
The reviewed catalog must be staged by an operator, authorized by R05 and applied by R17.
"""
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import sys

import pypdfium2 as pdfium
from pypdf import PdfReader, PdfWriter


def require(value):
    if not value:
        raise ValueError("Unverified source binding")


def csv_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.reader(stream, delimiter=";"))[1:]


def binder(src, dest, pins, links, cache):
    def bind(key, relative, revision, page, category, matches, mode):
        path = src / relative
        require(path.resolve().is_relative_to(src.resolve()))
        if relative not in cache:
            raw = path.read_bytes()
            require(sha256(raw).hexdigest() == pins[relative])
            cache[relative] = raw, PdfReader(io.BytesIO(raw))
        raw, doc = cache[relative]
        sheet = doc.pages[page - 1]
        text = sheet.extract_text()
        require(all(s in text for s in matches))
        if mode == "sheet":
            writer = PdfWriter()
            writer.add_page(sheet)
            out = io.BytesIO()
            writer.write(out)
            data = out.getvalue()
            require(len(PdfReader(io.BytesIO(data)).pages) == 1)
        elif mode == "row":
            # Other modules share the same schedule. Render only the exact approved row.
            with pdfium.PdfDocument(raw) as pdf:
                p = pdf[page - 1]
                tp = p.get_textpage()
                match = tp.search(matches[0], match_case=True).get_next()
                require(match)
                left, bottom, right, top = tp.get_charbox(match[0])
                require(0 < left < right < p.get_width() and 6 < bottom < top < p.get_height() - 6)
                crop = (0, bottom-5, 0, p.get_height()-top-5)
                sample = tp.get_text_bounded(0, bottom-5, p.get_width(), top+5)
                require(all(s in sample for s in matches))
                bitmap = p.render(scale=3, crop=crop)
                out = io.BytesIO()
                bitmap.to_pil().convert("RGB").save(out, format="PDF", resolution=216, quality=95)
                data = out.getvalue()
        else:
            require(mode == "original")
            data = raw
        pin = sha256(data).hexdigest()
        (dest / (pin + ".pdf")).write_bytes(data)
        links.setdefault(key, []).append(dict(name=path.name, revision=revision, page=page,
                                               category=category, mode=mode, original=pins[relative], sha256=pin))

    return bind


def prepare(src, supplies, dest):
    dest.mkdir(parents=True)
    pr = src.name
    pins = {v[66:]: v[:64] for v in (src / "SHA256SUMS.txt").read_text("utf-8-sig").splitlines()}
    links = {}
    cache = {}

    bind = binder(src, dest, pins, links, cache)

    base = src / "11_Roles"
    docs = {r[0]: r for r in csv_rows(base / "DS/Documents.csv")}
    tags = {r[0]: r for r in csv_rows(src / "03_Input/CSV/Tags.csv")}
    registry = csv_rows(src / "03_Input/CSV/Documents.csv")
    pid = next(r for r in registry if r[2] == "PX2365")
    snapshots = csv_rows(base / "History/Snapshots.csv")
    for row in snapshots:
        if row[0] != "2026-11-30" or row[6] != "VA" or row[9] != "M01":
            continue
        oid, tag = row[1:3]
        require(tags[oid][1] == tag and tags[oid][8:10] == ["M01", "VA"])
        refs = [r for r in csv_rows(base / "DS/2026-11-30/DocTag.csv") if r[6:8] == [tag, oid]]
        for r in refs:
            doc = docs[r[3]]
            if doc[2] not in ("MP4368", "MP2111"):
                continue
            require(doc[1] == r[4])
            if doc[2] == "MP4368":
                require(Path(doc[6]).name == row[26] and r[5] == row[27])
            bind(tag, doc[6], r[4], int(r[5]), doc[2], [tag], "row")
        if tag in PdfReader(src / pid[6]).pages[0].extract_text():
            bind(tag, pid[6], pid[1], 1, "PID", [tag, "M01", "P&ID"], "sheet")
    for path in sorted((base / "Control").glob("*-8101_R*.pdf")):
        revision = path.stem.split("_R")[-1]
        bind("control-" + revision, path.relative_to(src).as_posix(), revision, 1, "control", [pr, "8101"], "original")
    supply = json.loads(supplies.read_bytes())
    orders = {v[0]: v for v in supply["Поставки"][1:]}
    for r in supply["Ревизии"][1:]:
        if r[5] != "PS":
            continue
        line, vendor, tag, eq = r[:4]
        require(orders[line][1] == vendor and orders[line][7:9] == [tag, eq] and line.startswith(pr+"-"))
        relative = "11_Roles/Supply/" + vendor + "/" + r[8]
        bind(line, relative, r[6], int(r[9]), "passport", [line, tag, eq], "sheet")
    (dest / "links.json").write_text(json.dumps(links, ensure_ascii=False, indent=2), encoding="utf8")
    print(pr, len(links), len(cache), "bindings", sum(map(len, links.values())))


if __name__ == "__main__":
    prepare(*map(Path, sys.argv[1:]))
