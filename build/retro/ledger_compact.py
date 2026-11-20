# -*- coding: utf-8 -*-
"""从 build/shotlog.tsv 生成复盘用的紧凑台账（只读，不改任何东西）。

输出：
  build/retro/ledger_compact.tsv   —— 82 行，炮号 / 时间 / 包名 / 用例1 / 用例2
  追加一段统计到 build/retro/ledger_stats.txt
"""

import io
import os
import re
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SRC = os.path.join(ROOT, "build", "shotlog.tsv")


def main():
    rows = []
    with io.open(SRC, encoding="utf-8", newline="") as f:
        header = f.readline()
        for line in f:
            line = line.rstrip("\n").rstrip("\r")
            if not line.strip():
                continue
            parts = line.split("\t")
            while len(parts) < 6:
                parts.append("")
            rows.append(parts[:6])
    out = ["no\ttime\tvariant\tsid\tcase1\tcase2"]
    for i, r in enumerate(rows, 1):
        out.append("%d\t%s\t%s\t%s\t%s\t%s" % (i, r[0], r[1], r[2], r[3], r[4]))

    with io.open(os.path.join(HERE, "ledger_compact.tsv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out) + "\n")

    # 统计
    stats = []
    stats.append("总炮数 = %d" % len(rows))
    days = {}
    for r in rows:
        d = r[0].split(" ")[0].split("T")[0] if " " in r[0] or "T" in r[0] else r[0][:8]
        days[d] = days.get(d, 0) + 1
    stats.append("按日期：" + "，".join("%s = %d" % (k, v) for k, v in sorted(days.items())))

    def case2_val(r):
        m = re.search(r"([01]\.\d+|0\.\d+|[01])", r[4])
        return float(m.group(1)) if m else None

    vals = [(i + 1, r[1], case2_val(r)) for i, r in enumerate(rows)]
    good = [(i, v, p) for i, v, p in vals if p is not None]
    good.sort(key=lambda t: -t[2])
    stats.append("用例 2 读数最高的 12 炮：")
    for i, v, p in good[:12]:
        stats.append("  #%-3d %-18s %.6g" % (i, v, p))
    stats.append("用例 2 = 1.0 的炮数 = %d" % sum(1 for _, _, p in good if p == 1.0))
    stats.append("用例 2 读数 == 0 的炮：%s" %
                 ", ".join("#%d %s" % (i, v) for i, v, p in good if p == 0.0))
    stats.append("用例 1 非 Pass 的炮：%s" %
                 ", ".join("#%d %s(%s)" % (i, r[1], r[3]) for i, r in enumerate(rows, 1)
                           if "Pass" not in r[3]))
    with io.open(os.path.join(HERE, "ledger_stats.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(stats) + "\n")
    print("\n".join(stats))
    return 0


if __name__ == "__main__":
    sys.exit(main())
