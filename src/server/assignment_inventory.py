"""Scoped exchange references. The local catalog owns labels, never a browser or an E26 file."""
import hashlib
import json
from datetime import datetime, timezone

DIMENSIONS = ("project", "organization", "contract", "discipline", "module", "package",
              "revision", "status", "object_type", "object_id")
READS = frozenset("link search suggest count filter card attachment snapshot export history cache background".split())
PROFILES = {
    "R01": ("document", "read edit reply"),
    "R02": ("finding", "review close_finding return"),
    "R03": ("submission", "prepare reconcile return"),
    "R04": ("model", "inspect compare annotate"),
    "R05": ("publication", "approve release"),
    "R06": ("property", "technical_decision"),
    "R07": ("standard", "prepare issue_range publish_approved"),
    "R08": ("dashboard", "read"),
    "R09": ("supply", "read request track"),
    "R10": ("passport", "read submit reply"),
    "R11": ("submission", "edit submit reply"),
    "R12": ("installation", "read record_actual"),
    "R13": ("dossier", "check_completeness"),
    "R14": ("submission", "read accept return"),
    "R15": ("asset", "read screen_eam"),
    "R16": ("obligation", "record_obligation track notify"),
    "R17": ("service", "maintain restore diagnose"),
    "R18": ("warehouse", "read"),
    "R19": ("works", "read"),
    "R20": ("inspection", "read"),
    "R23": ("documentControl", "read"),
    "R24": ("commission", "read"),
}


def require(condition):
    if not condition:
        raise ValueError("Invalid inventory")


def exact(value):
    return (isinstance(value, str) and 0 < len(value) <= 256 and value == value.strip()
            and value.isprintable() and "*" not in value)


def encode(data):
    return json.dumps(data, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def digest(data):
    return hashlib.sha256(encode(data).encode()).hexdigest()


def stamp():
    return datetime.now(timezone.utc).isoformat()


def resource(scope, fields):
    require(isinstance(scope, dict) and scope.keys() == set(DIMENSIONS) and all(map(exact, scope.values())))
    require(isinstance(fields, dict) and fields and all(map(exact, fields)))
    require(all(isinstance(v, (str, int, float, bool)) and len(str(v)) <= 4096 for v in fields.values()))
    for key in fields.keys() & scope.keys():
        require(fields[key] == scope[key])
    if scope["object_type"] == "service":
        require(fields.keys() == {"event"})
    else:
        require(fields.get("id") == scope["object_id"] and fields.get("status") == scope["status"])
    return digest(scope)


def check_grant(role, scope, actions, fields):
    kind, verbs = PROFILES[role]
    require(kind == scope["object_type"] and actions and fields)
    allowed = set(verbs.split())
    if role == "R08":
        allowed.update(("distribute", "escalate"))
    if role != "R17":
        allowed |= READS
    else:
        require(fields == {"event"} and scope["status"] == "active")
    require(actions <= allowed)
    status = scope["status"]
    if role == "R14":
        require(status in {"issued", "accepted", "returned"})
        require(status == "issued" or not actions.intersection({"accept", "return"}))
    if role == "R08" or role == "R07" and actions.intersection({"issue_range", "publish_approved"}):
        require(status == "approved")
    if role == "R15":
        require(status == "accepted")


def inventory(project, rows):
    """Versioned companion to E26. Carries visible references only, never credentials or grants."""
    require(exact(project))
    refs = []
    for row in rows:
        fields = row["fields"]
        require(all(exact(fields.get(k)) for k in ("id", "revision", "sha256", "document", "tag")))
        require(len(fields["sha256"]) == 64 and all(c in "0123456789abcdef" for c in fields["sha256"]))
        refs.append({k: fields[k] for k in ("id", "revision", "sha256", "document", "tag")})
    data = dict(schema="edwall.hub.e26.references/1", purpose="E26", project=project, records=refs)
    return dict(data, sha256=digest(data))


def verify_references(data, project, permitted):
    """Resolve again against the receiver's own projection, without trusting file claims."""
    require(data == inventory(project, permitted))
    return data["sha256"]
