#!/usr/bin/env python3
"""Generate the Hub SBOM-style inventory from tracked and new non-ignored files (no network)."""
import argparse,hashlib,json,os,platform,subprocess,tomllib
from datetime import datetime,timezone
from importlib import metadata
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"SBOM.json"
def git(*args):
    return subprocess.run(["git","-C",str(ROOT),*args],capture_output=True,check=True).stdout
def gv(keys):
    try:
        m=metadata.metadata(keys[0]); return m.get("License-Expression") or next((m.get(x) for x in keys if m.get(x)),None)
    except Exception: return None
def collect_inventory():
    deleted=set(git("ls-files","--deleted","-z").decode().split("\0"))
    rel=sorted(x for x in git("ls-files","--cached","--others","--exclude-standard","-z").decode().split("\0") if x and x not in deleted and x!="SBOM.json")
    fs=[]
    for p in rel:
        b=(ROOT/p).read_bytes(); fs.append({"path":p.replace("\\","/"),"bytes":len(b),"sha256":hashlib.sha256(b).hexdigest()})
    aggregate=hashlib.sha256("\n".join(f"{x['sha256']}  {x['path']}" for x in fs).encode()).hexdigest()
    return fs, aggregate
def main(argv=None):
    ap=argparse.ArgumentParser(description="Generate or verify the Hub SBOM file inventory.")
    ap.add_argument("--check",action="store_true",help="Verify SBOM.json matches tracked files without writing.")
    args=ap.parse_args(argv)
    fs,aggregate=collect_inventory()
    version=tomllib.loads((ROOT/"pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    ocr="Tesseract.js-core 7.0.0"
    if args.check:
        current=json.loads(OUT.read_text(encoding="utf-8"))
        inv=current.get("fileInventory",{})
        ok=(current.get("version")==version and ocr in current.get("runtimeDependencies",[])
            and any(x.startswith(ocr+",") for x in current.get("licenseSummary",{}).get("bundledThirdPartyRuntime",[]))
            and inv.get("count")==len(fs) and inv.get("aggregateSha256")==aggregate and inv.get("files")==fs)
        print(json.dumps({"ok":ok,"expectedFiles":len(fs),"actualFiles":inv.get("count"),"expectedAggregate":aggregate,"actualAggregate":inv.get("aggregateSha256")}))
        return 0 if ok else 1
    comps=[{"name":"CPython standard library","version":platform.python_version(),"license":"PSF-2.0","source":"python.org (operator-provided; not bundled)","role":"Server runtime baseline, stdlib only"},
           {"name":"pytest","version":metadata.version("pytest"),"license":gv(["pytest"]) or "MIT","source":"PyPI package metadata installed locally; dev/test only","role":"dev/test dependency, pinned in requirements-dev.txt, not redistributed"},
           {"name":"Portable HTML/CSS/JS","version":"Hub "+version,"license":"Apache-2.0 (project)","source":"this repository","role":"browser-only runtime"},
           {"name":"Tesseract.js-core","version":"7.0.0","license":"Apache-2.0","role":"Offline text recognition","source":"tesseract.js-core"},
           {"name":"core-js","version":"3.51.0","license":"MIT","source":"pdfjs-dist legacy build","role":"PDF worker browser compatibility"},
           {"name":"PDF.js","version":"6.5.438","license":"Apache-2.0","source":"Mozilla Foundation, pdfjs-dist","role":"offline PDF text and page rendering"}]
    kit = ROOT / "fixtures/hub-training-0.2.0"
    provenance = json.loads((kit / "PROVENANCE.json").read_bytes())
    comps.append({"name": "EDWall Contracts (Hub training subset)", "version": "0.2.0",
                  "license": "Apache-2.0", "source": kit.relative_to(ROOT).as_posix(),
                  "upstreamCommit": provenance["contractsRevision"],
                  "inventorySha256": hashlib.sha256((kit / "SHA256SUMS").read_bytes()).hexdigest(),
                  "role": "Optional Server demo and baseline catalog plus inventory test dependencies"})
    try:
        pw_env=os.environ.get("EDWALL_PLAYWRIGHT_PACKAGE_JSON")
        if pw_env:
            pw=json.loads(Path(pw_env).read_text(encoding="utf-8"))
            comps.append({"name":"playwright-core","version":pw.get("version"),"license":pw.get("license"),"source":"local verification harness only; outside repository; not bundled/not redistributed","role":"local browser automation for evidence"})
        else:
            comps.append({"name":"playwright-core","version":"not-configured","license":"unknown","note":"optional local verification harness; set EDWALL_PLAYWRIGHT_PACKAGE_JSON to include"})
    except Exception:
        comps.append({"name":"playwright-core","version":"unknown","license":"unknown","note":"local verification harness; metadata unreadable"})
    epoch=os.environ.get("SOURCE_DATE_EPOCH") or git("log","-1","--format=%ct").strip()
    doc={"schema":"ew08-hub-sbom-1","application":"EDWall Hub","version":version,"generatedAt":datetime.fromtimestamp(int(epoch),timezone.utc).isoformat(),"baseCommit":git("rev-parse","HEAD").decode().strip(),"scope":"Source inventory for Hub and its examples. This inventory is not a certified SPDX or CycloneDX document.","applicationLicense":{"name":"Apache-2.0","path":"LICENSE","copyright":"EDWall Hub contributors"},"components":comps,"runtimeDependencies":["PDF.js 6.5.438",ocr,"@tesseract.js-data/eng and /rus 1.0.0","EDWall exchange profiles (bundled)", "Supply and project setup: pypdf >=6.0, reportlab >=4.0, XlsxWriter 3.2.9, openpyxl 3.1.5, et_xmlfile 2.0.0 (legacy Node.js 24 optional)"],"transitiveDependencies":{"runtime":"Contracts subset uses Python stdlib only","devOnly":["pytest==9.1.1 (MIT)"],"externalOptionalNotBundled":["Historical 0.1.0 kit for explicit --ct3-legacy only"],"limitations":["No package-lock.json or node_modules is tracked.","Optional external fixtures/modules are separate projects and have their own licenses/metadata." ]},"fileInventory":{"count":len(fs),"aggregateSha256":aggregate,"algorithm":"SHA-256 over newline-joined lines of sha256 + two spaces + path","files":fs},"licenseSummary":{"project":"Apache-2.0","bundledThirdPartyRuntime":["Tesseract.js-core 7.0.0, Apache-2.0, see NOTICE","@tesseract.js-data/eng and /rus 1.0.0, MIT, see NOTICE","PDF.js 6.5.438, Apache-2.0, see NOTICE","EDWall Contracts subset, Apache-2.0, see fixtures/hub-training-0.2.0/NOTICE"],"devDependency":"pytest 9.1.1 — MIT metadata locally confirmed","notBundledHarness":"playwright-core — local harness only","knownGaps":["No offline vulnerability/advisory metadata; no clean-license legal review.","Hashes identify the local staged/working content, not a signed release attestation.","Optional external modules are not covered here."]}}
    OUT.write_bytes((json.dumps(doc,ensure_ascii=False,indent=2)+"\n").encode("utf-8"))
    print(json.dumps({"out":str(OUT),"files":len(fs),"aggregate":aggregate,"bytes":OUT.stat().st_size}))
    return 0
if __name__=="__main__": raise SystemExit(main())
