# -*- coding: utf-8 -*-
import io, os, sys
sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
OUTD = os.path.join(HERE, 'research', '2dtile', '_suite_cells')
PKG = 'v1780-c4-xstrip-sort'
NAME = sys.argv[1] if len(sys.argv) > 1 else 'cells-c4like-k64'
K = int(sys.argv[2]) if len(sys.argv) > 2 else 64
ROW = int(sys.argv[3]) if len(sys.argv) > 3 else 0

def toks(p):
    with io.open(p, encoding='utf-8', errors='replace') as f:
        return f.read().split()

A = toks(os.path.join(OUTD, '%s.%s.A.txt' % (PKG, NAME)))
B = toks(os.path.join(OUTD, '%s.%s.B.txt' % (PKG, NAME)))
M = (len(A) - 1) // (2 * K)
print('m =', M, ' k =', K)
o0A = A[1:1 + K]
o1A = A[1 + M * K:1 + M * K + K]
o0B = B[1:1 + K]
o1B = B[1 + M * K:1 + M * K + K]
r = '%d' % ROW
print('o0 row %s A: %s' % (r, o0A))
print('o0 row %s B: %s' % (r, o0B))
print('o1 row %s A: %s' % (r, o1A))
print('o1 row %s B: %s' % (r, o1B))

# per-row hit counts, A vs B
cntA = [0] * M
cntB = [0] * M
for i in range(M):
    blkA = A[1 + i * K:1 + (i + 1) * K]
    blkB = B[1 + i * K:1 + (i + 1) * K]
    cntA[i] = sum(1 for v in blkA if v != '-1')
    cntB[i] = sum(1 for v in blkB if v != '-1')
diffrows = [i for i in range(M) if cntA[i] != cntB[i]]
print('rows with different hit counts:', len(diffrows), diffrows[:20])
for i in diffrows[:10]:
    print('  row %d: A=%d B=%d' % (i, cntA[i], cntB[i]))
from collections import Counter
print('hitcount histogram (A):', sorted(Counter(cntA).items())[:12])
print('hitcount histogram (B):', sorted(Counter(cntB).items())[:12])
