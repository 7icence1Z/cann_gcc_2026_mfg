"""臂级覆盖：证明 fp16 × !seg × n>=256 **真的进** `RadiusVecGateScanHalf`（不是死代码），
同时点名 fp32 各用例落到哪条臂（网格 / 网格退化后门控 / 小 n 老路）。

做法：把 v332 的 [CORE-BEGIN..CORE-END] 拼进 TU（与 ab.py 完全相同的环境），只在**文本层**
插 4 个计数器（`++g_ngrid/++g_ngridok/++g_nvec/++g_nhalf`）+ 驱动里加一行 stderr 打印。
计数器是纯增量，不改变任何控制流 ⇒ 对拍结论不受影响（对拍本身用它未插桩的那份，见 ab.py）。
"""
import importlib.util
import io
import os
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
GXX = r'C:\mingw64\bin\g++.exe'
SHIM = os.path.join(ROOT, 'build', 'research', 'fp16gate', 'shim_fp16.h')
DRV = os.path.join(ROOT, 'build', 'research', 'fp16gate', 'sim_driver.cpp')
KERNEL = os.path.join(ROOT, 'ops', 'radius', 'v332-gridtile-fp32', 'op_kernel', 'radius.cpp')
OUTD = os.path.join(HERE, '_out')


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


AB = _load(os.path.join(HERE, 'ab.py'), 'ab_gridtile')
SIM = AB.SIM
REF = AB.REF

COUNTERS = 'static long g_ngrid=0, g_ngridok=0, g_nvec=0, g_nhalf=0;\n'
PATCHES = [
    ('        if (a.n >= GRID_NB) {\n',
     '        if (a.n >= GRID_NB) {\n            ++g_ngrid;\n'),
    ('if (RadiusGridScan<DD>(a, qs0, qs1, a0, b0, a1, b1)) { return; }',
     'if (RadiusGridScan<DD>(a, qs0, qs1, a0, b0, a1, b1)) { ++g_ngridok; return; }'),
    ('        RadiusVecGateScan<DD>(a, qs0, qs1, a0, b0, a1, b1);',
     '        ++g_nvec;\n        RadiusVecGateScan<DD>(a, qs0, qs1, a0, b0, a1, b1);'),
    ('        RadiusVecGateScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1);',
     '        ++g_nhalf;\n        RadiusVecGateScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1);'),
]
DRV_ANCHOR = '    // 门控统计打到 stderr'
DRV_PRINT = ('    fprintf(stderr, "ARMS grid=%ld gridok=%ld vec=%ld half=%ld\\n",\n'
             '            g_ngrid, g_ngridok, g_nvec, g_nhalf);\n')


def compose():
    core = SIM.extract_core(KERNEL)
    for a, b in PATCHES:
        if core.count(a) != 1:
            sys.exit('ABORT: 桩点不是唯一命中（%d 次）: %r' % (core.count(a), a[:60]))
        core = core.replace(a, b)
    with io.open(SHIM, 'r', encoding='utf-8') as f:
        shim = f.read()
    with io.open(DRV, 'r', encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    if drv.count(DRV_ANCHOR) != 1:
        sys.exit('ABORT: 驱动桩点不唯一')
    drv = drv.replace(DRV_ANCHOR, DRV_PRINT + DRV_ANCHOR)
    parts = [
        '// 自动生成，勿手改（build/research/gridtile/armcov.py）',
        SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF, shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        COUNTERS, core, drv,
    ]
    tu = os.path.join(HERE, '_tu_armcov.cpp')
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(HERE, '_armcov.exe')
    p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        sys.exit('编译失败 (armcov)')
    return exe


def arms(exe, casepath, out, bn=1, qblk=0):
    p = subprocess.run([exe, casepath, out, '0', str(bn), str(qblk), '0', '0'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    got = {}
    for line in (p.stderr or '').split('\n'):
        if line.startswith('ARMS '):
            for kv in line.split()[1:]:
                k, v = kv.split('=')
                got[k] = int(v)
    return got, p.returncode


def main():
    os.makedirs(OUTD, exist_ok=True)
    exe = compose()
    casepath = os.path.join(HERE, '_arm_case.txt')
    out = os.path.join(OUTD, '_arm_out.txt')
    rows = []
    f16_ok = 0
    bad = []
    for name, case in AB.case_list():
        REF.dump_case(case, casepath)
        a, rc = arms(exe, casepath, out)
        if rc != 0 or not a:
            bad.append('%s: rc=%d 没有 ARMS 输出' % (name, rc))
            continue
        n = int(case.x.shape[0])
        d = int(case.x.shape[1])
        dt = case.dtype
        rows.append((name, dt, n, d, a.get('grid', 0), a.get('gridok', 0),
                     a.get('vec', 0), a.get('half', 0)))
        if dt == 'f16':
            if n >= 256 and a.get('half', 0) >= 1 and a.get('vec', 0) == 0 and a.get('grid', 0) == 0:
                f16_ok += 1
            else:
                bad.append('%s: fp16 没进 fp16 臂（ARMS=%s, n=%d）' % (name, a, n))
        else:
            if n >= 2048 and (a.get('gridok', 0) + a.get('vec', 0)) < 1:
                bad.append('%s: fp32 n>=2048 没进任何向量臂（ARMS=%s）' % (name, a))
            if n < 2048 and (a.get('vec', 0) < 1 or a.get('grid', 0) != 0):
                bad.append('%s: fp32 n<2048 应只走 v327 老路（ARMS=%s）' % (name, a))

    lines = []
    lines.append('=' * 92)
    lines.append('[gridtile] 臂级覆盖（v332 文本插桩计数；只加计数，不改控制流）')
    lines.append('=' * 92)
    lines.append('%-24s %4s %7s %2s %6s %7s %5s %5s' %
                 ('case', 'dt', 'n', 'd', 'grid', 'gridok', 'vec', 'half'))
    lines.append('-' * 92)
    for r in rows:
        lines.append('%-24s %4s %7d %2d %6d %7d %5d %5d' % r)
    lines.append('-' * 92)
    lines.append('fp16 且 n>=256 且真的进 fp16 臂的用例数 = %d（要求 >= 2）' % f16_ok)
    lines.append('反例 = %d' % len(bad))
    for b in bad:
        lines.append('  !! ' + b)
    txt = '\n'.join(lines) + '\n'
    print(txt)
    with io.open(os.path.join(HERE, 'ARMCOVER.txt'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)
    ok = (not bad) and f16_ok >= 2
    print('RESULT: %s' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
