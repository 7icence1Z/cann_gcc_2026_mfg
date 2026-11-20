# -*- coding: utf-8 -*-
"""A7: 用 12 个全量快照做逐队逐用例耗时分析（Q1/Q2 的第一手证据）。"""
import json, os, time

ROOT = r"D:\cann_gcc_2026_mfg"
SER = os.path.join(ROOT, "build", "analysis", "hist", "radius_series.json")
OUT = os.path.join(ROOT, "build", "analysis", "a7_series.txt")
buf = []
def P(*a): buf.append(" ".join(str(x) for x in a))
def ts(ms): return time.strftime("%m-%d %H:%M:%S", time.localtime(ms / 1000))

snaps = json.load(open(SER, encoding="utf-8"))
P(f"快照 {len(snaps)} 个: {ts(snaps[0]['capturedAt'])} .. {ts(snaps[-1]['capturedAt'])}")
P("")
labels = [t["label"] for t in snaps[0]["testcases"]]
ids = [t["id"] for t in snaps[0]["testcases"]]
P("用例顺序:", list(zip(labels, ids)))
P("")

# 快照概览
P("=" * 120)
P("① 快照概览：capturedAt / total / rows / 各用例 tbest / 榜首 subId")
P("=" * 120)
P(f"{'#':>2} {'capturedAt':19s} {'rows':>4} {'tbest TP1..TP8':60s} {'leader subId':16s}")
prev_tb = None
for i, s in enumerate(snaps):
    tb = [t["tbest"] for t in s["testcases"]]
    rows = s.get("rows") or []
    ldr = max(rows, key=lambda r: r.get("score") or 0) if rows else {}
    P(f"{i:2d} {ts(s['capturedAt']):19s} {len(rows):4d} "
      + " ".join(f"{v:.4f}" if v is not None else "   -   " for v in tb)
      + f"  {str(ldr.get('submissionId'))[:14]}")
    if prev_tb is not None:
        ups = [(labels[j], prev_tb[j], tb[j]) for j in range(len(tb))
               if prev_tb[j] is not None and tb[j] is not None and tb[j] > prev_tb[j] + 1e-12]
        dns = [(labels[j], prev_tb[j], tb[j]) for j in range(len(tb))
               if prev_tb[j] is not None and tb[j] is not None and tb[j] < prev_tb[j] - 1e-12]
        if ups:
            P("      *** tbest 回升(变慢): " + "; ".join(f"{a} {b:.4f}->{c:.4f} (+{(c/b-1)*100:.2f}%)" for a, b, c in ups))
        if dns:
            P("      tbest 下降: " + "; ".join(f"{a} {b:.4f}->{c:.4f} ({(c/b-1)*100:+.2f}%)" for a, b, c in dns))
    prev_tb = tb

# 逐队逐用例时间序列
P("")
P("=" * 120)
P("② 逐队逐用例 time 序列：只列“至少出现过一次变化”的格子（team × case）")
P("=" * 120)
have = {}
for i, s in enumerate(snaps):
    for r in s.get("rows") or []:
        tid = r["id"]
        for j, cid in enumerate(ids):
            v = (r.get("times") or {}).get(cid)
            have.setdefault((tid, r.get("name"), cid), []).append((i, v, r.get("submissionId")))

changed = []
for (tid, name, cid), seq in have.items():
    vals = [v for _, v, _ in seq if v is not None]
    if len(vals) >= 2 and (max(vals) - min(vals)) > 1e-12:
        changed.append(((tid, name, cid), seq))
P(f"有变化的格子数: {len(changed)} / 总格子数 {len(have)}")
P("")
k = 0
for (tid, name, cid), seq in sorted(changed, key=lambda x: -max((v for _, v, _ in x[1] if v is not None), default=0)):
    lab = labels[ids.index(cid)]
    vals = [v for _, v, _ in seq if v is not None]
    lo, hi = min(vals), max(vals)
    subs = {s for _, _, s in seq if s}
    k += 1
    P(f"  [{k:3d}] {name:22s} {lab}: n={len(vals)} min={lo:.4f} max={hi:.4f} "
      f"spread={(hi/lo-1)*100:+.2f}%  不同subId={len(subs)}")
    line = []
    for i, v, sid in seq:
        line.append(f"{i}:{v:.4f}" if v is not None else f"{i}:-")
    P("        " + "  ".join(line))

# 同一 subId 跨快照是否恒定？
P("")
P("=" * 120)
P("③ 同一 (team, submissionId, case) 在不同快照里 time 是否恒定（存储值 vs 现场重测）")
P("=" * 120)
bysub = {}
for i, s in enumerate(snaps):
    for r in s.get("rows") or []:
        sid = r.get("submissionId")
        for cid in ids:
            v = (r.get("times") or {}).get(cid)
            if v is not None:
                bysub.setdefault((r["id"], sid, cid), []).append((i, v))
viol = 0
for (tid, sid, cid), seq in bysub.items():
    vals = {round(v, 9) for _, v in seq}
    if len(vals) > 1:
        viol += 1
        P(f"  VIOLATION team={sid} case={labels[ids.index(cid)]} vals={[v for _, v in seq]}")
P(f"  结论: 同一 submissionId 下的 time 取值种类 >1 的格子数 = {viol} / 共 {len(bysub)}")
P(f"  （0 ⇒ 榜单上的 time 是判题时一次性写入 DB 的存储值，不会随采样重测）")

# subId 变化时，同一队的 time 变化幅度
P("")
P("=" * 120)
P("④ submissionId 变化（= 该队重新提交）时的 time 变化幅度 —— 同一队伍、同一用例、不同提交")
P("=" * 120)
byteam = {}
for i, s in enumerate(snaps):
    for r in s.get("rows") or []:
        byteam.setdefault(r["id"], []).append((i, r))
P(f"{'队':22s} {'用例':5s} {'subId变化次数':>12} {'各次读数':40s}")
for tid, rs in byteam.items():
    name = rs[0][1].get("name")
    prev_sid = None
    for i, r in rs:
        sid = r.get("submissionId")
        if sid == prev_sid:
            continue
        prev_sid = sid
    # 逐用例列出 (subId, time)
    for j, cid in enumerate(ids):
        seq = []
        last = object()
        for i, r in rs:
            sid = r.get("submissionId")
            v = (r.get("times") or {}).get(cid)
            if v is None:
                continue
            if sid != last:
                seq.append((i, sid[:8] if sid else None, v))
                last = sid
        if len(seq) > 1:
            P(f"{name:22s} {labels[j]:5s} {len(seq):12d} " +
              " -> ".join(f"{v:.4f}({s})" for _, s, v in seq))

open(OUT, "w", encoding="utf-8", newline="\n").write("\n".join(buf) + "\n")
print("wrote", OUT)
