# -*- coding: utf-8 -*-
"""**补充证据**（不是规格门禁）：在「稠密 fixture」上把 `rowOK` 的两条新路真的跑起来，再做 A==B 逐字节对拍。

为什么需要：本地那 29 + 8 个用例里，真正走进 `m4` 向量写的只有 2 个（见 `build/v1231_cov.py` 报告）
——因为绝大多数用例是 `half=400` 的稀疏点云，每查询命中数 < 8，被规格 §6 强制的运行期门退回标量支。
⇒ 若不补这一组，"新写端正确"这句话在本地只由 2 个用例支撑。

本脚本用 `_suite_vec.py` 里 `dense-*` 那类参数（`r=2.0, half=4` ⇒ 每查询几十个命中）铺
`k ∈ {8,16,32}` × `D ∈ {2,3}` × `dtype ∈ {f32,f16}` × `m ∈ {33,97}`，做同一件事：
  A 列（不定义 `RADIUS_HAVE_VEC`，逐查询标量链） vs B 列（向量臂）**逐字节相同**，
  并用探针版确认「m4 向量写」在这些用例上真的执行了（否则 A==B 又是自比自）。

⚠️ 本脚本**不是**规格 §7 列的七道门禁之一，产物不进 `NOTES.md` 的"门禁输出"节，
   只作为 NOTES §7「补充证据」一节的输入。语义结论仅对本地 shim 有效。
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
ROOT = r'D:\cann_gcc_2026_mfg'
HERE = os.path.join(ROOT, 'build')
OUTD = os.path.join(HERE, 'cb01', 'rowvec', '_attempt', 'cov')
os.makedirs(OUTD, exist_ok=True)
PKG = 'v1231-idrow'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')

spec = importlib.util.spec_from_file_location('ab2dt', os.path.join(HERE, 'research', '2dtile', 'ab2dt.py'))
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_extra.txt')

SHIM = io.open(ab.SHIM, encoding='utf-8').read()
DRV0 = io.open(ab.DRV, encoding='utf-8').read()
DRV0 = '\n'.join(l for l in DRV0.split('\n') if 'shim_fp16.h' not in l)
DRV_ALN = DRV0.replace(
    '    const int64_t PAD = 64;\n'
    '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);',
    '    int64_t PAD = 64;\n'
    '    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD + 8), 424242);\n'
    '    while ((((unsigned long long)(std::uintptr_t)(big.data() + PAD)) & 31u) != 0u) { ++PAD; }')
assert DRV_ALN != DRV0

A_ROWOK = '&& (a.k > 0) && (a.k <= 256) && (a.k % 4 == 0) && (ntab >= 8u);'
A_NHX = '                            const int64_t nhx = (nh < (kk - cntq)) ? nh : (kk - cntq);'
P_ROWOK = (A_ROWOK + '\n'
           '            { if (bs && sk.burst && (!a.seg) && (!a.ignSame) && (!segGate) && (a.k > 0) &&'
           ' (a.k <= 256) && (a.k % 4 == 0) && (ntab >= 8u))'
           ' { std::fprintf(stderr, "[VC] rok\\n"); } }')
P_NHX = (A_NHX + '\n'
         '                            { std::fprintf(stderr, (nhx >= 8) ? "[VC] m4\\n" :'
         ' "[VC] fb\\n"); }')


def build(vec, tag, drv, probe):
    core = ab.SIM.extract_core(KERNEL)
    if probe:
        assert core.count(A_ROWOK) == 1 and core.count(A_NHX) == 1
        core = core.replace(A_ROWOK, P_ROWOK).replace(A_NHX, P_NHX)
    parts = ['// build/cb01/rowvec/_attempt/extra_dense.py  %s %s' % (PKG, tag),
             ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, SHIM, 'using namespace AscendC;']
    if vec:
        parts.append('#define RADIUS_HAVE_VEC 1')
    parts += [core, drv]
    tu = os.path.join(OUTD, '_xtu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_x_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        print((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败：' + tag)
    return exe


CASES = []
for d in (2, 3):
    for dt in ('f32', 'f16'):
        for k in (8, 16, 32):
            for m in (33, 97):
                CASES.append(('X-d%d-%s-k%d-m%d' % (d, dt, k, m), 4097, m, d, k, 2.0, dt, 4))

exA = build(False, 'A', DRV0, False)
exB = build(True, 'B', DRV0, False)
exP = build(True, 'P', DRV_ALN, True)

bad = 0
print('== 补充证据：稠密 fixture 上 A（标量链） vs B（向量臂）逐字节对拍 + 新写端是否真跑 ==')
print('  %-20s %-6s %-8s %s' % ('用例', 'A==B', 'rok/m4/fb', '备注'))
for (name, n, m, d, k, r, dt, half) in CASES:
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
    _nm, c = ab.case_of(name, n, m, d, k, r, ign=False, dtype=dt, seed=seed, same=False, half=half)
    oA = os.path.join(OUTD, 'x.%s.A.txt' % name)
    oB = os.path.join(OUTD, 'x.%s.B.txt' % name)
    rA, _eA = ab.run(exA, c, oA, 1)
    rB, _eB = ab.run(exB, c, oB, 1)
    _rP, eP = ab.run(exP, c, os.path.join(OUTD, 'x.%s.P.txt' % name), 1)
    rok = (eP or '').count('[VC] rok')
    m4 = (eP or '').count('[VC] m4')
    fb = (eP or '').count('[VC] fb')
    res = ab.cmp_bytes(rA, rB)
    ok = (res == 'OK')
    bad += 0 if ok else 1
    note = ''
    if ok and m4 == 0:
        note = '**m4 未触发 ⇒ 这行只证老路**'
        bad += 1
    print('  %-20s %-6s %-8s %s' % (name, res, '%d/%d/%d' % (rok, m4, fb), note))
print('')
print('RESULT: %s   （%d 个用例有问题 / 共 %d）' % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
