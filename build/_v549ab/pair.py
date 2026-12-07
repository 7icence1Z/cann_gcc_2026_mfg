# -*- coding: utf-8 -*-
"""交替配对 A/B：同一台机器、同一套私有安装树，A,B,A,B… 各 3 轮，每轮 20 reps。

    python -X utf8 -B build/_v549ab/pair.py <B名> <fx1,fx2> [轮数=3]
A 恒为 `v545-segvec2`（私有树名 `v545`）。每轮记 median µs；最后按格输出逐对差值、
中位差、以及预登记判据的结论行（判据由 lead 定，本脚本只打印，不自己下结论）。
"""
import re
import statistics
import subprocess
import sys

UB = r"build\_v549ab\ub.py"
PY = sys.executable


def run(pk, fx, priv, reps="20"):
    p = subprocess.run([PY, "-X", "utf8", "-B", UB, "run", pk, fx, priv, reps],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    o = (p.stdout or "") + (p.stderr or "")
    m = re.search(r"median=([0-9.]+) min=([0-9.]+)", o)
    md = re.search(r"verify=(\w+) mismatches=(\d+)", o)
    h = re.search(r"([0-9a-f]{32})\s+/workspace", o)
    if not m:
        print(o[-800:])
        raise RuntimeError("没读到 median：%s %s %s" % (pk, fx, priv))
    return dict(med=float(m.group(1)), mn=float(m.group(2)),
                ver=md.group(1) if md else "?",
                mis=int(md.group(2)) if md else -1,
                md5=h.group(1) if h else "?")


def main(argv):
    bname, cells = argv[0], argv[1].split(",")
    rounds = int(argv[2]) if len(argv) > 2 else 3
    print("A = v545-segvec2 (priv=v545)   B = %s (priv=%s)   轮数=%d，每轮 20 reps，交替 A/B\n"
          % (bname, bname, rounds))
    for fx in cells:
        A, B, rows = [], [], []
        Am, Bm = [], []
        for i in range(rounds):
            a = run("v545", fx, "v545")
            b = run(bname, fx, bname)
            A.append(a["med"])
            B.append(b["med"])
            Am.append(a["mn"])
            Bm.append(b["mn"])
            rows.append((i + 1, a, b))
            print("  %-9s 第%d对  A %7.2f (min %6.2f)  B %7.2f (min %6.2f)  Δ %+7.2f  Δmin %+7.2f  | A %s/%d %s…  B %s/%d %s…"
                  % (fx, i + 1, a["med"], a["mn"], b["med"], b["mn"],
                     b["med"] - a["med"], b["mn"] - a["mn"],
                     a["ver"], a["mis"], a["md5"][:8], b["ver"], b["mis"], b["md5"][:8]))
        d = [b - a for a, b in zip(A, B)]
        dm = [b - a for a, b in zip(Am, Bm)]
        print("  %-9s A 全轮 %s  中位 %.2f (min 中位 %.2f)" % (fx, ["%.2f" % x for x in A], statistics.median(A), statistics.median(Am)))
        print("  %-9s B 全轮 %s  中位 %.2f (min 中位 %.2f)" % (fx, ["%.2f" % x for x in B], statistics.median(B), statistics.median(Bm)))
        print("  %-9s 逐对 Δ %s  中位差 %+0.2f   | 逐对 Δmin %s  中位差 %+0.2f   | 同 md5：%s\n"
              % (fx, ["%+.2f" % x for x in d], statistics.median(d),
                 ["%+.2f" % x for x in dm], statistics.median(dm),
                 all(a["md5"] == b["md5"] for _, a, b in rows)))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
