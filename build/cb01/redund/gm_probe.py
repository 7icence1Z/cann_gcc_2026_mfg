# -*- coding: utf-8 -*-
"""v1508-cellgm 的执行计数对拍（**本地脚本，不是常设门禁**）。

## 为什么要这个脚本

`v1032_pc.py` 只报 A==B（标量链 vs 向量链），**报不出"新机制到底跑了几次"**
（`AGENTS ⑳`：bn=40 通过 ≠ 机制被验证；`v1231-idrow` 七门全绿但新分支只真跑 2 条）。

本脚本用**驱动自带的计数器**（`drv.cpp` L183–188 无条件打 `ST2 gath=` / `ST3 gmsk=`）
做跨包对拍 `v940-c2vec`（基线） vs `v1508-cellgm`（本包），一次拿到三件事：

1. **语义**：两个包的逐字节输出相同（`AGENTS §5.5`：与同一窗口的基线逐格比）；
2. **机制真的执行了**：`Δgmsk = +DD × 装载次数`、`Δgath = −DD × 装载次数`，两条同时成立才叫换掉了；
3. **每核装载次数** ⇒ 回答「c4 `46 次/核`、c5 `33 次/核` 还成不成立」。

## 用法
    python -B build/cb01/redund/gm_probe.py [bn]
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
OUTD = os.path.join(HERE, '_gmprobe')

BASE = 'v940-c2vec'
NEW = 'v1508-cellgm'
BN = int(sys.argv[1]) if len(sys.argv) > 1 else 40

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

# 与 `v1032_pc.py` 逐字相同的 8 个 cells 用例（判题 c4/c5 的真形状在 1、2、6 行）
# name                    n      m      d  k    r     dtype  ign   same  half
CASES = [
    ('c4-k64',        20000,  6000,  2, 64,  6.0, 'f32', False, False, 400),
    ('c4-dense64',    20000,  6000,  2, 64,  2.0, 'f32', False, False, 4),
    ('c4-k8',         16384,  6144,  2, 8,   6.0, 'f32', False, False, 400),
    ('c4-k128',       24576,  6144,  2, 128, 6.0, 'f32', False, False, 400),
    ('c4-d3-k32',     20000,  6000,  3, 32,  6.0, 'f32', False, False, 400),
    ('c5-f16-k64',    61440,  5100,  3, 64,  6.0, 'f16', False, False, 400),
    ('c5-f16-d2',     61440,  5100,  2, 32,  6.0, 'f16', False, False, 400),
    ('c4-ign-k16',    20000, 20000,  2, 16,  6.0, 'f32', True,  True,  400),
]


def compose(pkg, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    kernel = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    assert os.path.isfile(kernel), kernel
    parts = [
        '// 自动生成，勿手改（build/cb01/redund/gm_probe.py）  %s %s bn=%d' % (pkg, tag, BN),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        ab.SIM.extract_core(kernel), drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (pkg, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (pkg, tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (pkg, tag))
    return exe


def stat(err, key):
    for line in (err or '').split('\n'):
        for tok in line.split():
            if tok.startswith(key + '='):
                return int(tok.split('=', 1)[1])
    return None


def main():
    print('== v1508-cellgm 执行计数对拍   bn=%d   %s vs %s ==' % (BN, NEW, BASE))
    exB = compose(BASE, 'base')
    exN = compose(NEW, 'new')
    print('  %-14s %6s %6s %2s | %6s %6s | %7s %7s | %6s %6s | %5s %6s | %s'
          % ('case', 'n', 'm', 'D', 'gath0', 'gath1', 'gmsk0', 'gmsk1',
             'dc0', 'dc1', 'loads', 'dset', 'out'))
    bad = 0
    allloads = {}
    for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half)
        o0 = os.path.join(OUTD, '%s.%s.A.txt' % (BASE, name))
        o1 = os.path.join(OUTD, '%s.%s.B.txt' % (NEW, name))
        r0, e0 = ab.run(exB, c, o0, BN)
        r1, e1 = ab.run(exN, c, o1, BN)
        if r0 is None or r1 is None:
            print('  %-14s 运行失败 base=%s new=%s' % (name, (e0 or '')[-90:], (e1 or '')[-90:]))
            bad += 1
            continue
        g0, g1 = stat(e0, 'gath'), stat(e1, 'gath')
        k0, k1 = stat(e0, 'gmsk'), stat(e1, 'gmsk')
        c0, c1 = stat(e0, 'dc'), stat(e1, 'dc')
        s0, s1 = stat(e0, 'set'), stat(e1, 'set')
        if None in (g0, g1, k0, k1, c0, c1, s0, s1):
            print('  %-14s 计数缺失' % name)
            bad += 1
            continue
        dg, dk = g1 - g0, k1 - k0
        ok_out = (r0 == r1)
        loads = dk // d
        # 换原语的指纹（缺一条就不是"确实换掉了"）：
        #   ① gmsk 增 dk、gath **减** dk（同量反向）；② dk 是 DD 的整数倍；
        #   ③ GM→UB 元素数 dc **逐位不变**（DMA 路径没被我碰过）。
        consistent = (dk == -dg) and (dk % d == 0) and (dk > 0) and (c1 == c0)
        if loads:
            allloads[(name, d)] = loads
        tag = []
        tag.append('IDENT' if ok_out else 'DIFF!')
        if not loads:
            tag.append('cells 臂未进入（k<16 走 grid 臂）')
        else:
            if not consistent:
                tag.append('恒等式不符!')
            if not ok_out or not consistent:
                bad += 1
        print('  %-14s %6d %6d %2d | %6d %6d | %7d %7d | %6d %6d | %5d %6d | %s'
              % (name, n, m, d, g0, g1, k0, k1, c0, c1, loads, s1 - s0,
                 ', '.join(tag)))
    print('')
    print('-- 每核装载次数（= 装载总次数 / %d 核）：' % BN)
    for (name, d), loads in allloads.items():
        print('   %-14s D=%d  装载 %4d 次 / 核 = %8.2f   （GatherMask 调用 %d 次/核）'
              % (name, d, loads, loads / float(BN), (loads * d) / float(BN)))
    print('')
    print('RESULT: %s' % ('PASS' if bad == 0 else 'FAIL (%d)' % bad))
    return 0 if bad == 0 else 1


sys.exit(main())
