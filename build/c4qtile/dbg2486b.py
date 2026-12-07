# -*- coding: utf-8 -*-
"""dbg2486b.py —— 在 real_shape_bn40 的建包器上加两条边界打印，定位 QWIN 的越界点。"""
import importlib.util
import os
import subprocess
import sys
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS  # noqa: E402

ab = RS.ab
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2486-c4qtile'
spec = importlib.util.spec_from_file_location('rs40', os.path.join(ROOT, 'build', 'real_shape_bn40.py'))
mod = importlib.util.module_from_spec(spec)
sys.argv = [sys.argv[0], PKG]
spec.loader.exec_module(mod)

A_LOAD = 'DataCopyPad(u.qcb[0], gQX[(uint32_t)wS], {1u, (uint32_t)(wN * 4), 0u, 0u, 0u}, padF);'
A_QO = 'const int32_t qo = qbase - qWinS;'
DBG = [
    (A_LOAD, 'if (wN <= 0 || wN > RadiusCsrUB<DD>::qblk || wS < 0 || wS + wN > m) { '
             'fprintf(stderr, "BADLOAD wS=%d wN=%d qbase=%d qm=%d Q0i=%d Q1i=%d m=%d\\n", '
             'wS, wN, qbase, qm, Q0i, Q1i, (int)m); fflush(stderr); }\n                    ' + A_LOAD),
    (A_QO, 'if (qbase < wS || qbase + qm > wS + wN) { '
           'fprintf(stderr, "BADWIN qbase=%d qm=%d wS=%d wN=%d qWinS=%d qWinN=%d Q0i=%d Q1i=%d\\n", '
           'qbase, qm, wS, wN, qWinS, qWinN, Q0i, Q1i); fflush(stderr); }\n                ' + A_QO),
]
mod.INJ2 = list(mod.INJ2) + DBG
exe, cdt, nq = mod.build_exe(PKG)
print('exe', exe, 'build %.1fs' % cdt)

CASES = [
    ('c4-n24025-m7585-k64-f32', 24025, 7585, 2, 64, 6.0, 'f32', 0, False),
]
for (name, n, m, d, k, r, dt, ign, same) in CASES:
    c = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                   seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                   same=same, bx=1, by=1, half=400)[1]
    casef = os.path.join(RS.OUTD, '_dbg_case.txt')
    ab.REF.dump_case(c, casef)
    out = os.path.join(RS.OUTD, '_dbg_out.txt')
    p = subprocess.run([exe, casef, out, '1', '40', '0', '0', '0'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    print('=' * 100)
    print(name, 'rc=', p.returncode)
    print('--stderr tail--'); print((p.stderr or '')[-3000:])
