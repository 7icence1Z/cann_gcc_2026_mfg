# -*- coding: utf-8 -*-
# 跑探针：一次编译，四个 c4 用例 @bn=40；打印每核 nRes/over/nqc/cw 与 bid0 逐子格 (nPool, negJ)。
import os
import subprocess
import sys
import zlib

ROOT = r'D:\cann_gcc_2026_mfg'
PKG = 'v2277-flat-idx'
ISO = os.path.join(ROOT, 'build', 'v2202_suite', '_probe_%d' % os.getpid())
os.makedirs(ISO, exist_ok=True)

sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))
import run_suite as RS  # noqa: E402
import ab2dt as ab      # noqa: E402

RS.OUTD = ISO
ab.CASE = os.path.join(ISO, '_case_%d.txt' % os.getpid())

EXTRA = [('bigm-c4', 20480, 5120, 2, 64, 6.0, 'f32', 0, False, 400, 1, 1, (40,))]
NAMES = ['csr-c4-d2k64-f32', 'csr-c4-n24k', 'csr-c4-m1600', 'bigm-c4']
ALL = list(RS.CASES) + EXTRA
BN = 40

exe, cdt = RS.build_exe(PKG, '_probe')
print('build %.2fs' % cdt, flush=True)

for nm in NAMES:
    spec = [x for x in ALL if x[0] == nm][0]
    name, n, m, d, k, r, dt, ign, same, hf, bx, by, bns = spec
    case = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                      seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                      nohit=False, same=same, bx=bx, by=by, half=hf)[1]
    ab.REF.dump_case(case, ab.CASE)
    out = os.path.join(ISO, 'o_%s.txt' % nm)
    try:
        p = subprocess.run([exe, ab.CASE, out, '1', str(BN), '0', '0', '0'],
                           capture_output=True, text=True, timeout=300)
    except subprocess.TimeoutExpired:
        print('%s TIMEOUT' % nm)
        continue
    try:
        tok = open(out, 'rb').read().split(b'\n')
        v = [int(x) for x in tok[1].split()] if len(tok) > 1 else []
    except Exception as e:
        print('%s parse fail %s' % (nm, e))
        continue
    print('== %s n=%d m=%d rc=%d E=%d' % (nm, n, m, p.returncode, len(v)))
    if len(v) < 480:
        print('   !! too short')
        continue
    for fd, off in (('nRes', 0), ('over', 1), ('nqc', 2), ('cw', 3)):
        print('   %-4s %s' % (fd, ' '.join('%d' % v[200 + 4 * b + off] for b in range(40))))
    pairs = [(v[400 + 2 * i], v[401 + 2 * i]) for i in range(40)]
    print('   bid0 (nPool/negJ): %s' % ' '.join('%d/%d' % q for q in pairs))
