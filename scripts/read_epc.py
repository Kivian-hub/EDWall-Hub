"""Build pending training grants from a pinned local EPC 1.2 exchange. No network or account changes."""
import argparse
import csv
import hashlib
import io
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from server.assignment_inventory import digest, require
from server.epc import AUDIENCES, DOCUMENTS, STEPS, permissions


def checksum(data):
    return hashlib.sha256(data).hexdigest()


def save(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf8")


def generate(project, read, target):
    def rows(path):
        return list(csv.DictReader(io.StringIO(read(path).decode("utf-8-sig")), delimiter=";"))

    def one(values):
        value, = values
        return value

    def original(code):
        short = code.replace(".", "")
        name = f"{project}-EPC-{short}-R00.pdf"
        return name, read(f"{project}/12_EPC/{short[:2]}/{name}")

    supply = json.loads(read(project + "-supply.json"))
    line = project + "-S001"
    purchase = one(v for v in supply["Поставки"] if v[0] == line)
    _, vendor, request, package, contract, module, source, tag, equipment, _, order = purchase[:11]
    asset = one(v for v in supply["Активы"] if v[0] == line)
    serial = asset[7]
    require(asset[2:4] == [tag, equipment] and vendor == "V01" and source == project + "-T000001")
    obligations = {v[4]: v[6][:10] for v in supply["Обязательства"]
                   if v[:4] == [line, vendor, contract, package]}
    require(obligations.keys() == {"PS", "OP", "EX"})
    master = one(v for v in rows(f"{project}/13_Audit/{project}-Tags-R03.csv") if v["ID"] == source)
    require(master["Тег"] == tag and master["Модуль"] == module and master["Редакция"] == "03")
    fields = {}
    for group in ("04", "06", "07", "08", "09", "11", "12"):
        base = f"{project}/12_EPC/{group}/"
        info = json.loads(read(base + "descriptor.json"))
        require(info["project"] == project and info["scope"] == "EPC" + group)
        for entry in info["files"]:
            data = read(base + entry["path"])
            require(len(data) == entry["bytes"] and checksum(data) == entry["sha256"])
        for row in rows(base + f"{project}-EPC-{group}-Fields.csv"):
            code, name = row["Код обмена"], row["Поле"]
            require(code.startswith(group + ".") and row["ID"].startswith(project + "-EPC-"))
            if group == "09" and code not in ("09.06", "09.08", "09.09", "09.10"):
                continue
            require(name not in fields.setdefault(code, {}))
            fields[code][name] = row["Значение"]

    f = fields
    required = f["04.04"]["Требуется"]
    offered = f["04.03"]["Заявленный номинал"]
    column = "A3" if project == "NPS" else "A1"
    require(required.split()[0] == master[column] and "DEV-04" in f["04.04"]["Статус"])
    require(offered == f["04.04"]["Получено"] == f["04.05"]["Ответ завода"] != required)
    require(required == f["04.05"]["Требование"] == f["04.06"]["Подтверждено"]
            == f["04.07"]["Номинал"] == f["04.10"]["Исполнение"])
    require(source == f["04.07"]["Позиция"] and asset[6] == f["04.07"]["Исполнение"])
    require(line == f["04.05"]["Строка"] == f["04.09"]["Строка"] == f["07.04"]["Строка"])
    require(request == f["04.09"]["Заявка"] and vendor == f["04.09"]["Поставщик"])
    require(contract == f["04.10"]["Договор"] and package == f["04.10"]["Пакет"])
    require(order == f["04.11"]["Заказ"].split()[0] == f["07.04"]["Заказ"]
            == f["07.05"]["Заказ"] == f["07.09"]["Заказ"])
    require(serial in f["07.05"]["Место 1"] and equipment == f["08.07"]["Экземпляр"])
    require(serial == f["07.07"]["Маркировка"] == f["07.10"]["Номер таблички"]
            == f["07.11"]["Табличка"] == f["07.12"]["Заводской номер"] == f["08.07"]["Табличка"])
    require(f["07.11"]["Заявлено / принято"] == "2 / 2 места" and "IC-07" in f["07.12"]["Основание"])
    require(line in f["07.08"]["Ограничение"] and f["07.09"]["Основание"] == "NCR-07")
    require(f["07.08"]["Срок"] == f["07.09"]["Крайний срок"])
    require(f["06.11"]["Индекс"] == f["06.12"]["Индекс комплекта"] == f["08.01"]["Получен индекс"] == "02")
    history = [v for v in rows(project + "/11_Roles/History/IssueState.csv")
               if v["Вопрос"] == project + "-H001"]
    require(len(history) == 3 and all(v["ID"] == source and v["Сторона"] == vendor and
            v["Статус"] == f["11.07"]["Статус"] for v in history))

    risk = "risk2/" + project
    pairs = json.loads(read(risk + "-clashes.json"))
    for suffix, key in (("-V1.json", "before"), ("-V2.json", "after")):
        model = {v["id"]: v for v in json.loads(read(risk + suffix))}
        require(len(model) == len(pairs) == len({v["id"] for v in pairs}) == 10)
        for pair in pairs:
            ref = pair["id"]
            require(ref.startswith(project + "-CL-") and sorted(model[ref]["ids"]) == sorted([pair["guidA"], pair["guidB"]]))
            require(model[ref]["status"] == pair[key])
    risk_file = read(risk + "-risk.pdf")
    transitions = {p["id"]: (p["before"], p["after"]) for p in pairs}
    hit = "intersection"
    base = dict(line=line, order=order, tag=tag, sourceId=source, supplier=vendor)
    notice, lot = f["09.09"], f["08.02"]
    sheet = notice["Применять"]
    pipe = lot["Граница"]
    current = f["09.08"]["Координата в применимом листе"]
    require(current == f["09.06"]["Действующая координата X"] == f["09.10"]["По повторному замеру X"])
    require(notice["Код изменения"] == "CR-17" and notice["Статус"] == f["09.06"]["Решение"])
    require(lot["Передача"] == f["08.01"]["Входящая передача"] and pipe == f["09.08"]["Линия"])
    require(notice["Участок"] == module and notice["Получатель"] == "СМР-01")
    require((sheet, current) == (("Лист ОП-17, ред. 01", "13 320 мм") if project == "NPS"
                                 else ("Лист ОП-17, ред. 00", "13 200 мм")))
    details = {
        "OP-17": dict(exchange="09.09", recipient=project + "-R19", sheet=sheet, pipe=pipe,
                      sheetRevision=sheet[-2:], xMM=int(current[:-3].replace(" ", "")), decision=notice["Статус"],
                      evidence0=checksum(original("09.08")[1]), evidence1=checksum(original("09.09")[1])),
        "SITE-02": dict(exchange="08.02", recipient=project + "-R19", transmissionId=lot["Передача"],
                        pipe=pipe, extent=lot["Объём"],
                        evidence0=checksum(original("08.02")[1])),
        "DEV-04": dict(**base, request=request, parameter=column, offered=offered, required=required,
                       corrected=f["04.06"]["Подтверждено"], due=f["04.05"]["Срок"],
                       **{"due" + k: v for k, v in obligations.items()}),
        "NCR-07": dict(**base, equipment=equipment, serial=serial, places=2, inspection="IC-07",
                       shortage=f["07.07"]["Недостача"], due=f["07.08"]["Срок"],
                       cargo=f["07.05"]["Место 1"], spare=f["07.05"]["Место 2"]),
        "WORK-02": dict(tag=tag, currentIndex="02", withdrawnIndex=f["08.01"]["Отозван индекс"]),
        "COMMISSION": dict(system=asset[5], extent=f["12.11"]["Объём"], decision=f["12.11"]["Решение комиссии"]),
        "H001": dict(tag=tag, issue=project + "-H001", due=history[-1]["Срок"], issueState=history[-1]["Статус"]),
        "RISK-3D": dict(pairs=len(pairs), initial=sum(a == hit for a, b in transitions.values()),
                        remaining=sum(b == hit for a, b in transitions.values()),
                        persistent=sum(a == b == hit for a, b in transitions.values()),
                        cleared=sum(a == hit != b for a, b in transitions.values()),
                        introduced=sum(a != hit == b for a, b in transitions.values()),
                        **{"pair" + k[-3:]: k + " " + a + " / " + b for k, (a, b) in transitions.items()}),
    }
    records, recipients, examples = [], {}, []
    target.mkdir()
    (target / "files").mkdir()
    for case, values in details.items():
        for i, (_, _, code, _) in enumerate(STEPS.get(case, ())):
            values["evidence" + str(i)] = checksum(original(code)[1])
        is_risk = case == "RISK-3D"
        binding = digest([project, case, values, checksum(risk_file) if is_risk else [purchase, asset, obligations]])
        for role in sorted(AUDIENCES[case]):
            name, data = ((project + "-risk.pdf", risk_file) if is_risk else original(DOCUMENTS[case][role]))
            sha = checksum(data)
            require(data.startswith(b"%PDF-"))
            (target / "files" / (sha + ".pdf")).write_bytes(data)
            rev = "V2-risk2" if is_risk else "00"
            oid = f"{project}-{case}-{role}"
            item = case in ("DEV-04", "NCR-07")
            scope = dict(project=project, organization=vendor if item else "EPC",
                         contract=contract if item else project + "-EPC", discipline="3D" if is_risk else master["Раздел"],
                         module="3D" if is_risk else module, package=package if item else case,
                         revision=rev, object_id=oid, object_type="epc", status="approved")
            attrs = dict(id=oid, revision=rev, status="approved", epcCase=case, recipientRole=role,
                         document=name, pdfDigest=sha, binding=binding, **values)
            records.append(dict(scope=scope, fields=attrs))
            grant = dict(scope=scope, fields=sorted(attrs), actions=sorted(permissions(role, case)))
            recipients.setdefault(role, []).append(grant)
            examples.append(dict(account=project + "-" + role, body=dict(project=project, generation=1,
                                 action="epcFile", ref=digest(scope), revision=rev, sha256=sha)))
    proposals = [dict(account=project + "-" + role, role=role, grants=grants)
                 for role, grants in sorted(recipients.items())]
    save(target / "catalog.json", dict(project=project, authorities=[project + "-owner", project + "-operator"],
                                       records=records, proposals=proposals))
    save(target / "examples.json", dict(deliveries=examples, noDirectLogin={
        project + "-R21": "EPC / Audit 09.03, 09.11", project + "-R22": "EPC / Handover"}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("pins", type=Path)
    parser.add_argument("sha256")
    parser.add_argument("target", type=Path)
    args = parser.parse_args()
    raw = args.pins.read_bytes()
    require(checksum(raw) == args.sha256)
    pins = json.loads(raw)

    def read(name):
        path = (args.source / name).resolve()
        require(path.is_relative_to(args.source.resolve()))
        data = path.read_bytes()
        require(checksum(data) == pins[name])
        return data

    args.target.mkdir()
    for project in ("NPS", "KOT"):
        generate(project, read, args.target / project)
    index = {p.relative_to(args.target).as_posix(): checksum(p.read_bytes())
             for p in sorted(args.target.rglob("*")) if p.is_file()}
    save(args.target / "INDEX.json", index)
    print(len(index), checksum((args.target / "INDEX.json").read_bytes()))


if __name__ == "__main__":
    main()
