#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Probe user repo lists on GitCode and GitHub for the 11 radius-passing submitters."""
import io
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RAW = os.path.join(ROOT, "build", "solhunt", "raw")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/126.0"

USERS = [
    "xdInternet", "sownelayt", "bewater", "lonesomex", "算容升豪",
    "24123084", "awaw_a", "We1chan", "Paramecium_killer", "StrayRN",
    "Doubao-Seed-1.5-Pro",
]


def get(url):
    for i in range(2):
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=45) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, b""
        except Exception as e:  # noqa
            time.sleep(1)
    return 0, b""


def main():
    platform = sys.argv[1] if len(sys.argv) > 1 else "gitcode"
    outf = os.path.join(RAW, "users_%s.jsonl" % platform)
    with io.open(outf, "w", encoding="utf-8", newline="\n") as f:
        for u in USERS:
            q = urllib.parse.quote(u)
            if platform == "gitcode":
                url = "https://api.gitcode.com/api/v5/users/%s/repos?per_page=100&sort=updated" % q
            else:
                url = "https://api.github.com/users/%s/repos?per_page=100&sort=updated" % q
            st, b = get(url)
            rec = {"user": u, "status": st, "n": 0, "repos": []}
            if st == 200 and b:
                try:
                    js = json.loads(b.decode("utf-8", "replace"))
                    if isinstance(js, list):
                        rec["repos"] = [{"full_name": x.get("full_name") or x.get("name"),
                                         "path": x.get("path") or x.get("name"),
                                         "desc": (x.get("description") or "")[:120],
                                         "updated": x.get("updated_at") or x.get("last_activity_at")}
                                        for x in js]
                        rec["n"] = len(rec["repos"])
                except Exception as e:  # noqa
                    rec["err"] = repr(e)
            print("%-22s %s n=%d %s" % (u, st, rec["n"], [r["full_name"] for r in rec["repos"]][:8]))
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            time.sleep(0.8)
    print("wrote", outf)


if __name__ == "__main__":
    main()
