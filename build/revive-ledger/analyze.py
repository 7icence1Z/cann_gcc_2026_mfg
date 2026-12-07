# -*- coding: utf-8 -*-
"""revive-ledger 分析：窗口归一化 + 翻转重算 + 门槛差。

只读 ledger.csv（由 parse_ledger.py 生成），只写 build/revive-ledger/_analysis.txt。

口径（AGENTS.md §2）：
    score_c = 100 / (1 + ln(t_c/tbest_c)/ln1.5),  ln1.5 = 0.405465, 8 格等权
"""
import io
import math
import os
import re
import sys
from collections import Counter

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "_analysis.txt")
LEDGER = os.path.join(HERE, "ledger.csv")

TBEST = [5.130, 4.527, 32.367, 85.356, 67.390, 38.860, 5.197, 4.660]
LN15 = 0.405465
NOISE = [0.05, 0.18, None, 6.0, 3.0, 4.0, 0.15, 0.05]   # 逐格绝对重复性 µs（c3 未测）
NOISE_PCT = [1.0, 2.5, 9.0, 0.9, 1.8, 0.1, 1.6, 0.7]    # 同二进制成对实测的相对带宽 %
INBOARD = 33.59
TODAY = [8.850, 7.240, 69.754, 584.988, 266.638, 385.774, 8.983, 7.297]

# 同二进制 / 逐字节相同的成对锚点（全部能指到台账行）
ANCHORS = [
    ("v854 R1→R2", 376, 377, "同一份二进制重发（note 明写）"),
    ("v982→v983", 405, 406, "内核字节完全相同，只加 tiling_key（+59 B）"),
    ("v735 08:19→08:49", 344, 345, "同一二进制复测"),
    ("v735 08:19→09:19", 344, 346, "同一二进制复测"),
    ("v775→v776", 353, 354, "note 明写 c1/c3/c4/c5/c6/c7 内核逐字节相同"),
]


def sc(t, tb):
    return 100.0 / (1.0 + math.log(t / tb) / LN15)


def mean_score(ts, tbest=TBEST):
    v = [sc(ts[i], tbest[i]) for i in range(8) if ts[i] is not None and ts[i] > 0]
    return (sum(v) / len(v)) if v else 0.0, len(v)


def load():
    import csv
    rows = list(csv.DictReader(io.open(LEDGER, encoding="utf-8", newline="")))
    for r in rows:
        r["T"] = [float(r["t%d" % i]) if r["t%d" % i] else None for i in range(1, 9)]
        r["S"] = [r["status%d" % i] for i in range(1, 9)]
        r["n_t"] = int(r["n_t"])
        r["line"] = int(r["line_no"])
        r["M"], _ = mean_score(r["T"])
        r["h"] = _hours(r["time"])
    return rows


def fmt(ts):
    return " / ".join(("%.3f" % x if x is not None else "-") for x in ts)


def _hours(t):
    import datetime
    t = t.strip()
    for f in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            d = datetime.datetime.strptime(t, f)
            return (d - datetime.datetime(2026, 11, 17)).total_seconds() / 3600.0
        except ValueError:
            pass
    return None


