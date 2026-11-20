# -*- coding: utf-8 -*-
"""把 build/audit46/REPORT_template.md 里的 {{TABLE42}} 换成真实表格，输出 REPORT.md。只读缓存。"""
from fractions import Fraction
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
data = json.loads((ROOT / "build" / "shots_cache.json").read_text(encoding="utf-8"))

rows = []
for sid, rec in data.items():
    cases = rec.get("cases") or []
    c1 = cases[0] if len(cases) > 0 else {}
    c2 = cases[1] if len(cases) > 1 else {}
    rows.append((rec.get("fetched", ""), sid, rec.get("variant", "?"), c1, c2))
rows.sort(key=lambda r: r[0])

out = []
out.append("| # | 时间 | 变体 | sid(前8) | 用例1 | 用例2 prec | p×160 | p×75 | p×2400 |")
out.append("|---|---|---|---|---|---|---|---|---|")
for n, (fetched, sid, var, c1, c2) in enumerate(rows, 1):
    hhmm = fetched[11:16] if len(fetched) >= 16 else "?"
    s1 = "%s %s" % (c1.get("status", "?"), ("%.6g" % c1["prec"]) if c1.get("prec") is not None else "-")
    if c2.get("status") == "Skipped":
        s2 = "Skipped"
        x160 = x75 = x2400 = "-"
    else:
        p = c2.get("prec")
        s2 = "%.6g" % p
        x160 = "%d" % round(p * 160)
        x75 = ("%.4f" % (p * 75)) + ("" if abs(p * 75 - round(p * 75)) < 1e-6 else " ✗")
        x2400 = "%d" % round(p * 2400)
    out.append("| %d | %s | `%s` | `%s` | %s | **%s** | %s | %s | %s |" % (n, hhmm, var, sid[:8], s1, s2, x160, x75, x2400))

table = "\n".join(out)

tpl = (HERE / "REPORT_template.md").read_text(encoding="utf-8")
(HERE / "REPORT.md").write_text(tpl.replace("{{TABLE42}}", table), encoding="utf-8")

pairs = []
for fetched, sid, var, c1, c2 in rows:
    if c2.get("status") != "Skipped" and c2.get("prec") is not None:
        pairs.append((var, c2["prec"]))

bad75 = [v for v, p in pairs if abs(p * 75 - round(p * 75)) > 1e-6]
bad160 = [v for v, p in pairs if abs(p * 160 - round(p * 160)) > 1e-6]
vals = sorted({Fraction(p).limit_denominator(10**7) for _, p in pairs})
diffs = [vals[i + 1] - vals[i] for i in range(len(vals) - 1)]
print("case2 记录数 =", len(pairs))
print("不在 1/75 网格上 =", len(bad75), bad75)
print("不在 1/160 网格上 =", len(bad160))
print("不同读数 =", len(vals), " 最小正差 =", min(diffs), "=", float(min(diffs)))
print("写入 REPORT.md 字节数 =", (HERE / "REPORT.md").stat().st_size)
