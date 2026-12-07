# -*- coding: utf-8 -*-
"""delta22.py —— 逐相 Δ（= 相位中位 − 同一 run 的热态中位），wall 与 dev 各一份，用来填报告表。"""
import pathlib
import re
import statistics as st

HERE = pathlib.Path(__file__).resolve().parent
PH = re.compile(r"PHASE (\S+) k=(-?\d+) rc=(-?\d+) wall_nosync=([\d.]+) sync_only=([\d.]+) "
                r"wall_sync=([\d.]+) dev=([\d.]+)")
PHASES = ["C_newin", "C_restore", "D_newout", "E_revisit", "F_newshape", "G_backshape"]


def load(name):
    p = HERE / name
    out = []
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        m = PH.match(line)
        if m:
            out.append(dict(ph=m.group(1), k=int(m.group(2)), wall=float(m.group(6)), dev=float(m.group(7))))
    return out


for tag, seq, prf in (("a1", "run_seq_a1.txt", "run_proof_a1.txt"),
                      ("b1", "run_seq_b1.txt", "run_proof_b1.txt")):
    print("=" * 92)
    print(tag)
    for label, fn in (("seq", seq), ("proof", prf)):
        recs = load(fn)
        warm = [r for r in recs if r["ph"] == "B_warm_x1_o1"]
        ww, wd = st.median([r["wall"] for r in warm]), st.median([r["dev"] for r in warm])
        print("  [%s] warm wall=%.2f dev=%.2f" % (label, ww, wd))
        for pre in PHASES:
            g = [r for r in recs if r["ph"].startswith(pre)]
            if not g:
                continue
            mw, md = st.median([r["wall"] for r in g]), st.median([r["dev"] for r in g])
            print("    %-12s n=%d  wall=%7.2f (Δ%+6.2f)  dev=%7.2f (Δ%+6.2f)  k1_wall=%.2f"
                  % (pre, len(g), mw, mw - ww, md, md - wd, g[0]["wall"]))
