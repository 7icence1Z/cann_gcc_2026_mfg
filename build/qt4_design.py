# -*- coding: utf-8 -*-
"""
qt4_design.py  --  Q-tile (query-batching) design table for the four microsecond cells.

STOP-CONDITION GATE (from the task):
    if predicted c1 body >= ~1.0 us  (i.e. c1 >~ 7.5 us)  ->  DO NOT WRITE THE KERNEL;
    report the number that kills it.

This script PRINTS arithmetic only.  It writes no kernel and modifies no existing file.
Input tags:  [M] measured / read from source;  [D] derived here;  [A] assumption.

[M] sources
  ALLROADS.md  L11 (tbest), L17-24 (our us), L9 (four-step arithmetic), L28-38 (t0+prep floor)
  AGENTS.md    §0.1 itemised body; §0.7(5) price law (GM 73 / UB 7.4 / mask-word 15.5)
  ops/radius/v940-c2vec/op_kernel/radius.cpp
     L479-483  VEC_CH=1024, VEC_REP=16, VEC_QB=16, VEC_GSL=256   (gate path)
     L849-850  GRID_NB=2048, GRID_QMAX=512                       (grid path: this is c1)
     L949      NB dispatch: c1 is DD=3 -> NB=2048
     L960-991  UB static layout and the 188 KB guard (L989)
     L1233-1350 the per-query inner loop being priced
     L1255 CompareScalar | L1277 GatherMask | L1280 selv = count readback
     L1286-1312 per-hit extraction, paired 64-bit V->S reads (v775), capped by cntq < kk
     L154-159 RadiusPut (int64 GM) vs the sink-row writes actually used by grid arm
"""

# ------------------------------------------------------------------ [M] inputs
TBEST = [5.130, 4.527, 32.367, 85.356, 67.390, 38.860, 5.197, 4.660]
OURS  = [8.850, 7.240, 69.754, 584.988, 266.638, 385.774, 8.983, 7.297]
LN15  = 0.405465

GHZ      = 1.803      # cycles quoted at 1.803 GHz
T0_A     = 3.466      # t0(B) = 3.466 + 0.0812*B
T0_B     = 0.0812
PREP     = 1.381      # table build + point DMA + de-interleave (v940, pfl=0)
K1       = 32         # k for c1/c2/c7/c8
M1       = 75         # m for c1/c7
M2       = 20         # m for c2/c8
BDIM     = 20         # blockDim, us cells
NB_C1    = 2048       # L949: DD=3 -> NB=2048
LANES    = 64
DENSITY  = 0.036      # [M] cycle/lane, dense law

P_UB     = 7.4        # [M] UB scalar access price
P_GM     = 88.0       # [M] GatherMask per call (v859-probe-gm8x)
P_VS_LO  = 177.0      # [M] V->S dependency chain
P_VS_HI  = 228.0


def t0(B):
    return T0_A + T0_B * B


