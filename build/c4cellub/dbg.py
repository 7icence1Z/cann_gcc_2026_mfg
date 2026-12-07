"""单用例 A/B 行级对拍：打印首个不一致查询的完整行（A=新臂，B=CSR 金标）。"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'c4cellub'))

import run_suite as RS  # noqa: E402
import verify_c4 as V  # noqa: E402
import ab2dt as ab  # noqa: E402


def rows(path):
    with io.open(path, 'r') as f:
        t = f.read().split()
    E = int(t[0])
    a = [int(x) for x in t[1:]]
    g = a[0:E]
    j = a[E:2 * E]
    return g, j, E


def main():
    idx = [int(x) for x in sys.argv[1:]] or [0, 4]
    RS.DRVFIX.append((V.ANCHOR, V.INJECT))
    exeA = RS.build_exe(V.PKG, '_dbgA')[0]
    RS.DRVFIX.pop()
    exeB = RS.build_exe(V.PKG, '_dbgB')[0]
    outd = os.path.join(ROOT, 'build', 'c4cellub')
    for ci in idx:
        name, n, m, d, k, r, dt, ign, same, hf, bx, by, bns = V.CASES[ci]
        import zlib; sd = (zlib.crc32(name.encode()) & 0xFFFF) + 7
        c = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt, seed=sd,
                       same=same, bx=bx, by=by, half=hf)[1]
        pA = os.path.join(outd, 'dbgA.txt')
        pB = os.path.join(outd, 'dbgB.txt')
        _, eA = ab.run(exeA, c, pA, 40)
        _, eB = ab.run(exeB, c, pB, 40)
        gA, jA, E = rows(pA)
        gB, jB, _ = rows(pB)
        M = E // k
        bad = [q for q in range(M) if gA[q * k:(q + 1) * k] != gB[q * k:(q + 1) * k]
               or jA[q * k:(q + 1) * k] != jB[q * k:(q + 1) * k]]
        print('== %s  M=%d k=%d  badQueries=%d  %s' % (name, M, k, len(bad), eA or eB or ''))
        for q in bad[:4]:
            ca = sum(1 for s in range(k) if jA[q * k + s] >= 0)
            cb = sum(1 for s in range(k) if jB[q * k + s] >= 0)
            print('   q%d  A_cnt=%d  B_cnt=%d' % (q, ca, cb))
            print('     A i:', gA[q * k:(q + 1) * k][:cb + 2])
            print('     B i:', gB[q * k:(q + 1) * k][:cb + 2])
            print('     A j:', jA[q * k:(q + 1) * k][:cb + 2])
            print('     B j:', jB[q * k:(q + 1) * k][:cb + 2])
        if bad:
            print('   gold j of q%d (all):' % bad[0], jB[bad[0] * k:(bad[0] + 1) * k])
            print('   ours j of q%d (all):' % bad[0], jA[bad[0] * k:(bad[0] + 1) * k])


if __name__ == '__main__':
    main()
