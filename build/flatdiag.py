# -*- coding: utf-8 -*-
"""c4 `RadiusFlatIdx2` 回退根因诊断（本地、零判题额度）。

在 `v2307-c4c6-combo` 的 kernel 上注入 5 处 fprintf（不改任何逻辑）：
  @@R  resTrunc 触发（nRes 逼近 RCAP=4096）
  @@P  poolTrunc 触发（nPool 逼近 PP=1024）
  @@N  nqS > QCAP(1024)
  @@T  trunc && nh < kk
  @@S  每核投票摘要（all/nRes/nqc）
判据：`bn=40`、`ignSame=1`、`k∈{32,64}`、`n≈16384~24576`、`m∈{24576,65536,131072}`，
`r` 调到「判题密度」（本地 cloud 是 0.5 格点 / [-200,200] ⇒ h≈37 时 r≈8.8）。
目标：找出**哪一条 over 先炸**，以及 m>65536 是否被 L5617 门掉。

用法：python -B build\flatdiag.py [tag ...]
"""
import importlib.util
import io
import os
import re
import subprocess
import sys
import time

ROOT = r'D:\cann_gcc_2026_mfg'
os.chdir(ROOT)
spec = importlib.util.spec_from_file_location('rs', os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py'))
rs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rs)
ab = rs.ab
OUT = os.path.join(ROOT, 'build', 'flatdiag_out')
os.makedirs(OUT, exist_ok=True)

PKG = 'v2307-c4c6-combo'

INJ = [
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
     '    fprintf(stderr, "@@S bid=%d all=%d nRes=%d nqc=%d\\n", (int)bidI, (int)all, '
     '(int)nRes, (int)nqc); fflush(stderr);\n    if (all) { return false; }'),
]

RE_R = re.compile(r'@@R bid=(-?\d+) nRes=(-?\d+) got=(-?\d+)')
RE_P = re.compile(r'@@P bid=(-?\d+) nPool=(-?\d+) gc8=(-?\d+)')
RE_N = re.compile(r'@@N bid=(-?\d+) nqS=(-?\d+)')
RE_T = re.compile(r'@@T bid=(-?\d+) nh=(-?\d+) kk=(-?\d+)')
RE_S = re.compile(r'@@S bid=(-?\d+) all=(-?\d+) nRes=(-?\d+) nqc=(-?\d+)')

# (tag, n, m, d, k, r, ign)
CASES = [
    ('A-k32-r8.8-ig1', 24576, 24576, 2, 32, 8.8, True),
    ('B-k64-r8.8-ig1', 24576, 24576, 2, 64, 8.8, True),
    ('C-k32-r11-ig1', 24576, 24576, 2, 32, 11.0, True),
    ('D-k32-r6-ig1', 24576, 24576, 2, 32, 6.0, True),
    ('E-k32-r8.8-ig0', 24576, 24576, 2, 32, 8.8, False),
    ('F-n16384-k32-r8.8', 16384, 24576, 2, 32, 8.8, True),
    ('G-m65536-k32-r8.8', 16384, 65536, 2, 32, 8.8, True),
    ('H-m131072-k32-r8.8', 16384, 131072, 2, 32, 8.8, True),
]

# 聚类/非均匀 fixture：判题真实点云几乎必然成簇（均匀云是本地最乐观的假设）
import numpy as np


def cluster_case(tag, n, m, d, k, r, nc=8, span=60.0, sd=1.5, ign=True, seed=5):
    rng = np.random.default_rng(seed)
    Cx = ((rng.random((nc, d)).astype(np.float32) * 2.0 - 1.0) * span).astype(np.float32)
    Cy = ((rng.random((nc, d)).astype(np.float32) * 2.0 - 1.0) * span).astype(np.float32)
    gx = (Cx[rng.integers(0, nc, n)] + rng.normal(0.0, sd, (n, d))).astype(np.float32)
    gy = (Cy[rng.integers(0, nc, m)] + rng.normal(0.0, sd, (m, d))).astype(np.float32)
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
        assert core.count(old) == 1, 'anchor x%d: %s' % (core.count(old), old[:60])
        core = core.replace(old, new)
    for old, new in rs.INJ:
        assert core.count(old) == 1, 'INJ %s' % old[:50]
        core = core.replace(old, new)
    parts = ['// autogen build/flatdiag.py pkg=%s' % PKG,
             '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
             rs.DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
             '#define V2202_SHIM_INLINED 1', rs.SHIMBASE, rs.SHIMTXT,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core,
             rs.RUNTIME, drv + rs.DUMP]
    tu = os.path.join(OUT, '_tu_diag.cpp')
    exe = os.path.join(OUT, '_diag.exe')
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        errs = [l for l in ((p.stdout or '') + (p.stderr or '')).split('\n') if 'error:' in l]
        sys.stderr.write('\n'.join(errs[:10]) + '\n')
        raise SystemExit('编译失败')
    return exe


def main():
    exe = build_exe()
    print('%-20s %-6s %-6s %5s %5s %6s %6s %6s %6s' % (
        'case', 'gold', 'sec', 'R', 'P', 'N', 'T', 'okcores', 'all'))
    CL = [('I-cl8-n24576-m24576-r8.8', 24576, 24576, 2, 32, 8.8, 8, 60.0, 1.5, True),
          ('J-cl2-n24576-m24576-r8.8', 24576, 24576, 2, 32, 8.8, 2, 120.0, 3.0, True),
          ('K-cl16-n24576-m24576-r8.8', 24576, 24576, 2, 32, 8.8, 16, 40.0, 1.0, True),
          ('L-cl8-n24576-m24576-r20', 24576, 24576, 2, 32, 20.0, 8, 60.0, 1.5, True)]
    todo = []
    for tag, n, m, d, k, r, ign in []:
        todo.append((tag, lambda tag=tag, n=n, m=m, k=k, r=r, ign=ign:
                     ab.case_of(tag, n, m, d if False else 2, k, r, ign=ign)[1]))
    for tag, n, m, d, k, r, nc, span, sd, ign in CL:
        todo.append((tag, lambda tag=tag, n=n, m=m, k=k, r=r, nc=nc, span=span, sd=sd, ign=ign:
                     cluster_case(tag, n, m, 2, k, r, nc=nc, span=span, sd=sd, ign=ign)[1]))
    for tag, mk in todo:
        c = mk()
        out = os.path.join(OUT, 'o_%s.bin' % tag)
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
        okc = sum(1 for b, a, nr, nq in S if a == '0')
        allv = sorted(set(a for b, a, nr, nq in S))
        nres_max = max([int(nr) for b, a, nr, nq in S], default=-1)
        print('%-20s %-6s %5.1f %5d %5d %6d %6d %6d %6s  nRes<=%d' % (
            tag, 'OK' if ok else 'DIFF', sec, nR, nP, nN, nT, okc, ','.join(allv), nres_max))
        # 头三条触发细节（只打 bid 最小的）
        for pat in (RE_R, RE_P, RE_N, RE_T):
            hits = sorted(set(pat.findall(err)), key=lambda x: int(x[0]))[:2]
            if hits:
                print('    %s %s' % (pat.pattern[2:4], hits))
    print('\n判读：R=resTrunc(>RCAP4096) P=poolTrunc(>PP1024) N=nqS>QCAP1024 T=trunc&&nh<kk '
          'okcores=投票通过核数(40 满分) all=各核 over 取值集合')


if __name__ == '__main__':
    main()
