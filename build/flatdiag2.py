# -*- coding: utf-8 -*-
"""v2311（切片重试版）的本地诊断：同类 `flatdiag.py`，但按 argv 指定包，并额外打「重跑了几趟」。

新增/改动的插桩：
  @@S  末尾投票摘要，多打 `pass`（1=一次成功, 2=切细重跑过）与 `tr`（截断子格实例数）
其余 @@R/@@P/@@N/@@T 与 flatdiag.py 相同。

用法：python -B build\flatdiag2.py [包名]
"""
import importlib.util
import io
import os
import re
import subprocess
import sys
import time

import numpy as np

ROOT = r'D:\cann_gcc_2026_mfg'
os.chdir(ROOT)
spec = importlib.util.spec_from_file_location('rs', os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py'))
rs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rs)
ab = rs.ab
OUT = os.path.join(ROOT, 'build', 'flatdiag_out')
os.makedirs(OUT, exist_ok=True)

PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2311-flat-narrow'

INJ = [
    ('    bool over = false;   // 逐核溢出标记：只置位，末尾 40 核投票，绝不单独 return false',
     '    bool over = false;\n    int32_t dbgPass = 0, dbgTr = 0;'),
    ('    const int32_t nSX = 1 << pass, nSY = 1 << pass;',
     '    const int32_t nSX = 1 << pass, nSY = 1 << pass; dbgPass = pass + 1;'),
    ('        if (trunc) { anyTr = true; }',
     '        if (trunc) { dbgTr++; anyTr = true; }'),
    ('        if (nRes + got + 8 > RCAP) { resTrunc = true; break; }',
     '        if (nRes + got + 8 > RCAP) { fprintf(stderr, "@@R bid=%d nRes=%d got=%d\\n", '
     '(int)bidI, (int)nRes, (int)got); fflush(stderr); resTrunc = true; break; }'),
    ('                if (nPool + gc8 > PP) { poolTrunc = true; break; }',
     '                if (nPool + gc8 > PP) { fprintf(stderr, "@@P bid=%d nPool=%d gc8=%d\\n", '
     '(int)bidI, (int)nPool, (int)gc8); fflush(stderr); poolTrunc = true; break; }'),
    ('        if (nqS > QCAP) { over = true; continue; }',
     '        if (nqS > QCAP) { fprintf(stderr, "@@N bid=%d nqS=%d\\n", (int)bidI, (int)nqS); '
     'fflush(stderr); over = true; continue; }'),
    ('                if (trunc && nh < kk) { over = true; }',
     '                if (trunc && nh < kk) { fprintf(stderr, "@@T bid=%d nh=%d kk=%d\\n", '
     '(int)bidI, (int)nh, (int)kk); fflush(stderr); over = true; }'),
    ('    if (all) { return false; }',
     '    fprintf(stderr, "@@S bid=%d all=%d pass=%d tr=%d\\n", (int)bidI, (int)all, '
     '(int)dbgPass, (int)dbgTr); fflush(stderr);\n    if (all) { return false; }'),
]

RE_R = re.compile(r'@@R bid=(-?\d+) nRes=(-?\d+) got=(-?\d+)')
RE_P = re.compile(r'@@P bid=(-?\d+) nPool=(-?\d+) gc8=(-?\d+)')
RE_N = re.compile(r'@@N bid=(-?\d+) nqS=(-?\d+)')
RE_T = re.compile(r'@@T bid=(-?\d+) nh=(-?\d+) kk=(-?\d+)')
RE_S = re.compile(r'@@S bid=(-?\d+) all=(-?\d+) pass=(-?\d+) tr=(-?\d+)')

UNIF = [
    ('A-k32-r8.8-ig1', 24576, 24576, 32, 8.8, True),
    ('B-k64-r8.8-ig1', 24576, 24576, 64, 8.8, True),
    ('C-k32-r11-ig1', 24576, 24576, 32, 11.0, True),
    ('D-k32-r6-ig1', 24576, 24576, 32, 6.0, True),
    ('F-n16384-k32-r8.8', 16384, 24576, 32, 8.8, True),
    ('G-m65536-k32-r8.8', 16384, 65536, 32, 8.8, True),
    ('H-m131072-k32-r8.8', 16384, 131072, 32, 8.8, True),
]

CL = [
    ('I-cl8-r8.8', 24576, 24576, 32, 8.8, 8, 60.0, 1.5, True),
    ('J-cl2-r8.8', 24576, 24576, 32, 8.8, 2, 120.0, 3.0, True),
    ('K-cl16-r8.8', 24576, 24576, 32, 8.8, 16, 40.0, 1.0, True),
    ('L-cl8-r20', 24576, 24576, 32, 20.0, 8, 60.0, 1.5, True),
]


