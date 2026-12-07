# -*- coding: utf-8 -*-
"""Metadata-only peek at a submission id (never prints or stores file bodies).

Usage: python -X utf8 -B build/judgeapi/probe_peek.py <sid> [<sid> ...]

Prints only scalar metadata + the LENGTH of each code field, so that we can
learn what the platform exposes about a submission without copying somebody
else's source into this repo.  GET only.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
import probe_api as P  # noqa: E402  (its guard asserts GET-only)

CODE = ("kernel_cpp", "host_cpp", "tiling_h", "tiling_key_h", "tiling_key_cpp")
for sid in sys.argv[1:]:
    r = P.fetch("/api/submissions/%s" % sid, save=False)
    print("\n=== %s  http=%s  bytes=%d" % (sid, r["status"], len(r["body"])))
    if r["status"] != 200:
        print("   body: %s" % r["body"][:200].decode("utf-8", "replace"))
        continue
    d = json.loads(r["body"].decode("utf-8"))
    print("   top-level keys : %s" % ", ".join(sorted(d.keys())))
    print("   status=%s  score=%s  create_time=%s  can_view_code=%s"
          % (d.get("status"), d.get("score"), d.get("create_time"), d.get("can_view_code")))
    u = d.get("user") or {}
    print("   user           : ID=%s nickname=%r" % (u.get("ID"), (u.get("nickname") or "")[:12]))
    print("   files[]        : %d entries: %s"
          % (len(d.get("files") or []), [f.get("path") for f in (d.get("files") or [])]))
    for k in CODE:
        v = d.get(k)
        print("   %-14s : %s" % (k, ("len=%d" % len(v)) if isinstance(v, str) else repr(v)[:40]))
    print("   result[]       : %d entries, keys=%s"
          % (len(d.get("result") or []),
             sorted((d.get("result") or [{}])[0].keys())))
