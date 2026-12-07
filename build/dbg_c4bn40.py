# -*- coding: utf-8 -*-
# 逐个 c4 用例跑 bn=40，报告：是否进新臂(sort32==0 且 csr==40)、以及 golden 判定
import os
import subprocess
import sys
import zlib

ROOT = r'D:\cann_gcc_2026_mfg'
PKG = 'v2277-flat-idx'
ISO = os.path.join(ROOT, 'build', 'v2202_suite', '_iso_%d' % os.getpid())
os.makedirs(ISO, exist_ok=True)
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))
import run_suite as RS  # noqa: E402
import ab2dt as ab      # noqa: E402

RS.OUTD = ISO
ab.CASE = os.path.join(ISO, '_case_%d.txt' % os.getpid())

names = sys.argv[1:] or ['csr-c4-d2k64-f32', 'csr-c4-n24k', 'csr-c4-m1600', 'c4-d2k64-f32']
exe, cdt = RS.build_exe(PKG, '_c4bn40')
print('build %.2fs' % cdt, flush=True)
for cn in names:
    spec = [x for x in RS.CASES if x[0] == cn]
    if not spec:
        print(cn, 'NO CASE')
        continue
    name, n, m, d, k, r, dt, ign, same, hf, bx, by, bns = spec[0]
    case = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                      seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                      nohit=(name == 'nohit-d2k8-f32'), same=same, bx=bx, by=by, half=hf)[1]
    ab.REF.dump_case(case, ab.CASE)
    out = os.path.join(ISO, 'o_%s.txt' % cn)
    try:
        p = subprocess.run([exe, ab.CASE, out, '1', os.environ.get('BN', '40'), '0', '0', '0'],
                           capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        print('%-22s n=%-6d TIMEOUT' % (cn, n), flush=True)
        continue
    err = p.stderr or ''
    def grab(tag):
        for line in err.splitlines():
            if line.startswith(tag + ' '):
                return line
        return tag + ' ?'
    srt = grab('SORT')
    bad = [ln for ln in err.splitlines()
           if ('mism' in ln.lower() or 'MISMATCH' in ln or 'TOUT' in ln or 'nbad' in ln)]
    print('%-22s n=%-6d rc=%d %s' % (cn, n, p.returncode, srt), flush=True)
    if bad:
        print('    !! ' + ' | '.join(bad[:3]), flush=True)
    print('    ' + grab('STAT'), flush=True)
