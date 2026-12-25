"""Local, offline secrets-style scan of tracked files and (optionally) git history.

This is a focused high-confidence indicator scan, not a replacement for a dedicated secret scanner.
"""
import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATTERNS = [
    ("private_key_block", re.compile(r"-----BEGIN[ A-Z0-9]*PRIVATE KEY-----")),
    ("github_token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{20,})\b")),
    ("aws_access_key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("slack_token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b")),
    ("openai_style_key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("credential_url", re.compile(r"[a-z][a-z0-9+.-]*://[^/\s:@]+:[^@\s]+@")),
    ("literal_secret_assignment", re.compile(r"(?i)\b(?:api[_-]?key|access[_-]?token|client[_-]?secret|password|passwd)\b\s*[:=]\s*['\"][^'\"\s]{8,}['\"]")),
]

def git(*args):
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, encoding="utf-8", errors="replace")

def scan(text, source):
    found = []
    for n, line in enumerate(text.splitlines(), 1):
        for name, rx in PATTERNS:
            for match in rx.finditer(line):
                # never echo a possible credential back into logs
                found.append({"source": source, "line": n, "pattern": name, "match_length": len(match.group(0))})
    return found

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--history", action="store_true")
    ap.add_argument("--json", dest="jsonout")
    ap.add_argument("--root", default=str(ROOT))
    args = ap.parse_args()
    root = Path(args.root).resolve()
    try:
        ls = subprocess.run(["git", "-C", str(root), "ls-files", "-z"], capture_output=True, check=True)
        files = [x for x in ls.stdout.decode("utf-8", "replace").split("\0") if x]
        head = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    except Exception as e:
        print("git ls-files failed:", e, file=sys.stderr)
        return 2
    findings = []
    scanned = 0
    for rel in files:
        p = root / rel
        if not p.is_file():
            continue
        raw = p.read_bytes()
        if b"\0" in raw[:4096]:
            continue  # binary file
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            text = raw.decode("utf-8", "replace")
        scan_text = text
        hits = scan(scan_text, rel)
        scanned += 1
        findings.extend(hits)
    history_scanned_lines = 0
    if args.history:
        h = subprocess.run(["git", "-C", str(root), "log", "-p", "--all", "--no-ext-diff", "--format=fuller"], capture_output=True, text=True, encoding="utf-8", errors="replace")
        history_scanned_lines = len(h.stdout.splitlines())
        findings.extend(scan(h.stdout, "git-history-diff"))
    result = {
        "schema": "ew07-hub-secrets-scan-1",
        "at": datetime.now(timezone.utc).isoformat(),
        "root": str(root),
        "head": head,
        "trackedFilesScanned": len(files),
        "textFilesScanned": scanned,
        "historyIncluded": bool(args.history),
        "historyLinesScanned": history_scanned_lines,
        "patterns": [name for name, _ in PATTERNS],
        "findingCount": len(findings),
        "findings": findings,
        "ok": len(findings) == 0,
        "scope": "heuristic high-confidence patterns in tracked text files" + (" and git log patches" if args.history else ""),
    }
    if args.jsonout:
        Path(args.jsonout).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("trackedFilesScanned", "textFilesScanned", "historyIncluded", "historyLinesScanned", "findingCount", "ok")}, ensure_ascii=False))
    for f in findings[:50]:
        print(f["source"], f["line"], f["pattern"])
    return 0 if result["ok"] else 1

if __name__ == "__main__":
    raise SystemExit(main())
