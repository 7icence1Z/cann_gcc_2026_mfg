# -*- coding: utf-8 -*-
"""把远端两份 A/B 日志取回本地并汇总成表。"""
import pathlib
import re
import sys
sys.path.insert(0, "build")
sys.path.insert(0, "build/_v549ab")
import ub  # noqa

R = ub.REM
LOC = pathlib.Path("build/msbulk")
for name in ["abdir", "abtime"]:
    import _devlab
    _devlab.get("%s/logs_ms/%s.log" % (R, name), str(LOC / ("%s.log" % name)))
    print("got", name)


def parse(path):
    rows = []
    cur = None
    for line in pathlib.Path(path).read_text(errors="replace").splitlines():
        m = re.match(r"RUN arm=(\w) fx=(\S+) rdim=(\S+)", line)
        if m:
            cur = {"arm": m.group(1), "fx": m.group(2), "rdim": m.group(3)}
            rows.append(cur)
            continue
        m = re.search(r"TIMING n=(\d+) kernel_us median=([\d.]+)", line)
        if m and cur is not None:
            cur["us"] = float(m.group(2))
            cur["reps"] = int(m.group(1))
    return [r for r in rows if "us" in r]


for name in ["abdir", "abtime"]:
    p = LOC / ("%s.log" % name)
    rows = parse(p)
    print("== %s : %d runs" % (name, len(rows)))
    by = {}
    for r in rows:
        by.setdefault((r["fx"], r["rdim"]), {}).setdefault(r["arm"], []).append(r["us"])
    for (fx, rdim), d in sorted(by.items()):
        a = sorted(d.get("A", []))
        b = sorted(d.get("B", []))
        if not a or not b:
            continue
        ma = a[len(a) // 2]
        mb = b[len(b) // 2]
        print("%-10s %-5s A=%s  B=%s  |  medA=%.1f medB=%.1f  d=%+.1f%%"
              % (fx, rdim, a, b, ma, mb, (mb - ma) / ma * 100.0))
