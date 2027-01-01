"""Load addressed references from a pinned EPC training kit. Never forward the referenced files."""

import csv
import hashlib
import re
from io import StringIO
from pathlib import PurePosixPath

from server.assignment_inventory import PROFILES, digest, require


def catalog_reader(folder, pin):
    raw = (folder / "SHA256SUMS.txt").read_bytes()
    require(hashlib.sha256(raw).hexdigest() == pin)
    entries = [line.split(maxsplit=1) for line in raw.decode("utf-8-sig").splitlines()]
    pins = {key.replace(chr(92), "/"): value for value, key in entries}
    require(len(pins) == len(entries))

    def read(relative):
        path = (folder / relative).resolve(strict=True)
        require(path.is_relative_to(folder) and relative in pins)
        data = path.read_bytes()
        require(hashlib.sha256(data).hexdigest() == pins[relative])
        return data

    return read


def documents(read):
    page = read("00_EPC.html").decode("utf-8-sig")
    docs = {}
    for code, row in re.findall(
        r"<tr><td><b>([0-9]{2}\.[0-9]{2})</b>(.*?)</tr>", page, re.S
    ):
        require(code not in docs)
        docs[code] = re.findall(r'href="([^"]+)"', row)
    require(len(docs) == 144)
    return docs


DESIGN = {
    "Технолог": "PX",
    "Механик": "ME",
    "КИПиА": "IN",
    "Трубопроводы": "MP",
    "Строительная часть": "CS",
    "Электрик": "EA",
    "Проектировщик": "ALL",
}


def employee(full):
    role, name = full.split(" ", 1)
    return role + "-" + DESIGN[name] if role == "R01" else role


def extract(project, row, code, details, files, read):
    sender, recipient = (employee(row[key]) for key in ("Отправитель", "Получатель"))
    key = project + "-EPC-" + code.replace(".", "")
    require(row["ID"] == key and row["Проект"] == project and sender != recipient)
    refs = []
    for rel in dict.fromkeys(files):
        if PurePosixPath(rel).name == row["Образец"]:
            raw = read(rel)
            refs.append(dict(file=rel, sha256=hashlib.sha256(raw).hexdigest()))
    require(refs)
    values = []
    for value in details:
        if value["Код обмена"] != code:
            continue
        require(
            value["ID"].startswith(key + "-")
            and value["Тег"] == row["Тег"]
            and value["Документ"] == row["Образец"]
            and value["Лист"].isdigit()
        )
        values.append(
            dict(field=value["Поле"], value=value["Значение"], page=value["Лист"])
        )
    require(sender[:3] in PROFILES and recipient[:3] in PROFILES)
    # Only technical references are visible to the project operator.
    if "R17" in (sender, recipient):
        require(code in ("01.05", "01.06"))
        values = []
    return dict(
        id=key,
        project=project,
        sender=sender,
        recipient=recipient,
        code=code,
        title=row["Документ"],
        basis=row["Основание"],
        condition=row["Условие"],
        references=refs,
        fields=values,
    )


def deliveries(folder, pin):
    read = catalog_reader(folder, pin)
    docs = documents(read)
    project = folder.name
    result = []
    for group in range(1, 13):
        directory = f"12_EPC/{group:02}/{project}-EPC-{group:02}-"

        def records(name):
            raw = read(directory + name + ".csv")
            return list(
                csv.DictReader(
                    StringIO(raw.decode("utf-8-sig")), delimiter=";", strict=True
                )
            )

        details = records("Fields")
        rows = records("Register")
        require(len(rows) == 12)
        for index, row in enumerate(rows, 1):
            code = f"{group:02}.{index:02}"
            if {row[k].split()[0] for k in ("Отправитель", "Получатель")} & {
                "R21",
                "R22",
            }:
                continue  # Audit-only participants have no Hub account.
            result.append(extract(project, row, code, details, docs[code], read))
    require(len(result) == 129)
    return result


def workspace(folder, pin):
    project = folder.name
    desk = deliveries(folder, pin)
    owner, operator = project + "-owner", project + "-operator"
    people = {owner: "R05", operator: "R17"}
    catalog = dict(
        project=project, authorities=[owner, operator], records=[], proposals=[]
    )
    assignments = {}
    for employee_id in sorted(
        {entry[k] for entry in desk for k in ("sender", "recipient")}
    ):
        role = employee_id[:3]
        name = project + "-" + employee_id
        people[name] = role
        items = [r for r in desk if employee_id in (r["sender"], r["recipient"])]
        oid = project + "-Desk-" + employee_id
        state = (
            "active"
            if role == "R17"
            else "issued"
            if role == "R14"
            else "accepted"
            if role == "R15"
            else "approved"
        )
        scope = dict(
            project=project,
            organization=role,
            contract=project + "-EPC",
            module="M01",
            discipline=employee_id[4:] or "EPC",
            revision="00",
            package=project + "-M01",
            status=state,
            object_type=PROFILES[role][0],
            object_id=oid,
        )
        attrs = (
            dict(event="EPC dispatch")
            if role == "R17"
            else dict(id=oid, status=state, desk="EPC dispatch")
        )
        actions = ["diagnose" if role == "R17" else "card", "exchangeExtract"]
        catalog["records"].append(dict(scope=scope, fields=attrs))
        grant = dict(scope=scope, fields=sorted(attrs), actions=actions)
        catalog["proposals"].append(dict(account=name, role=role, grants=[grant]))
        assignments[employee_id] = (name, digest(scope), items)
    return catalog, people, assignments
