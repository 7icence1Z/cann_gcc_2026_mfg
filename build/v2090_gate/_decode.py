import os, sys, struct

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
OUTD = os.path.join(ROOT, 'build', 'v2090_gate', '_csr_out')
name = sys.argv[1] if len(sys.argv) > 1 else 'd3-k128'
kk = int(sys.argv[2]) if len(sys.argv) > 2 else 128
m = int(sys.argv[3]) if len(sys.argv) > 3 else 2048

a = open(os.path.join(OUTD, '_%s_A.bin' % name), 'rb').read()
b = open(os.path.join(OUTD, '_%s_B.bin' % name), 'rb').read()
n = len(a) // 8
A = struct.unpack('<%dq' % n, a)
B = struct.unpack('<%dq' % n, b)
MK = m * kk
O0A, O0B = A[:MK], B[:MK]
O1A, O1B = A[MK:2 * MK], B[MK:2 * MK]
print('name=%s kk=%d m=%d  A==B:%s' % (name, kk, m, a == b))

for tag, X, Y in (('o0', O0A, O0B), ('o1', O1A, O1B)):
    d = [i for i in range(MK) if X[i] != Y[i]]
    rq = sorted(set(i // kk for i in d))
    print('%s: diff=%d/%d  queries_with_diff=%d' % (tag, len(d), MK, len(rq)))

def nz(row, v):
    return sum(1 for x in row if x != v)

print('--- per-query hit counts (o1 != -1) A vs B, first 8 queries ---')
for q in range(8):
    ra = O1A[q * kk:(q + 1) * kk]
    rb = O1B[q * kk:(q + 1) * kk]
    print(' q=%3d A: hits=%3d  first8=%s   |  B: hits=%3d first8=%s'
          % (q, nz(ra, -1), list(ra[:8]), nz(rb, -1), list(rb[:8])))
ca = sum(1 for x in O1A if x != -1)
cb = sum(1 for x in O1B if x != -1)
print('total hits  A=%d  B=%d' % (ca, cb))
# distribution of hit counts
import collections
da = collections.Counter(nz(O1A[q * kk:(q + 1) * kk], -1) for q in range(m))
db = collections.Counter(nz(O1B[q * kk:(q + 1) * kk], -1) for q in range(m))
print('A hit-count hist:', sorted(da.items())[:10], '... max', max(da))
print('B hit-count hist:', sorted(db.items())[:10], '... max', max(db))
