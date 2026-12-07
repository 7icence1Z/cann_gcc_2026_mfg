# -*- coding: utf-8 -*-
"""定位 `rej-kw-m512`（n=8192 m=512 k=12 r=6.0）在 cap4096 窗口路径上的假命中。

对 bid=18（q230..242，含坏查询 235）打印：
  @@C  每桶候选表（t / j=hi2/4 / cf[t] / cf[4096+t]）
  @@H  每条被采纳命中的 (qq, j, st, t)
用法：python -B build\v2290_dbg.py
"""
import importlib.util
import io
import os
import subprocess
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
os.chdir(ROOT)
spec = importlib.util.spec_from_file_location('ap', os.path.join(ROOT, 'build', 'v2290_armprobe.py'))
ap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ap)
rs, ab = ap.rs, ap.ab

PKG = 'v2290-dbgc6'
A_SPAN = '                span = lp;'
N_SPAN = ('                span = lp;\n'
          '                if (a.bid == 18) { fprintf(stderr, "@@B b=%d nb=%d q0=%d gn=%d ap=%d lp=%d\\n", '
          'b, nb, q0, gn, ap, lp); for (int32_t _i = 0; _i < ap; ++_i) { '
          'fprintf(stderr, "@@C b=%d i=%d j=%d x=%.4f y=%.4f\\n", b, _i, '
          '(int)(hi2.GetValue((uint32_t)_i) / 4), (double)cf.GetValue((uint32_t)_i), '
          '(double)cf.GetValue((uint32_t)(4096 + _i))); } fflush(stderr); }')
A_HIT = '                        const int32_t j = hb.GetValue((uint32_t)t) / 4;'
N_HIT = ('                        const int32_t j = hb.GetValue((uint32_t)t) / 4;\n'
         '                        if (a.bid == 18) { fprintf(stderr, "@@H qq=%d j=%d st=%d t=%d got=%d\\n", '
         '(int)qq, j, st, t, got); fflush(stderr); }')
A_Q = '            float qx = qgp[qq * 2];'
N_Q = ('            float qx = qgp[qq * 2];\n'
       '            if (a.bid == 18) { fprintf(stderr, "@@Q qq=%d qx=%.4f qy=%.4f\\n", (int)qq, '
       '(double)qx, (double)qgp[qq * 2 + 1]); fflush(stderr); }')


def main():
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', PKG.replace('dbgc6', 'c6xst-cap4k'),
                                            'op_kernel', 'radius.cpp'))
    anchors = [(ap.A_CSR90.replace('RadiusC6XStrip(a, cq0, cq1)', 'RadiusC6XStrip(a, cq0, cq1)'),
                ap.N_CSR90), (ap.A_RR, ap.N_RR), (A_SPAN, N_SPAN), (A_HIT, N_HIT), (A_Q, N_Q)]
    for old, new in list(rs.INJ) + anchors:
        assert core.count(old) == 1, '命中 %d: %s' % (core.count(old), old[:60])
        core = core.replace(old, new)
    drv = io.open(ab.DRV, encoding='utf-8').read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    for old, new in rs.DRVFIX:
        drv = drv.replace(old, new)
    tu = os.path.join(rs.OUTD, '_tu_%s.cpp' % PKG)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join([rs.DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
                           '#define V2202_SHIM_INLINED 1', rs.SHIMBASE, rs.SHIMTXT, ap.ABSSTUB,
                           'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core,
                           rs.RUNTIME, drv + rs.DUMP]))
    exe = os.path.join(rs.OUTD, '_%s.exe' % PKG)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        print(((p.stdout or '') + (p.stderr or ''))[-1200:])
        raise SystemExit('编译失败')
    case = ab.case_of('rejkw-m512', 8192, 512, 2, 12, 6.0, ign=False, dtype='f32',
                      seed=(__import__('zlib').crc32(b'rejkw-m512') & 0xFFFF) + 7,
                      nohit=False, same=False, bx=1, by=1, half=400)[1]
    out = os.path.join(rs.OUTD, '%s.txt' % PKG)
    raw, err = ab.run(exe, case, out, 40, 0, 1, 0)
    ok, msg, det = rs.cmp_gold(raw, case)
    print('golden:', 'OK' if ok else 'DIFF ' + (det or '')[:100])
    io.open(os.path.join(rs.OUTD, 'dbg_c6.log'), 'w', encoding='utf-8', newline='\n').write(err or '')
    print('лог:', os.path.join(rs.OUTD, 'dbg_c6.log'))
    return 0


sys.exit(main())