def cluster_case(tag, n, m, k, r, nc=8, span=60.0, sd=1.5, ign=True, seed=5):
    rng = np.random.default_rng(seed)
    Cx = ((rng.random((nc, 2)).astype(np.float32) * 2.0 - 1.0) * span).astype(np.float32)
    Cy = ((rng.random((nc, 2)).astype(np.float32) * 2.0 - 1.0) * span).astype(np.float32)
    gx = (Cx[rng.integers(0, nc, n)] + rng.normal(0.0, sd, (n, 2))).astype(np.float32)
    gy = (Cy[rng.integers(0, nc, m)] + rng.normal(0.0, sd, (m, 2))).astype(np.float32)
    c = ab.REF._mk_case(gx, gy, r, k, [0, n], [0, m], ignore_same=ign, dtype='f32')
    return tag, c


def build_exe():
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in rs.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX %s' % old[:40]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp'))
    for old, new in INJ:
        assert core.count(old) == 1, 'anchor x%d: %s' % (core.count(old), old[:70])
        core = core.replace(old, new)
    for old, new in rs.INJ:
        assert core.count(old) == 1, 'INJ %s' % old[:50]
        core = core.replace(old, new)
    parts = ['// autogen build/flatdiag2.py pkg=%s' % PKG,
             '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
             rs.DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
             '#define V2202_SHIM_INLINED 1', rs.SHIMBASE, rs.SHIMTXT,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core,
             rs.RUNTIME, drv + rs.DUMP]
    tu = os.path.join(OUT, '_tu_%s.cpp' % PKG.replace('/', '_'))
    exe = os.path.join(OUT, '_diag_%s.exe' % PKG.replace('/', '_'))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        errs = [l for l in ((p.stdout or '') + (p.stderr or '')).split('\n') if 'error:' in l]
        sys.stderr.write('\n'.join(errs[:12]) + '\n')
        raise SystemExit('编译失败')
    return exe


def main():
    exe = build_exe()
    print('pkg = %s' % PKG)
    print('%-20s %-5s %5s %4s %4s %4s %5s %8s %6s %6s %6s' % (
        'case', 'gold', 'sec', 'R', 'P', 'N', 'T', 'okcores', 'all', 'pass', 'tr'))
    cases = []
    for tag, n, m, k, r, ign in UNIF:
        cases.append((tag, lambda tag=tag, n=n, m=m, k=k, r=r, ign=ign:
                      ab.case_of(tag, n, m, 2, k, r, ign=ign)[1]))
    for tag, n, m, k, r, nc, span, sd, ign in CL:
        cases.append((tag, lambda tag=tag, n=n, m=m, k=k, r=r, nc=nc, span=span, sd=sd, ign=ign:
                      cluster_case(tag, n, m, k, r, nc=nc, span=span, sd=sd, ign=ign)[1]))
    for tag, mk in cases:
        c = mk()
        out = os.path.join(OUT, 'o2_%s.bin' % tag)
        t0 = time.time()
        raw, err = ab.run(exe, c, out, 40)
        sec = time.time() - t0
        if raw is None:
            print('%-20s RUNFAIL %s' % (tag, (err or '')[:80]))
            continue
        ok, msg, det = rs.cmp_gold(raw, c)
        nR = len(RE_R.findall(err))
        nP = len(RE_P.findall(err))
        nN = len(RE_N.findall(err))
        nT = len(RE_T.findall(err))
        S = RE_S.findall(err)
        okc = sum(1 for b, a, p_, t_ in S if a == '0')
        allv = ','.join(sorted(set(a for b, a, p_, t_ in S)))
        pv = ','.join(sorted(set(p_ for b, a, p_, t_ in S)))
        tv = sum(int(t_) for b, a, p_, t_ in S)
        print('%-20s %-5s %5.1f %4d %4d %4d %5d %8d %6s %6s %6d' % (
            tag, 'OK' if ok else 'DIFF', sec, nR, nP, nN, nT, okc, allv, pv, tv))
        if not ok:
            print('    goldmsg=%s' % (msg or '')[:160])
    print('\n判读：R=resTrunc P=poolTrunc N=nqS>QCAP T=(trunc&&nh<kk) okcores=投票通过核数(40满分) '
          'all=各核 over 集合 pass=重跑趟数(1/2) tr=截断子格实例总数')


if __name__ == '__main__':
    main()
