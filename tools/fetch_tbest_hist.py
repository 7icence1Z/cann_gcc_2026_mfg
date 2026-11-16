#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""拉「官方 tbest 真值」与榜单历史，出 gap / 合并前沿 / 活跃度 / 稳定性 四张表。

数据源：<https://cann.aw4w.com> —— 一个第三方做的 CANNJudge 榜单观测站，2 分钟一采样，
把平台公布的**逐用例 tbest**、每队逐用例耗时、以及历史快照都存了下来。
它比 `tools/fetch_contest.py`（直接打 cannjudge 公开 API）多两样东西：
  ① 官方 tbest 的时间序列（能看到"跑步机"到底跑多快）；
  ② 每队逐用例耗时 → 可以算"把各队最快的格子拼起来能得多少分"（合并前沿）。

用法（仓库根目录）：
    python tools/fetch_tbest_hist.py                 # 默认每题抓最近 10 页快照
    python tools/fetch_tbest_hist.py --pages 20      # 抓更深的历史（24h/48h 更准）
    python tools/fetch_tbest_hist.py --report-only   # 不联网，用已存的 JSON 出表

产出：`data/hist/official_tbest.json`（16 题的 tbest 序列 + 最新榜单逐用例耗时 + 前沿）

四张表怎么读：
  ① 真值 gap —— 榜首耗时 ÷ tbest。**≥1.15 才算"洞"**。洞在哪不重要，"洞落在多大量级的用例上"才重要：
     µs 级的洞靠启动开销/切分策略（我们的长板），ms 级的洞靠带宽与负载均衡（我们没实绩）。
  ② 合并前沿 —— 全榜拼装能到多少分。**如果拼装也上不去，说明那题的墙是真的**，别碰。
  ③ 活跃度 —— 近 24h 单用例最快被刷新的次数。高 = 强队正在猛攻，我们的窗口在关闭。
  ④ 稳定性 —— 同一组耗时，换 24h/48h 前的 tbest 重算。跌幅大 = 这题被别人推着走，早入晚入差别很大。
