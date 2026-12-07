# -*- coding: utf-8 -*-
"""build/c4abs/repro.py —— 复现 v2527 的 CRASH 用例，抓 returncode / stderr 尾部。

用法:
  python -X utf8 -B build/c4abs/repro.py v2527-c4abs-scan csr-c4-d2k64-f32 40
"""
import io
import os
import sys
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))

import subprocess  # noqa: E402

import ab2dt as ab     # noqa: E402
import run_suite as rs  # noqa: E402

PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2527-c4abs-scan'
TARGET = sys.argv[2] if len(sys.argv) > 2 else 'csr-c4-d2k64-f32'
BN = int(sys.argv[3]) if len(sys.argv) > 3 else 40

exe = os.path.join(rs.OUTD, '_%s.exe' % PKG)
if not os.path.exists(exe):
    exe, _ = rs.build_exe(PKG)
print('exe:', exe)

for spec in rs.CASES:
    name, n, m, d, k, r, dt, ign, same, hf, bx, by, bns = spec
    if name != TARGET:
        continue
    case = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                      seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                      nohit=(name == 'nohit-d2k8-f32'), same=same, bx=bx, by=by, half=hf)[1]
    CaseF = os.path.join(rs.OUTD, '_repro_case.txt')
    out = os.path.join(rs.OUTD, '_repro_out.txt')
    ab.REF.dump_case(case, CaseF)
    p = subprocess.run([exe, CaseF, out, '1', str(BN), '0', '0', '0'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    print('returncode =', p.returncode)
    err = (p.stderr or '')
    print('stderr bytes =', len(err))
    print('---- stderr head ----')
    print(err[:2000])
    print('---- stderr tail ----')
    print(err[-4000:])
    if os.path.exists(out):
        raw = io.open(out, 'rb').read()
        print('out bytes =', len(raw))
