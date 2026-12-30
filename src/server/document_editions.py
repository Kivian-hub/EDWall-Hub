"""Document edition wire format. Shipped locally with each application."""
from datetime import datetime
import re


IDENTITY = ("document", "revision", "sha256", "publication")
REQUIRED = frozenset(IDENTITY) | {"at", "author", "number"}


def edition_key(item):
    return tuple(item[field] for field in IDENTITY)


def check_editions(items, require):
    """Use the caller's error contract and preserve original text and ordering."""
    require(isinstance(items, list) and len(items) <= 150000)
    seen = set()
    for item in items:
        require(isinstance(item, dict) and item.keys() - {"sequence"} == REQUIRED)
        if "sequence" in item:
            sequence = item["sequence"]
            require(isinstance(sequence, str) and re.fullmatch(r"[1-9][0-9]{0,8}", sequence))
        for field, value in item.items():
            require(isinstance(value, str) and len(value.encode("utf-16-le")) <= 1024 and
                    (field == "revision" or value.strip()) and not re.search(r"[\x00-\x1f\x7f-\x9f]", value))
        require(re.fullmatch("[a-f0-9]{64}", item["sha256"]))
        datetime.fromisoformat(item["at"].replace("Z", "+00:00"))
        key = edition_key(item)
        require(key not in seen)
        seen.add(key)
