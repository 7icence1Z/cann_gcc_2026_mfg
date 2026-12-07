# -*- coding: utf-8 -*-
"""交替配对 A/B（本包专用）：A 与 B 都按名字选 devlab 私有安装树，A,B,A,B… 各 N 轮。

    python -X utf8 -B build/_v549ab/../qgrid_csr/_pair2.py <A私名> <B私名> <fx1,fx2> [轮数=3] [reps=20]

为什么不改 build/_v549ab/pair.py：`build/` 既有脚本冻结（AGENTS「一个字节都不许改」），
且那份把 A 硬编码成 `v545-segvec2`；本包的 A 必须是血统 `v511-f2cast`。

判据不在这里下（判据由 lead 定），本脚本只打印：逐对 Δmedian、Δmin、中位差、两臂 OUTBIN 是否同 md5、
verify/mismatches。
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
        print(o[-1200:])
        raise RuntimeError("没读到 median：%s %s %s" % (pk, fx, priv))
    return dict(med=float(m.group(1)), mn=float(m.group(2)),
                ver=md.group(1) if md else "?", mis=int(md.group(2)) if md else -1,
                md5=h.group(1) if h else "?")


def main(argv):
    a_priv, b_priv, cells = argv[0], argv[1], argv[2].split(",")
    rounds = int(argv[3]) if len(argv) > 3 else 3
    reps = argv[4] if len(argv) > 4 else "20"
    print("A = %s (priv=%s)   B = %s (priv=%s)   轮数=%d，每轮 %s reps，交替 A/B\n"
          % (a_priv, a_priv, b_priv, b_priv, rounds, reps))
    for fx in cells:
        A, B, Am, Bm, rows = [], [], [], [], []
        for i in range(rounds):
            a = run(a_priv, fx, a_priv, reps)
            b = run(b_priv, fx, b_priv, reps)
            A.append(a["med"]); B.append(b["med"])
            Am.append(a["mn"]); Bm.append(b["mn"])
            rows.append((i + 1, a, b))
            print("  %-9s 第%d对  A %8.2f (min %7.2f)  B %8.2f (min %7.2f)  Δ %+8.2f  Δ%% %+6.2f%%"
                  "  | A %s/%d %s…  B %s/%d %s…"
                  % (fx, i + 1, a["med"], a["mn"], b["med"], b["mn"],
                     b["med"] - a["med"], 100.0 * (b["med"] - a["med"]) / a["med"],
                     a["ver"], a["mis"], a["md5"][:8], b["ver"], b["mis"], b["md5"][:8]))
        d = [b - a for a, b in zip(A, B)]
        dm = [b - a for a, b in zip(Am, Bm)]
        print("  %-9s A 全轮 %s  中位 %8.2f (min 中位 %7.2f)"
              % (fx, ["%.2f" % x for x in A], statistics.median(A), statistics.median(Am)))
        print("  %-9s B 全轮 %s  中位 %8.2f (min 中位 %7.2f)"
              % (fx, ["%.2f" % x for x in B], statistics.median(B), statistics.median(Bm)))
        print("  %-9s 逐对 Δ %s  中位差 %+8.2f (%+0.1f%%)  | 逐对 Δmin %s  中位差 %+7.2f"
              "  | 同 md5：%s\n"
              % (fx, ["%+.2f" % x for x in d], statistics.median(d),
                 100.0 * statistics.median(d) / statistics.median(A),
                 ["%+.2f" % x for x in dm], statistics.median(dm),
                 all(a["md5"] == b["md5"] for _, a, b in rows)))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
