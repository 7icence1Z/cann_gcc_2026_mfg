# -*- coding: utf-8 -*-
"""sum22.py —— 把 8 条 run 汇总成报告用的两张表（冷/热 + 逐相），数字全部现算。"""
import pathlib
import re
import statistics as st

HERE = pathlib.Path(__file__).resolve().parent
PH = re.compile(r"PHASE (\S+) k=(-?\d+) rc=(-?\d+) wall_nosync=([\d.]+) sync_only=([\d.]+) "
                r"wall_sync=([\d.]+) dev=([\d.]+)")


def load(name):
    p = HERE / name
    if not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        m = PH.match(line)
        if m:
            out.append(dict(ph=m.group(1), k=int(m.group(2)), wall=float(m.group(6)), dev=float(m.group(7))))
    return out


def by(recs, prefix):
    return [r for r in recs if r["ph"].startswith(prefix)]


def med(xs):
    return st.median(xs) if xs else float("nan")


GROUPS = {
    "a1 (m75 K32 n1024 D3 fp32)": ["run_seq_a1.txt", "run_proof_a1.txt", "run_cold_a1.txt", "run_cold_a1b.txt"],
    "b1 (m20 K16 n1024 D2 bx=by=2 fp32)": ["run_seq_b1.txt", "run_proof_b1.txt", "run_cold_b1.txt", "run_cold_b1b.txt"],
}

for name, files in GROUPS.items():
    print("=" * 100)
    print(name)
    colds, warms = [], []
    phases = {}
    for f in files:
        recs = load(f)
        if not recs:
            continue
        a = by(recs, "A_cold")
        b = by(recs, "B_warm")
        if a:
            colds.append((f, a[0]["wall"], a[0]["dev"]))
        if b:
            warms.append((f, med([x["wall"] for x in b]), med([x["dev"] for x in b]),
                          min(x["wall"] for x in b)))
        for pre in ("C_newin", "C_restore", "D_newout", "E_revisit", "F_newshape", "G_backshape"):
            g = by(recs, pre)
            if g:
                phases.setdefault(pre, []).append((f, med([x["wall"] for x in g]), med([x["dev"] for x in g])))
    print("  COLD 逐进程: " + "  ".join("%s=%.1f/%.1f" % (f.replace("run_", "").replace(".txt", ""), w, d)
                                       for f, w, d in colds))
    print("  COLD 中位: wall=%.1f dev=%.1f  (n=%d, 范围 %.0f~%.0f)"
          % (med([c[1] for c in colds]), med([c[2] for c in colds]), len(colds),
             min(c[1] for c in colds), max(c[1] for c in colds)))
    print("  WARM50 中位: " + "  ".join("%s=%.2f/%.2f(min %.1f)" % (f.replace("run_", "").replace(".txt", ""), w, d, mn)
                                        for f, w, d, mn in warms))
    print("  WARM50 汇总: wall=%.2f dev=%.2f" % (med([w[1] for w in warms]), med([x[2] for x in warms])))
    wm = med([w[1] for w in warms])
    print("  冷/热 = %.1f×" % (med([c[1] for c in colds]) / wm))
    print("  逐相（med wall / med dev，Δ vs 同 run 的 warm 中位）:")
    for pre, rows in phases.items():
        print("    %-12s " % pre + "  ".join("%s=%.1f/%.1f" % (f.replace("run_", "").replace(".txt", ""), w, d)
                                            for f, w, d in rows))
