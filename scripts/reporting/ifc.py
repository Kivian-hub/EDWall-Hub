"""Read the IFC text export format used for the training projects."""

import re

from server.assignment_inventory import require


def decode(t):
    return re.sub(r"\\X2\\(.*?)\\X0\\", lambda m: bytes.fromhex(m[1]).decode("utf-16-be"), t.replace("''", "'"))


def parse(f, pr):
    objs = {}
    props = {}
    sets = {}
    result = {}
    for s in f.open(encoding="utf8"):
        if "=IFCPROPERTYSINGLEVALUE(" in s:
            m = re.match(r"#(\d+)=IFCPROPERTYSINGLEVALUE\('(.*?)',\$,IFCTEXT\('(.*)'\),\$\);", s)
            if m:
                props[m[1]] = (decode(m[2]), decode(m[3]))
        elif "=IFCPROPERTYSET(" in s:
            m = re.match(r"#(\d+)=IFCPROPERTYSET\('[^']+',\$,'(EDWall[^']*)',\$,\((.*?)\)", s)
            if m:
                sets[m[1]] = (m[2], [props.get(k, ("", "")) for k in re.findall(r"#(\d+)", m[3])])
        elif "=IFCRELDEFINESBYPROPERTIES(" in s:
            m = re.search(r",\(#(\d+)\),#(\d+)\);", s)
            if m and m[2] in sets:
                obj = m[1]
                typ, vals = sets.pop(m[2])
                if typ == "EDWall":
                    info = dict(vals)
                    guid, tag = objs[obj]
                    require(obj not in result and info["Project"] == pr)
                    result[obj] = dict(
                        id=info["RecordId"],
                        guid=guid,
                        tag=tag,
                        equipment=info.get("Equipment", ""),
                        module=info["Module"],
                        section=info["Discipline"],
                    )
                elif obj in result:
                    result[obj][typ] = vals
        elif "',$,'" in s:
            m = re.match(r"#(\d+)=IFC[A-Z0-9]+\('([^']{22})',\$,'([^']+)'", s)
            if m:
                objs[m[1]] = (m[2], decode(m[3]))
    require(
        len(result) == len(set(v["guid"] for v in result.values())) == len(set(v["id"] for v in result.values()))
    )
    return {v["id"]: v for v in result.values()}
