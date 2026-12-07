# -*- coding: utf-8 -*-
"""逐布局成对 A/B：同一布局下先跑父包再跑候选包，直接比两份 dump。
用途：证明「布局敏感的绝对读数」是 harness 性质，不是候选包引入的。
用法：python -B -X utf8 build/uslean2/_detab.py <exeA> <exeB> [nslot]
"""
import hashlib
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MINE = os.path.join(HERE, '_abi')


def run(exe, casepath, outpath, nslot):
    p = subprocess.run([exe, casepath, outpath, '1', nslot, '0', '0', '0'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        return None, (p.stderr or '')[-300:]
    with io.open(outpath, 'rb') as f:
        return f.read(), ''


def main(argv):
    exeA, exeB = argv[1], argv[2]
    nslot = argv[3] if len(argv) > 3 else '40'
    base = io.open(os.path.join(MINE, 'case.txt'), 'rb').read()
    dims = [(6, 6), (8, 40), (40, 8), (40, 40), (12, 12), (60, 6)]
    bad = 0
    for ci, (cl, ol) in enumerate(dims):
        cp = os.path.join(MINE, 'cc%d_%s.txt' % (ci, 'c' * max(0, cl - 8)))
        op = os.path.join(MINE, 'oo%d_%s.txt' % (ci, 'o' * max(0, ol - 8)))
        io.open(cp, 'wb').write(base)
        ra, ea = run(exeA, cp, op, nslot)
        ha = hashlib.md5(ra).hexdigest()[:8] if ra else 'CRASH'
        rb, eb = run(exeB, cp, op, nslot)
        hb = hashlib.md5(rb).hexdigest()[:8] if rb else 'CRASH'
        same = (ra == rb)
        if not same:
            bad += 1
            if ra and rb:
                ta, tb = ra.split(), rb.split()
                d = sum(1 for i in range(min(len(ta), len(tb))) if ta[i] != tb[i])
                print('  case(%d) out(%d)  A=%s B=%s  差 %d token' % (cl, ol, ha, hb, d))
            else:
                print('  case(%d) out(%d)  A=%s B=%s  (%s | %s)' % (cl, ol, ha, hb, ea, eb))
        else:
            print('  case(%d) out(%d)  A=%s B=%s  逐字节相同' % (cl, ol, ha, hb))
    print('RESULT: %d/%d 布局下 A==B' % (len(dims) - bad, len(dims)))


if __name__ == '__main__':
    main(sys.argv)
