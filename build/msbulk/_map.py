# -*- coding: utf-8 -*-
"""从 abdir/abtime 两份日志里抽出「arm / fx / rdim / shape / median」全表。
用途：v604 结案时反查「攒批到底在哪些形状上生效」的激活区（只读日志，不碰设备）。"""
import io
import re

rows = []
for fn in ("build/msbulk/abdir.log", "build/msbulk/abtime.log"):
    cur = None
    sh = ""
    for ln in io.open(fn, encoding="utf-8", errors="replace").read().splitlines():
        m = re.match(r"RUN arm=(\w+) fx=(\S+) rdim=(\S+)", ln)
        if m:
            cur = (m.group(1), m.group(2), m.group(3))
            sh = ""
            continue
        s = re.match(r"shape (.*)$", ln)
        if s:
            sh = s.group(1)
            continue
        q = re.search(r"median=([\d.]+)", ln)
        if q and cur:
            rows.append((cur[0], cur[1], cur[2], sh, float(q.group(1))))

# 关键量：n / K / D / bx / by 从 shape 串里再抽一遍，便于按激活区排序
def field(s, key):
    m = re.search(key + r"=(\S+)", s)
    return m.group(1) if m else "?"

print("arm fx rdim median n K D bx by")
for arm, fx, rdim, sh, med in rows:
    print("%-1s %-10s %-3s %9.2f  n=%-6s K=%-4s D=%s bx=%s by=%s"
          % (arm, fx, rdim, med, field(sh, "n"), field(sh, "K"),
             field(sh, "D"), field(sh, "bx"), field(sh, "by")))

# 配对：同 (fx, rdim) 的 A/B
pair = {}
for arm, fx, rdim, sh, med in rows:
    pair.setdefault((fx, rdim), {}).setdefault(arm, []).append(med)
print("\n=== A/B 配对（中位数）===")
for (fx, rdim), d in sorted(pair.items()):
    if "A" in d and "B" in d:
        a = sorted(d["A"])[len(d["A"]) // 2]
        b = sorted(d["B"])[len(d["B"]) // 2]
        print("%-10s rdim=%-4s A=%9.2f B=%9.2f  %+.1f%%"
              % (fx, rdim, a, b, (b / a - 1.0) * 100.0))
