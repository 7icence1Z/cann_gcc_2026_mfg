#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""拉取 cannjudge.cn 公开赛事数据（题面 / 榜单 / tbest），并做两件校验。

用法（仓库根目录执行，只用标准库）：
    python tools/fetch_contest.py                 # 拉默认赛事 gcc_2026_mfg，写入 data/
    python tools/fetch_contest.py --report-only    # 不联网，只读 data/ 里的 JSON 出报表
    python tools/fetch_contest.py --contest xxx    # 换赛事名

产出（写入 data/）：
    contest.json                 赛事元信息
    prob_<problemid>.json        每题元信息 + desc（题面正文全在 desc 里）
    rank_<problemid>.json        该题榜单（合并全部分页，rows 里含逐用例 time / precision_ratio）
    problems_of_contest.json     16 题的简表（id / name / title / difficulty / tbest 数组）

报表（stdout）：
    1) 16 题画像：Pass 队数、榜首/第2/第3、>=80 分区人数、榜首离 tbest 的最大倍数
    2) 计分公式核验：score_i = 100/(1+ln(t_i/tbest_i)/ln1.5)，总分 = 逐用例等权平均
       —— 用榜单上每个 Pass 队的逐用例时间反算总分，与平台给的 score 对账（残差 RMS）。

为什么要这个脚本：tbest 会随时间往下掉（旧项目实测十几分钟掉 13%），
跨日跨小时的分数不可比。任何"我们比榜首快 N 倍"的结论，都必须用同一时刻拉到的
tbest 和 time 现场算，不许抄文档里的旧数字。
"""

import argparse
import json
import math
import os
import sys
import time
import urllib.error
import urllib.request

BASE = "https://cannjudge.cn/api"
LN15 = math.log(1.5)
UA = "Mozilla/5.0 (compatible; cann-lab-fetch/1.0)"


# --------------------------------------------------------------------------- #
# HTTP
# --------------------------------------------------------------------------- #
def get_json(url, retries=3, timeout=45):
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


def save(out_dir, name, obj):
    path = os.path.join(out_dir, name)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    return path


# --------------------------------------------------------------------------- #
# 计分模型
# --------------------------------------------------------------------------- #
def case_score(t, tbest):
    """单用例得分。t/tbest <= 1 或 tbest 缺失时给 100 / None。"""
    if not tbest or tbest <= 0:
        return None
    if t is None or t <= 0:
        return 0.0
    if t <= tbest:
        return 100.0
    return 100.0 / (1.0 + math.log(t / tbest) / LN15)


def utime(us):
    """把 µs 印成好读的形式。"""
    if us is None:
        return "   -   "
    if us >= 10000:
        return f"{us/1000:8.2f} ms"
    if us >= 1000:
        return f"{us:8.1f} us"
    return f"{us:8.2f} us"


def solve_tbest(times, score, iters=200):
    """无 tbest 时的兜底：已知某队逐用例时间和总分，单参数反解 tbest 标量。

    仅在该题 testcases 里没有 tbest 字段时才用（当前接口都给了 tbest，正常用不到）。
    假设 8 个用例共享同一个 tbest 是错的，这里只作为量级估计，不写入 data/。
    """
    lo, hi = 1e-3, 1e9
    for _ in range(iters):
        mid = math.sqrt(lo * hi)
        s = sum(case_score(t, mid) or 0.0 for t in times) / len(times)
        if s > score:
            lo = mid
        else:
            hi = mid
    return math.sqrt(lo * hi)


# --------------------------------------------------------------------------- #
# 拉取
# --------------------------------------------------------------------------- #
def fetch_all(contest_name, out_dir):
    contest = get_json(f"{BASE}/contests/name/{contest_name}")
    save(out_dir, "contest.json", contest)
    print(f"[contest] {contest.get('title')}  id={contest.get('_id')}  "
          f"{contest.get('start_time')} ~ {contest.get('end_time')}")

    pids = [p["problem_id"] for p in contest.get("problems", [])]
    print(f"[contest] {len(pids)} 题")

    brief = []
    for i, pid in enumerate(pids, 1):
        prob = get_json(f"{BASE}/problems/{pid}")
        save(out_dir, f"prob_{pid}.json", prob)

        rows, page = [], 1
        while True:
            d = get_json(f"{BASE}/problems/{pid}/ranking?page={page}&size=100")
            rows.extend(d.get("rows", []))
            if page >= d.get("pages", 1):
                tcs = d.get("testcases", [])
                total = d.get("total")
                break
            page += 1
        save(out_dir, f"rank_{pid}.json",
             {"total": total, "rows": rows, "testcases": tcs})

        tbest = [t.get("tbest") for t in tcs]
        brief.append({
            "problem_id": pid,
            "ID": prob.get("ID"),
            "name": prob.get("name"),
            "title": prob.get("title"),
            "difficulty": prob.get("difficulty"),
            "iterations": prob.get("iterations"),
            "ranking_testcase_count": prob.get("ranking_testcase_count"),
            "total_testcase_count": prob.get("total_testcase_count"),
            "ranking_submission_mode": prob.get("ranking_submission_mode"),
            "teams": total,
            "tbest": tbest,
        })
        print(f"  [{i:2d}/{len(pids)}] {prob.get('name'):20s} teams={total:<4} "
              f"diff={prob.get('difficulty')}")

    save(out_dir, "problems_of_contest.json", brief)
    print(f"[done] 写入 {out_dir}/")
    return brief


# --------------------------------------------------------------------------- #
# 报表
# --------------------------------------------------------------------------- #
def load(out_dir):
    def rd(name):
        with open(os.path.join(out_dir, name), encoding="utf-8") as f:
            return json.load(f)
    brief = rd("problems_of_contest.json")
    out = []
    for b in brief:
        pid = b["problem_id"]
        rank = rd(f"rank_{pid}.json")
        out.append((b, rank))
    return out


def report(data):
    print()
    print("=" * 132)
    print("16 题画像（同一时刻口径：全部来自本次拉取的 rank_*.json）")
    print("=" * 132)
    hdr = (f"{'#':>2} {'name':20s} {'diff':>4} {'队/Pass':>8} {'榜首':>7} {'第2':>7} "
           f"{'第3':>7} {'第3-4':>6} {'>=80':>5} {'>=60':>5} {'榜首/tbest':>10}")
    print(hdr)
    print("-" * 132)
    for i, (b, rank) in enumerate(data, 1):
        rows = [r for r in rank.get("rows", []) if r.get("score") is not None]
        rows.sort(key=lambda r: -r["score"])
        sc = [r["score"] for r in rows]
        npass = sum(1 for r in rows if r.get("status") == "Pass")
        g80 = sum(1 for s in sc if s >= 80)
        g60 = sum(1 for s in sc if s >= 60)

        def at(k):
            return f"{sc[k]:7.2f}" if len(sc) > k else "      -"

        d34 = (sc[2] - sc[3]) if len(sc) > 3 else float("nan")

        # 榜首离 tbest 的最坏倍数（逐用例比 time/tbest，取最大者）
        worst = 0.0
        if rows:
            tbest = [t.get("tbest") for t in rank.get("testcases", [])]
            for res in rows[0].get("result", []):
                tb = None
                for j, t in enumerate(rank.get("testcases", [])):
                    if t.get("id") == res.get("testcase_id") or t.get("_id") == res.get("testcase_id"):
                        tb = tbest[j]
                        break
                if tb and res.get("time"):
                    worst = max(worst, res["time"] / tb)
        print(f"{i:2d} {b['name']:20s} {b['difficulty']:>4} {b['teams']:4d}/{npass:<3d} "
              f"{at(0)} {at(1)} {at(2)} {d34:6.2f} {g80:5d} {g60:5d} {worst:9.2f}x")

    # ---------------- 公式核验 ----------------
    print()
    print("=" * 132)
    print("计分公式核验：score_i = 100/(1+ln(t_i/tbest_i)/ln1.5)，总分 = 逐用例等权平均")
    print("=" * 132)
    print(f"{'#':>2} {'name':20s} {'队数':>5} {'最大残差':>9} {'RMS':>8} {'判定':>6}")
    print("-" * 132)
    for i, (b, rank) in enumerate(data, 1):
        tcs = rank.get("testcases", [])
        idx = {}
        for j, t in enumerate(tcs):
            idx[t.get("id")] = j
            idx[t.get("_id")] = j
        errs = []
        for r in rank.get("rows", []):
            if r.get("status") != "Pass" or r.get("score") is None:
                continue
            got = []
            for res in r.get("result", []):
                j = idx.get(res.get("testcase_id"))
                if j is None:
                    continue
                got.append(case_score(res.get("time"), tcs[j].get("tbest")))
            got = [g for g in got if g is not None]
            if not got:
                continue
            errs.append(abs(sum(got) / len(got) - r["score"]))
        if errs:
            mx = max(errs)
            rms = math.sqrt(sum(e * e for e in errs) / len(errs))
            verdict = "OK" if mx < 1.0 else ("近似" if mx < 3.0 else "不符")
            print(f"{i:2d} {b['name']:20s} {len(errs):5d} {mx:9.4f} {rms:8.4f} {verdict:>6}")
        else:
            print(f"{i:2d} {b['name']:20s} {0:5d} {'-':>9} {'-':>8} {'无Pass':>6}")
    print()
    print("读法：残差 < 1 分 = 公式成立，可以拿它做『我们若比榜首快 k 倍能拿多少分』的外推；")
    print("      >= 3 分 = 该题另有口径（精度比、超时截断等），不要用公式外推。")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--contest", default="gcc_2026_mfg")
    ap.add_argument("--out", default=None, help="默认 <repo>/data")
    ap.add_argument("--report-only", action="store_true", help="不联网，只用已有 JSON 出报表")
    a = ap.parse_args()

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out_dir = a.out or os.path.join(root, "data")
    os.makedirs(out_dir, exist_ok=True)

    if not a.report_only:
        fetch_all(a.contest, out_dir)

    try:
        report(load(out_dir))
    except FileNotFoundError as e:
        print(f"[warn] 缺文件，跳过报表：{e}", file=sys.stderr)


if __name__ == "__main__":
    main()
