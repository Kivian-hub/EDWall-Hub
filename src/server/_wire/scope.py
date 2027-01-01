# EDWall contributors, Apache-2.0. Adapted for in-package exchange.
"""Recipient checks for untrusted scope hints. No account or policy comes from wire data."""
from .validation import require
from .projection import ID, _match

VERSION = "scope-1"
DIMENSIONS = ("project", "organization", "contract", "discipline", "module", "package",
              "revision", "status", "object_type", "object_id")
GRANT = {"account", "role", "scope", "actions", "fields", "epoch", "approved_by", "applied_by"}


def _scope(value):
    return (type(value) is dict and value.keys() == set(DIMENSIONS)
            and all(_match(v, ID) for v in value.values()))


def _names(values):
    return (type(values) is list and bool(values) and all(_match(v, ID) for v in values)
            and len(set(values)) == len(values))


def _epoch(value):
    return type(value) is int and 0 < value < 2**53


def _covers(grant, account, current, action, fields, epoch):
    if type(grant) is not dict or grant.keys() != GRANT:
        return False
    actors = [grant[k] for k in ("account", "approved_by", "applied_by")]
    return (_names(actors) and grant["account"] == account and _match(grant["role"], r"R(?:0[1-9]|1[0-7])")
            and _epoch(grant["epoch"]) and grant["epoch"] == epoch and grant["scope"] == current
            and _names(grant["actions"]) and action in grant["actions"]
            and _names(grant["fields"]) and set(fields) <= set(grant["fields"])
            and (grant["role"] != "R17" or
                 (current["object_type"] == "service" and action in ("diagnose", "maintain", "restore")
                  and fields == ["event"])))


def check_access(hint, *, account, epoch, grants, current, action, fields):
    """Match a request against trusted session, object, operation and ONE current assignment.

    The service supplies every keyword argument, including the fields actually returned.
    Re-read them at commit and before each release, including cached responses.
    """
    valid = (type(hint) is dict and hint.keys() == {"version", "scope", "action", "fields", "epoch"}
             and hint["version"] == VERSION and _scope(current) and hint["scope"] == current
             and _match(account, ID) and _match(action, ID) and hint["action"] == action
             and _epoch(epoch) and _epoch(hint["epoch"]) and epoch == hint["epoch"]
             and _names(fields) and _names(hint["fields"]) and set(fields) == set(hint["fields"])
             and type(grants) is list
             and any(_covers(g, account, current, action, fields, epoch) for g in grants))
    require(valid, "scope", "current recipient assignment", "ACCESS_DENIED")
