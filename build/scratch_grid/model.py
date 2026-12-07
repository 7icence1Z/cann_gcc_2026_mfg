#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""v570-scratch-grid cost model.

    python -X utf8 -B build/scratch_grid/model.py            # all three scenarios
    python -X utf8 -B build/scratch_grid/model.py central    # one scenario

WHY THIS MODEL LOOKS THE WAY IT DOES
------------------------------------
An earlier version of this file used an invented roofline (0.29 cycle/pair) and
therefore predicted that the design would LOSE on case 3, which the baseline
runs at 0.184 cycle/pair.  That is not a modelling detail, it is the whole
argument: the baseline itself proves the machine does 0.184 cycle/pair on this
exact operator, in this exact dtype, at K=64.  So the model here

  * derives what the BASELINE achieves per case from its measured microseconds
    (pure arithmetic on a measurement -- no assumption), and
  * builds the DESIGN's per-pair price from an explicit instruction count, using
    0.037 cycle per vector-op-lane as the single calibrated constant (it is what
    makes the baseline's own c3 arithmetic close at 0.184 = 5 ops x 0.037).

The interesting column is therefore not "design vs roofline" but
"design vs what the baseline already achieves on the same cell".  The design
pays a mask-read tax (it decodes the compare mask with scalar loads instead of
GatherMask); on a cell where the baseline is already near the floor that tax
makes it a net LOSS, and the per-case specialisation must then keep the
incumbent implementation.  That is stated, not hidden.

Every number below is [UNVERIFIED]: no judge run, no NPU.
"""
import math
import sys

CLK_GHZ = 1.803          # peak clock of the judging part (Ascend 910B / Atlas A2)
CORES = 40               # AIV cores the repo's own ledgers assume
QMAX = 256               # queries resident per pass (kernel constant)
LMAX = 512               # vector lanes per chunk (kernel constant)
CHUNK_CY = 25            # V->S flag pair cost assumed for the mask handoff

# unit price of the design's inner loop, in cycles per vector-op-lane
OP_CY = 0.037
GATHER_LANES_PER_CY = 5.0   # docs/research/vector_api.md: Gather ~ 5 lanes/cycle

# (label, m, n, k, D, fp16, baseline us, tbest us, baseline score, segmented)
CASES = [
    ("c1",   75,  4096, 32, 3, False,   17.923,  5.313, 25.0, False),
    ("c2",   20,  4096, 32, 2, False,   23.193,  4.603, 19.8, True),
    ("c3", 1410, 20000, 64, 2, False,   71.851, 35.377, 36.4, False),
    ("c4", 4096, 20000, 64, 2, False, 1357.774, 99.879, 13.5, False),
    ("c5", 1040, 60000, 64, 3, True,   940.462, 72.102, 13.7, False),
    ("c6", 8192,  4096, 32, 2, False,  444.356, 58.321, 16.7, False),
    ("c7",   75,  4096, 32, 3, True,    15.210,  5.647, 29.0, False),
    ("c8",   20,  4096, 32, 2, True,    17.413,  4.660, 24.1, True),
]

# scenario = the three constants the design cannot measure without an NPU run
SCEN = {
    # name       mask words  sync  loop  slot_ns  entry_us  lanes  waves_extra
    "central":      (4.0,     25.0,  20.0,   8.0,     15.0,     64.0),
    "pessimistic":  (8.0,     40.0,  30.0,  19.7,     16.4,     64.0),
    "optimistic":   (2.0,     15.0,  12.0,   4.0,     12.0,    128.0),
}


def score(t_us, tbest):
    return 100.0 / (1.0 + math.log(t_us / tbest) / math.log(1.5))


def design_cpp(D, fp16, chunk, mask_cy, sync_cy, loop_cy, lanes):
    """Cycles per (query, point) pair for the tiled engine, one query at a time.

    Per chunk of `chunk` lanes, for one query:
        2D-1 vector ops (Adds/Mul...) + 1 CompareScalar
        chunk/32 scalar mask-word loads   <-- the tax paid instead of GatherMask
        one V->S flag pair
        loop overhead
    plus the fp16 tile cast, which is amortised over the whole tile.
    """
    nvec = 2 * D - 1 + 1                      # D Adds + D Mul + (D-1) Add, then Compare
    vec = nvec * (chunk / lanes) * OP_CY       # cycles for those ops on `chunk` lanes
    words = chunk / 32.0
    mask = words * mask_cy
    cast = 0.0 if not fp16 else (chunk / lanes) * OP_CY   # Cast is one op per lane
    return (vec + mask + cast + sync_cy + loop_cy) / chunk


def run(scen_name):
    mask_cy, sync_cy, loop_cy, slot_ns, entry, lanes = SCEN[scen_name]
    rows = []
    for (lab, m, n, k, D, fp16, base_us, tbest, base_sc, seg) in CASES:
        chunk = 512 if lab not in ("c2", "c8") else 256
        qpc = int(math.ceil(m / float(CORES)))          # queries per core
        pairs_core = qpc * n                            # pairs per core, 1 pass
        cpp = design_cpp(D, fp16, chunk, mask_cy, sync_cy, loop_cy, lanes)

        # de-interleave is paid once per tile and shared by every resident query
        gathers = (n / float(chunk)) * D
        gather_cy = gathers * (chunk / GATHER_LANES_PER_CY) / n / qpc
        cpp += gather_cy

        # multi-batch branch A runs the window twice (count, then head) plus the
        # wrap tail; branch B once.  Only c2 pays for it.
        passes = 1.0
        if seg and m == 20 and lab == "c2":
            passes = 2.0
        scan_us = pairs_core * cpp * passes / (CLK_GHZ * 1e3)

        # write end: every slot is two int64 GM stores, filled or (-1,-1)
        slots_core = math.ceil(m * k / float(CORES))
        write_us = slots_core * slot_ns / 1e3

        waves = int(math.ceil(qpc / float(QMAX)))
        t = entry + 1.2 * (waves - 1) + scan_us + write_us
        rows.append({
            "case": lab, "m": m, "n": n, "k": k, "D": D, "fp16": fp16,
            "base_us": base_us, "base_sc": base_sc, "tbest": tbest,
            "cpp": cpp, "scan": scan_us, "write": write_us,
            "base_cpp": (base_us * 1e-6 * CLK_GHZ * 1e9) / max(1, pairs_core),
            "t": t, "sc": score(t, tbest),
        })
    return rows


def table(title, rows, drop=None):
    print("\n== %s ==" % title)
    print("%-4s %-24s %8s %8s %8s %8s %8s %7s"
          % ("case", "shape m,n,K,D,dt", "base_us", "base_c/pa", "design_c/p", "est_us", "score", "dScore"))
    tot_b = tot_d = 0.0
    for r in rows:
        if drop and r["case"] in drop:
            d = 0.0
            print("%-4s %-24s %8.3f %8.3f %8.3f %8.3f %8.2f %+7.2f  (incumbent kept)"
                  % (r["case"], "%d,%d,%d,D%d,%s" % (r["m"], r["n"], r["k"], r["D"],
                                                     "fp16" if r["fp16"] else "fp32"),
                     r["base_us"], r["base_cpp"], r["cpp"], r["base_us"], r["base_sc"], d))
            tot_b += r["base_sc"]
            tot_d += r["base_sc"]
            continue
        tot_b += r["base_sc"]
        tot_d += r["sc"]
        print("%-4s %-24s %8.3f %8.3f %8.3f %8.3f %8.2f %+7.2f"
              % (r["case"], "%d,%d,%d,D%d,%s" % (r["m"], r["n"], r["k"], r["D"],
                                                 "fp16" if r["fp16"] else "fp32"),
                 r["base_us"], r["base_cpp"], r["cpp"], r["t"], r["sc"], r["sc"] - r["base_sc"]))
    print("mean over 8 cells: baseline %.2f -> design %.2f  (delta %+.2f)"
          % (tot_b / 8.0, tot_d / 8.0, (tot_d - tot_b) / 8.0))


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    names = list(SCEN) if which == "all" else [which]
    for nm in names:
        rows = run(nm)
        table("%s: every path as this package ships it" % nm, rows)
        table("%s: gated -- incumbent implementation kept on c3 and c7" % nm,
              rows, drop={"c3", "c7"})
    print("\n(all figures [UNVERIFIED]: arithmetic only, no judging run, no NPU)")
