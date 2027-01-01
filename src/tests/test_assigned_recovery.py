"""Single-project copies must reject unrelated assigned records, even in a detached database."""
import pytest

from server.assignments import stage
from server.project_copy import preserve, recover
from server.project_hub import MODULES, provision
from server.store import Store


def test_mixed_assignment_database_cannot_travel_with_single_project(tmp_path):
    folders = tmp_path / "instance"
    provision(folders, "North", "Plant", 8768)
    sources = {name: folders / name for name in (*MODULES, "Hub")}
    store = Store(sources["Hub"] / "hub.sqlite3")
    archive = tmp_path / "first"
    preserve(archive, sources, "North")
    recover(archive, tmp_path / "restored", "North")
    label = dict(project="South", organization="A", contract="Order", discipline="ME",
                 module="M01", package="Kit", revision="01", status="approved",
                 object_type="dashboard", object_id="First")
    stage(store, dict(project="South", authorities=[], proposals=[], records=[
        dict(scope=label, fields=dict(id="First", status="approved"))]))
    with pytest.raises(ValueError):
        preserve(tmp_path / "second", sources, "North")
    assert not (tmp_path / "second").exists()
