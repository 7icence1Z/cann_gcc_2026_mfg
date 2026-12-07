# -*- coding: utf-8 -*-
"""wild / G: first-principles budget engine for radius (8 judging cells).

NO measurement. Everything is arithmetic on (a) the contract, (b) the given
hardware constants, (c) [REAL] ledger anchors named in the docstrings.
Run:  python -B build/cb01/wild/bounds.py [--test io|launch|store|scan|all]

Model assumptions (each one is a falsifiable statement, see REPORT.md §4):
  RATE   : 1 vector instr (64 lanes f32) per cycle per AIV core.
           Cross-check: c3 full scan (m*n=2.46e7, D=2, 6 ops/64 pairs)
           = 32.1 us vs tbest 32.367 us  -> 0.8% agreement.
           The literal reading of "0.156 cycle/lane" (=10 cycles/instr) would
           predict 321 us for c3, i.e. 4.6x slower than our OWN measured
           69.75 us -> that literal reading is arithmetically refuted.
  OPS    : D=2 distance+compare = 6 ops/64 pairs, D=3 = 9 ops/64 pairs.
  T0     : t0(B) = 3.547 + 0.0812*(B-1) us   [REAL: v579 B=1 3.547, v578 B=48 9.250]
  BW     : 1.30 TB/s aggregate GM, derived from [REAL] "2048-lane block access
           = 1317 cycles" (=24576 B / 1317 cyc = 18.7 B/cyc/core = 33.6 GB/s/core).
  STORE  : scalar GM store issue ~8.5 cyc (UB scalar price used as floor).
  FIXQ   : 60 cycles/query fixed cost for 2 DMA issues + K-list build [ASSUME].
"""
import sys

F = 1.8e9            # cycles / s / core   [given]
CORES = 40           # AIV cores           [given]
BW = 1.30e12         # B/s aggregate       [derived from [REAL] 1317 cyc/2048 pts]
BW_HI = 1.60e12      # B/s, public-spec ballpark for 910B class [DOC, unverified]
T0B, BETA = 3.547, 0.0812   # us  [REAL fit]
STORE_CYC = 8.5
FIXQ = 60.0
GRAN = 32            # GM write granule B  [given]

OPS = {2: 6, 3: 9}

# m, n, D, K, elem bytes, tbest us, our v940 us.  m/n are BINNED UPPER BOUNDS except
# where a [REAL] reading exists ([REAL] v534/v438/AGENTS 0.3); ours = [REAL] BRIEF §1.
CELLS = [
    # id  m       n      D  K    s   tbest    ours      note
    ("c1",    75,    448,  3, 32, 4,   5.130,   8.850, "fp32 D3 K=32 (TP1 M*K=2400)"),
    ("c2",    20,    448,  2, 32, 4,   4.527,   7.240, "fp32 D2 multi-batch"),
    ("c3",  1500,  16384,  2, 64, 2,  32.367,  69.754, "fp16 D2 K>=64"),
    ("c4", 20000,  20480,  2, 64, 4,  85.356, 584.988, "fp32 D2 K>=64 n in [16384,24576)"),
    ("c5",  5100,  60000,  3, 64, 2,  67.390, 266.638, "fp16 D3 K>=64 n in [57344,65536)"),
    ("c6", 32000,   8192,  2, 32, 4,  38.860, 385.774, "fp32 D2 n<8192, m>n"),
    ("c7",    75,    448,  3, 32, 2,   5.197,   8.983, "fp16 D3 K=32 (TP1)"),
    ("c8",    20,    448,  2, 32, 2,   4.660,   7.297, "fp16 D2 multi-batch"),
]


def t0(B):
    return T0B + BETA * (B - 1)


def pairs(m, n):
    return m * n


