# -*- coding: utf-8 -*-
"""Field inventory for a saved GET /api/submissions/<sid> body.

Prints every key (top level, one nested level, files[], result[]) with type and
size, and -- for result[] -- which keys appear on which testcase index, so the
report can state exactly which fields the platform returns and which it does not.

Usage: python -X utf8 -B build/judgeapi/probe_subkeys.py [<submission.json>]
"""
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
F = Path(sys.argv[1] if len(sys.argv) > 1 else
         "build/judgeapi/raw/api_submissions_6b07068c85ad43bbe0658308.json")
d = json.loads(F.read_text(encoding="utf-8"))


def t(v):
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, (int, float)):
        return "num"
    if isinstance(v, str):
        return "str[%d]" % len(v)
    if isinstance(v, list):
        return "list[%d]" % len(v)
    if isinstance(v, dict):
        return "dict[%d]" % len(v)
    return type(v).__name__


def val(v):
    if isinstance(v, (str, int, float, bool)) or v is None:
        s = repr(v)
        return s if len(s) <= 44 else s[:41] + "..."
    return ""


print("== %s ==" % F.name)
print("\n## top level (%d keys)" % len(d))
for k in sorted(d.keys()):
    print("  %-22s %-12s %s" % (k, t(d[k]), val(d[k])))

for k in ("problem", "contest", "group", "user", "submitter", "team"):
    if isinstance(d.get(k), dict):
        print("\n## %s{}%s" % (k, " (%d keys)" % len(d[k])))
        for kk in sorted(d[k].keys()):
            print("  %-22s %-12s %s" % (kk, t(d[k][kk]), val(d[k][kk])))

if isinstance(d.get("files"), list) and d["files"]:
    print("\n## files[] (%d entries) keys = %s" % (len(d["files"]), sorted(d["files"][0].keys())))
    for f in d["files"]:
        print("  %-28s key=%-10s label=%-10s editable=%s content=%s"
              % (f.get("path"), f.get("key"), f.get("label"), f.get("editable"), t(f.get("content"))))

res = d.get("result") or []
print("\n## result[] (%d entries)" % len(res))
union = set()
for r in res:
    union |= set(r.keys())
print("  union of keys: %s" % ", ".join(sorted(union)))
print("  %-3s %-8s %-26s %9s %9s %9s %10s %-16s" %
      ("#", "status", "testcase_id", "time", "best_time", "score", "prec", "type"))
for i, r in enumerate(res, 1):
    print("  %-3d %-8s %-26s %9s %9s %9s %10s %-16s"
          % (i, str(r.get("testcase_status"))[:8], str(r.get("testcase_id")),
             r.get("time"), r.get("best_time"), r.get("score"),
             r.get("precision_ratio"), str(r.get("type"))))
print("\n  per-key presence over the %d entries:" % len(res))
for k in sorted(union):
    n = sum(1 for r in res if k in r)
    print("    %-18s %d/%d" % (k, n, len(res)))
