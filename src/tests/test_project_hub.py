"""Exercise project separation, replay, history and review filtering."""
import json
import pytest
from server.project_hub import Conflict, Project, provision, SCHEMA


def test_document_exchange(tmp_path):
    dest = tmp_path / "connections"
    provision(dest, "North", "Area", 8768)
    folder = dest / "Hub"
    config = json.loads((folder / "connection.json").read_bytes())
    hub = Project(folder, config)
    message = dict(project="North", scope="Area", installation=config["installation"],
                   base=0, seen={}, publish=None)
    found = dict(id="review-pdf:x", parent="", tag="001", document="Drawing.pdf",
                 revision="01", origin="mention", module="Audit", page=2,
                 locator="", fragment="", author="", note="", at="", sha256="", action="found")
    accepted = dict(found, id="checked:review-pdf:x#ok", parent=found["id"], author="A",
                    action="confirm", at="2026-01-01T00:00:00Z")
    packet = dict(schema=SCHEMA, project="North", events=[found])
    first = hub.sync("Audit", dict(message, publish=packet))
    assert hub.sync("Audit", dict(message, publish=packet)) == first
    def read(module):
        return hub.sync(module, message)["incoming"]["Audit"]["data"]["events"]
    assert read("3D") == [found]
    assert read("Handover") == []
    packet["events"].append(accepted)
    with pytest.raises(Conflict):
        hub.sync("Audit", dict(message, publish=packet))
    hub.sync("Audit", dict(message, publish=packet, base=first["version"]))
    assert read("Handover") == [found, accepted]
    assert len(hub.view("")["history"]) == 2
    with pytest.raises(ValueError):
        hub.sync("3D", dict(message, project="West"))
    with pytest.raises(ValueError):
        hub.sync("3D", dict(message, publish=packet))
    with pytest.raises(ValueError):
        hub.sync("Audit", dict(message, publish=dict(packet, events=[dict(found, module="3D")])))
    assert read("3D") == [found, accepted]


def test_project_directory_and_revision_isolation(tmp_path):
    from server.project_hub import Portfolio
    dest = tmp_path / "connections"
    provision(dest, "North", "Area", 8768)
    folder = dest / "Hub"
    config = json.loads((folder / "connection.json").read_bytes())
    directory = Portfolio(folder,config)
    other = directory.manage(dict(action="create",project="South",scope="Area",host="",port=443,
                                  standard="S",model="s"),None)["id"]
    north, south = directory.items[directory.primary], directory.items[other]
    assert directory.view("", "reader", "reader", other) is None
    assert len(directory.view("", "coord", "coordinator")["catalog"])==2
    message = dict(project="North",scope="Area",installation=config["installation"],base=0,seen={},publish=None)
    date="2026-01-01T00:00:00Z"
    edition=dict(document="Drawing.pdf",number="D-1",revision="01",sha256="a"*64,author="A",
                 publication="Standard 1",at=date)
    first=dict(id="review-pdf:x",parent="",tag="001",document="Drawing.pdf",revision="01",
               origin="mention",module="Audit",page=2,locator="",fragment="001",author="",note="",
               at=date,sha256="a"*64,action="found")
    accept=dict(first,id="checked:review-pdf:x#0",parent=first["id"],author="A",action="confirm")
    data=dict(schema=SCHEMA,project="North",events=[first,accept],editions=[edition])
    v=north.sync("Audit",dict(message,publish=data))["version"]
    for payload in [message,dict(message,project="South"),dict(message,installation=other),
                    dict(message,project="South",installation=other,publish=data)]:
        with pytest.raises(ValueError):
            south.sync("Audit",payload)
    assert south.view("")["sources"]=={}
    second=dict(edition,revision="02",sha256="b"*64,at="2026-01-02T00:00:00Z")
    delta=dict(append=v,events=[],editions=[second])
    v2=north.sync("Audit",dict(message,base=v,publish=delta))["version"]
    assert v2>v and north.sync("Audit",dict(message,base=v,publish=delta))["version"]==v2
    current=north.sync("Handover",message)["incoming"]["Audit"]["data"]
    assert current["events"]==[first,accept] and current["editions"]==[edition,second]
    reply=north.sync("3D",dict(message,seen={"Audit":v},incremental=True))
    assert reply["incoming"]["Audit"]["data"]==delta
    assert north.view("")["peers"]["3D"]["received"]=={"Audit":v}
    assert directory.manage(dict(action="backup",id=directory.primary),None)["revision"]==v2
    restarted=Portfolio(folder,config)
    assert restarted.items[other].view("")["sources"]=={}
    assert restarted.items[config["installation"]].view("")["revision"]==v2


def test_destinations_require_current_server_approval(tmp_path, monkeypatch):
    from server.project_hub import Portfolio

    dest = tmp_path / "connections"
    provision(dest, "North", "Area", 8768)
    folder = dest / "Hub"
    config = json.loads((folder / "connection.json").read_bytes())
    monkeypatch.setenv("EDWALL_HUB_SERVICE_ORIGINS", "https://project.example:8443")
    portfolio = Portfolio(folder, config)

    def set_url(value):
        portfolio.manage(dict(id=portfolio.primary, action="endpoint", module="Audit", url=value), None)

    set_url("http://127.0.0.1:8100/")
    assert portfolio.destinations("Audit")[0]["url"] == "http://127.0.0.1:8100/"
    # A trusted authority embedded as user information is not the destination.
    misleading = "https://project.example:8443" + "@other.example"
    for url in ("http://project.example:8443", "https://project.example", misleading,
                "https://other.example/project", "https://project.example:8443/?project=other"):
        with pytest.raises(ValueError):
            set_url(url)
    set_url("https://project.example:8443/office")
    assert len(portfolio.destinations("Audit")) == 1
    monkeypatch.delenv("EDWALL_HUB_SERVICE_ORIGINS")
    assert not Portfolio(folder, config).destinations("Audit")
    assert portfolio.destinations("Audit")[0]["url"].endswith("/office")
