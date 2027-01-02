"""Prepare a browser test from pinned Portable applications without extracting arbitrary ZIP paths."""
import hashlib
import sys
from pathlib import Path
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from portable.build import render_hub, render_module, sample_project
from portable.suite import PINS

ARCHIVES = {
    "Standard": "d42f7eae7d4d5b2ca1b6ba547d9299981e151a86306eed48de5a66df68f135f1",
    "3D": "5684c70a49b0b8d8f0a42e527a3babc7dfa29fd5dad9120f63c85f68e162823c",
    "Audit": "3226035ddfc33d586f8c94762d9b91f7bce9642d6f12de4674422db4956b586a",
    "Handover": "4c6852dfe3fab4240cb8606ba5c3262833aa7d9e5fbdffde4b32466316ce1df4"
}
CURRENT_ARCHIVES = {
    "Handover": "fa870f21c5023a668d873361ea61ed78dcadf9128b6b344414d47f9e8564d7b9",
    "Standard": "21945366581abe01c507b3c8442289642e8b27555460216c4afc6ec4f697a368",
    "3D": "8205a9197acd63eb4221e45ea7a2d08ed4c7f3ed4111e24afd79e8b3b7415ba2",
    "Audit": "ac4b4db1ce7366b7d0ef45d5235507cffb9f91cdc074cc49488ea0d30c3acab9"
}
PRIOR_ARCHIVES = {
    "Standard": "2937a877bc55257971a3abc72a67833e3728d2213a4f9d66eadf65711ac58ac1",
    "Handover": "802faf26db88fed3a7d2b41b5227c874c4f68404cb0bb1a9df18f0ce232a5c88",
    "3D": "1b40b6eda1c67554770debb3a084fd8a54051872ccf51a33a273dfc3c7947fa9",
    "Audit": "16d2490bb30ff24cbe59dc99e3ffb987d6e88619c29751da2d7831b19ba8cc5a"
}
RELEASE_20261230_1 = {
    "Standard": "d77dfdf76d991b793d9b7d65fee17f671cd6fd4b22a7d6f8aa5dfc47392e1b02",
    "Handover": "a6685be49053f5898a501b0c0e9b1463aca3672566b6bb207a96fac514e65c1f",
    "3D": "44b8eeb8a2adfd1c5bd4d313175b4f280ebc6acd47d2d6f90d685c1f996417da",
    "Audit": "bb86814e2f37567c62e1ab540d1a43f894ead7b02332445eef1ffeaa18bae5df"
}
CANDIDATE_ARCHIVES = {
    "Standard": "9f2f877ddaf0e31ba14853ab840a1c08ffccc06b0d390cfed2b93792f9bb3071",
    "Handover": "b8dea7c765ba47ba19cdcfb8043096dac8a0866608c8c0076c7bd0bac4a1374a",
    "3D": "85821ae45fa5073582743f75a7a741b7ea42e387987126fe7395ea760b121db3",
    "Audit": "3920825fba32d5fdf1bf095a989b6d3f9930a2f28ec793c5a698dfa281289a80"
}


SPATIAL_20270102 = {
    "Standard": "45eb120af4f717bf54253a261af61b2e4eb3642954157b92fa98e8cd7fc8faf6",
    "Audit": "bf11e5fcf3a946254d0a51c267d53238811ef84ede3a9f278b81901fdf27fa57",
    "3D": "de6bf02d25a399722aff9c011dc33b1594b3115b3602edb71cd6bcb24a91cb9d",
    "Handover": "a121dc3166c48c4855c415fd18775f5002d4aa57f77765e0c98c5f79a04ddd41"
}


def build(source, target):
    target.mkdir()
    entries = {}
    digests = {name: hashlib.sha256((source / f"EDWall-{name}-Portable.zip").read_bytes()).hexdigest()
               for name in PINS}
    if digests not in (ARCHIVES, CURRENT_ARCHIVES, PRIOR_ARCHIVES, RELEASE_20261230_1, CANDIDATE_ARCHIVES, SPATIAL_20270102):
        raise ValueError("Supply the complete set of Portable archives listed for this suite")
    for name in PINS:
        archive = source / f"EDWall-{name}-Portable.zip"
        if hashlib.sha256(archive.read_bytes()).hexdigest() != digests[name]:
            raise ValueError(f"Unexpected archive for {name}")
        pin = PINS[name]
        entry = f"Apps/{name}/{pin['entry']}"
        with ZipFile(archive) as package:
            data = package.read(Path(entry).name)
        file = target / entry
        file.parent.mkdir(parents=True)
        file.write_bytes(data)
        entries[name] = dict(entry=entry, version=pin["version"], preferences=pin["preferences"],
                             bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    demos = ("Standard", "Audit")
    for name in demos:
        (target / (name + ".html")).write_bytes(render_module(name).encode())
    home = render_hub(sample_project(demos), demos, applications=entries)
    (target / "EDWall.html").write_bytes(home.encode())
    pages = sorted(file.relative_to(target).as_posix() for file in target.rglob("*.html"))
    inventory = "".join(f"{hashlib.sha256((target / page).read_bytes()).hexdigest()}  {page}\n" for page in pages)
    (target / "FILES.sha256").write_bytes(inventory.encode())


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]))
