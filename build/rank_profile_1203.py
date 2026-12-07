# -*- coding: utf-8 -*-
"""把 data/rank_<我们的题>.json 的 51 行挖成"逐格人类最好 + 每行按现行 tbest 重算"。

用途：回答"同一道题、同一台机器上，别人做到过什么"，而不是"离 tbest 多远"。
输出纯文本表；不写任何既有文件。
"""
import json
import math
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
F = ROOT / "data" / "rank_6af1ca066bd0f9be379a6c84.json"

# 现行 tbest（2026-12-03 20:0x，来自 build/_read_shot.py 的当场打印）
TBEST = [5.130, 4.460, 31.128, 80.106, 60.555, 31.061, 5.197, 4.660]
# 我们现行最好（v2335-us4-fma，sid 6b11536185ad43bbe080b535，38.83）
OURS = [7.170, 6.683, 64.311, 422.002, 196.424, 187.501, 7.177, 6.917]
LN15 = math.log(1.5)


def score(t, tb):
    if t is None or tb is None or t <= 0:
        return None
    r = t / tb
    if r <= 1.0:
        return 100.0
    return 100.0 / (1.0 + math.log(r) / LN15)


def main():
    d = json.loads(F.read_text(encoding="utf-8"))
    rows = d["rows"]
    print(f"快照: {F.name}   行数: {len(rows)}   total: {d.get('total')}")
    print(f"快照自带 tbest: {[round(tc.get('tbest', 0), 3) for tc in d['testcases']]}")
    print(f"现行   tbest: {TBEST}")
    print()

    # 1) 逐格人类最好
    per_cell = [[] for _ in range(8)]
    for r in rows:
        res = r.get("result") or []
        if len(res) != 8:
            continue
        for c, item in enumerate(res):
            if item.get("testcase_status") == "Pass" and item.get("time"):
                per_cell[c].append((item["time"], r["rank"], r["user"]["nickname"],
                                    r["submission_id"][:18], r["score"],
                                    (item.get("precision_ratio") or 0)))
    print("=" * 108)
    print("逐格：人类在这道题上做到过的最好 5 档（快照 11-20）")
    print("=" * 108)
    print(f"{'格':>3} {'人类最好':>9} {'第2':>9} {'第3':>9} {'第4':>9} {'第5':>9} | "
          f"{'我们 v2335':>10} {'我们/人类最好':>12} {'我们能拿的分':>10} {'若到人类最好':>11}")
    for c in range(8):
        vals = sorted(per_cell[c])
        top = [v[0] for v in vals[:5]]
        while len(top) < 5:
            top.append(None)
        best = top[0]
        ours = OURS[c]
        ratio = (ours / best) if best else None
        s_now = score(ours, TBEST[c])
        s_best = score(best, TBEST[c])
        print(f"{c+1:>3} " + " ".join(f"{x:>9.3f}" if x else f"{'-':>9}" for x in top)
              + f" | {ours:>10.3f} {ratio:>11.3f}× {s_now:>10.2f} {s_best:>11.2f}")

    print()
    print("=" * 108)
    print("每行用【现行 tbest】重算的均分 —— 谁在今天的 tbest 下站在哪")
    print("=" * 108)
    rec = []
    for r in rows:
        res = r.get("result") or []
        if len(res) != 8 or r.get("status") != "Pass":
            continue
        ts = [it.get("time") for it in res]
        if any(t is None for t in ts):
            continue
        ss = [score(t, tb) for t, tb in zip(ts, TBEST)]
        mean = sum(ss) / 8.0
        rec.append((mean, r["rank"], r["user"]["nickname"], r["submission_id"][:18], ts, ss))
    rec.sort(reverse=True)
    print(f"{'现均分':>7} {'快照名次':>8} {'选手':<18} {'c1':>8} {'c2':>8} {'c3':>9} {'c4':>10} {'c5':>10} {'c6':>10} {'c7':>8} {'c8':>8}")
    for mean, rank, nick, sid, ts, ss in rec[:12]:
        nick_s = (nick or "")[:16]
        print(f"{mean:>7.2f} {rank:>8} {nick_s:<18} "
              + " ".join(f"{t:>8.3f}" if t < 100 else f"{t:>8.1f}" for t in ts))
    ours_mean = sum(score(t, tb) for t, tb in zip(OURS, TBEST)) / 8.0
    print()
    print(f"我们 v2335-us4-fma 按同一套 tbest 重算 = {ours_mean:.2f}")
    better = [x for x in rec if x[0] > ours_mean]
    print(f"快照里按现行 tbest 重算比我们高的行数 = {len(better)} / {len(rec)}")
    if better:
        bm, br, bn, bs, bts, bss = better[0]
        print(f"  最高的一行: 均分 {bm:.2f}  快照名次 {br}  {bn}  {bs}")
        print(f"  逐格: {[round(t,3) for t in bts]}")
        print(f"  逐格分: {[round(s,2) for s in bss]}")
        print(f"  我们逐格分: {[round(score(t,tb),2) for t,tb in zip(OURS,TBEST)]}")
    print()
    print("逐格 hex 定位（分差从大到小）:")
    sd = sorted(range(8), key=lambda c: score(OURS[c], TBEST[c]) - (score(better[0][4][c], TBEST[c]) if better else 0))
    if better:
        for c in sd:
            print(f"  c{c+1}: 我们 {score(OURS[c],TBEST[c]):6.2f} vs 最高行 {score(better[0][4][c],TBEST[c]):6.2f}"
                  f"  ⇒ 差 {score(OURS[c],TBEST[c])-score(better[0][4][c],TBEST[c]):+7.2f}")


if __name__ == "__main__":
    main()
