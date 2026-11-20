# -*- coding: utf-8 -*-
"""A8 (Q3 硬判据): 全 16 题的 tbest 时间序列单调性检查。
数据: data/hist/tbest.json 的 history[*].snaps[*].tc[] = 逐用例 tbest 压缩序列。
另外叠加: build/analysis/hist/radius_series.json 的 12 个全量快照（含 testcases[].tbest）。
"""
import json, os, time

ROOT = r"D:\cann_gcc_2026_mfg"
OUT = os.path.join(ROOT, "build", "analysis", "a8_tbest_mono.txt")
buf = []
def P(*a): buf.append(" ".join(str(x) for x in a))
def ts(ms): return time.strftime("%m-%d %H:%M", time.localtime(ms / 1000))

d = json.load(open(os.path.join(ROOT, "data", "hist", "tbest.json"), encoding="utf-8"))
hist, mons = d["history"], d["monitors"]

P("=" * 118)
P("Q3 硬判据：tbest（历史最快）是否出现过『回升』= 变慢")
P("数据源: data/hist/tbest.json  history[*].snaps[*].tc[{l,v}]（v 为该用例该时刻的官方 tbest，单位 µs）")
P("=" * 118)
P(f"{'题(aw#+op)':26s} {'用例':5s} {'采样数':>5s} {'有效':>5s} {'下降':>4s} {'回升':>4s} 首→末 / 最大一次回升")
P("-" * 118)

tot_up = 0
tot_dn = 0
up_list = []
for mid, h in hist.items():
    m = mons[mid]
    snaps = sorted(h["snaps"], key=lambda s: s["capturedAt"])
    ncase = len(snaps[0]["tc"])
    for j in range(ncase):
        lab = snaps[0]["tc"][j]["l"]
        ser = []
        for s in snaps:
            tc = s["tc"]
            if j < len(tc) and tc[j].get("l") == lab:
                ser.append((s["capturedAt"], tc[j].get("v")))
        vals = [(t, v) for t, v in ser if v is not None]
        dn = up = 0
        worst = None
        prev = None
        for t, v in vals:
            if prev is not None:
                if v < prev - 1e-12:
                    dn += 1
                elif v > prev + 1e-12:
                    up += 1
                    r = v / prev - 1
                    if worst is None or r > worst[0]:
                        worst = (r, prev, v, t)
            prev = v
        tot_up += up
        tot_dn += dn
        if up:
            up_list.append((m.get("problemNumber"), m.get("problem"), lab, up, worst))
        first = vals[0][1] if vals else None
        last = vals[-1][1] if vals else None
        mark = "  <<< 回升" if up else ""
        pn = m.get("problemNumber")
        pns = f"aw#{pn:<2d}" if pn is not None else "aw#-- "
        pname = str(m.get("problem"))
        if first is None:
            P(f"{pns} {pname:22s} {lab:5s} {len(ser):5d} {len(vals):5d} "
              f"{dn:4d} {up:4d}  (全程 null)" + mark)
            continue
        P(f"{pns} {pname:22s} {lab:5s} {len(ser):5d} {len(vals):5d} "
          f"{dn:4d} {up:4d} {first:>10.4f}->{last:<10.4f}"
          + (f" 最大回升 +{worst[0]*100:.3f}% ({worst[1]:.4f}->{worst[2]:.4f} @{ts(worst[3])})" if worst else "")
          + mark)

P("-" * 118)
P(f"合计: 下降事件 {tot_dn} 次，回升事件 {tot_up} 次")
P("")
if up_list:
    P("!! 有回升的 (题, 用例)：")
    for x in up_list:
        P("   ", x)
else:
    P("结论: 在 16 题 × 8 用例 × 全部已存快照里，tbest 从未回升过一次（严格单调不增）。")

# radius 12 个全量快照再核一遍
P("")
P("=" * 118)
P("补充：radius 的 12 个全量快照（13:10–19:48，build/analysis/hist/radius_series.json）")
P("=" * 118)
ser = json.load(open(os.path.join(ROOT, "build", "analysis", "hist", "radius_series.json"), encoding="utf-8"))
labels = [t["label"] for t in ser[0]["testcases"]]
prev = None
ups = dns = 0
for s in ser:
    tb = [t["tbest"] for t in s["testcases"]]
    if prev is not None:
        for j, lab in enumerate(labels):
            if prev[j] is not None and tb[j] is not None:
                if tb[j] < prev[j] - 1e-12:
                    dns += 1
                elif tb[j] > prev[j] + 1e-12:
                    ups += 1
                    P(f"  回升 {ts(s['capturedAt'])} {lab} {prev[j]:.4f}->{tb[j]:.4f} (+{(tb[j]/prev[j]-1)*100:.3f}%)")
    prev = tb
P(f"  12 快照内：下降 {dns} 次，回升 {ups} 次")

open(OUT, "w", encoding="utf-8", newline="\n").write("\n".join(buf) + "\n")
print("wrote", OUT)
