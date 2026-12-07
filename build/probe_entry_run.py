# -*- coding: utf-8 -*-
# 跑入口探针：打印 o0[0..8) = (bnI, kk, n, m, x&31, y&31, flags, 777)
import os
import subprocess
import sys
import zlib

ROOT = r'D:\cann_gcc_2026_mfg'
PKG = 'v2277-flat-idx'
ISO = os.path.join(ROOT, 'build', 'v2202_suite', '_pe_%d' % os.getpid())
os.makedirs(ISO, exist_ok=True)
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))
import run_suite as RS  # noqa: E402
import ab2dt as ab      # noqa: E402

RS.OUTD = ISO
ab.CASE = os.path.join(ISO, '_case_%d.txt' % os.getpid())
EXTRA = [('bigm-c4', 20480, 5120, 2, 64, 6.0, 'f32', 0, False, 400, 1, 1, (40,))]
ALL = list(RS.CASES) + EXTRA
NAMES = ['csr-c4-d2k64-f32', 'csr-c4-n24k', 'csr-c4-m1600', 'bigm-c4']

exe, cdt = RS.build_exe(PKG, '_pe')
print('build %.2fs' % cdt, flush=True)
for nm in NAMES:
    name, n, m, d, k, r, dt, ign, same, hf, bx, by, bns = [x for x in ALL if x[0] == nm][0]
    case = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                      seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                      nohit=False, same=same, bx=bx, by=by, half=hf)[1]
    ab.REF.dump_case(case, ab.CASE)
    out = os.path.join(ISO, 'e_%s.txt' % nm)
    try:
        p = subprocess.run([exe, ab.CASE, out, '1', '40', '0', '0', '0'],
                           capture_output=True, text=True, timeout=300)
    except subprocess.TimeoutExpired:
        print('%s TIMEOUT' % nm)
        continue
    tok = open(out, 'rb').read().split(b'\n')
    v = [int(x) for x in tok[1].split()][:8] if len(tok) > 1 else []
    print('%-18s rc=%d  head=%s' % (nm, p.returncode, v))
