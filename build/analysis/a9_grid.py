# -*- coding: utf-8 -*-
"""A9 (Q4): precision_ratio 的网格（分母 E）是否恒定。
样本来源：
  S1 data/rank_<radius>.json        32 队 × 8 用例（每队取最高分提交）
  S2 build/api/p_api_problems_..._ranking.json  20 队 × 8 用例（另一次抓取）
  S3 build/api/p_api_submissions_6afae52e*.json  我自己的 1 次提交（8 槽，多数 Skipped）
判据：对每个用例，求最小的 N 使所有 non-1.0 的 precision 都满足 precision*N ∈ ℤ。
      N 若存在且不大，则 E（输出元素数 = 2·M·K）= N 或 N 的约数 ⇒ 规模固定。
"""
import json, os, math
from fractions import Fraction

ROOT = r"D:\cann_gcc_2026_mfg"
OUT = os.path.join(ROOT, "build", "analysis", "a9_grid.txt")
buf = []
def P(*a): buf.append(" ".join(str(x) for x in a))

# ---------- 收集 ----------
samples = []   # (source, team, case_label, precision, time, status, subId)
LAB = {}

def add_rank(fn, srcname):
    d = json.load(open(fn, encoding="utf-8"))
    tcs = d.get("testcases") or []
    ids = [t["id"] for t in tcs]
    lab = [t.get("label") or f"TP{i+1}" for i, t in enumerate(tcs)]
    for t, l in zip(ids, lab):
        LAB[t] = l
    n = 0
    for r in d.get("rows") or []:
        team = ((r.get("team") or {}).get("team_name") or (r.get("user") or {}).get("nickname")
                or (r.get("name")))
        sid = r.get("submission_id") or r.get("submissionId")
        for res in r.get("result") or []:
            cid = res.get("testcase_id")
            if cid not in Lab_ids:
                continue
            samples.append((srcname, team, LAB[cid], res.get("precision_ratio"),
                            res.get("time"), res.get("testcase_status"), sid))
            n += 1
    return len(d.get("rows") or []), n

# radius 的 8 个用例 id（用于过滤）
rad = json.load(open(os.path.join(ROOT, "data", "rank_6af1ca066bd0f9be379a6c84.json"), encoding="utf-8"))
Lab_ids = {t["id"] for t in rad["testcases"]}
P("radius 用例 id:", sorted(Lab_ids))
P("")

for fn, s in [("data/rank_6af1ca066bd0f9be379a6c84.json", "rank32"),
              (r"build/api/p_api_problems_6af1ca066bd0f9be379a6c84_ranking.json", "rank20")]:
    rows, n = add_rank(os.path.join(ROOT, fn), s)
    P(f"载入 {s}: rows={rows} result 条目={n}")
P("")

# ---------- 逐用例网格 ----------
P("=" * 112)
P("① 逐用例：所有 non-1.0 的 precision_ratio 落在多细的网格上")
P("=" * 112)
P(f"{'用例':6s} {'样本':>4s} {'=1.0':>5s} {'<1.0':>5s} {'不同取值':>6s}  最小分母 N   N 的分解   全在 1/160? 全在 1/4800?")
bycase = {}
for src, team, lab, p, t, st, sid in samples:
    if p is None:
        continue
    bycase.setdefault(lab, []).append(p)

def min_denom(vals, tol=1e-9, cap=200000):
    for N in range(1, cap + 1):
        if all(abs(v * N - round(v * N)) < tol for v in vals):
            return N
    return None

def factor(n):
    if n is None: return "-"
    f, d = [], 2
    m = n
    while d * d <= m:
        while m % d == 0:
            f.append(d); m //= d
        d += 1
    if m > 1: f.append(m)
    from collections import Counter
    c = Counter(f)
    return "·".join(f"{k}^{v}" if v > 1 else f"{k}" for k, v in sorted(c.items()))

for lab in sorted(bycase, key=lambda x: int(x[2:])):
    vals = bycase[lab]
    lt = [v for v in vals if v < 1.0 - 1e-12]
    N = min_denom(lt) if lt else None
    ok160 = all(abs(v * 160 - round(v * 160)) < 1e-9 for v in lt) if lt else True
    ok4800 = all(abs(v * 4800 - round(v * 4800)) < 1e-9 for v in lt) if lt else True
    P(f"{lab:6s} {len(vals):4d} {len(vals)-len(lt):5d} {len(lt):5d} {len(set(round(v,12) for v in vals)):6d}  "
      f"{str(N):>8s}  {factor(N):12s}  {str(ok160):11s} {str(ok4800)}")

P("")
P("=" * 112)
P("② 全局：把 radius 全部 non-1.0 的 precision 合在一起求最小分母")
P("=" * 112)
allv = [p for _, _, _, p, _, _, _ in samples if p is not None and p < 1.0 - 1e-12]
N = min_denom(allv)
P(f"样本数 {len(allv)}，不同取值 {len(set(round(v,12) for v in allv))}，全局最小分母 N = {N} = {factor(N)}")
P(f"1/160 网格: {all(abs(v*160-round(v*160))<1e-9 for v in allv)}")
P(f"1/4800 网格: {all(abs(v*4800-round(v*4800))<1e-9 for v in allv)}")
P("")
P("非 1.0 的取值（去重、按出现次数）：")
from collections import Counter
c = Counter(round(v, 12) for v in allv)
for v, k in sorted(c.items(), key=lambda x: -x[1]):
    P(f"  {v:<20.12f} ×{k:<3d}  ×4800={v*4800:10.4f}  ×160={v*160:9.4f}  = {Fraction(v).limit_denominator(100000)}")

# ---------- 我自己的读数 ----------
P("")
P("=" * 112)
P("③ 我自己提交的 precision 读数（原始 API result[]）")
P("=" * 112)
import glob as g
for fn in sorted(g.glob(os.path.join(ROOT, "build", "api", "p_api_submissions_6afa[0-9a-f]*.json"))):
    try:
        d = json.load(open(fn, encoding="utf-8"))
    except Exception as e:
        P(f"--- {os.path.basename(fn)}  非 JSON（{type(e).__name__}），跳过 ---")
        continue
    P(f"--- {os.path.basename(fn)}  status={d.get('status')} create={d.get('create_time')} ---")
    P(f"    keys={sorted(d.keys())}")
    res = d.get("result")
    if not res:
        P("    (no result)"); continue
    for i, r in enumerate(res):
        P(f"    [{i}] tc={str(r.get('testcase_id'))[:26]} time={r.get('time')} "
          f"prec={r.get('precision_ratio')} status={r.get('testcase_status')} "
          f"score={r.get('score')} "
          + ("  ×4800=" + f"{(r.get('precision_ratio') or 0)*4800:.6f}" if r.get('precision_ratio') else ""))
    P(f"    score={d.get('score')} tbest={d.get('tbest')}")

open(OUT, "w", encoding="utf-8", newline="\n").write("\n".join(buf) + "\n")
print("wrote", OUT)
