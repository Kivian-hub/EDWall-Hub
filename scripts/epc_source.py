"""First-use training import. Only the comparison PDF and approved EPC fields are staged."""
import hashlib
import io
import json
import re
from email.parser import BytesParser
from email.policy import default

from server.assignment_inventory import require


def verify_upload(data, expected):
    require(data.startswith(b"%PDF-") and hashlib.sha256(data).hexdigest() == expected)


def compare_scans(project, first, second):
    later = {r["id"]: r for r in second}
    require(first and len(first) == len(second) == len(later))
    rows = []
    for r in first:
        key = r["id"]
        require(key.startswith(project + "-CL-") and key in later)
        after = later.pop(key)
        require(len(r["ids"]) == len(set(r["ids"])) == 2 and sorted(r["ids"]) == sorted(after["ids"]))
        require(all(item["status"] in ("intersection", "clear") for item in (r, after)))
        rows.append(dict(id=key, guidA=r["ids"][0], guidB=r["ids"][1], before=r["status"], after=after["status"]))
    return rows


def multipart(content_type, data):
    require(len(content_type) < 200 and "\r" not in content_type and "\n" not in content_type)
    msg = BytesParser(policy=default).parsebytes(
        b"Content-Type: " + content_type.encode("ascii") + b"\r\n\r\n" + data)
    require(msg.get_content_type() == "multipart/form-data" and not msg.defects)
    fields = {}
    for part in msg.iter_parts():
        name = part.get_param("name", header="content-disposition")
        require(name in {"confirm", "code", "risk", "V1", "V2"} and name not in fields)
        require(not part.is_multipart() and not part.get("Content-Transfer-Encoding"))
        fields[name] = part.get_payload(decode=True)
    require(len(fields) == 5)
    return fields


def workspace(source, target, fields, pins):
    from openpyxl import load_workbook
    from read_epc import generate, checksum
    project = source.name
    manifest = {}
    for line in (source/"SHA256SUMS.txt").read_text("utf-8-sig").splitlines():
        h, name = line.split(maxsplit=1)
        require(name not in manifest)
        manifest[name] = h

    def original(name):
        path = (source/name).resolve()
        require(name in manifest and path.is_relative_to(source))
        data = path.read_bytes()
        require(checksum(data) == manifest[name])
        return data

    pdf = fields["risk"]
    verify_upload(pdf, pins[0])
    scans = []
    for i, rev in enumerate(("V1", "V2"), 1):
        require(checksum(fields[rev]) == pins[i])
        result = json.loads(fields[rev])
        path = "07_3D/" + project + ".ifc" if i == 1 else "11_Roles/Model/V2.ifc"
        pin = checksum(original(path))
        require(result["ref"]["revision"] == rev and result["ref"]["sha256"] == pin)
        require((rev + "     " + pin).encode() in pdf)
        scans.append(result["checks"])
    pairs = compare_scans(project, *scans)
    require(len(pairs) == 10 and ("EDWall 3D   /   " + project + ")").encode() in pdf)
    values = re.findall(rb"^BT /F 10 Tf (?:48|205|330|448) \d+ Td \(([^()\n]*)\) Tj ET$", pdf, re.M)
    require(len(values) == 4*len(pairs))
    for i, row in enumerate(pairs):
        require(values[4*i:4*i+3] == [row[k].encode() for k in ("id", "before", "after")])
    book = load_workbook(io.BytesIO(original("11_Roles/Supply/Supply.xlsx")), read_only=True, data_only=True)
    try:
        supply = {key: list(book[key].values)[1:] for key in ("Поставки", "Активы", "Обязательства")}
    finally:
        book.close()
    risk = "risk2/" + project
    prepared = {project+"-supply.json": json.dumps(supply, default=str).encode(),
                risk+"-risk.pdf": pdf, risk+"-clashes.json": json.dumps(pairs).encode(),
                risk+"-V1.json": json.dumps(scans[0]).encode(), risk+"-V2.json": json.dumps(scans[1]).encode()}

    def read(name):
        if name in prepared:
            return prepared[name]
        require(name.startswith(project+"/"))
        return original(name[len(project)+1:])

    generate(project, read, target)
    catalog = json.loads((target/"catalog.json").read_bytes())
    people = dict(zip(catalog["authorities"], ("R05", "R17"), strict=True))
    people.update({p["account"]: p["role"] for p in catalog["proposals"]})
    return catalog, people
