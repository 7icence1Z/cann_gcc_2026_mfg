# -*- coding: utf-8 -*-
"""把两发真机 A/B 的**配对中位差**读成表（`dv[k] = cur[0] - cur[k]` ⇒ 正数 = 该臂更快）。

为什么只认配对中位差：同一臂跑两次（null test）时 cell 级 mn/median 会差 **12.3 vs 17.2 µs**，
而配对中位差是 0.00~0.30 µs、p10/p90 ∓1.5 µs ⇒ **只有配对差可用**，cell 级读数一概不许引用。

用法：python -B build/devlab/wr/wr511_readab.py <run.txt> [...]
"""
import re
import statistics
import sys


def parse(path):
    rows = []
    cell = None
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            m = re.match(r"CELL fp16=(\d) n=(\d+)\s+m=(\d+)\s+K=(\d+)\s+fills=(\d+)\s+\|(.*)", line.strip())
            if m:
                cell = dict(fp16=int(m.group(1)), n=int(m.group(2)), m=int(m.group(3)),
                            K=int(m.group(4)), fills=int(m.group(5)))
                arms = dict(re.findall(r"d(\d+):\s*([\d.]+)", m.group(6)))
                cell["mn"] = {int(k): float(v) for k, v in arms.items()}
                for d, med in re.findall(r"d(\d+)-d0 med\s*([+-][\d.]+)", m.group(6)):
                    c = dict(cell); c["arm"] = int(d); c["save"] = float(med)
                    rows.append(c)
                continue
            if cell is None:
                continue
            for d, med in re.findall(r"d(\d+)-d0 med\s*([+-][\d.]+)", line):
                c = dict(cell)
                c["arm"] = int(d)
                c["save"] = float(med)      # 正 = 该臂比 d0 快多少 µs
                rows.append(c)
    return rows


for path in sys.argv[1:]:
    rows = parse(path)
    print("=== %s   (%d 条配对记录) ===" % (path, len(rows)))
    by = {}
    for r in rows:
        by.setdefault(r["arm"], []).append(r)
    for arm in sorted(by):
        rs = by[arm]
        saves = [r["save"] for r in rs]
        # 每个 cell 的 d0 最小值做分母，估百分比
        pct = []
        for r in rs:
            base = r["mn"].get(0)
            if base and base > 0:
                pct.append(100.0 * r["save"] / base)
        print("  bit%-2d (diag=%-2d)  n=%2d cell: 省中位 %+.2f µs  (min %+.2f / max %+.2f)  相对 d0 %+.1f%%"
              % (arm, arm, len(rs), statistics.median(saves), min(saves), max(saves),
                 statistics.median(pct) if pct else float("nan")))
        pos = sum(1 for s in saves if s > 0.3)
        neg = sum(1 for s in saves if s < -0.3)
        print("      更快(>0.3µs) %d 格 / 更慢(<-0.3µs) %d 格 / 噪声 %d 格" % (pos, neg, len(saves) - pos - neg))
