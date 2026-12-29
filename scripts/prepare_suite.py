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
    "Handover": "2f6cf08fc91a7d987bc8ae7872acbc1cf8e0a8c6856266e3972a7a3df0547608",
    "Standard": "c1cd6b55eb76f124bd234ce98f4d36684afdc2dbaa6dd8c9ee0a834b9ff6840f",
    "3D": "2ca61162834d5f37ee301cd6ac35bcc403f220ed8811cbe574586ac422a4fa69",
    "Audit": "57d7394c0c4625e7758572448cb6ab4a2268fc62e36c14a0d6975019c50a2c1b"
}


def build(source, target):
    target.mkdir()
    entries = {}
    digests = {name: hashlib.sha256((source / f"EDWall-{name}-Portable.zip").read_bytes()).hexdigest()
               for name in PINS}
    if digests not in (ARCHIVES, CURRENT_ARCHIVES):
        raise ValueError("Supply a complete set of verified Portable archives from the same release")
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
