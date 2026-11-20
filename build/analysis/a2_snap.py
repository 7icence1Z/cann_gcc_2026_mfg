# -*- coding: utf-8 -*-
"""A2: 深挖 data/hist/tbest.json 的 snapshot 结构（每队逐用例耗时是否存在）。"""
import json, os

ROOT = r"D:\cann_gcc_2026_mfg"
OUT = os.path.join(ROOT, "build", "analysis", "a2_snap.txt")
buf = []
def P(*a): buf.append(" ".join(str(x) for x in a))

d = json.load(open(os.path.join(ROOT, "data", "hist", "tbest.json"), encoding="utf-8"))
hist = d["history"]
mons = d["monitors"]

# 每个 monitor 的 snapshot 数
P("=" * 110); P("history: 每题快照数"); P("=" * 110)
for mid, h in hist.items():
    m = mons[mid]
    sh = h["snaps"][0]
    P(f"  aw#{m.get('problemNumber')} {m.get('problem'):22s} n={h['n']:4d} pages={h['pages']} "
      f"snapKeys={sorted(sh.keys())}")

RAD = "b5e16059-73cf-494b-bfa6-17a87472d9ea"
h = hist[RAD]
snaps = h["snaps"]
P("")
P("=" * 110); P(f"radius monitor {RAD}: {len(snaps)} 快照"); P("=" * 110)
s = snaps[0]
P("snapshot 顶层字段:")
for k, v in s.items():
    if isinstance(v, (list, dict)):
        P(f"  {k}: {type(v).__name__}({len(v)})  sample={json.dumps(v, ensure_ascii=False)[:520]}")
    else:
        P(f"  {k}: {v!r}")
P("")
P("--- testcases[0] 全字段 ---")
P(json.dumps(s["testcases"][0], ensure_ascii=False, indent=1)[:2000])
P("")
P("--- 有没有 rows? ---", "rows" in s)
if "rows" in s:
    P("rows n =", len(s["rows"]))
    P(json.dumps(s["rows"][0], ensure_ascii=False, indent=1)[:2500])
P("")
P("--- 所有 snapshot 的 (capturedAt, keys, n_testcases, n_rows) ---")
for i, ss in enumerate(snaps):
    rows = ss.get("rows")
    P(f"  [{i:3d}] capturedAt={ss.get('capturedAt')} keys={sorted(ss.keys())} "
      f"tc={len(ss.get('testcases') or [])} rows={len(rows) if rows is not None else 'NONE'} "
      f"subs={ss.get('submissions') if not isinstance(ss.get('submissions'), list) else len(ss.get('submissions'))}")

open(OUT, "w", encoding="utf-8", newline="\n").write("\n".join(buf) + "\n")
print("wrote", OUT)
