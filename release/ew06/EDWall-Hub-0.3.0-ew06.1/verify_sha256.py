"""Verify every shipped file against SHA256SUMS (ignore runtime/test caches)."""
import hashlib, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
EX={".local","__pycache__",".pytest_cache"}
def main():
    bad=[]; expected={}
    for line in (ROOT/"SHA256SUMS").read_text(encoding="utf-8").splitlines():
        if not line.strip(): continue
        digest, rel=line.split("  ",1); expected[rel]=digest
    actual={p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*") if p.is_file() and p.name!="SHA256SUMS" and not (set(p.parts)&EX)}
    for rel in sorted(set(expected)|actual):
        p=ROOT/rel
        if rel not in expected: bad.append((rel,"missing from manifest")); continue
        if not p.is_file(): bad.append((rel,"missing file")); continue
        h=hashlib.sha256(p.read_bytes()).hexdigest()
        if h!=expected[rel]: bad.append((rel,"sha mismatch"))
    print(f"files={len(expected)} verified={len(expected)-len(bad)} mismatches={len(bad)}")
    for rel,why in bad[:20]: print(rel, why)
    return 0 if not bad else 1
if __name__=="__main__": raise SystemExit(main())