def scan_us(m, B, L, D):
    if B <= 0:
        return 1e9
    per_q = (L / 64.0) * OPS[D] + FIXQ          # cycles for one query over L points
    return ((m + B - 1) // B) * per_q / F * 1e6  # us (per-core serial)


def write_us(m, B, K):
    """ideal: two contiguous runs of K*8 B per query -> 16*E bytes total."""
    E = m * K
    per_core_bw = BW / CORES
    return (E * 16.0) / B / per_core_bw * 1e6


def io_bytes(c):
    _, m, n, D, K, s, tb, ours, _ = c
    rd = (n + m) * D * s
    wr = 16 * m * K
    return rd, wr


def table_io():
    print("\n### T1  I/O lower bound per cell (bytes) and vs tbest")
    print("| cell | read B | write B | out share | IObound@1.30TB/s us | @1.60 us | tbest us | IO/tbest |")
    print("|---|---|---|---|---|---|---|---|")
    for c in CELLS:
        cid, m, n, D, K, s, tb, ours, _ = c
        rd, wr = io_bytes(c)
        tot = rd + wr
        lo = tot / BW * 1e6
        hi = tot / BW_HI * 1e6
        print("| %s | %d | %d | %.1f%% | %.4f | %.4f | %.3f | **%.3f** |"
              % (cid, rd, wr, 100.0 * wr / tot, lo, hi, tb, lo / tb))


def table_launch():
    print("\n### T2  launch floor t0(B) vs tbest  ->  max block count that CAN reach 1.0x")
    print("| cell | tbest | t0(20) | B_max = 1+(tbest-3.547)/0.0812 | t0(B_max) | body left us |")
    print("|---|---|---|---|---|---|")
    for c in CELLS:
        cid, tb = c[0], c[6]
        bmax = 1 + (tb - T0B) / BETA
        print("| %s | %.3f | %.3f | **%.1f** | %.3f | %.3f |"
              % (cid, tb, t0(20), bmax, t0(int(bmax)), tb - t0(int(bmax))))


def table_floor():
    print("\n### T3  three floors per cell: launch / full-scan compute / I/O")
    print("| cell | m*n | per-pair budget | fullscan us | +t0(20) | IO us | floor=max(launch,IO) | tbest | floor/tbest | ours | ours/fullscan |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    for c in CELLS:
        cid, m, n, D, K, s, tb, ours, _ = c
        p = pairs(m, n)
        full = scan_us(m, 40, n, D)   # 40 blocks, no early exit, no write
        rd, wr = io_bytes(c)
        iou = (rd + wr) / BW * 1e6
        floor = max(T0B, iou)
        print("| %s | %.3g | %.4f | %.1f | %.1f | %.2f | %.3f | %.3f | %.2f | %.3f | %.2f |"
              % (cid, p, tb * 72000.0 / p, full, full + t0(20), iou, floor, tb, floor / tb, ours, ours / full))


def implied_L(c):
    """Largest per-query scan length L consistent with tbest under the model.
    Most generous to the leader: fixed per-query cost = 0, best B.
    Any real fixed cost only shrinks this L, i.e. this is an UPPER bound on L,
    hence a LOWER bound on the density rho that early exit needs."""
    cid, m, n, D, K, s, tb, ours, _ = c
    best = 0.0
    bestB = 0
    for B in range(1, 41):
        wu = write_us(m, B, K)
        rem = tb - t0(B) - wu
        if rem <= 0:
            continue
        cycles_per_q = rem * 1e-6 * F / ((m + B - 1) // B)
        L = cycles_per_q * 64.0 / OPS[D]
        if L > best:
            best, bestB = L, B
    return best, bestB


def split(c, B, L):
    """3-way budget split at (B, L): launch / scan / write, in us."""
    cid, m, n, D, K, s, tb, ours, _ = c
    la = t0(B)
    sc = scan_us(m, B, L, D) - (FIXQ * ((m + B - 1) // B) / F * 1e6)  # strip fixed term
    wu = write_us(m, B, K)
    return la, sc, wu


def table_scan():
    print("\n### T4  inverse problem: how many points per query does tbest imply?")
    print("L_max = generous upper bound (fixed per-query cost = 0). rho_min = K/L_max")
    print("= the smallest fixture density at which early exit alone fits the budget.")
    print("| cell | n | L_max pts/q | L_max/n | rho_min | fullscan us | cut needed | early-exit ok at rho>=15%? |")
    print("|---|---|---|---|---|---|---|---|")
    for c in CELLS:
        cid, m, n, D, K, s, tb, ours, _ = c
        L, B = implied_L(c)
        full = scan_us(m, 40, n, D)
        rho = K / L if L > 0 else 0.0
        ok = "yes (L=%.0f)" % (K / 0.15) if (K / 0.15) <= L else "NO"
        print("| %s | %d | %.0f | %.1f%% | %.2f%% | %.1f | %.1fx | %s |"
              % (cid, n, L, 100.0 * L / n, 100.0 * rho, full, full / tb, ok))


def table_param():
    print("\n### T5  per-query budgets  (aggregate = tbest*72000/m core-cycles;")
    print("      latency allowance = what ONE query may take if a core runs m/B of them serially)")
    print("| cell | cycles/pair | cycles/query aggregate | @B=1 | @B=2 | @B=4 | @B=10 | @B=20 |")
    print("|---|---|---|---|---|---|---|---|")
    for c in CELLS:
        cid, m, n, D, K, s, tb, ours, _ = c
        agg = tb * 72000.0 / m
        row = []
        for B in (1, 2, 4, 10, 20):
            if B > m:
                row.append("n/a")
            else:
                lat = (tb - t0(B)) / ((m + B - 1) // B) * 1800.0
                row.append("%.0f%s" % (lat, "" if lat > 0 else "!"))
        print("| %s | %.4f | %.0f | %s |" % (cid, tb * 72000.0 / pairs(m, n), agg, " | ".join(row)))


def table_capacity():
    print("\n### T6  UB capacity (192512 B) for the unified kernel")
    print("| cell | x resv B | y resv B | E=M*K | out B | Q=64 acc B | x-tile2048 B | fits? |")
    print("|---|---|---|---|---|---|---|---|")
    UB = 192512
    for c in CELLS:
        cid, m, n, D, K, s, tb, ours, _ = c
        xr = n * D * s
        yr = m * D * s
        E = m * K
        acc = 64 * K * 8 + 64 * 4
        xt = 2048 * D * s
        small = min(xr, yr)
        print("| %s | %d | %d | %d | %d | %d | %d | y-res(%.0f%%) |"
              % (cid, xr, yr, E, E * 16, acc, xt, 100.0 * (small + acc + xt) / UB))


def table_store():
    print("\n### T7  the mandatory-store instruction bound (2*E scalar int64 stores)")
    print("| cell | E=M*K | 2E stores | @8.5cyc us | @8.5 vs tbest | scalar-war bytes (2E*32) | x ideal |")
    print("|---|---|---|---|---|---|---|")
    for c in CELLS:
        cid, m, n, D, K, s, tb, ours, _ = c
        E = m * K
        st = 2 * E
        t = st * STORE_CYC / CORES / F * 1e6
        print("| %s | %d | %d | %.1f | %.2f | %.1f MB | 4.0x |" % (cid, E, st, t, t / tb, 2 * E * GRAN / 1e6))


def g1():
    print("\n### G1  'launch impossibility' theorem")
    print("claim: T >= t0(B), so any cell needs B <= 1+(tbest-3.547)/0.0812.")
    print("| cell | tbest | B at t0(20)=5.09 | verdict |")
    print("|---|---|---|---|")
    for c in CELLS:
        cid, tb = c[0], c[6]
        bmax = 1 + (tb - T0B) / BETA
        v = ("IMPOSSIBLE at B=20" if t0(20) >= tb else "ok, body %.3f us" % (tb - t0(20)))
        print("| %s | %.3f | B<=%.1f | %s |" % (cid, tb, bmax, v))
    print("\nfalsifier: beta < 0.030 us/block (=> B<=40 possible) kills this whole theorem.")


def g2():
    print("\n### G2  c6 is store-instruction bound, not algorithm bound")
    for c in CELLS:
        if c[0] != "c6":
            continue
        cid, m, n, D, K, s, tb, ours, _ = c
        E = m * K
        st = 2 * E
        t_meas = 385.774   # [REAL] v940 c6
        cyc = t_meas * 1e-6 * F * CORES
        print("E=%d  2E=%d  current 385.774us*40*1.8G = %.2e core-cycles => %.1f cycles per mandatory store"
              % (E, st, cyc, cyc / st))
        print("8.5 cyc/store model -> %.1f us = %.0f%% of measured 385.774us"
              % (st * STORE_CYC / CORES / F * 1e6, 100.0 * st * STORE_CYC / CORES / F * 1e6 / t_meas))
        print("fix 2E -> 2M stores: %.1f us saved => c6 ~ %.1f us (%.2fx of tbest 38.86)"
              % (st * STORE_CYC / CORES / F * 1e6,
                 t_meas - st * STORE_CYC / CORES / F * 1e6,
                 (t_meas - st * STORE_CYC / CORES / F * 1e6) / tb))
    print("falsifier: if K_c6=8 (E=2.56e5) the store term is only 60us and G2 dies.")


def g3():
    print("\n### G3  c4/c5/c6 need NO spatial index -- 'early exit + 2 DMA / query-tile'")
    print("    is arithmetically enough *iff* the fixture density rho >= rho_min.")
    print("| cell | L_max pts/q | rho_min=K/L_max | early-exit L at rho=15% | verdict |")
    print("|---|---|---|---|---|")
    for c in CELLS:
        if c[0] not in ("c3", "c4", "c5", "c6"):
            continue
        cid, m, n, D, K, s, tb, ours, _ = c
        L, B = implied_L(c)
        Le = K / 0.15
        rho_min = K / L if L else 9.99
        v = ("early exit alone SUFFICES (%.1fx margin)" % (L / Le) if Le <= L else "index mandatory")
        print("| %s | %.0f | %.2f%% | %.0f | %s |" % (cid, L, 100.0 * rho_min, Le, v))
    print("falsifier: if the true rho of cell c is BELOW its rho_min, then L > budget and")
    print("           a real spatial index (grid/CSR) becomes mandatory.")


def table_audit():
    print("\n### T9  per-query SERIAL budget audit at B=40 (the only currency that matters)")
    print("| cell | q/core | serial budget cyc/q | 2K scalar stores cyc | store/budget | early-exit pts fit |")
    print("|---|---|---|---|---|---|")
    for c in CELLS:
        cid, m, n, D, K, s, tb, ours, _ = c
        B = 40
        rem = tb - t0(B) - write_us(m, B, K)
        qpc = (m + B - 1) // B
        cyc = rem / qpc * 1e-6 * F
        st = 2 * K * STORE_CYC
        Lfit = max(0.0, cyc) * 64.0 / OPS[D]
        print("| %s | %d | %.0f | %.0f | %.2fx | %.0f |"
              % (cid, qpc, cyc, st, st / cyc if cyc > 0 else 99.0, Lfit))


def table_residency():
    UB = 192512
    RES = 32000   # room kept for accumulators + pipeline
    print("\n### T10 residency decision + x re-read cost (per core, 33.6 GB/s/core)")
    print("| cell | x B | y B | decision | resident read us | acc(Q=64,K) B |")
    print("|---|---|---|---|---|---|")
    for c in CELLS:
        cid, m, n, D, K, s, tb, ours, _ = c
        xb, yb = n * D * s, m * D * s
        if xb <= UB - RES:
            dec = "x resident"
            rd = xb
        elif yb <= UB - RES:
            dec = "y resident, stream x"
            rd = xb
        else:
            dec = "STREAM smaller"
            rd = min(xb, yb)
        us = rd / (BW / CORES) * 1e6
        print("| %s | %d | %d | %s | %.2f | %d |" % (cid, xb, yb, dec, us, 64 * K * 8 + 256))


def table_8x3():
    print("\n### T8  the 8x3 table (budget split at the self-consistent rho_min, B = argmin T)")
    print("| cell | io floor us | my reachable us (t/tbest) | launch us | scan us | write us | driver |")
    print("|---|---|---|---|---|---|---|")
    for c in CELLS:
        cid, m, n, D, K, s, tb, ours, _ = c
        rd, wr = io_bytes(c)
        iou = (rd + wr) / BW * 1e6
        L, Bm = implied_L(c)
        best = (1e9, 0, 0.0, 0.0, 0.0)
        for B in range(1, 41):
            la, sc, wu = split(c, B, L)
            T = la + sc + wu
            if T < best[0]:
                best = (T, B, la, sc, wu)
        print("| %s | %.3f | **%.1f (%.2fx)** | %.2f | %.1f | %.2f | B=%d |"
              % (cid, iou, best[0], best[0] / tb, best[2], best[3], best[4], best[1]))


def table_blk():
    print("\n### T11  block count is NOT a tunable constant -- it is a readout of body cost")
    print("B*(c) = sqrt(m*c/beta):  c=1240cyc(0.689us, our measured) vs c=180cyc(0.100us) vs c=100cyc")
    print("| cell | m | B*(ours,c=.689us) | B*(c=.100us) | B*(c=.056us) | tbest | B_max(launch only) |")
    print("|---|---|---|---|---|---|---|")
    for c in CELLS:
        cid, m, n, D, K, s, tb, ours, _ = c
        def bs(us):
            return min(40.0, (m * us / BETA) ** 0.5)
        print("| %s | %d | %.1f | %.1f | %.1f | %.3f | %.1f |"
              % (cid, m, bs(1240.0 / 1800.0), bs(0.100), bs(0.056), tb,
                 1 + (tb - 3.466) / BETA))
    print("\n  feasible-with-minimal-body band (c_min = ceil(n/64)*ops + 40cyc for 2 DMA):")
    print("| cell | c_min cyc | B band @c_min | B band @2*c_min | c1/c7 B=20 needs |")
    print("|---|---|---|---|---|")
    for c in CELLS:
        cid, m, n, D, K, s, tb, ours, _ = c
        cmin = (n + 63) // 64 * OPS[D] + 40
        ok1, ok2 = [], []
        for B in range(1, 41):
            allow = (tb - t0(B)) / ((m + B - 1) // B) * 1800.0
            if allow >= cmin:
                ok1.append(B)
            if allow >= 2 * cmin:
                ok2.append(B)
        r1 = "%d..%d" % (ok1[0], ok1[-1]) if ok1 else "NONE"
        r2 = "%d..%d" % (ok2[0], ok2[-1]) if ok2 else "NONE"
        print("| %s | %d | %s | %s | %.0f cyc |" % (cid, cmin, r1, r2, (tb - t0(20)) / ((m + 19) // 20) * 1800.0))


def table_mmax():
    print("\n### T12  the writeback floor BOUNDS the unknown m  (2E scalar stores @9 cyc measured)")
    print("m_max = tbest*F*CORES/(2K*STORE_CYC_GM).  Static bytes alone never bind; instructions do.")
    print("| cell | K | 2K stores cyc | m_max from writeback | m used here | consistent? |")
    print("|---|---|---|---|---|---|")
    for c in CELLS:
        cid, m, n, D, K, s, tb, ours, _ = c
        st = 2 * K * 9.0
        mm = tb * 1e-6 * F * CORES / st
        print("| %s | %d | %.0f | %.1f | %d | %s |"
              % (cid, K, st, mm, m, "yes (uses %.0f%% of budget)" % (100.0 * m / mm) if m <= mm else "NO"))


if __name__ == "__main__":
    arg = (sys.argv[1] if len(sys.argv) > 1 else "--test")
    which = (sys.argv[2] if len(sys.argv) > 2 else "all").lstrip("-")
    if which in ("all", "io"):
        table_io()
    if which in ("all", "launch"):
        table_launch()
    if which in ("all", "floor"):
        table_floor()
    if which in ("all", "scan"):
        table_scan()
    if which in ("all", "param"):
        table_param()
    if which in ("all", "cap"):
        table_capacity()
    if which in ("all", "store"):
        table_store()
    if which in ("all", "audit"):
        table_audit()
    if which in ("all", "blk"):
        table_blk()
    if which in ("all", "res"):
        table_residency()
    if which in ("all", "mmax"):
        table_mmax()
    if which in ("all", "g1"):
        g1()
    if which in ("all", "g2"):
        g2()
    if which in ("all", "g3"):
        g3()
    if which in ("all",):
        table_8x3()
