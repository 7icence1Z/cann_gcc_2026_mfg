# -*- coding: utf-8 -*-
"""把 driver3 的 ab.log 解析成「格 × 臂 × 轮」表：min / median / mean / max 全取。

  python -X utf8 -B build/bd910/parse.py build/bd910/ab.log
读数口径：同一进程内 device-event、30 reps、5 次暖机；跨轮取 **best-of-N 的 min**，
并把 min 的轮间极差（max-min）一并报出，避免把单轮抖动当机制。
"""
import collections
import re
import sys

PAT_HDR = re.compile(r"--- AB r=(\d+) shape=(\S+) arm=([AB]) rdim=(\S+)")
PAT_T = re.compile(r"TIMING n=(\d+) kernel_us median=([\d.]+) min=([\d.]+) mean=([\d.]+) max=([\d.]+)")
PAT_V = re.compile(r"verify=(\S+) mismatches=(\S+)")
PAT_O = re.compile(r"outbin ([AB]) (\w{32})")


def main(path):
    rows = collections.defaultdict(dict)     # (shape, arm) -> {round: (min, median, ...)}
    ver = collections.defaultdict(set)       # (shape, arm) -> {verify}
    ob = collections.defaultdict(list)       # (shape, arm) -> [outbin md5]
    cur = None
    for line in open(path, encoding="utf-8", errors="replace"):
        m = PAT_HDR.search(line)
        if m:
            cur = (m.group(2), m.group(3), int(m.group(1)), m.group(4))
            continue
        m = PAT_T.search(line)
        if m and cur:
            rows[(cur[0], cur[1])][cur[2]] = (float(m.group(3)), float(m.group(2)),
                                              float(m.group(4)), float(m.group(5)), int(m.group(1)))
            continue
        m = PAT_V.search(line)
        if m and cur:
            ver[(cur[0], cur[1])].add(m.group(1))
            continue
        m = PAT_O.search(line)
        if m and cur:
            ob[(cur[0], cur[1])].append(m.group(2))
    order = []
    for k in rows:
        if k[0] not in order:
            order.append(k[0])
    print("%-12s %-4s %5s %8s %8s %8s %8s   %-8s %s"
          % ("shape", "arm", "runs", "bestmin", "rndmin", "median", "meansp", "verify", "outbin(unique)"))
    for sh in order:
        for arm in ("A", "B"):
            if (sh, arm) not in rows:
                continue
            d = rows[(sh, arm)]
            mins = [v[0] for v in d.values()]
            meds = [v[1] for v in d.values()]
            best = min(mins)
            print("%-12s %-4s %5d %8.2f %8.2f %8.2f %8.2f   %-8s %d %s"
                  % (sh, arm, len(d), best, max(mins) - best, sum(meds) / len(meds),
                     max(meds) - min(meds), ",".join(sorted(ver[(sh, arm)])),
                     len(set(ob[(sh, arm)])), ",".join(sorted(set(ob[(sh, arm)]))[:2])))
        if (sh, "A") in rows and (sh, "B") in rows:
            a = min(v[0] for v in rows[(sh, "A")].values())
            b = min(v[0] for v in rows[(sh, "B")].values())
            print("%-12s Δ(A-B) %8.2f µs   B/A = %.3f" % (sh, a - b, b / a))
    print()
    print("逐轮明细（min µs）：")
    for sh in order:
        for arm in ("A", "B"):
            if (sh, arm) in rows:
                d = rows[(sh, arm)]
                print("  %-12s %s  %s" % (sh, arm,
                      "  ".join("r%d=%.2f" % (k, d[k][0]) for k in sorted(d))))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "build/bd910/ab.log")
