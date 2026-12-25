"""Self-contained unit tests for server.navigation using tmp_path."""

from __future__ import annotations

import hashlib
import json
from types import SimpleNamespace

import pytest

from server.baselines import CatalogError
from server.navigation import Navigation

PROJECT = "proj-synth"
PACKAGE = "pkg-base"
REVISION = "rev-1"
DIGEST = "a" * 64


def _ref(revision: str = REVISION, manifest_sha: str = DIGEST) -> dict:
    return {
        "projectId": PROJECT,
        "packageId": PACKAGE,
        "revision": revision,
        "kind": "baseline",
        "manifestSha256": manifest_sha,
    }


def _write_source(folder, rel_path: str, payload: dict) -> tuple[str, dict]:
    raw = json.dumps(payload).encode("utf-8")
    target = folder / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest(), payload


def _make_nav(tmp_path, *, records: list[dict], ref: dict | None = None):
    ref = ref or _ref()
    index = tmp_path / "navigation.json"
    index.write_text(
        json.dumps({"synthetic": True, "projectId": PROJECT, "slices": [{"reference": ref, "records": records}]}),
        encoding="utf-8",
    )
    baselines = SimpleNamespace(
        folder=tmp_path.resolve(),
        detail=lambda pkg, rev: {"reference": ref},
    )
    return Navigation(baselines, index), index, baselines


def _ctx(query: str = "TAG-1", record: str = "rec-1", digest: str = DIGEST, revision: str = REVISION) -> dict:
    return {
        "project": PROJECT,
        "package": PACKAGE,
        "revision": revision,
        "digest": digest,
        "q": query,
        "record": record,
    }


def test_navigation_load_and_read(tmp_path):
    ref = _ref()
    source_sha, _ = _write_source(
        tmp_path,
        "sources/rec-1.json",
        {
            "reference": ref,
            "id": "rec-1",
            "document": "DOC-1",
            "module": "audit",
            "sourceRevision": "R1",
            "fields": [{"name": "power", "value": "160 kW", "locator": "p1#A1"}],
        },
    )
    records = [
        {
            "id": "rec-1",
            "tag": "TAG-1",
            "document": "DOC-1",
            "module": "audit",
            "roles": ["engineer", "reviewer"],
            "source": {"file": "sources/rec-1.json", "sha256": source_sha},
        }
    ]
    nav, _, _ = _make_nav(tmp_path, records=records, ref=ref)
    assert nav.project == PROJECT
    result = nav.read(_ctx(), role="engineer", modules={"audit"})
    assert result["reference"] == ref
    assert result["record"] == {"id": "rec-1", "tag": "TAG-1", "document": "DOC-1", "module": "audit"}
    assert result["source"] == {
        "revision": "R1",
        "sha256": source_sha,
        "fields": [{"name": "power", "value": "160 kW", "locator": "p1#A1"}],
    }


def test_navigation_reload_picks_up_updated_index(tmp_path):
    ref = _ref()
    nav, index, _ = _make_nav(
        tmp_path,
        ref=ref,
        records=[{"id": "rec-1", "tag": "TAG-1", "document": "DOC-1", "module": "audit", "roles": ["engineer"]}],
    )
    assert len(nav.search(_ctx("TAG-1"), role="engineer", modules={"audit"})["results"]) == 1

    updated = {
        "synthetic": True,
        "projectId": PROJECT,
        "slices": [
            {
                "reference": ref,
                "records": [
                    {"id": "rec-2", "tag": "TAG-2", "document": "DOC-2", "module": "audit", "roles": ["engineer"]},
                ],
            }
        ],
    }
    index.write_text(json.dumps(updated), encoding="utf-8")
    nav.reload()

    assert nav.search(_ctx("TAG-1"), role="engineer", modules={"audit"})["results"] == []
    assert [r["id"] for r in nav.search(_ctx("TAG-2"), role="engineer", modules={"audit"})["results"]] == ["rec-2"]


def test_navigation_role_filtering(tmp_path):
    ref = _ref()
    source_sha, _ = _write_source(
        tmp_path,
        "sources/rec-1.json",
        {
            "reference": ref,
            "id": "rec-1",
            "document": "DOC-1",
            "module": "audit",
            "sourceRevision": "R1",
            "fields": [],
        },
    )
    nav, _, _ = _make_nav(
        tmp_path,
        ref=ref,
        records=[
            {
                "id": "rec-1",
                "tag": "TAG-1",
                "document": "DOC-1",
                "module": "audit",
                "roles": ["reviewer"],
                "source": {"file": "sources/rec-1.json", "sha256": source_sha},
            }
        ],
    )
    assert nav.search(_ctx("TAG-1"), role="guest", modules={"audit"})["results"] == []
    assert [r["id"] for r in nav.search(_ctx("TAG-1"), role="reviewer", modules={"audit"})["results"]] == ["rec-1"]
    with pytest.raises(CatalogError) as exc:
        nav.read(_ctx(), role="guest", modules={"audit"})
    assert exc.value.code == "NOT_FOUND"


def test_navigation_rejects_digest_mismatch(tmp_path):
    ref = _ref()
    source_path = tmp_path / "sources" / "rec-1.json"
    source_path.parent.mkdir(parents=True, exist_ok=True)
    source_path.write_bytes(b'{"tampered": true}')

    nav, _, _ = _make_nav(
        tmp_path,
        ref=ref,
        records=[
            {
                "id": "rec-1",
                "tag": "TAG-1",
                "document": "DOC-1",
                "module": "audit",
                "roles": ["engineer"],
                "source": {"file": "sources/rec-1.json", "sha256": "0" * 64},
            }
        ],
    )
    with pytest.raises(CatalogError) as exc:
        nav.read(_ctx(), role="engineer", modules={"audit"})
    assert exc.value.code == "DIGEST_MISMATCH"
