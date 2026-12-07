# -*- coding: utf-8 -*-
"""在 _out 之外做可重复 A/B：自己写 case 文件、自己跑 exe，各跑 N 次取 hash。
用法：python -B -X utf8 build/uslean2/_abi.py <pkgA> <pkgB> [--n= --m= --k= --half= --r= --bn= --rep=]
产出：每个包的 dump md5 + i/j 平面逐点差。
"""
import hashlib
import io
import os
import subprocess
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
for p in (os.path.join(ROOT, 'build', 'v2202_suite'), os.path.join(ROOT, 'build', 'research', '2dtile')):
    if p not in sys.path:
        sys.path.insert(0, p)

import ab2dt as ab            # noqa: E402
import run_suite as rs        # noqa: E402
import t4probe as tp          # noqa: E402

MINE = os.path.join(HERE, '_abi')
os.makedirs(MINE, exist_ok=True)


def build(pkg):
    exe, dt = tp.build_aligned(pkg, True)
    dst = os.path.join(MINE, 'exe_%s.exe' % pkg)
    with open(exe, 'rb') as f, open(dst, 'wb') as g:
        g.write(f.read())
    return dst, dt


def run(exe, case, out):
    p = subprocess.run([exe, ab.CASE, out, '1', str(BN), '0', '0', '0'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        return None, (p.stderr or '')[-2000:]
    with io.open(out, 'rb') as f:
        return f.read(), (p.stderr or '')


def planes(raw, k):
    toks = raw.decode('utf-8', 'replace').split()
    E = int(toks[0])
    v = [int(t) for t in toks[1:1 + 2 * E]]
    return v[:E], v[E:2 * E]


def main(argv):
    pkgs = [a for a in argv[1:] if not a.startswith('--')]
    global BN
    n, m, k, hf, r, bn, rep = 1960, 15232, 32, 64, 1.00, 40, 3
    for a in argv[1:]:
        if a.startswith('--n='):
            n = int(a.split('=', 1)[1])
        elif a.startswith('--m='):
            m = int(a.split('=', 1)[1])
        elif a.startswith('--k='):
            k = int(a.split('=', 1)[1])
        elif a.startswith('--half='):
            hf = int(a.split('=', 1)[1])
        elif a.startswith('--r='):
            r = float(a.split('=', 1)[1])
        elif a.startswith('--bn='):
            bn = int(a.split('=', 1)[1])
        elif a.startswith('--rep='):
            rep = int(a.split('=', 1)[1])
    BN = bn
    ab.CASE = os.path.join(MINE, 'case.txt')     # 挪出 _out，别人清不掉
    case = ab.case_of('c3t4', n, m, 2, k, r, ign=False, dtype='f32',
                      seed=(zlib.crc32(b'c3t4') & 0xFFFF) + 7, same=False, bx=1, by=1, half=hf)
    ab.REF.dump_case(case[1], ab.CASE)
    print('case=%s  n=%d m=%d k=%d half=%d r=%.2f bn=%d rep=%d' % (ab.CASE, n, m, k, hf, r, bn, rep))
    res = {}
    for pkg in pkgs:
        exe, dt = build(pkg)
        hs = []
        for i in range(rep):
            out = os.path.join(MINE, 'o_%s_%d.txt' % (pkg, i))
            raw, err = run(exe, case[1], out)
            if raw is None:
                print('  %-18s run%d CRASH %s' % (pkg, i, err.replace('\n', ' | ')[:300]))
                hs.append('CRASH')
            else:
                hs.append(hashlib.md5(raw).hexdigest()[:10])
        print('  %-18s 编译%.1fs  %s' % (pkg, dt, ' '.join(hs)))
        res[pkg] = (out, raw)
    if len(pkgs) == 2 and all(res[p].__getitem__(1) for p in pkgs):
        a, b = pkgs
        ia, ja = planes(res[a][1], k)
        ib, jb = planes(res[b][1], k)
        di = [t for t in range(len(ia)) if ia[t] != ib[t]]
        dj = [t for t in range(len(ja)) if ja[t] != jb[t]]
        print('  i 平面差 %d / j 平面差 %d （E=%d）' % (len(di), len(dj), len(ia)))
        if di:
            print('    di 前 6: %s' % [(t // k, t % k, ia[t], ib[t]) for t in di[:6]])
        if dj:
            print('    dj 前 6: %s' % [(t // k, t % k, ja[t], jb[t]) for t in dj[:6]])


if __name__ == '__main__':
    main(sys.argv)
