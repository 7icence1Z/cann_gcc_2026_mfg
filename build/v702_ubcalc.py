# -*- coding: utf-8 -*-
"""按**真代码**读 UB 高水位：把 `ubEnd` / `wEnd` 从 kernel 里打出来（不靠手算）。

为什么要它：NOTES 里的 UB 容量表必须逐格算准（[v702] 的 dist/delta 各要 3*NB 个 float，
而静态闸是 `ubEnd > 188*1024 ⇒ return false` 与 `wOK = wEnd <= 188*1024`，192512 B 硬顶）。
手算容易差一个 64 B 对齐步（本仓已出现过 104768 / 104832 这种争议）⇒ 直接让代码自己报。

做法：把包内 kernel 原文读进来，在 `const uint32_t wEnd = ...` 之后插一行带 static 去重的
fprintf（只在本目录副本里），再用同一套 shim / driver 编 B 列跑合成用例；每种可达的
（DD, FP16, NB）组合各跑一个用例，stderr 上就有真值。**只用于对账，不是性能证据。**

用法：python -X utf8 -B build\\v702_ubcalc.py
输出：build/v702_ubcalc/（自建目录）
"""
import importlib.util
import io
import os
import re
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, 'v702_ubcalc')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

ANCHOR = '    const uint32_t wEnd = oW1 + (uint32_t)(WSLOT * 8);'
INJECT = ANCHOR + '''
    {   // [ubcalc] 每实例只报一次
        static long long p_ub_key = -1;
        const long long p_ub_now = (long long)DD * 1000000 + (FP16 ? 1000 : 0) + (long long)NB;
        if (p_ub_key != p_ub_now) {
            p_ub_key = p_ub_now;
            fprintf(stderr, "UB DD=%d FP16=%d NB=%lld ubEnd=%u wEnd=%u gate188=%d\\n",
                    DD, (int)FP16, (long long)NB, (unsigned)ubEnd, (unsigned)wEnd,
                    (int)(ubEnd <= 188u * 1024u && wEnd <= 188u * 1024u));
        }
    }'''

PRE = ('static long long g_ub_pad[1] = {0};   // [ubcalc] 占位（保持与 v702_probe 同形）')

# 每种可达实例一个用例：(DD, FP16, NB 由 k 派发) ⇒ 名字只用于生成点云
#   k >= 64 ⇒ NB = 2048；k < 64 ∧ DD==2 ∧ !fp16 ⇒ NB = 512；其余 NB = 2048
JOBS = [
    ('c4 档 D=2/fp32/NB=2048', 'v702-q3way', ('u-d2-f32-k64',  20000, 64, 2, 64, 6.0, 'f32')),
    ('c6 档 D=2/fp32/NB=512 ', 'v702-q3way', ('u-d2-f32-k32',  20000, 64, 2, 32, 6.0, 'f32')),
    ('c1 档 D=3/fp32/NB=2048', 'v702-q3way', ('u-d3-f32-k64',  20000, 64, 3, 64, 6.0, 'f32')),
    ('c8 档 D=2/fp16/NB=2048', 'v702-q3way', ('u-d2-f16-k32',  20000, 64, 2, 32, 6.0, 'f16')),
    ('c5 档 D=3/fp16/NB=2048', 'v702-q3way', ('u-d3-f16-k32',  20000, 64, 3, 32, 6.0, 'f16')),
    # 血统包对照（同一注入、同一用例）
    ('v701 c4 档', 'v701-qpair', ('u-d2-f32-k64',  20000, 64, 2, 64, 6.0, 'f32')),
    ('v701 c6 档', 'v701-qpair', ('u-d2-f32-k32',  20000, 64, 2, 32, 6.0, 'f32')),
    ('v701 c1 档', 'v701-qpair', ('u-d3-f32-k64',  20000, 64, 3, 64, 6.0, 'f32')),
    ('v701 c8 档', 'v701-qpair', ('u-d2-f16-k32',  20000, 64, 2, 32, 6.0, 'f16')),
    ('v701 c5 档', 'v701-qpair', ('u-d3-f16-k32',  20000, 64, 3, 32, 6.0, 'f16')),
]


def compose(pkg, tag):
    kernel = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    assert os.path.isfile(kernel), kernel
    with io.open(kernel, encoding='utf-8') as f:
        src = f.read()
    assert src.count(ANCHOR) == 1, '锚点不唯一: %s' % pkg
    probe = os.path.join(OUTD, '_kernel_%s.cpp' % pkg)
    with io.open(probe, 'w', encoding='utf-8', newline='\n') as f:
        f.write(src.replace(ANCHOR, INJECT, 1))
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    parts = [
        '// 自动生成，勿手改（build/v702_ubcalc.py）  %s  %s' % (pkg, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1', PRE,
        ab.SIM.extract_core(probe), drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (pkg, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (pkg, tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % pkg)
    return exe


def main():
    exes = {}
    print('== UB 高水位实测（kernel 自报 ubEnd / wEnd；192512 B 硬顶，静态闸 188*1024）==')
    bad = 0
    for label, pkg, (name, n, m, d, k, r, dt) in JOBS:
        if pkg not in exes:
            exes[pkg] = compose(pkg, 'B')
        seed = (zlib.crc32(name.encode('utf-8')) & 0x7FFF) + 11
        _nm, c = ab.case_of(name, n, m, d, k, r, dtype=dt, seed=seed, half=400)
        out = os.path.join(OUTD, '%s.%s.txt' % (pkg, name))
        rr, err = ab.run(exes[pkg], c, out, 1)
        mt = re.search(r'UB DD=(\d+) FP16=(\d) NB=(\d+) ubEnd=(\d+) wEnd=(\d+) gate188=(\d)',
                       err or '')
        if rr is None or not mt:
            print('  %-22s 运行失败/无读数: %s' % (label, err))
            bad += 1
            continue
        dd, f16, nb, ue, we, g = mt.groups()
        print('  %-22s %-10s DD=%s FP16=%s NB=%-5s ubEnd=%-7s wEnd=%-7s 闸=%s'
              % (label, pkg, dd, f16, nb, ue, we, 'PASS' if g == '1' else 'FAIL'))
        if g != '1':
            bad += 1
    print('')
    print('RESULT: %s' % ('PASS' if bad == 0 else 'FAIL'))
    return 0 if bad == 0 else 1


sys.exit(main())
