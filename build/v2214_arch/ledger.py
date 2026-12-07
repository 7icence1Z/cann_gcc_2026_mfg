# -*- coding: utf-8 -*-
"""v2214 arch2x -- reproducible cost ledger for `RadiusGlobalCSR` stage 5/6 (c4 / c5).

Prices are the repo's calibrated laws (OPLAW.md / AGENTS.md 0.7 #5):
  A (dependency chain):  73 + 0.036*L   per vector op
  B (pipelined):      14.60 + 0.036*L   per vector op
  UB scalar access 7.4 ; GM scalar store 20 ; GM scalar load 73 ;
  DMA launch 30 ; PipeBarrier<PIPE_V> 1.04 ; V_S/S_V flag 73
theta = 0.856 = the interpolation that reproduced the 419.368 us reading (v2161).

Everything printed here is [MODEL] unless marked [STATIC] (read out of the source).
Nothing here is a measurement; the only real readings quoted are the parent
package's judge numbers (c4 = 421 us, c5 = 196 us) which are inputs, not outputs.

Run:  python -X utf8 -B build\\v2214_arch\\ledger.py
"""
import sys

THETA = 0.856


def A(L):
    return 73.0 + 0.036 * L


def B(L):
    return 14.60 + 0.036 * L


def P(L):
    return THETA * A(L) + (1.0 - THETA) * B(L)


FLAG = 73.0
UB_S = 7.4
GM_S = 20.0
GM_L = 73.0
DMA = 30.0
PB = 1.04
LANE = 1.0 / 64.0          # one lane-cycle at peak

