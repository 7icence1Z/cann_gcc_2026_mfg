# -*- coding: utf-8 -*-
"""解析 c1chain2 原始输出，出 P0..P4 × n 的 min / median-of-mins 表。"""
import ast
import io
import re
import statistics
import sys

sys.stdout.reconfigure(encoding="utf-8")

raw = io.open("build/_v549ab/c1chain2.raw.txt", encoding="utf-8").read()
m = re.search(r"\{'rc': \d+, 'out': (.*), 'err'", raw, re.S)
txt = ast.literal_eval(m.group(1)) if m else raw
txt = txt.replace("\\n", "\n")

rows = {}
for l in txt.split("\n"):
    g = re.match(
        r"\s+(\w+) n=(\d+) p(\d+) TIMING n=(\d+) kernel_us median=([0-9.]+) min=([0-9.]+)",
        l,
    )
    if g:
        pk, n = g.group(1), int(g.group(2))
        rows.setdefault((pk, n), []).append(
            (float(g.group(5)), float(g.group(6)), int(g.group(4)))
        )

hdr = "%-6s %-5s %5s | %8s %10s %10s | %s"
print(hdr % ("arm", "n", "procs", "reps", "min(all)", "med(mins)", "per-proc medians"))
print("-" * 96)
for n in (512, 1024, 2048):
    for pk in ("bd592", "p1", "p2", "p3", "p4"):
        v = rows.get((pk, n), [])
        if not v:
            print(pk, n, "MISSING")
            continue
        mins = [x[1] for x in v]
        meds = [x[0] for x in v]
        print(
            hdr
            % (
                pk,
                n,
                len(v),
                v[0][2],
                "%.2f" % min(mins),
                "%.2f" % statistics.median(mins),
                " ".join("%.1f" % x for x in meds),
            )
        )
    # 每列的 min(min) 差分
    base = min(x[1] for x in rows[("bd592", n)])
    print("  n=%d 以 min 计: " % n, end="")
    parts = []
    for pk in ("bd592", "p1", "p2", "p3", "p4"):
        mn = min(x[1] for x in rows[(pk, n)])
        parts.append("%s=%.2f" % (pk, mn))
    print(" ".join(parts))
    print(
        "  n=%d 以 med(mins) 计: " % n,
        " ".join(
            "%s=%.2f" % (pk, statistics.median([x[1] for x in rows[(pk, n)]]))
            for pk in ("bd592", "p1", "p2", "p3", "p4")
        ),
    )
    print()
