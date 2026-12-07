# -*- coding: utf-8 -*-
r"""c3 档 · k>=64 普查（`build/c3diag.py` 的 k 扩展版，**不改原文件**）。

背景：v2316-t104-combo 判题 c3 = 66.231 µs（父包 66.040）⇒ 预登记判据第 1 条
      「c3 >= 64 => 臂未进」命中。而原 c3diag 只跑了 k in {8,16,24,32}，
      AGENTS §0.3 写明 c3 的 `K>=64` = 1 ⇒ **真机 k 从来没被测过**。

本脚本 = c3diag.py 的 5 处 fprintf 插桩逐字保留（`@@R/@@P/@@N/@@T/@@S` + `dbgQ`），
只换 CASES（新增 D 维、dtype 维），用来回答「k>=64 时 RadiusFlatIdx2 进不进得去」。

判据（与 c3diag 相同）：
  - `okcores=40` 且 `sum_q == m` 且 `gold OK` ⇒ 臂真跑；
  - `okcores=0` 且 R/P/N/T 全 0 ⇒ **准入闸**挡的（本脚本会把 `@@DBG` 的闸号打出来）；
  - `okcores=0` 且有 R/P/N/T ⇒ 容量溢出投票回退。

用法：python -X utf8 -B build\c3diag_k64.py [包名]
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
OUT = os.path.join(ROOT, 'build', 'c3diag_k64_out')
os.makedirs(OUT, exist_ok=True)
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2316-t104-combo'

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

# (tag, n, m, d, k, r, ignSame, nc, span, sd, dtype)
CASES = []
for k in (48, 64):
    for n in (16384, 24576, 65536, 98304, 131072):
        for m in (512, 1023):
            CASES.append(('F16-d2-n%d-m%d-k%d' % (n, m, k), n, m, 2, k, 8.8, 0, 0, 0.0, 0.0, 'f16'))
for k in (96, 128):
    for n in (16384, 65536, 131072):
        for m in (512, 1023):
            CASES.append(('F16-d2-n%d-m%d-k%d' % (n, m, k), n, m, 2, k, 8.8, 0, 0, 0.0, 0.0, 'f16'))
# 对照：D=2/fp32(c4 档，k=64 已由 run_suite `csr-c4-d2k64-f32` 覆盖过) + D=3/fp16(c5 档)
CASES.append(('CTL-f32-d2-n16384-m512-k64', 16384, 512, 2, 64, 8.8, 0, 0, 0.0, 0.0, 'f32'))
CASES.append(('CTL-f32-d2-n24576-m1023-k64', 24576, 1023, 2, 64, 8.8, 0, 0, 0.0, 0.0, 'f32'))
CASES.append(('CTL-f16-d3-n16384-m512-k64', 16384, 512, 3, 64, 8.8, 0, 0, 0.0, 0.0, 'f16'))
CASES.append(('CTL-f16-d3-n16384-m1023-k96', 16384, 1023, 3, 96, 8.8, 0, 0, 0.0, 0.0, 'f16'))


def mk(tag, n, m, d, k, r, nc, span, sd, dtype, seed=7):
    rng = np.random.default_rng(seed)
    if nc == 0:
        gx = (rng.uniform(-400.0, 400.0, (n, d)).astype(np.float32))
        gy = (rng.uniform(-400.0, 400.0, (m, d)).astype(np.float32))
    else:
        Cx = ((rng.random((nc, d)).astype(np.float32) * 2.0 - 1.0) * span).astype(np.float32)
        Cy = ((rng.random((nc, d)).astype(np.float32) * 2.0 - 1.0) * span).astype(np.float32)
        gx = (Cx[rng.integers(0, nc, n)] + rng.normal(0.0, sd, (n, d))).astype(np.float32)
        gy = (Cy[rng.integers(0, nc, m)] + rng.normal(0.0, sd, (m, d))).astype(np.float32)
    # fp16 用例要求坐标在 half 里**精确可表示**（tools/radius_ref.py 会拒收有损 f16）
    if dtype == 'f16':
        gx = (np.round(gx * 2.0) / 2.0).astype(np.float32)
        gy = (np.round(gy * 2.0) / 2.0).astype(np.float32)
    c = ab.REF._mk_case(gx, gy, r, k, [0, n], [0, m], ignore_same=False, dtype=dtype)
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
    parts = ['// autogen build/c3diag_k64.py pkg=%s' % PKG,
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
    print('%-26s %-5s %5s %4s %4s %4s %5s %8s %5s %7s %s' % (
        'case', 'gold', 'sec', 'R', 'P', 'N', 'T', 'okcores', 'all', 'sum_q', 'm'))
    narm = 0
    for tag, n, m, d, k, r, ign, nc, span, sd, dt in CASES:
        tag, c = mk(tag, n, m, d, k, r, nc, span, sd, dt)
        out = os.path.join(OUT, 'o_%s.bin' % tag)
        t0 = time.time()
        raw, err = ab.run(exe, c, out, 40)
        sec = time.time() - t0
        if raw is None:
            print('%-26s RUNFAIL %s' % (tag, (err or '')[:80]))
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
        flag = 'OK' if ok else 'DIFF'
        if ok and okc == 40 and sq == m:
            narm += 1
        print('%-26s %-5s %5.1f %4d %4d %4d %5d %8d %5s %7d %d' % (
            tag, flag, sec, nR, nP, nN, nT, okc, allv, sq, m))
    print('\n臂真跑(k>=64) = %d / %d 个用例（okcores=40 且 sum_q==m 且 gold OK）' % (narm, len(CASES)))


if __name__ == '__main__':
    main()
