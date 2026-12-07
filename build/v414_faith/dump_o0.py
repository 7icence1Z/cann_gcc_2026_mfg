"""Dump cap_<arm>_out.bin against ref_<tag>.bin for one cell.

out is (2, E) int64: row0 = query index, row1 = reference index, miss (-1,-1).
    python3 dump_o0.py <cap> <ref> <m> <k>
"""
import sys

import numpy as np

cap = np.fromfile(sys.argv[1], dtype=np.int64)
ref = np.fromfile(sys.argv[2], dtype=np.int64)
m = int(sys.argv[3])
k = int(sys.argv[4])
e = m * k
cap = cap[:2 * e].reshape(2, e)
ref = ref[:2 * e].reshape(2, e)


def per_row(a):
    return (a.reshape(2, m, k) != -1).any(axis=0).sum(axis=1)


print("cap hits", int((cap[0] != -1).sum()), "ref hits", int((ref[0] != -1).sum()))
print("rows-with-hits cap=%d ref=%d" % (int((cap[0].reshape(m, k) != -1).any(1).sum()),
                                        int((ref[0].reshape(m, k) != -1).any(1).sum())))
show = 0
for i in range(m):
    ch = int((cap[0, i * k:(i + 1) * k] != -1).sum())
    rh = int((ref[0, i * k:(i + 1) * k] != -1).sum())
    if (ch or rh) and show < 10:
        show += 1
        print("row %3d cap_hits=%2d ref_hits=%2d" % (i, ch, rh))
        print("   cap row0 %s" % cap[0, i * k:i * k + 8].tolist())
        print("   ref row0 %s" % ref[0, i * k:i * k + 8].tolist())
        print("   cap row1 %s" % cap[1, i * k:i * k + 8].tolist())
        print("   ref row1 %s" % ref[1, i * k:i * k + 8].tolist())
print("ndiff", int((cap != ref).sum()), "identical", bool((cap == ref).all()))
print("row0 diff", int((cap[0] != ref[0]).sum()), "row1 diff", int((cap[1] != ref[1]).sum()))
