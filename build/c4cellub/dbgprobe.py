"""读 DBGPROBE v4：rsv / 掩码字 / t1 / 盒边界。"""
import io
import os
import sys
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))

import run_suite as RS  # noqa: E402
import ab2dt as ab  # noqa: E402

PKG = 'v2599-c4cellub'
ANCHOR = '                    const bool r = RadiusGlobalCSR<DD, FP16>(av[(size_t)bid], V2202Sync{&bar});'
INJECT = ('                    if (RadiusCellUB2D<DD, FP16>(av[(size_t)bid])) { okv[(size_t)bid] = 1; return; }\n'
          + ANCHOR)

CASES = [
    ('c4ub-judge', 20480, 7585, 2, 64, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
]

LBL = ['rsv', 'm[0]', 'm[1]', 'm[16]', 'm[32]', 'm[63]', 't1[0]', 't1[1]', 't1[1024]',
       'lo0', 'hi0', 'lo1', 'hi1', 'p0[1024]', 'p1[1024]', 'gf[0]']


def main():
    ci = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    RS.DRVFIX.append((ANCHOR, INJECT))
    exe = RS.build_exe(PKG, '_prb')[0]
    RS.DRVFIX.pop()
    name, n, m, d, k, r, dt, ign, same, hf, bx, by, bns = CASES[ci]
    sd = (zlib.crc32(name.encode()) & 0xFFFF) + 7
    c = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt, seed=sd,
                   same=same, bx=bx, by=by, half=hf)[1]
    out = os.path.join(ROOT, 'build', 'c4cellub', 'prb.txt')
    _, err = ab.run(exe, c, out, 40)
    with io.open(out, 'r') as f:
        t = f.read().split()
    E = int(t[0])
    v = [int(x) for x in t[1:]]
    print('== %s  %s' % (name, err or ''))
    for b in (0, 8, 39):
        if b * k + 16 > E:
            break
        g = v[b * k:b * k + 16]
        print(' core %2d : %s' % (b, '  '.join('%s=%d' % (LBL[i], g[i]) for i in range(16))))


if __name__ == '__main__':
    main()
