# -*- coding: utf-8 -*-
"""cellrank/topo_pick —— 在 topo_sweep 的结果上做**联合筛选**。

真机给了两个独立锚点（LEDGER §04:42 空探针反演）：
    v115 后缀窗 fill ≈ 22 / 查询      golden fill ≈ 14.6 / 查询
只有同时对上这两个数的批拓扑才可能是用例 2 的真拓扑。
在这类拓扑上，再看 9 个「单批 agree=1.0」的候选格落在哪个 agree 区间。
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ATTR = ["full-attr-global-scan", "full-attrlocal-global-scan",
        "full-attrlocal-local-scan", "closed-attr-global-scan",
        "closed-attrlocal-global-scan", "closed-attrlocal-local-scan",
        "suffix-attr-global-scan", "suffix-attrlocal-global-scan",
        "suffix-attrlocal-local-scan"]
GOLD = "closed-attr-global-scan"


def main():
    d = json.load(open(os.path.join(HERE, "topo_sweep.json"), encoding="utf-8"))
    rows = d["rows"]
    print("拓扑总数 %d；填充目标 fS=22.0 fC=14.6" % len(rows))

    def sel(fs_lo, fs_hi, fc_lo, fc_hi):
        return [r for r in rows
                if fs_lo <= r["fill_suffix"] <= fs_hi
                and fc_lo <= r["fill_closed"] <= fc_hi]

    for (fsl, fsh, fcl, fch) in [(21.0, 23.0, 13.6, 15.6),
                                 (19.5, 24.5, 12.8, 16.4),
                                 (18.0, 26.0, 12.0, 17.5)]:
        sub = sel(fsl, fsh, fcl, fch)
        print("\n=== 联合筛：fS∈[%.1f,%.1f] fC∈[%.1f,%.1f] ⇒ %d 个拓扑 ==="
              % (fsl, fsh, fcl, fch, len(sub)))
        sub.sort(key=lambda r: r["agree"][GOLD])
        for r in sub:
            inband = 0.52 <= r["agree"][GOLD] <= 0.70
            print("  %-4s bx=%d by=%d ex=%d ey=%d r=%.2f fS=%4.1f fC=%4.1f | "
                  "closed-attr-g=%.4f%s  closed-attrl-g=%.4f  "
                  "suffix-attr-g=%.4f"
                  % (r["variant"], r["bx"], r["by"], r["ex"], r["ey"], r["r"],
                     r["fill_suffix"], r["fill_closed"], r["agree"][GOLD],
                     "  <<< IN BAND" if inband else "",
                     r["agree"]["closed-attrlocal-global-scan"],
                     r["agree"]["suffix-attr-global-scan"]))
        if sub:
            ags = [r["agree"][GOLD] for r in sub]
            print("  closed-attr-global-scan agree 区间 = [%.4f, %.4f]；"
                  "落在 0.52-0.70 的拓扑 %d 个"
                  % (min(ags), max(ags),
                     sum(1 for a in ags if 0.52 <= a <= 0.70)))
            # 其余候选格在同一批拓扑上的区间
            print("  同一批拓扑上各候选格的 agree 区间：")
            for nm in ATTR:
                a = [r["agree"][nm] for r in sub]
                nb = sum(1 for x in a if 0.52 <= x <= 0.70)
                print("    %-34s [%.4f, %.4f]  在带内 %d/%d"
                      % (nm, min(a), max(a), nb, len(a)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
