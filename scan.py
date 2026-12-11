#!/usr/bin/env python3
"""Leak scanner: check a copy of this repository for personal or private data before you share it.

  python3 scan.py [repo_dir]
  SCAN_DENYLIST=my-terms.txt python3 scan.py        # add your own private terms (one regex per line, # = comment)

Built-in checks (case-insensitive): email addresses (except example.com / example.org), phone numbers
(except 555-01xx fictional numbers), 100.x.x.x (Tailscale-range) and other private/public IPv4 addresses,
street addresses, local file paths (/workspace, /home/<user>, /Users/<user>, C:\\Users), tailnet hostnames,
and social-profile URLs. Keep your personal denylist OUTSIDE the repository, since a list of your own
names and employers would itself be a leak.

Exit code 0 = clean, 1 = hits found. Prints file:line and the matched text for every hit.
"""
import os, re, sys

BUILTIN = {
    "email": r"[A-Za-z0-9._%+-]+@(?!example\.(?:com|org|net)\b)[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+",
    "phone": r"(?<![\d.])(?:\+?1[-. ]?)?\(?\b\d{3}\)?[-. ]\d{3}[-. ]\d{4}\b",
    "ipv4": r"\b(?:\d{1,3}\.){3}\d{1,3}\b",
    "tailnet-100.x": r"\b100\.\d{1,3}\.\d{1,3}\.\d{1,3}\b",
    "tailnet-host": r"\.ts\.net\b|\btailscale\.com/[a-z]",
    "street-address": r"\b\d{1,6}\s+(?:[NSEW]\.?\s+)?(?:[A-Z][A-Za-z]+\s+){1,3}(?:St|Street|Ave|Avenue|Rd|Road|Blvd|Boulevard|Dr|Drive|Ln|Lane|Ct|Court|Way|Pkwy|Pl|Place)\b\.?",
    "zip-code": r"\b[A-Z]{2}\s\d{5}(?:-\d{4})?\b",
    "local-path": r"/workspace\b|/home/[A-Za-z0-9_.-]+|/Users/[A-Za-z0-9_.-]+|/cursor/|C:\\\\Users|~/agent-data|agent-data/",
    "profile-url": r"(?:linkedin\.com/in/|github\.com/(?!your|<|example)[A-Za-z0-9_-]+/?(?:\s|$|\)))[A-Za-z0-9_-]*",
}
ALLOW = {"phone": re.compile(r"555[-. ]?01\d\d")}   # fictional 555-01xx numbers are fine
SKIP_DIRS = {".git", "__pycache__", ".venv", "node_modules"}
SKIP_FILES = {"scan.py"}
TEXT_EXT = {".md", ".txt", ".py", ".json", ".csv", ".sh", ".yml", ".yaml", ".toml", ".html", ""}


def load_denylist():
    rules = {}
    path = os.environ.get("SCAN_DENYLIST")
    if path:
        for i, line in enumerate(open(path, encoding="utf-8"), 1):
            line = line.strip()
            if line and not line.startswith("#"):
                rules[f"denylist:{line[:30]}"] = line
    return rules


def scan(root):
    rules = dict(BUILTIN)
    rules.update(load_denylist())
    compiled = {k: re.compile(v, re.I) for k, v in rules.items()}
    hits = []
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d not in SKIP_DIRS]
        for f in fn:
            if f in SKIP_FILES:
                continue
            p = os.path.join(dp, f)
            rel = os.path.relpath(p, root)
            # the file NAME is scanned too
            for k, rx in compiled.items():
                m = rx.search(rel)
                if m:
                    hits.append((rel, 0, k, m.group(0)))
            if os.path.splitext(f)[1].lower() not in TEXT_EXT:
                hits.append((rel, 0, "non-text-file", "binary or unexpected file type; review by hand"))
                continue
            try:
                lines = open(p, encoding="utf-8").read().splitlines()
            except UnicodeDecodeError:
                hits.append((rel, 0, "non-utf8", "unreadable as UTF-8"))
                continue
            for n, line in enumerate(lines, 1):
                for k, rx in compiled.items():
                    for m in rx.finditer(line):
                        if k in ALLOW and ALLOW[k].search(m.group(0)):
                            continue
                        hits.append((rel, n, k, m.group(0)))
    return hits


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.abspath(__file__))
    hits = scan(root)
    for rel, n, k, text in sorted(hits):
        print(f"{rel}:{n}: [{k}] {text!r}")
    files = sum(len(f) for _, _, f in os.walk(root))
    print(f"\nscanned {root} ({files} files incl. skipped dirs): {len(hits)} hit(s)")
    sys.exit(1 if hits else 0)


if __name__ == "__main__":
    main()