def main():
    rows = load()
    o = []
    a = o.append
    byline = {r["line"]: r for r in rows}
    full = [r for r in rows if r["n_t"] == 8]
    ok = [r for r in rows if r["verdict"] == "Pass"]

    a("=== 0. 概览 ===")
    a("行数 %d，8 格全 µs %d，部分 %d，零 %d" % (len(rows), len(full),
      sum(1 for r in rows if 0 < r["n_t"] < 8), sum(1 for r in rows if r["n_t"] == 0)))
    a("verdict: %r" % dict(Counter(r["verdict"] or "(部分/无读数)" for r in rows)))
    a("8 格全 µs 且 8/8 Pass（唯一可当速度数据点的集合）= %d 行" % len(ok))
    a("")

    # ------------------------------------------------ 1. 锚点
    a("=== 1. 同二进制锚点（窗口漂移的直接测量） ===")
    a("%-20s %-6s %-6s %-7s %s" % ("pair", "L_A", "L_B", "gap", "B/A 逐格"))
    worst = [0.0] * 8
    for name, la, lb, why in ANCHORS:
        ra, rb = byline.get(la), byline.get(lb)
        if not ra or not rb:
            a("%-20s MISSING" % name)
            continue
        rat = []
        for i in range(8):
            x, y = ra["T"][i], rb["T"][i]
            v = (y / x) if (x and y) else None
            rat.append(v)
            if v:
                worst[i] = max(worst[i], abs(v - 1) * 100)
        a("%-20s L%-5d L%-5d %6.2fh %s" % (name, la, lb, (rb["h"] or 0) - (ra["h"] or 0),
          " ".join(("%+.1f%%" % ((x - 1) * 100)) if x else "  -   " for x in rat)))
    a("")
    a("⇒ 逐格「同二进制成对差」的最大绝对值（= 窗口噪声带，不含机制）：")
    a("   " + "  ".join("c%d=±%.1f%%" % (i + 1, worst[i]) for i in range(8)))
    a("")

    # ------------------------------------------------ 2. 窗口系数
    a("=== 2. 窗口系数（把该段读数折到 v940 13:10 那一轮） ===")
    for seg, k, note in window_table():
        a("%-24s k(us)=%.3f k(c3)=%.3f k(ms)=%.3f  %s" % (seg, k["us"], k["c3"], k["ms"], note))
    a("")
    a("归一公式： t'_i = t_i × k_i(段_i)，其中 t'_i 才是「同一窗口下」的读数；")
    a("          两发同段时 k 相消 ⇒ 同段 A/B 不需要归一，只有跨段才需要。")
    a("")

    # ------------------------------------------------ 3. 复算
    a("=== 3. 按今天 tbest 复算（8 格齐全，按均分降序前 25） ===")
    scored = sorted(((r["M"], r) for r in full), key=lambda x: -x[0])
    for m, r in scored[:25]:
        a("%-22s L%-5s %-12s %s  均分 %.2f" % (r["variant"], r["line"], r["verdict"], fmt(r["T"]), m))
    a("")
    a("分布（8 格齐全 %d 行）：>=34 %d；33~34 %d；32~33 %d；30~32 %d；<30 %d" % (
        len(scored),
        sum(1 for m, _ in scored if m >= 34), sum(1 for m, _ in scored if 33 <= m < 34),
        sum(1 for m, _ in scored if 32 <= m < 33), sum(1 for m, _ in scored if 30 <= m < 32),
        sum(1 for m, _ in scored if m < 30)))
    a("")

    # ------------------------------------------------ 4. 历史最好（只认 8/8 Pass）
    a("=== 4. 逐格历史最好（**只认 8/8 Pass**，排除 WA/RE 的退化分支时间） ===")
    hist = []
    for i in range(8):
        cand = [(r["T"][i], r) for r in ok if r["T"][i]]
        v, r = min(cand)
        hist.append(v)
        d = sc(v, TBEST[i]) - sc(TODAY[i], TBEST[i])
        a("  c%d 最好 %9.3f（%-20s L%-4s %s） v940=%9.3f ⇒ %+6.2f 分 = %+.3f 均分；"
          "该格 8/8Pass 行数 %d、中位 %.3f"
          % (i + 1, v, r["variant"], r["line"], r["time"][5:16], TODAY[i], d, d / 8.0,
             len(cand), _median([x for x, _ in cand])))
    m, _n = mean_score(hist)
    a("  拼装（每格 8/8Pass 最小值）⇒ 均分 %.2f" % m)
    a("  拼装去重检查：" + ", ".join("c%d=%s" % (i + 1, min([(r["T"][i], r) for r in ok if r["T"][i]])[1]["variant"]) for i in range(8)))
    a("")
    a("--- 4b. 每格「8/8Pass 次好/第 3 好」是否有第二人拿到（判断是否单点侥幸） ---")
    for i in range(8):
        vals = sorted([(r["T"][i], r["variant"]) for r in ok if r["T"][i]])
        a("  c%d: %s" % (i + 1, " ; ".join("%.3f@%s" % (v, n) for v, n in vals[:3])))
    a("")

    # ------------------------------------------------ 5. 门槛差
    a("=== 5. 「差一点」：离在榜 %.2f 的 +0.5 门槛多远（只认 8/8 Pass） ===" % INBOARD)
    cand = [(INBOARD - r["M"], r) for r in ok if r["M"] >= INBOARD - 1.2]
    a("落在 [%.2f, ∞) 的 8/8Pass 行：%d" % (INBOARD - 1.2, len(cand)))
    for d, r in sorted(cand, key=lambda x: x[0]):
        a("   差 %+5.2f  均分 %.2f  %-22s L%-4s %s %s" % (-d, r["M"], r["variant"], r["line"],
                                                          r["time"][5:16], fmt(r["T"])))
    a("")

    # ------------------------------------------------ 6. 判负行 vs 当代基线
    a("=== 6. 判负行 ×（同段当代基线）逐格差：归一后是否其实为正 ===")
    a("基线 = 该行之前最近的 8/8 Pass 行（同一天内，间隔 <= 24 h）；k 相消（同段）。")
    a("%-20s %-4s %-11s %-20s %s" % ("variant", "L", "time", "baseline", "Δµs 逐格 / Δ均分"))
    flips = []
    for r in sorted(rows, key=lambda x: x["h"] or 0):
        if r["verdict"] == "Pass" or r["h"] is None:
            continue
        base = None
        for q in sorted(rows, key=lambda x: x["h"] or 0):
            if q["verdict"] == "Pass" and q["h"] is not None and q["h"] <= r["h"] and (r["h"] - q["h"]) <= 24:
                base = q
        if not base:
            continue
        d = [(r["T"][i] - base["T"][i]) if (r["T"][i] and base["T"][i]) else None for i in range(8)]
        dm = r["M"] - base["M"]
        good = [i for i in range(8) if d[i] is not None and NOISE[i] is not None
                and d[i] < -max(NOISE[i], 0.0) and -d[i] / base["T"][i] * 100 > NOISE_PCT[i]]
        a("%-20s L%-3s %-11s %-20s %s | Δ均分 %+.2f%s"
          % (r["variant"], r["line"], r["time"][5:16], base["variant"] + "@L%d" % base["line"],
             " ".join(("%+.2f" % x) if x is not None else "  -  " for x in d), dm,
             (" ★正向格 " + ",".join("c%d" % (i + 1) for i in good)) if good else ""))
        if good:
            flips.append((r, base, d, dm, good))
    a("")
    a("=== 6b. 上面 ★ 里「正向格 ≥ 该格噪声带」的判负行（候选翻转） ===")
    for r, base, d, dm, good in flips:
        a("  %-22s L%-4s vs %s(L%d)：%s" % (r["variant"], r["line"], base["variant"], base["line"],
          ", ".join("c%d %+.3f (%.1f%%)" % (i + 1, d[i], -d[i] / base["T"][i] * 100) for i in good)))
    a("")

    # ------------------------------------------------ 7. 全表
    a("=== 7. 全表（8 格齐全，时间序） ===")
    for r in sorted(full, key=lambda x: x["h"] or 0):
        a("%-17s %-22s L%-4d %-6s %s  均分 %.2f" % (r["time"][5:], r["variant"], r["line"],
                                                    r["verdict"], fmt(r["T"]), r["M"]))

    io.open(OUT, "w", encoding="utf-8", newline="\n").write("\n".join(o) + "\n")
    print("wrote", OUT, len(o), "lines")


