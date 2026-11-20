# -*- coding: utf-8 -*-
"""把三批探针 + 头部探针合并成一张表，落 build/api/_endpoints.json。只读 GET。"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import api_hunt as h  # noqa
import api_head as hd  # noqa

BASE = os.path.join(r"D:\cann_gcc_2026_mfg", "build", "api")


def load(p):
    out = []
    if os.path.isfile(p):
        with open(p, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    out.append(line)
    return out


paths = []
for b in ("paths_batch1.txt", "paths_batch2.txt", "paths_batch3.txt", "paths_batch4.txt"):
    paths += load(os.path.join(BASE, b))
paths += hd.PATHS
# dedupe, keep order
seen, uniq = set(), []
for p in paths:
    if p not in seen:
        seen.add(p)
        uniq.append(p)

rows = []
for p in uniq:
    url = h.BASE + p
    import urllib.error
    import urllib.request
    req = urllib.request.Request(url, headers={"Cookie": h.cookie(), "Accept": "*/*",
                                               "User-Agent": h.UA,
                                               "Referer": h.BASE + "/public/gcc_2026_mfg"},
                                 method="GET")
    row = {"path": p}
    try:
        with urllib.request.urlopen(req, timeout=30, context=h.CTX) as r:
            body = r.read()
            row["code"] = r.status
            row["server"] = r.headers.get("Server", "")
            row["xpb"] = r.headers.get("X-Powered-By", "")
            row["ctype"] = (r.headers.get("Content-Type") or "")[:60]
            row["bytes"] = len(body)
    except urllib.error.HTTPError as e:
        body = e.read()
        row["code"] = e.code
        row["server"] = e.headers.get("Server", "")
        row["xpb"] = e.headers.get("X-Powered-By", "")
        row["ctype"] = (e.headers.get("Content-Type") or "")[:60]
        row["bytes"] = len(body)
    except Exception as e:  # noqa
        row.update(code=-1, server="", xpb="", ctype="", bytes=0, err=str(e))
        body = b""
    if row["code"] not in (200,):
        row["body_head"] = body.decode("utf-8", "replace").replace("\n", " ")[:110]
    rows.append(row)
    time.sleep(0.12)

with open(os.path.join(BASE, "_endpoints.json"), "w", encoding="utf-8", newline="\n") as f:
    json.dump(rows, f, ensure_ascii=False, indent=1)

print(f"{len(rows)} endpoints")
for r in rows:
    gate = "nginx-deny" if (r["code"] == 403 and not r["xpb"]) else ("Express" if r["xpb"] else "-")
    print(f"| `{r['path']}` | {r['code']} | {gate} | {r['bytes']}B | {r['ctype']} |")
