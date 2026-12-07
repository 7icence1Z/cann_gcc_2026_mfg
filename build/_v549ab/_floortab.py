# -*- coding: utf-8 -*-
"""地板随块数：p4b（核函数第一行 return）vs p4（Process 第一行 return），7 档 b × 5 进程 × reps=20。
出 min / med(mins) 两条曲线 + 线性拟合截距/斜率 + tiling 链单价。"""
import ast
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
out = ub.sh("cat /workspace/dsh/wr/ab/floorb.out", 180)
txt = out["out"]
io.open("build/_v549ab/floorb.raw.txt", "w", encoding="utf-8", newline="\n").write(txt)

rows = {}
for l in txt.split("\n"):
    g = re.match(r"\s+(p4b|p4) b=(\d+) p(\d+) TIMING n=(\d+) kernel_us median=([0-9.]+) min=([0-9.]+)", l)
    if g:
        rows.setdefault((g.group(1), int(g.group(2))), []).append(
            (float(g.group(5)), float(g.group(6)))
        )

BS = [1, 2, 4, 8, 12, 20, 40]
print("%-4s %-4s %6s %6s %8s %8s %8s" % ("arm", "b", "n", "min", "med(mins)", "med(all)", "max(min)"))
for pk in ("p4b", "p4"):
    for b in BS:
        v = rows.get((pk, b), [])
        if not v:
            print(pk, b, "MISSING")
            continue
        mins = [x[1] for x in v]
        meds = [x[0] for x in v]
        print(
            "%-4s %-4d %6d %6.2f %8.2f %9.2f %8.2f"
            % (pk, b, len(v), min(mins), statistics.median(mins),
               statistics.median(meds), max(mins))
        )
    print()


def fit(xs, ys):
    n = len(xs)
    mx = sum(xs) / n
    my = sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    k = sxy / sxx
    return my - k * mx, k


print("=== 线性拟合 min = A + D*b ===")
for pk in ("p4b", "p4"):
    xs = [b for b in BS if rows.get((pk, b))]
    ys = [min(x[1] for x in rows[(pk, b)]) for b in xs]
    A, D = fit(xs, ys)
    ys2 = [statistics.median([x[1] for x in rows[(pk, b)]]) for b in xs]
    A2, D2 = fit(xs, ys2)
    print("%-4s 按 min      : A=%.2f µs  D=%.3f µs/块   (b=1 -> %.2f, b=40 -> %.2f)"
          % (pk, A, D, A + D, A + 40 * D))
    print("%-4s 按 med(mins): A=%.2f µs  D=%.3f µs/块" % (pk, A2, D2))

print()
print("=== tiling 链单价 (p4 - p4b) ===")
for b in BS:
    a = min(x[1] for x in rows[("p4b", b)])
    c = min(x[1] for x in rows[("p4", b)])
    a2 = statistics.median([x[1] for x in rows[("p4b", b)]])
    c2 = statistics.median([x[1] for x in rows[("p4", b)]])
    print("b=%-3d min: p4b=%.2f p4=%.2f  Δ=%+.2f   |  med(mins): %.2f -> %.2f  Δ=%+.2f"
          % (b, a, c, c - a, a2, c2, c2 - a2))
