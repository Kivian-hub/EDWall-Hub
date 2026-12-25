"""Durable technical receipts from the registered Handover route."""

from hashlib import sha256
import json


class ReceiptConflict(ValueError):
    pass


def canonical(data):
    return json.dumps(data, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))


class RegisteredReceipts:
    PAGE_SIZE = 50

    def __init__(self, store):
        self.store = store
        with store.connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS handover_stage_receipts (
                    sequence INTEGER PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    scope TEXT NOT NULL,
                    transfer_id TEXT NOT NULL,
                    context_json TEXT NOT NULL,
                    policy_sha256 TEXT NOT NULL,
                    receipt_json TEXT NOT NULL,
                    UNIQUE(project_id, transfer_id)
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS handover_stage_receipts_by_scope
                ON handover_stage_receipts(project_id, scope, sequence)
            """)

    @staticmethod
    def existing(db, project_id, transfer_id):
        return db.execute("""
            SELECT scope, context_json, receipt_json FROM handover_stage_receipts
            WHERE project_id=? AND transfer_id=?
        """, (project_id, transfer_id)).fetchone()

    def check(self, project_id, scope, transfer_id, context):
        with self.store.connect() as db:
            row = self.existing(db, project_id, transfer_id)
        if row is not None and row[:2] != (scope, canonical(context)):
            raise ReceiptConflict("transfer_context_conflict")

    def record(self, project_id, scope, transfer_id, context, policy_sha256, receipt):
        pinned = canonical(context)
        value = canonical(receipt)
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = self.existing(db, project_id, transfer_id)
            if row is not None:
                if row != (scope, pinned, value):
                    raise ReceiptConflict("transfer_receipt_conflict")
                return
            db.execute("""
                INSERT INTO handover_stage_receipts
                    (project_id, scope, transfer_id, context_json, policy_sha256, receipt_json)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (project_id, scope, transfer_id, pinned, policy_sha256, value))

    def page(self, project_id, scope, before):
        with self.store.connect() as db:
            rows = db.execute("""
                SELECT sequence, context_json, policy_sha256, receipt_json FROM handover_stage_receipts
                WHERE project_id=? AND scope=? AND (? IS NULL OR sequence<?)
                ORDER BY sequence DESC LIMIT ?
            """, (project_id, scope, before, before, self.PAGE_SIZE + 1)).fetchall()
        entries = []
        for _, context, policy, receipt in rows[:self.PAGE_SIZE]:
            pinned = json.loads(context)
            entries.append({"baseline": pinned["baseline"], "producer": pinned["producer"],
                            "policySha256": policy, "receipt": json.loads(receipt),
                            "receiptSha256": sha256(receipt.encode()).hexdigest()})
        return {"projectId": project_id, "scope": scope, "entries": entries,
                "nextBefore": str(rows[self.PAGE_SIZE - 1][0]) if len(rows) > self.PAGE_SIZE else None}
