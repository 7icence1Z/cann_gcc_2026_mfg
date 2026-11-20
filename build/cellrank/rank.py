# -*- coding: utf-8 -*-
"""cellrank/rank —— 按 lead 修订后的判据排序 47 格，打印最终表。"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
BAND = (0.39, 0.70)
CORE = (0.55, 0.65)
WATCH = ["closed-attr-global-scan", "closed-attrlocal-global-scan",
         "suffix-attr-global-scan"]


def main():
    a2 = json.load(open(os.path.join(HERE, "agreement2.json"), encoding="utf-8"))
    ta = json.load(open(os.path.join(HERE, "topo_all.json"), encoding="utf-8"))
    rows = a2["rows"]
    pc = ta["per_cell"]
    by_name = {r["name"]: r for r in rows}

    for r in rows:
        t = pc[r["name"]]
        r["t_amin"] = t["amin"]
        r["t_amax"] = t["amax"]
        r["t_amean"] = t["amean"]
        r["t_band"] = t["n_band"]
        r["t_core"] = t["n_core"]
        r["t_ntopo"] = t["n_topo"]
        r["t_fill"] = t["fill"]
        r["t_below05"] = t["n_below_05"]
        # (i) 硬筛子：单批逐位一致（否则用例 1 必挂）
        r["ok_i"] = abs(r["single"] - 1.0) < 1e-12
        # (ii) 多批 agree 必须能在填充数自洽的拓扑集合里落进 [0.39,0.70]
        r["ok_ii"] = r["t_band"] > 0
        r["ok_both"] = r["ok_i"] and r["ok_ii"]

    def key(r):
        return (0 if r["ok_both"] else 1 if r["ok_i"] else 2,
                -r["t_core"], -r["t_band"],
                abs(r["t_fill"] - 14.6), r["name"])

    rows.sort(key=key)
    print("判据(i)单批agree==1.0  判据(ii)多批agree在[%.2f,%.2f]内(填充自洽拓扑集合, %d 个拓扑)"
          % (BAND[0], BAND[1], ta["n_topo"]))
    print("")
    hdr = ("%-34s %7s %7s %7s %8s %7s %7s %5s %5s"
           % ("cell", "single", "brd", "cal", "topo区间", "fill", "带内", "筛选", "BOTH"))
    print(hdr)
    print("-" * len(hdr))
    for r in rows:
        mk = "*" if r["name"] in WATCH else " "
        print("%s%-33s %7.5f %7.5f %7.5f  %5.3f-%.3f %7.2f %5s %5s %5s"
              % (mk, r["name"], r["single"], r["multi_broad"], r["multi_cal"],
                 r["t_amin"], r["t_amax"], r["t_fill"],
                 "%d/%d" % (r["t_band"], r["t_ntopo"]),
                 "OK" if r["ok_i"] else "淘汰",
                 "YES" if r["ok_both"] else "-"))
    print("\n(#) 满足两条判据的格: %d 个"
          % sum(1 for r in rows if r["ok_both"]))
    print("   其中单批淘汰的格 %d 个（单批 agree < 1.0 ⇒ 用例 1 必挂，直接排除）"
          % sum(1 for r in rows if not r["ok_i"]))
    print("\n=== 三个 WATCH 行（lead 指定单独标注）===")
    for nm in WATCH:
        r = by_name[nm]
        print("  %-34s single=%.5f  broad=%.5f  cal=%.5f  topo=[%.3f,%.3f] "
              "带内 %d/%d  fill=%.2f"
              % (nm, r["single"], r["multi_broad"], r["multi_cal"],
                 r["t_amin"], r["t_amax"], r["t_band"], r["t_ntopo"], r["t_fill"]))
        print("      判据(i)=%s 判据(ii)=%s ⇒ %s"
              % ("满足" if r["ok_i"] else "不满足",
                 "满足" if r["ok_ii"] else "不满足",
                 "保留" if r["ok_both"] else "排除"))
    print("\n=== 单批 agree == 1.0 的 9 个幸存格（按「贴近 0.55-0.65」排序）===")
    surv = [r for r in rows if r["ok_i"]]
    surv.sort(key=lambda r: (-r["t_core"], -r["t_band"],
                             abs(r["t_fill"] - 14.6)))
    for r in surv:
        print("  %-34s topo=[%.3f,%.3f] mean=%.4f 带内 %d/%d 核心带 %d/%d "
              "fill=%.2f  <0.5 的拓扑 %d/%d"
              % (r["name"], r["t_amin"], r["t_amax"], r["t_amean"],
                 r["t_band"], r["t_ntopo"], r["t_core"], r["t_ntopo"],
                 r["t_fill"], r["t_below05"], r["t_ntopo"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