def nq_per_core(m, B):
    """queries on the BINDING (fullest) core, and on the emptiest."""
    return -(-m // B), m // B


def score(t, tb):
    """FOUR STEPS, in order:  ratio -> ln(ratio)/ln1.5 -> +1 -> 100/
       (step 2 is the LOG-ratio divided by ln1.5; skipping the ln inflates the result)."""
    import math
    ratio = t / tb
    s2 = math.log(ratio) / LN15
    s3 = 1.0 + s2
    return ratio, s2, s3, 100.0 / s3


# ------------------------------------------------------------ decompose the body
# The measured body is per core and set by the FULLEST core (m=75,B=20 -> 15 cores
# carry 4 queries, 5 cores carry 3).  So cycles/query must be anchored to 4, not 3.75.
C1_NOW   = OURS[0]
BODY_NOW = C1_NOW - t0(BDIM) - PREP            # 2.379 us
NQF, NQE = nq_per_core(M1, BDIM)               # 4, 3
PQ1      = BODY_NOW * 1e-6 * GHZ * 1e9 / NQF   # [D] cycles/query on the binding core
PQ1_AVG  = BODY_NOW * 1e-6 * GHZ * 1e9 / (M1 / BDIM)   # 1144: the task's average basis

# lane part: the block loop stops as soon as cntq reaches k, and with a 10-20% hit rate
# 32 hits are found inside the FIRST NB=2048 block -> exactly one 2048-lane pass/query.
LANE_PART = NB_C1 * DENSITY                    # 73.7 cyc
LANE_ALT  = 3072 * DENSITY                     # 110.6 cyc (task's 3072-point basis)


def costs(vs, lane):
    coord = 7.0 * P_UB            # [D] qfl/qy0/qy1/qy2 GetValue + qct/qfl SetValue
    serial = PQ1 - lane           # [D]
    batch = P_GM + vs             # [D] GatherMask + count readback: separable across Q
    extract = serial - batch - coord     # [D] residual = per-hit extraction, capped at k hits
    return dict(coord=coord, serial=serial, batch=batch, extract=extract,
                per_hit=extract / K1)


# ---- demultiplexing a Q-MIXED hit list back into per-query lists (the trap the
# ---- task flagged): one GatherMask over [q0|q1|q2|q3] lanes returns ONE ascending
# ---- compacted list with the queries interleaved by lane.  Splitting it costs either
# ----   (a) 1 scalar qid compare per hit   -> per-hit, NEVER amortised
# ----   (b) 4 vector ops + 1 readback per group -> amortised over Q
DEMUX_A = K1 * P_UB                          # [D] 237 cyc/query, per hit
DEMUX_B = 4 * 73.0 + 200.0                   # [D] 492 cyc/GROUP (per-op floor 73)


def pq(Q, vs, lane, demux='b'):
    """cycles/query at batch width Q. demux=None is the (impossible) free case.
       demux only exists once Q>=2 -- at Q=1 nothing is mixed, nothing to split."""
    c = costs(vs, lane)
    d = 0.0
    if Q >= 2:
        if demux == 'a':
            d = DEMUX_A
        elif demux == 'b':
            d = DEMUX_B / Q
    return lane + c['coord'] + c['extract'] + c['batch'] / Q + d, c


def predict(B, Q, vs, lane, demux='b'):
    """full c1 prediction in us"""
    nqf, _ = nq_per_core(M1, B)
    p, c = pq(Q, vs, lane, demux)
    body = nqf * p / (GHZ * 1e9) * 1e6
    return t0(B) + PREP + body, body, p, c


def main():
    W = 84
    print("=" * W)
    print("qt4_design.py -- Q-tile design table  (Q queries in one vector register group)")
    print("Every timing below is [DERIVED] from measured inputs. NOTHING was run on an NPU.")
    print("=" * W)

    print("\n[0] measured anchor (not re-derived)")
    print("    c1 = %.3f us | t0(B=%d) = %.3f | prep = %.3f  ->  body = %.3f us"
          % (C1_NOW, BDIM, t0(BDIM), PREP, BODY_NOW))
    print("    m = %d, B = %d  ->  fullest core %d queries, emptiest %d (avg %.2f)"
          % (M1, BDIM, NQF, NQE, M1 / BDIM))
    print("    body/%d = %.0f cyc/query  [binding core]   (the task's %.0f is body/3.75 = avg basis)"
          % (NQF, PQ1, PQ1_AVG))

    # ------------------------------------------------------------- [1] calibrate
    print("\n[1] does the price model reproduce 8.850 us at Q=1?  (calibration)")
    c1, body, p, c = predict(BDIM, 1, 200.0, LANE_PART)
    print("    serial/query       = %.0f cyc  (%.0f total - %.1f lane)" % (c['serial'], PQ1, LANE_PART))
    print("    batchable          = %.0f  = GatherMask %.0f + count-readback V->S %.0f"
          % (c['batch'], P_GM, 200.0))
    print("    NON-batchable      = %.0f  = extraction %.0f + coord UB %.0f"
          % (c['extract'] + c['coord'], c['extract'], c['coord']))
    print("    extraction         = %.0f / %d hits = %.1f cyc/hit" % (c['extract'], K1, c['per_hit']))
    print("    primitive check    : paired 64-bit reads %.1f/hit + 2 UB writes %.1f/hit = %.1f/hit  %s"
          % ((K1 / 2) * P_UB / K1, 2 * P_UB, (K1 / 2) * P_UB / K1 + 2 * P_UB,
             "consistent" if abs((K1 / 2) * P_UB / K1 + 2 * P_UB - c['per_hit']) < 6 else "MISMATCH"))
    print("    model c1 at Q=1    = %.3f us  vs measured %.3f  -> %.2f%% error"
          % (c1, C1_NOW, 100.0 * (c1 - C1_NOW) / C1_NOW))

    # ------------------------------------------------------------ [2] the layout
    Q = 4
    print("\n[2] lane layout (Q=4) and the op-count identity")
    print("    lanes  0-15 = q0 over 16 points | 16-31 = q1 | 32-47 = q2 | 48-63 = q3")
    print("    ops per query: today 9 (3 Adds + 3 Mul + 2 Add + 1 CompareScalar) + 1 GatherMask")
    print("                   batched 9 + 1 per GROUP, but lanes are re-partitioned:")
    print("                   n/64 = %d ops/query today   vs   n/(64/4) = %d ops per 4 queries = %d/query"
          % (NB_C1 // LANES, NB_C1 // (LANES // Q), (NB_C1 // (LANES // Q)) // Q))
    print("    => op count identical. ARITHMETIC WIN = EXACTLY 0. The only possible win")
    print("       is amortising serial work; anyone claiming an arithmetic win is wrong.")

    # --------------------------------------------------------------- [3] Q table
    print("\n[3] predicted c1 per Q   (V->S mid 200, lane %.1f = one 2048-lane pass)" % LANE_PART)
    print("    'free' = the impossible case where the mixed hit list demuxes for 0 cyc")
    print("    %-4s %-8s %-9s %-9s %-10s %-9s %-9s %-7s" %
          ("Q", "batch/Q", "demux/Q", "cyc/query", "us/query", "body us", "c1 us", "score"))
    for Qi in (1, 2, 3, 4):
        pf, c = pq(Qi, 200.0, LANE_PART, None)
        pb, _ = pq(Qi, 200.0, LANE_PART, 'b')
        c1f = t0(BDIM) + PREP + NQF * pf / (GHZ * 1e9) * 1e6
        c1b = t0(BDIM) + PREP + NQF * pb / (GHZ * 1e9) * 1e6
        print("    %-4d %-8.0f %-9.0f %-9.0f %-10.4f %-9.3f %-9.3f %-7.2f   (free-case c1 %.3f)"
              % (Qi, c['batch'] / Qi, (DEMUX_B / Qi) if Qi >= 2 else 0.0, pb,
                 pb / (GHZ * 1e9) * 1e6, NQF * pb / (GHZ * 1e9) * 1e6, c1b,
                 score(c1b, TBEST[0])[3], c1f))
    print("    Q<=%d is the hard ceiling: only %d queries reside in the fullest core." % (NQF, NQF))
    print("    demux (a) = 1 qid compare per hit = %.0f cyc/query, never amortised;" % DEMUX_A)
    print("    demux (b) = 4 vector ops + 1 readback per group = %.0f cyc/group." % DEMUX_B)
    print("    gross saving at Q=4 = %.0f*(1-1/4) = %.0f cyc; demux(b)/query = %.0f -> NET %+.0f cyc/query"
          % (c['batch'], c['batch'] * 0.75, DEMUX_B / 4, c['batch'] * 0.75 - DEMUX_B / 4))

    print("\n    V->S sensitivity at Q=4 (demux b):")
    for vs in (P_VS_LO, P_VS_HI):
        c1, body, p, c = predict(BDIM, 4, vs, LANE_PART, 'b')
        print("      V->S=%3.0f -> %6.1f cyc/query, body %.3f us, c1 %.3f us (%.4fx, score %.2f)"
              % (vs, p, body, c1, c1 / TBEST[0], score(c1, TBEST[0])[3]))

    # ---------------------------------------------------------------- [4] floor
    print("\n[4] Q -> infinity  (the number that decides the question)")
    print("    NOTE: the floor = PQ1 - batchable, i.e. it depends ONLY on the batchable")
    print("    share (GatherMask + count readback). The lane/extraction split is irrelevant.")
    print("    %-9s %-8s %-11s %-9s %-8s" % ("V->S", "batch", "floor cyc/q", "body us", "c1 us"))
    for vs in (P_VS_LO, 200.0, P_VS_HI):
        c1, body, p, c = predict(BDIM, 10 ** 9, vs, LANE_PART, None)
        print("    %-9.0f %-8.0f %-11.1f %-9.3f %-8.3f" % (vs, P_GM + vs, p, body, c1))
    c1inf, bodyinf, pinf, c = predict(BDIM, 10 ** 9, 200.0, LANE_PART, None)
    print("    non-batchable share of serial cost = %.0f/%.0f = %.1f%%"
          % (c['extract'] + c['coord'], c['serial'],
             100.0 * (c['extract'] + c['coord']) / c['serial']))

    # ------------------------------------------------------------- [5] UB bytes
    print("\n[5] UB bytes for c1 (DD=3, NB=%d, QM=512, fp32)" % NB_C1)
    mk = (((NB_C1 // 8) + 32) + 31) // 32 * 32
    base = mk + NB_C1 * 4 * 7 + NB_C1 * 3 * 4 + 512 * 4 * 4 + 512 * 4
    sink = 2 * 4096 * 8
    extra = NB_C1 * 3 * 4            # tiled query-coordinate plane; ix table reuses oIX (L967, unused)
    tot = base + sink + extra
    print("    mk+c0,c1,c2,d2,tt,ix,ixb+raw+qy0..qfl = %d B (%.1f KB)" % (base, base / 1024.0))
    print("    + sink rows w0/w1 (2 x 4096 x 8)      = %d B (%.1f KB)" % (base + sink, (base + sink) / 1024.0))
    print("    + Q-tile tiled-y plane (%d x 3 x 4 B)  = %d B (%.1f KB)" % (NB_C1, tot, tot / 1024.0))
    print("    guard at L989 = 188 KB -> headroom %.1f KB  %s"
          % ((188 * 1024 - tot) / 1024.0,
             "fits but at %.1f%% of budget" % (100.0 * tot / (188 * 1024)) if tot <= 188 * 1024
             else "OVERFLOW: arm would return false and never run"))

    # ------------------------------------------------------------- [6] c2 / c8
    print("\n[6] c2 / c8: structurally impossible -- stated plainly")
    print("    m = %d, B = min(20, m) = %d  ->  exactly %d query per core." % (M2, M2, M2 // BDIM))
    print("    Q-batching needs Q>=2 queries resident in ONE core. There is 1. So Q=1=today.")
    print("    Moving queries into a core means lowering B; that raises body/core 1:1:")
    print("    %-4s %-10s %-9s %-9s %-9s" % ("B", "q/core", "body us", "t0 us", "c1 us"))
    for B in (20, 10, 8):
        nqf, _ = nq_per_core(M1, B)
        for Qi in (min(nqf, 4),):
            c1, body, p, c = predict(B, Qi, 200.0, LANE_PART)
            print("    %-4d %-10d %-9.3f %-9.3f %-9.3f   (Q=%d)" % (B, nqf, body, t0(B), c1, Qi))
    print("    => c2/c8 (m=20,B=20) get nothing at all; c1/c7 are the only reachable cells.")

    # -------------------------------------------------------------- [7] verdict
    print("\n[7] VERDICT against the stop condition (body < 1.0 us / c1 <= 7.5 us)")
    c14, body4, p4, _ = predict(BDIM, 4, 200.0, LANE_PART)
    print("    Q=4  (reachable ceiling) : body %.3f us -> c1 %.3f us   %s"
          % (body4, c14, "PASS" if body4 < 1.0 else "FAIL"))
    print("    Q=inf (not implementable): body %.3f us -> c1 %.3f us   %s"
          % (bodyinf, c1inf, "PASS" if bodyinf < 1.0 else "FAIL"))
    print("    KILLER: %.0f of %.0f serial cycles/query (%.0f%%) are per-hit extraction plus"
          % (c['extract'] + c['coord'], c['serial'], 100.0 * (c['extract'] + c['coord']) / c['serial']))
    print("            per-query coordinate traffic. Both are invariant under Q-batching, and")
    print("            extraction is capped by the CONTRACT at k=%d hits (cntq < kk, L1286-1312)." % K1)
    print("    Floor even at Q=inf: body %.2f us, %.1fx the 1.0 us gate." % (bodyinf, bodyinf / 1.0))

    # ---------------------------------------------- [8] four-step arithmetic
    print("\n[8] what the mechanism is worth, four steps each, no shortcuts")
    print("    ratio -> ln(ratio)/0.405465 -> +1 -> 100/ ; c1 and c7 share the same")
    print("    per-query economics (D=3, m=75, B=20). c2/c8 excluded: Q=1, no mechanism.")
    for tag, dm in (("FREE  (impossible: demux costs 0)", None),
                    ("DEMUX (the honest model, b)" , 'b')):
        _, body_q4, _, _ = predict(BDIM, 4, 200.0, LANE_PART, dm)
        d_body = BODY_NOW - body_q4
        tot = 0.0
        print("\n    --- %s : Q=4 body %.3f us (-%.3f)" % (tag, body_q4, d_body))
        for idx, name in ((0, "c1"), (6, "c7")):
            before, after = OURS[idx], OURS[idx] - d_body
            sb, sa = score(before, TBEST[idx]), score(after, TBEST[idx])
            print("        %s %.3f -> %.3f : %.4f->%.4f->%.4f->%.2f  ||  %.4f->%.4f->%.4f->%.2f  || %+.2f"
                  % (name, before, after, sb[0], sb[1], sb[2], sb[3],
                     sa[0], sa[1], sa[2], sa[3], sa[3] - sb[3]))
            tot += sa[3] - sb[3]
        print("        mean delta = %+.2f/8 = %+.3f   %s"
              % (tot, tot / 8.0, "CLEARS the +0.5 bar (but this case cannot be built)"
                 if tot / 8.0 >= 0.5 else "SHORT of the +0.5 firing bar"))
    print("\n    Reading: the honest case delivers %.3f us on c1 (%.1fx c1's +-0.05 us band, so"
          % (BODY_NOW - predict(BDIM, 4, 200.0, LANE_PART, 'b')[1],
             (BODY_NOW - predict(BDIM, 4, 200.0, LANE_PART, 'b')[1]) / 0.05))
    print("    it WOULD be visible on a shot) but only %.2f mean -- below the firing bar,"
          % (sum(score(OURS[i] - (BODY_NOW - predict(BDIM, 4, 200.0, LANE_PART, 'b')[1]), TBEST[i])[3]
                  - score(OURS[i], TBEST[i])[3] for i in (0, 6)) / 8.0))
    print("    and it needs a 24.6 KB UB layout at 94.8% of the 188 KB gate plus a whole new")
    print("    per-hit demux stage. The demux-free case is the only one that clears +0.5.")

    print("\n    => STOP. Kernel not written. Reporting the killing number instead.")
    print("=" * W)


if __name__ == "__main__":
    main()
