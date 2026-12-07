# -*- coding: utf-8 -*-
"""warmprof.py —— 打印每个 run 的 B 相位逐次读数（看"热起来"要几次）+ 判题窗口预测。

判题窗口 = iterations=5 取均值，E1 说除数是 6（1 预热 + 5 计时）。
于是两个可比较的量：
  WIN6  = mean(第 1..6 次调用，含冷)   —— 若判题不预热
  WIN5w = mean(第 3..7 次调用)         —— 若判题 1 次预热后再计 5 次
与官方 tbest/我们自己的 µs 对比，就能反推判题窗口到底含不含第一次。
"""
import pathlib
import re
import statistics as st
import sys

HERE = pathlib.Path(__file__).resolve().parent
PH = re.compile(r"PHASE (\S+) k=(-?\d+) rc=(-?\d+) wall_nosync=([\d.]+) sync_only=([\d.]+) "
                r"wall_sync=([\d.]+) dev=([\d.]+)")


def load(p):
    out = []
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        m = PH.match(line)
        if m:
            out.append((m.group(1), int(m.group(2)), float(m.group(4)), float(m.group(6)), float(m.group(7))))
    return out


def main(argv):
    files = [pathlib.Path(a) for a in argv] or sorted(HERE.glob("run_*.txt"))
    for p in files:
        recs = load(p)
        if not recs:
            continue
        print("=" * 96)
        print(p.name)
        a = [r for r in recs if r[0] == "A_cold_x1_o1"]
        b = [r for r in recs if r[0] == "B_warm_x1_o1"]
        if not a:
            print("  cold: dev=%.1f wall=%.1f" % (recs[0][4], recs[0][3]))
            continue
        cold = a[0]
        print("  A cold      : dev=%8.2f  wall=%8.2f  (nosync=%6.2f)" % (cold[4], cold[3], cold[2]))
        if b:
            seq = [x[3] for x in b]
            dev = [x[4] for x in b]
            print("  B warm 曲线 : " + " ".join("%.0f" % v for v in seq[:12]) + " ...")
            print("  B dev  曲线 : " + " ".join("%.0f" % v for v in dev[:12]) + " ...")
            print("  warm n=%d wall med=%.2f min=%.2f | dev med=%.2f min=%.2f"
                  % (len(seq), st.median(seq), min(seq), st.median(dev), min(dev)))
            win = [cold[3]] + seq[:5]
            print("  WIN6  (不预热, 含冷) = mean(%.1f, %s) = %.1f µs"
                  % (win[0], " ".join("%.1f" % v for v in win[1:]), sum(win) / len(win)))
            if len(seq) >= 7:
                print("  WIN5w (1 预热,  5 计时) = mean(%.1f..%.1f) = %.1f µs"
                      % (seq[1], seq[6], sum(seq[1:7]) / 6))
            print("  WIN5a (5 计时跳过首冷)  = mean(%s) = %.1f µs"
                  % (" ".join("%.1f" % v for v in seq[:5]), sum(seq[:5]) / 5))
            print("  ⇒ 冷发占 WIN6 的比例 = %.1f%%；冷/热 = %.1fx"
                  % (100.0 * cold[3] / (sum(win) / len(win)), cold[3] / st.median(seq)))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
