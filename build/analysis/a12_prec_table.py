# -*- coding: utf-8 -*-
"""A12 (Q1/Q4 收口): 按 (队伍, 用例) 去重后的 precision 全表 + 跨队同值统计。
rank_*.json 与 ranking.json 有 20 队重叠，必须先按队伍去重，否则计数虚高。
"""
import json, os
from collections import defaultdict, Counter

ROOT = r"D:\cann_gcc_2026_mfg"
OUT = os.path.join(ROOT, "build", "analysis", "a12_prec_table.txt")
buf = []
def P(*a): buf.append(" ".join(str(x) for x in a))

rad = json.load(open(os.path.join(ROOT, "data", "rank_6af1ca066bd0f9be379a6c84.json"), encoding="utf-8"))
lab = {t["id"]: (t.get("label") or f"TP{i+1}") for i, t in enumerate(rad["testcases"])}

# team -> case -> [(prec, time, sid, src)]
rec = defaultdict(lambda: defaultdict(list))
teams = {}
def load(fn, src):
    d = json.load(open(os.path.join(ROOT, fn), encoding="utf-8"))
    for r in d.get("rows") or []:
        t = r.get("team") or {}
        name = t.get("team_name") or (r.get("user") or {}).get("nickname") or str(r.get("_id"))
        teams[name] = (r.get("score"), (r.get("submission") or {}).get("create_time"))
        sid = r.get("submission_id") or r.get("submissionId")
        for res in r.get("result") or []:
            cid = res.get("testcase_id")
            if cid not in lab:
                continue
            rec[name][lab[cid]].append((res.get("precision_ratio"), res.get("time"),
                                        sid, src, res.get("testcase_status")))

load("data/rank_6af1ca066bd0f9be379a6c84.json", "rank32")
load(r"build/api/p_api_problems_6af1ca066bd0f9be379a6c84_ranking.json", "rank20")

P(f"去重后队伍数: {len(rec)}")
P("")
P("=" * 118)
P("① 每个用例的 precision 值分布（按队伍去重；同队两帧一致则记一次）")
P("=" * 118)
for L in [f"TP{i}" for i in range(1, 9)]:
    vals = []
    for tm in rec:
        for p, t, sid, src, st in rec[tm].get(L, []):
            if p is not None:
                vals.append(round(p, 12))
                break
    c = Counter(vals)
    mult = {v: k for k, v in [(k, v) for k, v in c.items()]}
    P(f"{L}: n={len(vals)}  =1.0 {c.get(1.0,0)}  =0 {c.get(0.0,0)}  其它 {len(vals)-c.get(1.0,0)-c.get(0.0,0)}")
    for v, k in sorted(c.items(), key=lambda x: -x[1]):
        if v in (0.0, 1.0):
            continue
        P(f"      {v:<18.12f} ×{k:<2d}  ×4800={v*4800:9.3f}")

P("")
P("=" * 118)
P("② TP1 的每个非平凡 precision 对应哪些队伍（不同队伍 = 独立提交）")
P("=" * 118)
m = defaultdict(list)
for tm in rec:
    e = rec[tm].get("TP1") or []
    if not e:
        continue
    p, t, sid, src, st = e[0]
    if p is None:
        continue
    m[round(p, 12)].append((tm, t, sid, st, (teams[tm] or (None, None))[1]))
for v in sorted(m, key=lambda x: -len(m[x])):
    if v in (0.0, 1.0):
        continue
    P(f"  precision={v:.12f}  ×{len(m[v])} 个队")
    for tm, t, sid, st, ct in m[v]:
        P(f"      {tm[:26]:26s} time={str(t):<10s} sid={str(sid)[:12]} {st} create={ct}")

P("")
P("=" * 118)
P("③ 跨队同值汇总（同一 precision 值出现在 >=2 个不同队伍、且是不同提交）")
P("=" * 118)
allmap = defaultdict(set)
for tm in rec:
    for L in [f"TP{i}" for i in range(1, 9)]:
        e = rec[tm].get(L) or []
        if e and e[0][0] is not None and e[0][0] not in (0.0, 1.0):
            allmap[round(e[0][0], 12)].add((tm, e[0][2]))
n_multi = 0
for v, s in sorted(allmap.items(), key=lambda x: -len(x[1])):
    if len(s) >= 2:
        n_multi += 1
        P(f"  {v:<18.12f} ×{len(s)}   {sorted(x[0][:14] for x in s)}")
P(f"  ⇒ 出现在 >=2 支不同队伍上的 precision 取值个数 = {n_multi}")

open(OUT, "w", encoding="utf-8", newline="\n").write("\n".join(buf) + "\n")
print("wrote", OUT)
