# -*- coding: utf-8 -*-
"""c3 档（fp16 / D=2 / !seg / m∈[512,1023] / k∈{8,16,24,32}）诊断。

沿用 `build/flatdiag.py` 的 5 处 fprintf 插桩（不改逻辑），另外加一个 `dbgQ` 计数：
  每写一条查询的整行就 +1 ⇒ 40 核 `ΣdbgQ` 必须 == m（AGENTS ⑳ 的 `Σnq==m` 校验）。
判据：
  - `okcores=40` 且 `ΣdbgQ==m` 且 `gold OK` ⇒ 新臂在 c3 档**真的跑完了**；
  - `okcores=0` ⇒ 臂回退（`@@T/@@R/@@P/@@N` 会指出哪条）。

用法：python -B build\c3diag.py [包名]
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
OUT = os.path.join(ROOT, 'build', 'c3diag_out')
os.makedirs(OUT, exist_ok=True)
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2314-c3-flat2d'

INJ = [
    ('    bool over = false;   // 逐核溢出标记：只置位，末尾 40 核投票，绝不单独 return false',
     '    bool over = false;\n    int32_t dbgQ = 0;'),
    ('                const int32_t irow = qidx * kk;',
     '                const int32_t irow = qidx * kk; dbgQ++;'),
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
     '    fprintf(stderr, "@@S bid=%d all=%d q=%d\\n", (int)bidI, (int)all, (int)dbgQ); fflush(stderr);\n'
     '    if (all) { return false; }'),
]
RE_R = re.compile(r'@@R bid=(-?\d+) nRes=(-?\d+) got=(-?\d+)')
RE_P = re.compile(r'@@P bid=(-?\d+) nPool=(-?\d+) gc8=(-?\d+)')
RE_N = re.compile(r'@@N bid=(-?\d+) nqS=(-?\d+)')
RE_T = re.compile(r'@@T bid=(-?\d+) nh=(-?\d+) kk=(-?\d+)')
RE_S = re.compile(r'@@S bid=(-?\d+) all=(-?\d+) q=(-?\d+)')

# (tag, n, m, k, r, ignSame, clustered, nc, span, sd)
CASES = [
    ('U-n16384-m512-k8',   16384, 512,  8,  8.8, False, 0,  0.0,  0.0),
    ('U-n24576-m1023-k8',  24576, 1023, 8,  8.8, False, 0,  0.0,  0.0),
    ('U-n24576-m1023-k16', 24576, 1023, 16, 8.8, False, 0,  0.0,  0.0),
    ('U-n24576-m1023-k24', 24576, 1023, 24, 8.8, False, 0,  0.0,  0.0),
    ('U-n24576-m1023-k32', 24576, 1023, 32, 8.8, False, 0,  0.0,  0.0),
    ('U-n65536-m600-k16',  65536, 600,  16, 8.8, False, 0,  0.0,  0.0),
    ('U-n98304-m1023-k16', 98304, 1023, 16, 8.8, False, 0,  0.0,  0.0),
    ('C-cl8-n24576-m1023-k16', 24576, 1023, 16, 8.8, False, 8,  60.0, 1.5),
    ('C-cl4-n16384-m512-k32',  16384, 512,  32, 11.0, False, 4, 90.0, 2.0),
]


def mk(tag, n, m, k, r, nc, span, sd, seed=7):
    rng = np.random.default_rng(seed)
    if nc == 0:
        gx = (rng.uniform(-400.0, 400.0, (n, 2)).astype(np.float32))
        gy = (rng.uniform(-400.0, 400.0, (m, 2)).astype(np.float32))
    else:
        Cx = ((rng.random((nc, 2)).astype(np.float32) * 2.0 - 1.0) * span).astype(np.float32)
        Cy = ((rng.random((nc, 2)).astype(np.float32) * 2.0 - 1.0) * span).astype(np.float32)
        gx = (Cx[rng.integers(0, nc, n)] + rng.normal(0.0, sd, (n, 2))).astype(np.float32)
        gy = (Cy[rng.integers(0, nc, m)] + rng.normal(0.0, sd, (m, 2))).astype(np.float32)
    # fp16 用例要求坐标在 half 里**精确可表示**（tools/radius_ref.py L1014 会拒收有损 f16）
    gx = (np.round(gx * 2.0) / 2.0).astype(np.float32)
    gy = (np.round(gy * 2.0) / 2.0).astype(np.float32)
    c = ab.REF._mk_case(gx, gy, r, k, [0, n], [0, m], ignore_same=False, dtype='f16')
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
    parts = ['// autogen build/c3diag.py pkg=%s' % PKG,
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
    print('%-22s %-5s %5s %4s %4s %4s %5s %8s %5s %7s %s' % (
        'case', 'gold', 'sec', 'R', 'P', 'N', 'T', 'okcores', 'all', 'sum_q', 'm'))
    for tag, n, m, k, r, ign, nc, span, sd in CASES:
        tag, c = mk(tag, n, m, k, r, nc, span, sd)
        out = os.path.join(OUT, 'o_%s.bin' % tag)
        t0 = time.time()
        raw, err = ab.run(exe, c, out, 40)
        sec = time.time() - t0
        if raw is None:
            print('%-22s RUNFAIL %s' % (tag, (err or '')[:80]))
            continue
        ok, msg, det = rs.cmp_gold(raw, c)
        nR = len(RE_R.findall(err))
        nP = len(RE_P.findall(err))
        nN = len(RE_N.findall(err))
        nT = len(RE_T.findall(err))
        S = RE_S.findall(err)
        okc = sum(1 for b, a, q in S if a == '0')
        allv = ','.join(sorted(set(a for b, a, q in S)))
        sq = sum(int(q) for b, a, q in S)
        nres = -1
        flag = 'OK' if ok else 'DIFF'
        if ok and (okc != 40 or sq != m):
            flag += '(!%d/%d)' % (okc, sq)
        print('%-22s %-5s %5.1f %4d %4d %4d %5d %8d %5s %7d %d  nRes<=%d' % (
            tag, flag, sec, nR, nP, nN, nT, okc, allv, sq, m, nres))
    print('\n判据：okcores=40 且 sum_q==m 且 gold OK ⇒ c3 档新臂真的跑完；okcores=0 ⇒ 回退（看 R/P/N/T）。')


if __name__ == '__main__':
    main()
