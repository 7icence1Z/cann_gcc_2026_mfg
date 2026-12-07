# -*- coding: utf-8 -*-
"""按行号导出 note 视图（本报告的证据取证工具）。

用法:  python -B build\\revive-ledger\\show_row.py 395 399 401
输出:  build\\revive-ledger\\_show_row.txt
"""
import csv
import io
import os
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HERE = os.path.dirname(os.path.abspath(__file__))
rows = {int(r["line_no"]): r for r in csv.DictReader(io.open(os.path.join(HERE, "ledger.csv"), encoding="utf-8", newline=""))}
WANT = [int(x) for x in (sys.argv[1:] or [])]
N = 620
o = []
for ln in WANT:
    r = rows.get(ln)
    if not r:
        o.append("L%s MISSING" % ln)
        continue
    ts = " / ".join((r["t%d" % i] or "-") for i in range(1, 9))
    o.append("=== L%s %s %s [%s] %s" % (ln, r["time"], r["variant"], r["verdict"], ts))
    o.append("   note: " + r["note"][:N].replace("\n", " "))
    o.append("")
io.open(os.path.join(HERE, "_show_row.txt"), "w", encoding="utf-8", newline="\n").write("\n".join(o) + "\n")
print("ok")
