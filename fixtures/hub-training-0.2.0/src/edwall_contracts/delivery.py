
"""Summarize explicit recipient confirmations without updating another catalog."""
from collections.abc import Mapping
from dataclasses import dataclass

from tectum.contracts.validation import require

from .package import PackageReference
from .transfer import VERSION


@dataclass(frozen=True)
class RequiredDelivery:
    recipient_id: str
    transfer_id: str
    reference: PackageReference


def confirmed_recipients(required, receipts):
    """Return the confirmed and waiting recipient IDs in caller order.

    The caller must authenticate receipts before passing them here. Receipt
    status describes technical delivery separately from a business decision.
    """
    deliveries = tuple(required)
    expected = {(item.recipient_id, item.transfer_id): item for item in deliveries}
    require(len(expected) == len(deliveries) and
            len({item.recipient_id for item in deliveries}) == len(deliveries),
            "delivery", "one required transfer per recipient")
    known = set()
    for receipt in receipts:
        require(isinstance(receipt, Mapping), "delivery.receipt", "mapping receipt")
        key = receipt.get("recipientId"), receipt.get("transferId")
        item = expected.get(key)
        if item is None or receipt.get("status") not in ("applied", "restored"):
            continue
        ref = item.reference
        expected_ref = dict(projectId=ref.project_id, packageId=ref.package_id, revision=ref.revision,
                            kind=ref.kind, manifestSha256=ref.manifest_sha256)
        require(receipt.get("protocolVersion") == VERSION and receipt.get("projectId") == ref.project_id
                and receipt.get("reference") == expected_ref and receipt.get("current") == expected_ref,
                "delivery.receipt", "confirmation for the pinned delivery", "DIGEST_MISMATCH")
        known.add(item.recipient_id)
    return (tuple(item.recipient_id for item in deliveries if item.recipient_id in known),
            tuple(item.recipient_id for item in deliveries if item.recipient_id not in known))
