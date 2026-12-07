# -*- coding: utf-8 -*-
"""c3 分段：wA/wB @20 块，p4/p1/p2/p3/q1b 五臂。"""
import importlib.util
import io
import pathlib
import re
import statistics
import sys

sys.stdout.reconfigure(encoding="utf-8")
H = pathlib.Path("build/_v549ab")
spec = importlib.util.spec_from_file_location("ub", str(H / "ub.py"))
ub = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ub)
txt = ub.sh("cat /workspace/dsh/wr/ab/c3w2.out", 120)["out"]
io.open("build/_v549ab/c3w2.raw.txt", "w", encoding="utf-8", newline="\n").write(txt)

rows = {}
for l in txt.split("\n"):
    g = re.match(r"\s+(\w+) (w[AB]) b=(\d+) p(\d+) TIMING n=(\d+) kernel_us median=([0-9.]+) min=([0-9.]+)", l)
    if g:
        rows.setdefault((g.group(2), g.group(1)), []).append((float(g.group(6)), float(g.group(7))))

# Q0 从 c3w1 取
q0 = {("wA", "20"): 217.76, ("wA", "40"): 118.80, ("wB", "20"): 142.42, ("wB", "40"): 80.84}
print("%-4s %-5s %8s %9s %9s" % ("fx", "arm", "Q0(min)", "min", "Δ vs 全核"))
for fx in ("wA", "wB"):
    for pk in ("p4", "p1", "p2", "p3", "q1b"):
        v = rows.get((fx, pk), [])
        if not v:
            print(fx, pk, "MISSING")
            continue
        mn = min(x[1] for x in v)
        md = statistics.median([x[1] for x in v])
        base = q0[(fx, "20")]
        print("%-4s %-5s %8.2f %9.2f %9.2f   med(min)=%.2f  (%.0f%%)"
              % (fx, pk, base, mn, mn - base, md, 100.0 * mn / base))
    print()
