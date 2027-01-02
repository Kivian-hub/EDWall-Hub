"""Assemble the offline Hub suite from independently released, pinned ZIPs."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
import re
from pathlib import Path, PurePosixPath, PureWindowsPath
from stat import S_ISLNK
from zipfile import BadZipFile, ZipFile, ZipInfo, ZIP_DEFLATED

from portable.build import MODULES, ROOT, render_hub, render_module, sample_project

PINS = json.loads(Path(__file__).with_name("portable-releases.json").read_bytes())
MAX_SIZE = 512 * 1024 * 1024


def read_module(path, pin):
    """Read checked bytes once. Never extract an input archive to the filesystem."""
    if path.stat().st_size > MAX_SIZE:
        raise ValueError(f"Archive too large: {path.name}")
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != pin["sha256"]:
        raise ValueError(f"Wrong SHA-256: {path.name}")
    files, names = {}, set()
    with ZipFile(BytesIO(raw)) as source:
        if sum(info.file_size for info in source.infolist()) > MAX_SIZE:
            raise ValueError("Module exceeds the unpacked size limit")
        for info in source.infolist():
            name = info.filename.removesuffix("/")
            parts = name.split("/")
            if (info.orig_filename != info.filename or not name or PurePosixPath(name).is_absolute() or PureWindowsPath(name).drive
                    or any(char in name for char in "\\:?#") or S_ISLNK(info.external_attr >> 16)
                    or any(not part or part.endswith((" ", ".")) for part in parts)
                    or name.casefold() in names):
                raise ValueError(f"Invalid or duplicate archive member: {name}")
            names.add(name.casefold())
            if not info.is_dir():
                files[name] = source.read(info)
    if not pin["entry"].endswith(".html") or pin["entry"] not in files:
        raise ValueError(f"Missing Portable entry: {pin['entry']}")
    if not any(PurePosixPath(p).name == "LICENSE" for p in files):
        raise ValueError(f"Missing license: {path.name}")
    return files


def application_entry(name, page, *, integrated=False):
    """Keep the published entry path even if the embedded Audit release changes."""
    pin = PINS[name]
    version = pin["version"]
    if name == "Audit" and integrated:
        labels = re.findall(rb'<meta name="application-version" content="([^"]*)">', page[:8192])
        if len(labels) != 1 or not re.fullmatch(rb"[0-9]+[.][0-9]+[.][0-9]+(?:rc[0-9]+)?", labels[0]):
            raise ValueError("Expected one valid Audit application version")
        version = labels[0].decode("ascii")
    return dict(entry=f"Apps/{name}/{pin['entry']}", version=version,
                preferences=pin["preferences"], bytes=len(page), sha256=sha256(page).hexdigest())


def integrated_entries(pages):
    """Describe the exact checked standalone pages used by a coordinated release."""
    if set(pages) != set(MODULES) or not all(pages.values()):
        raise ValueError("Expected all four Portable applications")
    return {name: application_entry(name, pages[name], integrated=True) for name in MODULES}


def assemble(inputs, selected=MODULES):
    """Keep module files byte-identical and isolate their names under Apps/."""
    if not selected or len(set(selected)) != len(selected) or not set(selected) <= set(MODULES):
        raise ValueError("Select one or more distinct Portable applications")
    entries = {}
    files = {key: (ROOT / key).read_bytes() for key in (
        "LICENSE", "NOTICE", "fixtures/hub-project.json")}
    for name in MODULES:
        if name not in selected:
            continue
        pin = PINS[name]
        folder = f"Apps/{name}/"
        archive = inputs / pin["zip"]
        if not archive.is_file():
            archive = inputs / name / pin["zip"]
        members = read_module(archive, pin)
        files.update({folder + relative: data for relative, data in members.items()})
        entries[name] = application_entry(name, members[pin["entry"]])
    # These addresses are compiled into the neighboring releases. Never rewrite
    # their HTML to repair a missing relative entry point.
    locations = {
        "Standard": "Apps/Standard/EDWall-Standard Portable.html",
        "3D": "Apps/3D/EDWall-3D.html",
        "Audit": f"Apps/Audit/EDWall-Audit-Portable-{PINS['Audit']['version']}/Audit-Portable.html",
        "Handover": "Apps/Handover/Handover.html",
    }
    for sender, receiver in (("Standard", "3D"), ("3D", "Audit"), ("Audit", "Handover")):
        if sender in entries and receiver in entries:
            for name in (sender, receiver):
                if entries[name]["entry"] != locations[name]:
                    raise ValueError(f"Unexpected {name} location for direct transfer from {sender} to {receiver}")
    if "Handover" in entries and entries["Handover"]["entry"] != locations["Handover"]:
        raise ValueError("Unexpected Handover location for direct transfer to Hub")
    demos = ("Standard", "Audit")
    for module in demos:
        files[module + ".html"] = render_module(module).encode()
    files["EDWall.html"] = render_hub(sample_project(demos), demos, applications=entries).encode()
    pins = {name: PINS[name] for name in entries}
    files["applications.json"] = (json.dumps(pins, indent=2) + "\n").encode()
    files["START-HERE.txt"] = (ROOT / "docs/PORTABLE-SUITE.txt").read_bytes()
    inventory = "".join(f"{sha256(data).hexdigest()}  {name}\n" for name, data in sorted(files.items()))
    files["FILES.sha256"] = inventory.encode()
    return files


def build(inputs, output, selected):
    files = assemble(inputs, selected)
    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output, "x") as archive:
        for name, data in sorted(files.items()):
            info = ZipInfo("EDWall-Hub-0.3.5-Suite/" + name, (2026, 12, 26, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    return sha256(output.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", required=True, type=Path, help="Directory containing original module ZIPs")
    parser.add_argument("--output", required=True, type=Path, help="New ZIP path, never overwritten")
    parser.add_argument("--modules", nargs="+", choices=MODULES, default=MODULES)
    args = parser.parse_args()
    try:
        print(build(args.inputs, args.output, args.modules), args.output.name)
    except (OSError, ValueError, BadZipFile) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
