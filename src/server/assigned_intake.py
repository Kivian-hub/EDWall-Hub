"""Audit inventory intake under the same transaction as the named reconciliation grant."""
import json
from pathlib import Path
import re

from .assignment_inventory import digest, encode, stamp
from .assignments import allowed, grants, identifier, project_rows
from .intake import IntakeStore

SCHEMA = """
CREATE TABLE IF NOT EXISTS inventory_receipts(
 person TEXT, epoch INTEGER, ref TEXT, receipt TEXT,
 PRIMARY KEY(person,epoch,ref));
"""


class TransactionIntake:
    def __init__(self, db):
        self.db = db

    def submit(self, kind, record):
        return IntakeStore.submit_in(self.db, kind, record)


def command(db, identity, body):
    actor, generation, role = identity
    allowed(role == "R03" and body.keys() == {"action", "project", "generation", "ref"})
    project, ref = body["project"], body["ref"]
    allowed(identifier(ref))
    scope = grants(db, actor, generation, project, "reconcile", ref,
                   ["source", "manifest", "policySha256", "inventoryScope"])
    f = next(project_rows(db, scope))["fields"]
    pin = f["manifest"]
    allowed(f["source"] == "Audit / E26" and isinstance(pin, str) and re.fullmatch("[0-9a-f]{64}", pin))
    prior = db.execute("SELECT receipt FROM inventory_receipts WHERE person=? AND epoch=? AND ref=?",
                       (actor, generation, ref)).fetchone()
    if body["action"] == "inventoryReceipt":
        return {"receipt": json.loads(prior[0]) if prior else None}
    root = Path(db.execute("PRAGMA database_list").fetchone()[2]).resolve().parent
    folder = root / "inbox" / pin
    policy = root / "approved" / (pin + ".json")
    try:
        allowed(folder.resolve() == folder and policy.resolve() == policy)
        from . import e26_inventory as e26
        rules = json.loads(policy.read_bytes())
        allowed(digest(rules) == f["policySha256"] and rules["project"] == project
                and rules["scope"] == f["inventoryScope"] and rules["manifest"] == pin)
        sections = rules["sections"]
        allowed(sections.keys() == e26.INVENTORY_FIELDS | {"inputs", "manifestLimitations"})
        parents = list((folder / "parents").iterdir())
        allowed(parents and all(p.resolve() == p and p.is_dir() for p in parents))
        allowed((folder / "E26").resolve() == folder / "E26")
        allowed(not any(p.resolve() != p for p in folder.rglob("*")))
        result = e26.receive_e26(TransactionIntake(db), folder / "E26", parents,
                                 project=project, scope=f["inventoryScope"], manifest_sha256=pin,
                                 visible=lambda key, row: digest(row) in sections[key])
    except (ValueError, TypeError, OSError, KeyError, AttributeError, ImportError) as error:
        raise ValueError("Inventory or permission could not be verified") from error
    if prior:
        receipt = json.loads(prior[0])
        allowed(receipt["result"] == result)
        return receipt
    receipt = dict(result=result, actor=actor, generation=generation, ref=ref, at=stamp())
    receipt["id"] = digest(receipt)
    db.execute("INSERT INTO inventory_receipts VALUES(?,?,?,?)", (actor, generation, ref, encode(receipt)))
    return receipt
