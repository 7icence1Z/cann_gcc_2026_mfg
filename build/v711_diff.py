# -*- coding: utf-8 -*-
"""v711 对拍差异定位：按驱动落盘布局（[行0 全长][行1 全长]）还原 (查询, 槽) → (查询号, 点号)。"""
import io
import sys

PKG = 'v711-c6space'
D = r'build\research\2dtile\_c6space'
name = sys.argv[1] if len(sys.argv) > 1 else 'rho04-d2-n4097-k8'
K = int(sys.argv[2]) if len(sys.argv) > 2 else 8
SHOWQ = int(sys.argv[3]) if len(sys.argv) > 3 else 3

a = [int(t) for t in io.open('%s\\%s.%s.A.txt' % (D, PKG, name), encoding='utf-8').read().split()]
b = [int(t) for t in io.open('%s\\%s.%s.B.txt' % (D, PKG, name), encoding='utf-8').read().split()]
hdr = a[0]
A0, A1 = a[1:1 + hdr], a[1 + hdr:1 + 2 * hdr]
B0, B1 = b[1:1 + hdr], b[1 + hdr:1 + 2 * hdr]
m = len(A0) // K
print('hdr=%d  查询数=%d  K=%d' % (hdr, m, K))


def slots(R0, R1, q):
    return [(R0[q * K + s], R1[q * K + s]) for s in range(K)]


def nfill(R0, q):
    return sum(1 for s in range(K) if R0[q * K + s] >= 0)


tot_a = sum(nfill(A0, q) for q in range(m))
tot_b = sum(nfill(B0, q) for q in range(m))
eq = sum(1 for q in range(m) if slots(A0, A1, q) == slots(B0, B1, q))
print('总命中槽 A=%d B=%d   整查询相同 %d/%d' % (tot_a, tot_b, eq, m))
for q in range(m):
    if slots(A0, A1, q) != slots(B0, B1, q):
        print('首个不同查询 q=%d' % q)
        print('  A: %s' % (slots(A0, A1, q),))
        print('  B: %s' % (slots(B0, B1, q),))
        for qq in range(max(0, q - 1), min(m, q + SHOWQ)):
            print('  q=%d A[:4]=%s' % (qq, slots(A0, A1, qq)[:4]))
            print('       B[:4]=%s' % (slots(B0, B1, qq)[:4],))
        break