C = {}                     # c4 shape, all [STATIC] from radius.cpp
C["m"] = 25600
C["blockDim"] = 40
C["D"] = 2
C["k"] = 64
C["kk8"] = 64
C["G"] = 32
C["S"] = 400
C["ccap"] = 1280
C["pcap"] = 4096
C["nOwn"] = C["m"] // C["blockDim"]   # 640 queries per core
# each core owns m/blockDim = 640 queries ; queries are bucketed by cell, and a
# core owns C/blockDim = 1024/40 = 25.6 cell slots, of which only S/blockDim = 10
# are non-empty for c4 (S=400 active of G*G=1024) => E[qn] = 640/25.6 = 25.15
# (matches build/c4_250us DESIGN "Sigma qn = 644, E[qn] = 25.15").
C["qn"] = 25                           # queries per (non-empty) cell, per core
C["cellsPerCore"] = C["S"] // C["blockDim"]   # 10 non-empty cells per core
C["cellSlots"] = C["G"] * C["G"] // C["blockDim"]   # 25.6 slots per core
C["al"] = 512                          # v2161 probe: used=504 -> al64=512
C["as"] = C["al"]                      # v2177: as = al  (L4919)
C["TbB"] = max(1, min(16, C["pcap"] // C["as"]))
C["nb"] = min(C["TbB"], C["pcap"] // 2 // C["kk8"])
C["w"] = C["nb"] * C["as"]
C["batches"] = C["cellsPerCore"] * -(-C["qn"] // C["nb"])
C["pool9"] = 9 * (20000 // C["S"])     # geometric points in the 3x3 neighbourhood

CYC_US = 421.0 / (1184.0 * 640.0)      # one AIV cycle in us (1.8 GHz), from 1184 cq @ 421 us

print("=" * 78)
print("PART A  c4 live parameters  [STATIC from radius.cpp v2202]")
print("=" * 78)
for k in ("m", "blockDim", "D", "k", "G", "S", "ccap", "pcap", "al", "as",
          "TbB", "nb", "w", "qn", "nOwn", "cellsPerCore", "cellSlots", "batches"):
    print("  %-14s = %s" % (k, C[k]))
print("  pool 3x3 geometric mean P = 9*n/S = %d   (n=20000); al64 = 512" % C["pool9"])
print("  al64 over n in [16384,24576) : 448 .. 576  =>  nb = 7 .. 9")
print("  *** nb is NOT a free knob:  nb = pcap / as  (as = al)  ***")
print("  *** w  = nb*as  = 4096 = pcap  exactly     ***")

al, asz, nb, w = C["al"], C["as"], C["nb"], C["w"]

# ---- per-batch op table, verbatim from L4941..L5126 -------------------------
# (label, lanes, count, kind)  kind: 'v' vector op, 'g' GatherMask, 's' scalar, 'd' dma, 'b' barrier
OPS = [
    ("Adds  dim (per query)",            al,  2 * nb, "v"),
    ("Mul   dim",                        w,   2,      "v"),
    ("Add   d=1",                        w,   1,      "v"),
    ("Adds  ignSame penalty",            al,  nb,     "v"),
    ("Mul/Mins/Adds/Muls/Add penalty",   w,   5,      "v"),
    ("CompareScalar",                    w,   1,      "v"),
    ("Duplicate row32 (-1)",             nb * 64, 1,  "v"),
    ("Duplicate dd (-1)",                w,   1,      "v"),
    ("GatherMask",                       al,  nb,     "g"),
    ("Cast row (nc8<=64)",               64,  nb,     "v"),
    ("Cast row64",                       nb * 64, 1,  "v"),
    ("pCN scalar GM store",              0,   nb,     "s"),
    ("qif/nhv scalar read",              0,   2 * nb, "s"),
    ("DataCopyPad o1 row(512B)",         0,   nb,     "d"),
    ("DataCopyPad qcb/qif",              0,   4,      "d"),
    ("PipeBarrier<PIPE_V>",              0,   14,     "b"),
    ("PipeBarrier<PIPE_ALL>",            0,   2,      "b"),
]

print()
print("=" * 78)
print("PART B  per-batch op table (al=%d as=%d nb=%d w=%d)" % (al, asz, nb, w))
print("=" * 78)
print("  %-34s %6s %5s %9s %9s %9s" % ("op", "lanes", "cnt", "priceA", "priceB", "mixed"))
tot = {"v": 0, "g": 0, "s": 0, "d": 0, "b": 0, "lanes": 0, "A": 0.0, "B": 0.0, "P": 0.0}
for name, L, n, kind in OPS:
    if kind == "v":
        pa, pb, pm = n * A(L), n * B(L), n * P(L)
    elif kind == "g":
        pa = pb = pm = n * (FLAG + 0.036 * L)      # GatherMask priced like an op
    elif kind == "s":
        pa = pb = pm = n * (GM_S if "GM" in name else UB_S)
    elif kind == "d":
        pa = pb = pm = n * DMA
    else:
        pa = pb = pm = n * PB
    print("  %-34s %6d %5d %9.1f %9.1f %9.1f" % (name, L, n, pa, pb, pm))
    tot["A"] += pa
    tot["B"] += pb
    tot["P"] += pm
    tot["lanes"] += L * n
    if kind != "v":
        tot[kind] += n
    else:
        tot[kind] += n
print("  " + "-" * 74)
nv = sum(n for _, _, n, k in OPS if k == "v")
ng = sum(n for _, _, n, k in OPS if k == "g")
print("  per batch: %d vector ops (+%d GatherMask = %d V-queue ops), %d scalar, %d DMA, %d barrier"
      % (nv, ng, nv + ng, sum(n for _, _, n, k in OPS if k == "s"),
         sum(n for _, _, n, k in OPS if k == "d"),
         sum(n for _, _, n, k in OPS if k == "b")))
print("  lane work          = %d lanes = %.0f cycle  (%.1f%% of mixed price)"
      % (tot["lanes"], tot["lanes"] * LANE, 100.0 * tot["lanes"] * LANE / tot["P"]))
print("  issue wall (73/op) = %.0f cycle  (%.1f%% of mixed price)"
      % ((nv + ng) * 73.0, 100.0 * (nv + ng) * 73.0 / tot["P"]))
print("  mixed price / batch = %.0f cycle  (A %.0f / B %.0f)"
      % (tot["P"], tot["A"], tot["B"]))

# ---- per-core roll-up ------------------------------------------------------
print()
print("=" * 78)
print("PART C  per-core roll-up  [MODEL]")
print("=" * 78)
batch = tot["P"]
ids = C["batches"]
stage5_batch = batch * ids
poolDma = C["cellsPerCore"] * 9 * (3 + 1) * DMA if C["D"] == 2 else 0
poolSort = C["cellsPerCore"] * (16 * 150 + 15 * 200)      # 512-lane Sort32+MrgSort tree
stage5 = stage5_batch + poolDma + poolSort
print("  batches / core            = %d  (= %d active cells x ceil(%d/%d))"
      % (ids, C["cellsPerCore"], C["qn"], nb))
print("  batch loop                = %d x %.0f = %.0f cycle" % (ids, batch, stage5_batch))
print("  pool DMA (9x4 per cell)   = %.0f cycle" % poolDma)
print("  whole-pool sort (spOK)    = %.0f cycle" % poolSort)
print("  stage 5 total             = %.0f cycle = %.0f us"
      % (stage5, stage5 * CYC_US))
print("  cross-check: judge c4 = 421 us ; bucket table (w_c4c5_2x) says stage5 = 213 us")
print("  => model / measured = %.2f" % (stage5 * CYC_US / 213.0))

# ---- what is per-query and un-batchable -----------------------------------
print()
print("=" * 78)
print("PART D  the per-query floor (ops that cannot be shared between queries)")
print("=" * 78)
per_query = [
    ("Adds dim0/dim1",        2 * A(al),          "inherent: 1 broadcast per query per dim"),
    ("GatherMask",             FLAG + 0.036 * al, "inherent: compaction is per query"),
    ("Cast row int64",         A(64),             "inherent: 64-lane row"),
    ("pCN GM store",           GM_S,              "inherent"),
    ("o1 row DMA",             DMA,               "inherent"),
    ("qif/nhv read",           2 * UB_S,          "inherent"),
]
s = 0.0
for name, c, why in per_query:
    print("  %-22s %7.1f cycle   %s" % (name, c, why))
    s += c
print("  " + "-" * 74)
print("  floor / query = %.0f cycle  =>  %.0f cycle/core = %.0f us"
      % (s, s * C["nOwn"], s * C["nOwn"] * CYC_US))
print("  observed per-query tail (bucket (4), w_c4c5_2x) = 200 cq = 71 us")
print("  => this list is an UPPER bound: measured/model = %.2f, i.e. these ops"
      % (200.0 / s))
print("     already overlap each other in practice. It is a floor only in the")
print("     sense that NOT ONE of them can be removed without breaking the contract.")

# ---- ceilings -------------------------------------------------------------
print()
print("=" * 78)
print("PART E  ceilings")
print("=" * 78)
print("  E1 pure lane work of the whole stage-5 batch loop:")
lanes5 = tot["lanes"] * ids
print("     %d lanes/core = %.0f cycle = %.0f us  (%.0f%% of the 421 us)"
      % (lanes5, lanes5 * LANE, lanes5 * LANE * CYC_US,
         100.0 * lanes5 * LANE * CYC_US / 421.0))
stage5_B = stage5_batch / tot["P"] * tot["B"] + poolDma + poolSort
print("  E2 stage-5 if EVERY op were priced at law B (no 73-cycle base):")
print("     %.0f cycle = %.0f us  => stage 5 shrinks %.0f us => c4 = %.0f us"
      % (stage5_B, stage5_B * CYC_US, (stage5 - stage5_B) * CYC_US,
         421.0 - (stage5 - stage5_B) * CYC_US))
print("     i.e. even a PERFECT scheduler on the same op sequence only reaches ~%.0f us"
      % (421.0 - (stage5 - stage5_B) * CYC_US))
print("  E3 stage-5 if the pool shrinks 4x (C=1600, al=128) -- lanes only, op count SAME:")
print("     lane term 0.036*L falls by 75%% of the 13.1M pool pairs = %.1f us saved"
      % (0.036 * 13.1e6 * 0.75 / 40.0 * CYC_US))
print("     => shrinking the pool is worth single-digit us: the loop is ISSUE")
print("        bound, not lane bound.  (c4_big_gain 6 says the same.)")
print("  E4 best legal stack (model), nothing above needs a new architecture:")
items = [("v2167 ignSame single-lane mask  (built + gated, never fired)", -9, -46),
         ("stage-6: qi Gather -> Brcb broadcast (P0 of v2210 audit)",      -1, -24),
         ("stage-6: cnt Gather (run-length decode) -> DELETE",             0,   0)]
lo = sum(i[1] for i in items)
hi = sum(i[2] for i in items)
for n, a_, b_ in items:
    print("     %-62s %+4d .. %+4d us" % (n, a_, b_))
print("     TOTAL %+d .. %+d us  =>  c4 %.0f .. %.0f us" % (lo, hi, 421 + lo, 421 + hi))

# ---- c5 -------------------------------------------------------------------
print()
print("=" * 78)
print("PART F  c5 (DD=3, fp16) live parameters  [STATIC]")
print("=" * 78)
print("  pcap = 2048 (DD==3, L3458) ; ccap = 1736 ; al64 = 1728 ; as = al")
print("  TbB = pcap/as = 2048/1728 = 1  => nb = 1, w = 1728")
print("  spOK = false (qsArm) => the whole-pool sort is NOT paid (L4907)")
print("  per query: 3 x Adds(1728) + 3 Mul + 2 Add + Compare + GatherMask(1728)")
print("             + 96-lane Sort32/MrgSort + nhx per-hit scalar slot fill")
d3 = 3 * A(1728) + 3 * A(1728) + 2 * A(1728) + A(1728) + (FLAG + 0.036 * 1728)
sort96 = 3 * (FLAG + 0.036 * 96) + (FLAG + 0.036 * 192)
print("  [MODEL] distance chain  = %.0f cycle/query" % d3)
print("  [MODEL] 96-lane sort    = %.0f cycle/query" % sort96)
print("  [MODEL] per-hit fill    ~ 40 x (%0.1f + %0.1f + 2*%0.1f) = %.0f cycle/query"
      % (FLAG / 4, UB_S, UB_S, 40 * (FLAG / 4 + 3 * UB_S)))
print("  judge c5 = 196 us / 128 queries per core = %.0f cycle/query"
      % (196.0e3 / 128.0))
print("RESULT: LEDGER OK")
sys.exit(0)
