"""Read-only source navigation in an authorized, pinned HB-4 rehearsal slice."""

import hashlib
import json

from server.baselines import CatalogError, require, within


class Navigation:
    def __init__(self, baselines, index):
        self.baselines = baselines
        self.index = index
        self.reload()

    def reload(self):
        data = json.loads(self.index.read_bytes())
        require(data["synthetic"] is True, "ACCESS_DENIED", "Expected a synthetic navigation index")
        project = data["projectId"]
        slices = {}
        for item in data["slices"]:
            ref = item["reference"]
            require(ref["projectId"] == project and ref["kind"] == "baseline",
                    "CATALOG_INVALID", "Navigation reference does not match its scope")
            pin = ref["manifestSha256"]
            records = {record["id"]: record for record in item["records"]}
            require(pin not in slices and len(records) == len(item["records"]),
                    "CATALOG_INVALID", "Duplicate navigation identity")
            slices[pin] = ref, records
        self.project = project
        self.slices = slices

    def scoped_records(self, context):
        entry = self.slices.get(context["digest"])
        if entry is None or context["project"] != self.project:
            raise CatalogError("NOT_FOUND", "Source scope is unavailable")
        ref, records = entry
        if (ref["packageId"], ref["revision"]) != (context["package"], context["revision"]):
            raise CatalogError("NOT_FOUND", "Source scope is unavailable")
        detail = self.baselines.detail(ref["packageId"], ref["revision"])
        require(detail["reference"] == ref, "NOT_FOUND", "Source scope is unavailable")
        return ref, records

    @staticmethod
    def summary(record):
        return {key: record[key] for key in ("id", "tag", "document", "module")}

    def search(self, context, role, modules):
        ref, records = self.scoped_records(context)
        query = context["q"]
        matches = [self.summary(record) | {"available": record["module"] in modules and "source" in record}
                   for record in records.values()
                   if role in record["roles"] and query in (record["tag"], record["document"])]
        return {"reference": ref, "results": matches}

    def read(self, context, role, modules):
        ref, records = self.scoped_records(context)
        record = records.get(context["record"])
        if record is None or role not in record["roles"]:
            raise CatalogError("NOT_FOUND", "Source is unavailable")
        require(record["module"] in modules and "source" in record,
                "SOURCE_UNAVAILABLE", "Source module is unavailable")
        pin = record["source"]
        path = within(self.baselines.folder, pin["file"])
        try:
            raw = path.read_bytes()
        except FileNotFoundError as error:
            raise CatalogError("SOURCE_UNAVAILABLE", "Source file is unavailable") from error
        require(hashlib.sha256(raw).hexdigest() == pin["sha256"], "DIGEST_MISMATCH", "Pinned source bytes differ")
        payload = json.loads(raw)
        require(payload["reference"] == ref and payload["id"] == record["id"]
                and payload["document"] == record["document"] and payload["module"] == record["module"],
                "DIGEST_MISMATCH", "Pinned source identity differs")
        return {"reference": ref, "record": self.summary(record),
                "source": {"revision": payload["sourceRevision"], "sha256": pin["sha256"],
                           "fields": [{key: field[key] for key in ("name", "value", "locator")}
                                      for field in payload["fields"]]}}
