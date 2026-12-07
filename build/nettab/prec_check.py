# -*- coding: utf-8 -*-
"""v2561-nettab: exhaustive fp32 check of the DD==3 single-table round trip.

Question 1: table holds (float)(j*st); after GatherMask the value is exactly (float)(j*st).
            Publish row = Muls(tmpf, fl(1/st)) ; must equal (float)j for every j in [0, 2048].
Question 2: prefill = -(float)st ; Muls by fl(1/st) must be <= 0 (magic chain Mins) and
            Cast(ROUND) must give -1.
All arithmetic in numpy float32 (IEEE-754 binary32, round-to-nearest-even) = AscendC fp32 semantics.
"""
import numpy as np

NMAX = 2048
ok_all = True
for st in (12, 8):
    inv = np.float32(1.0) / np.float32(st)          # fl(1/st)
    js = np.arange(0, NMAX + 1, dtype=np.int64)
    tab = (js * st).astype(np.float32)               # exact: <= 24576 < 2^24
    back = (tab * inv).astype(np.float32)            # Muls by fl(1/st)
    exact = np.array([np.float32(float(j)) for j in js], dtype=np.float32)
    bad = np.nonzero(back != exact)[0]
    print("st=%d  fl(1/st)=%.12g (0x%08x)" % (st, float(inv), inv.view(np.uint32)))
    print("  tab exact check  : max |tab-(j*st)| =", np.max(np.abs(tab.astype(np.float64) - js * st)))
    print("  j*st*fl(1/st)==j : bad_count=%d  first=%s" % (bad.size, bad[:8]))
    if bad.size:
        j = int(bad[0])
        print("     j=%d  got=%.12g  want=%d  delta=%.3e" % (j, float(back[j]), j, float(back[j]) - j))
        # does it at least round (CAST_ROUND) to j, and stay >= 0?
        r = np.floor(back[bad].astype(np.float64) + 0.5)
        print("     round-trip to int after ROUND: mismatches =", int(np.sum(r != bad.astype(np.float64))))
        ok_all = False
    # empty-slot prefill: -st  ->  -1
    neg = np.float32(-float(st)) * inv
    print("  prefill -(st)*fl(1/st) = %.12g   exact -1.0f? %s   <=0? %s"
          % (float(neg), neg == np.float32(-1.0), neg <= np.float32(0.0)))
print("RESULT: EXACT" if ok_all else "RESULT: NOT-EXACT (needs Div instead of Muls)")
