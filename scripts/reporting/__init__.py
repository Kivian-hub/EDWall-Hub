"""Build a fresh training catalog from checked source packages, without activating any account."""

from server.assignment_inventory import READS, require, resource

from . import delivery, indicators, properties, registers, trends
from .inputs import AREAS, Sources, sha


def collect(folder, review, pin):
    config = delivery.index(review, pin)
    require(folder.name == review.name)
    source = Sources(folder, config["manifest"])
    delivery.bind(source, review)
    for reader in (
        registers.technical,
        registers.field,
        registers.enrich,
        registers.history,
        registers.changes,
        registers.observations,
        indicators.control,
        indicators.quality,
        indicators.overview,
        indicators.models_view,
        indicators.decisions,
        indicators.comments,
        indicators.customer,
        indicators.tables,
        trends.contracts,
        trends.assets,
        trends.schedule,
        trends.service,
        trends.references,
        trends.progress,
        trends.issued,
        trends.gaps,
        properties.verify,
    ):
        reader(source)
    delivery.exchanges(source, review)
    from .inputs import sheet

    pbs = folder / "02_PBS/PBS.xlsx"
    for module, label, *_ in sheet(pbs, "Модули"):
        source.add(
            "R05",
            "PBS",
            module,
            None,
            dict(sha256=sha(pbs), description=label, module=module),
            module=module,
            status="approved",
            package="PBS",
        )
    for entry in source.supply:
        source.data.append((entry, ["R09" if entry["scope"]["object_type"] == "supply" else "R16"]))
    return source


def draft(source, specs):
    project = source.pr
    people = {project + "-owner": "R05", project + "-operator": "R17"}
    catalog = dict(project=project, authorities=list(people), records=[], proposals=[])
    refs = set()
    requests = {
        role: dict(account=project + "-" + role, role=role, grants=[], create=[], reports=[]) for role in AREAS
    }
    for rec, roles in source.data:
        (role,) = roles
        fields, scope = rec["fields"], rec["scope"]
        ref = resource(scope, fields)
        require(ref not in refs and scope["project"] == project)
        refs.add(ref)
        catalog["records"].append(rec)
        actions = ["diagnose"] if role == "R17" else sorted(READS)
        if role == "R08" and fields.get("source") == "History / Risks":
            actions.append("escalate")
        requests[role]["grants"].append(dict(scope=scope, actions=actions, fields=sorted(fields)))
    titles = set()
    for key, item in specs.items():
        spec = item["spec"]
        p = requests[key[:3]]
        require(
            item["account"] == p["account"]
            and spec["name"].startswith(key + " ")
            and spec["kind"] in ("report", "chart", "view")
        )
        # The assignment key belongs to the template index, not the report title.
        title = spec["name"][len(key) + 1:].strip()
        identity = (p["account"], title)
        require(title and identity not in titles)
        titles.add(identity)
        spec = dict(spec, name=title)
        if item["operation"] == "openView":
            p["reports"].append(spec)
        else:
            require(item["operation"] == "saveView")
            if spec["kind"] not in p["create"]:
                p["create"].append(spec["kind"])
    for request in requests.values():
        require(request["grants"] and request["create"] and request["reports"])
        people[request["account"]] = request["role"]
        catalog["proposals"].append(request)
    # Only the approved risk dashboard can be distributed by the IM lead.
    risk_grants = [
        dict(g, actions=g["actions"] + ["distribute"])
        for g in requests["R08"]["grants"]
        if "escalate" in g["actions"]
    ]
    require(risk_grants and all(g["scope"]["status"] == "approved" for g in risk_grants))
    catalog["proposals"].append(
        dict(account=project + "-R05", role="R08", create=["report", "view", "chart"], grants=risk_grants)
    )
    catalog["startup"] = True
    return catalog, people


def workspace(folder, review, pin, target):
    source = collect(folder, review, pin)
    target.mkdir()
    (target / (sha(source.preview) + ".png")).write_bytes(source.preview.read_bytes())
    return draft(source, delivery.load(review, "templates"))
