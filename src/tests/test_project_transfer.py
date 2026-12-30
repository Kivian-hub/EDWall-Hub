"""Project transfers are resumable and isolated from other receivers."""
import base64
from hashlib import sha256
import json

import pytest

from server import project_transfer as transfer
from server.project_hub import Project, provision


def test_resume_after_restart_and_verify_recipient(tmp_path, monkeypatch):
    monkeypatch.setattr(transfer, "PART", 32)
    dest = tmp_path / "connections"
    provision(dest, "North", "Area", 8768)
    folder = dest / "Hub"
    config = json.loads((folder / "connection.json").read_bytes())
    service = Project(folder, config)
    identity = {key: config[key] for key in ("installation", "scope", "project")}
    request = dict(identity, base=0, seen={}, publish=None)
    raw = json.dumps(request).encode()
    digest = sha256(raw).hexdigest()

    def exchange(mode, part=0, payload=b"", token=digest, peer="Audit", **changes):
        message = dict(identity, transfer=mode, part=part, token=token,
                       payload=base64.b64encode(payload).decode())
        return transfer.exchange(service, peer, dict(message, **changes))

    exchange("write", 0, raw[:32])
    service = Project(folder, config)
    assert exchange("position")["position"] == 1
    assert exchange("position", peer="3D")["position"] == 0
    for action in (lambda: exchange("write", 2, b"x"), lambda: exchange("finish", 1),
                   lambda: exchange("write", 1, b"x", project="South")):
        with pytest.raises(ValueError):
            action()
    assert exchange("position")["position"] == 1
    for index, start in enumerate(range(32, len(raw), 32), 1):
        exchange("write", index, raw[start:start+32])
    receipt = exchange("finish", index+1)
    assert exchange("position")["position"] == 0
    with pytest.raises(ValueError):
        exchange("read", token=receipt["token"], peer="3D")
    result = b"".join(base64.b64decode(exchange("read", part, token=receipt["token"])["payload"])
                      for part in range(receipt["parts"]))
    assert len(result) == receipt["size"]
    assert sha256(result).hexdigest() == receipt["token"]
    assert json.loads(result)["incoming"] == {}