def _median(v):
    v = sorted(v)
    n = len(v)
    return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2.0


def window_table():
    return [
        ("11-23 18:5x–23:5x", {"us": 1.06, "c3": 1.00, "ms": 1.00}, "[估] 只有 v648/v663 的 c2 6.680→7.883(+18%) 一条锚"),
        ("11-24 00:0x–05:2x", {"us": 1.07, "c3": 1.00, "ms": 1.01}, "v711 note: +23536B ⇒ c1 +5.4%/c2 +6.2%（窗口，非税）"),
        ("11-24 07:2x–09:2x", {"us": 1.02, "c3": 1.00, "ms": 1.00}, "v735 三连发 1h：c1 +1.8% c7 +2.7% c8 +2.4%；ms ≤0.6%"),
        ("11-24 15:2x–16:1x", {"us": 1.00, "c3": 1.00, "ms": 1.00}, "v775→v776（9 min，逐字节同内核）"),
        ("11-24 16:1x–22:2x", {"us": 0.95, "c3": 1.00, "ms": 0.94}, "v773 note: cells 臂同 v735，c4 632.7→678.6(+7.2%) / 7h"),
        ("11-25 02:5x–09:0x", {"us": 1.00, "c3": 1.00, "ms": 1.00}, "v836/v847/v848 同段互比（µs 格 ≤2%、ms ≤1%）"),
        ("11-25 11:0x–13:1x", {"us": 1.03, "c3": 1.01, "ms": 1.03}, "[估] v870→v940，无同代码锚点"),
        ("11-25 14:1x–14:5x", {"us": 1.02, "c3": 1.00, "ms": 1.00}, "v982→v983（37 min，逐字节同内核，us ≤1.8%）"),
        ("11-25 16:2x–18:0x", {"us": 1.08, "c3": 1.00, "ms": 1.02}, "v1004 note 自述四格 +5~14%（含体积税，只能算上界）"),
        ("11-25 20:3x", {"us": 1.00, "c3": 1.00, "ms": 1.00}, "参照点：v940 13:10 / v1011 20:35"),
    ]


if __name__ == "__main__":
    main()