"""

import argparse
import json
import math
import os
import sys
import time
import urllib.error
import urllib.request

BASE = "https://cann.aw4w.com/api"
CONTEST = "gcc_2026_mfg"
LN15 = math.log(1.5)
UA = "Mozilla/5.0 (compatible; cann-lab-hist/1.0)"
DAY_MS = 86400 * 1000


def get_json(url, retries=3, timeout=60):
    last = None
    for i in range(retries):
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError) as e:
            last = e
            time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"GET {url} failed: {last}")


def score_c(t, tbest):
    if not t or not tbest or tbest <= 0:
        return None
    if t <= tbest:
        return 100.0
    return 100.0 / (1.0 + math.log(t / tbest) / LN15)


def fetch_problem(m, pages):
    """抓一个 monitor 的快照序列（新→旧），去重。"""
    seen, snaps, cursor = set(), [], None
    for _ in range(pages):
        u = f"{BASE}/monitors/{m['id']}/history" + (f"?cursor={cursor}" if cursor else "")
        h = get_json(u)
        for s in h.get("snapshots", []):
            if s["id"] not in seen:
                seen.add(s["id"])
                snaps.append(s)
        cursor = h.get("nextCursor")
        if not cursor:
            break
    snaps.sort(key=lambda s: s["capturedAt"], reverse=True)
    return snaps


def analyze(m, snaps):
    if not snaps:
        return None
    s0 = snaps[0]
    tcs = s0["testcases"]
    labels = [t.get("label") or f"TP{i+1}" for i, t in enumerate(tcs)]
    ids = [t["id"] for t in tcs]
    tb0 = [t.get("tbest") for t in tcs]
    rows = [r for r in s0.get("rows", []) if r.get("status") == "Pass"]
    if not rows:
        return None
    leader = max(rows, key=lambda r: r.get("score") or 0)
    lt = [ (leader.get("times") or {}).get(i) for i in ids ]
    lt_score = [score_c(a, b) for a, b in zip(lt, tb0)]
    lt_score = [x for x in lt_score if x is not None]
    board = leader.get("score")
    recomputed = sum(lt_score) / len(lt_score) if lt_score else None

    # 合并前沿：每格取全榜最快
    tmin, holders = [], []
    for i in ids:
        best, who = None, None
        for r in rows:
            v = (r.get("times") or {}).get(i)
            if v and v > 0 and (best is None or v < best):
                best, who = v, r.get("name")
        tmin.append(best)
        holders.append(who)
    fs = [score_c(a, b) for a, b in zip(tmin, tb0)]
    fs = [x for x in fs if x is not None]
    frontier = sum(fs) / len(fs) if fs else None

    # tbest 序列
    series = {lb: [] for lb in labels}
    for s in reversed(snaps):                      # 旧→新
        for j, t in enumerate(s["testcases"]):
            if j < len(labels):
                series[labels[j]].append((s["capturedAt"], t.get("tbest")))

    now = snaps[0]["capturedAt"]
    covered_ms = max(0, now - snaps[-1]["capturedAt"])      # 手上历史实际覆盖多久
    window_ms = min(DAY_MS, covered_ms)                    # 窗口 = min(24h, 实际覆盖)
    act24, drops = 0, 0
    for lb in labels:
        prev = None
        for ca, v in series[lb]:
            if v is None:
                continue
            if prev is not None and v < prev - 1e-9:
                drops += 1
                if ca >= now - window_ms:
                    act24 += 1
            prev = v if prev is None else min(prev, v)

    def tbest_at(ago_ms):
        """取 ago 之前最近的一份快照的 tbest（没有就返回 None）。"""
        want = now - ago_ms
        cand = [s for s in snaps if s["capturedAt"] <= want]
        if not cand:
            return None
        return [t.get("tbest") for t in cand[0]["testcases"]]

    def score_with_tbest(tb):
        if not tb:
            return None
        v = [score_c(a, b) for a, b in zip(lt, tb)]
        v = [x for x in v if x is not None]
        return sum(v) / len(v) if v else None

    holes = []
    for j, lb in enumerate(labels):
        if lt[j] and tb0[j] and lt[j] / tb0[j] >= 1.15:
            holes.append((lb, lt[j], tb0[j], lt[j] / tb0[j]))

    return {
        "problem": m.get("problem"),
        "problemNumber": m.get("problemNumber"),
        "problemId": m.get("problemId"),
        "title": m.get("title"),
        "monitorId": m["id"],
        "capturedAt": now,
        "labels": labels,
        "testcaseIds": ids,
        "tbest": tb0,
        "leader": {"name": leader.get("name"), "rank": leader.get("rank"),
                   "score": board, "recomputed": recomputed, "times": lt},
        "rows": len(rows),
        "frontier": {"score": frontier, "times": tmin, "holders": holders},
        "holes": [{"case": a, "leader_us": b, "tbest_us": c, "ratio": d} for a, b, c, d in holes],
        "activity24h": act24,
        "window_h": round(window_ms / 3600000.0, 2),
        "covered_h": round(covered_ms / 3600000.0, 2),
        "drops_all": drops,
        "score_24h_ago": score_with_tbest(tbest_at(DAY_MS)),
        "score_48h_ago": score_with_tbest(tbest_at(2 * DAY_MS)),
        "snapshots": len(snaps),
    }


def mag(us):
    if us is None:
        return "  -  "
    if us >= 1000:
        return f"{us/1000:7.2f}ms"
    return f"{us:7.2f}us"


def report(datas):
    now = max(d["capturedAt"] for d in datas)
    print()
    print("=" * 130)
    print(f"① 真值 gap（榜首耗时 ÷ 官方 tbest，≥1.15 才算洞）  快照时刻 "
          f"{time.strftime('%m-%d %H:%M', time.localtime(now/1000))}")
    print("=" * 130)
    print(f"{'aw#':>3} {'problem':20s} {'榜首':>7} {'重算':>7} {'前沿':>7} {'洞':>40}  量级")
    print("-" * 130)
    for d in sorted(datas, key=lambda x: -(x["frontier"]["score"] or 0)):
        hs = "; ".join(f"{h['case']} {h['leader_us']:.1f}×{h['ratio']:.2f}" for h in d["holes"]) or "-"
        if len(hs) > 40:
            hs = hs[:38] + ".."
        cl = [h["leader_us"] for h in d["holes"]]
        if cl:
            lo, hi = min(cl), max(cl)
            size = mag(lo).strip() if hi <= lo * 10 else f"{mag(lo).strip()}~{mag(hi).strip()}"
        else:
            size = "  -  "
        print(f"{d['problemNumber'] or 0:3d} {d['problem']:20s} {d['leader']['score']:7.2f} "
              f"{d['leader']['recomputed'] or 0:7.2f} {d['frontier']['score'] or 0:7.2f} {hs:40s}  {size}")

    print()
    print("=" * 130)
    print("② 合并前沿 = 全榜逐用例最快拼起来能得的分数（拼装人数从 holders 数）")
    print("=" * 130)
    print(f"{'problem':20s} {'榜首':>7} {'合并前沿':>9} {'差':>7} {'拼装队数':>8}  谁贡献了哪块")
    print("-" * 130)
    for d in sorted(datas, key=lambda x: -((x["frontier"]["score"] or 0) - (x["leader"]["score"] or 0))):
        hold = [h for h in d["frontier"]["holders"] if h]
        uniq = len(set(hold))
        names = ", ".join(sorted(set(hold))[:6])
        print(f"{d['problem']:20s} {d['leader']['score']:7.2f} {d['frontier']['score']:9.2f} "
              f"{d['frontier']['score']-d['leader']['score']:7.2f} {uniq:8d}  {names[:40]}")

    print()
    print("=" * 130)
    print("③ 活跃度（窗口内单用例最快被刷新次数，窗口 = min(24h, 手上历史覆盖)）"
          "+ ④ 稳定性（同一组耗时换更早时刻的 tbest 重算）")
    print("=" * 130)
    wh = sorted({d["window_h"] for d in datas})
    print(f"   历史覆盖：最长 {max(d['covered_h'] for d in datas):.1f}h / 最短 "
          f"{min(d['covered_h'] for d in datas):.1f}h；活跃度窗口 {wh[0]:.1f}~{wh[-1]:.1f}h"
          "（该站 history 深度有限，48h 那两列常常没有数）")
    print(f"{'problem':20s} {'刷新数':>7} {'累计降次':>8} {'今天':>7} {'更早':>7} {'更早2':>7} {'变化':>8} 判定")
    print("-" * 130)

    def f2(v):
        return f"{v:7.2f}" if v is not None else "      -"

    for d in sorted(datas, key=lambda x: -x["activity24h"]):
        s24, s48 = d["score_24h_ago"], d["score_48h_ago"]
        ch = (d["leader"]["score"] - s24) if s24 is not None else None
        rate = d["activity24h"] / max(d["window_h"], 0.1) * 24
        verdict = "热门" if rate >= 20 else ("活跃" if rate >= 8 else "安静")
        print(f"{d['problem']:20s} {d['activity24h']:7d} {d['drops_all']:8d} {d['leader']['score']:7.2f} "
              f"{f2(s24)} {f2(s48)} {f2(ch)} {verdict}")

    print()
    print("读法：① 只看『洞』落在 µs 还是 ms；② 合并前沿 - 榜首 = 这块天花板还差多少；")
    print("      ③ ≥20 次/24h = 强队正在猛攻，窗口在关；④ 24h 变化为负 = 被别人推着走。")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", type=int, default=10, help="每题抓多少页历史（每页约 6 个快照）")
    ap.add_argument("--out", default=None)
    ap.add_argument("--report-only", action="store_true")
    a = ap.parse_args()

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out_dir = a.out or os.path.join(root, "data", "hist")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "official_tbest.json")

    if a.report_only:
        with open(path, encoding="utf-8") as f:
            datas = json.load(f)["problems"]
        report(datas)
        return

    mon = get_json(f"{BASE}/monitors")["monitors"]
    gcc = [m for m in mon if m.get("contest") == CONTEST]
    print(f"[monitors] {CONTEST}: {len(gcc)} 个")
    datas = []
    for m in gcc:
        snaps = fetch_problem(m, a.pages)
        d = analyze(m, snaps)
        if d:
            datas.append(d)
            print(f"  {m.get('problem'):20s} snaps={len(snaps):3d} rows={d['rows']:3d} "
                  f"榜首={d['leader']['score']:6.2f} 前沿={d['frontier']['score']:6.2f} "
                  f"洞={len(d['holes'])} 窗口={d['window_h']:.1f}h 刷新={d['activity24h']}")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"contest": CONTEST, "fetchedAt": int(time.time() * 1000), "problems": datas},
                  f, ensure_ascii=False, indent=1)
        f.write("\n")
    print(f"[done] {path}")
    report(datas)


if __name__ == "__main__":
    main()
