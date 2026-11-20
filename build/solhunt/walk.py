#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Walk a GitCode repo subtree via api.gitcode.com v5 and list files.

usage: python walk.py <repo> <subpath> [maxdepth] [outname]
Writes build/solhunt/raw/<outname>.tsv (path, type, size) and prints stats.
"""
import io
import json
import os
import sys
import time
import urllib.error
import urllib.request
from collections import deque

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RAW = os.path.join(ROOT, "build", "solhunt", "raw")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/126.0"


def api(repo, path):
    url = "https://api.gitcode.com/api/v5/repos/%s/contents/%s" % (repo, path)
    for i in range(3):
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            if e.code in (404, 403, 401):
                return {"__err": e.code}
            time.sleep(1 + i)
        except Exception:
            time.sleep(1 + i)
    return {"__err": "timeout"}


def main():
    repo = sys.argv[1]
    base = sys.argv[2].strip("/")
    if base == ".":
        base = ""
    maxdepth = int(sys.argv[3]) if len(sys.argv) > 3 else 3
    outname = sys.argv[4] if len(sys.argv) > 4 else "tree.tsv"
    os.makedirs(RAW, exist_ok=True)
    q = deque([(base, 0)])
    rows, errs, seen = [], 0, set()
    while q:
        p, d = q.popleft()
        if p in seen:
            continue
        seen.add(p)
        js = api(repo, p)
        if isinstance(js, dict) and "__err" in js:
            errs += 1
            print("ERR %s -> %r" % (p, js["__err"]))
            continue
        if not isinstance(js, list):
            continue
        for it in js:
            t = it.get("type")
            rows.append((it.get("path"), t, it.get("size") or 0))
            if t == "dir" and d + 1 <= maxdepth:
                q.append((it.get("path"), d + 1))
        print("dir %-60s %d entries (queue %d)" % (p, len(js), len(q)))
    outp = os.path.join(RAW, outname)
    with io.open(outp, "w", encoding="utf-8", newline="\n") as f:
        f.write("path\ttype\tsize\n")
        for r in rows:
            f.write("%s\t%s\t%d\n" % r)
    print("total entries %d, errors %d -> %s" % (len(rows), errs, outp))


if __name__ == "__main__":
    main()
