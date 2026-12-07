# -*- coding: utf-8 -*-
"""v670 补充用例 —— 只补 29 例套件**打不到**的那一格：让 [v670] 探针分支真的进去。

为什么需要它：`build/_suite_vec.py` 的 29 例里唯一的 `n>=16384` 用例是 `n16385-d2-k32`
（k=32 < 64）⇒ [v670] 的门 `DD==2 ∧ !FP16 ∧ k>=64 ∧ n∈[16384,24576)` **一次都不开**
⇒ 套件 PASS 对探针分支是**零信息**（只证了"不进分支时逐字节相同"）。
本脚本用同一套 shim / driver（`build/research/2dtile/ab2dt.py`，只读不改）跑 3 个
**满足门**的构造用例，A 列（不定义 RADIUS_HAVE_VEC = 逐查询标量链）vs B 列（定义 = 向量臂
+ 探针），逐字节对拍 ⇒ 只证"探针不改输出"。**不证性能、不证真机**。

用法：python -B build\\v670_probe_case.py
输出：build/v670_probe_case/ 下 A/B dump（本脚本自建目录，不碰 research/2dtile/_suite）
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')
PKG = 'v670-buildtax'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, 'v670_probe_case')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())


def compose(vec, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)
    parts = [
        '// 自动生成，勿手改（build/v670_probe_case.py）  %s  %s' % (PKG, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (PKG, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (PKG, tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (PKG, tag))
    print('  编译 OK: %s_%s.exe' % (PKG, tag))
    return exe


# name                  n      m   d  k    r     dtype  ign   same  half
CASES = [
    # 门开：n 落进 c4 的判题区间 [16384,24576)、D=2、fp32、k=64
    ('gate-n20000-d2-k64',  20000, 64, 2, 64, 6.0,  'f32', False, False, 400),
    # 门开：左端点 n=16384，K 更大 + 稠密（填满 K ⇒ 走满槽/溢出那条尾路）
    ('gate-n16384-d2-k128', 16384, 64, 2, 128, 100.0, 'f32', False, False, 400),
    # 门关（对照）：同 n 但 k=32 < 64 ⇒ 探针一行都不该走
    ('nogate-n20000-d2-k32', 20000, 64, 2, 32, 6.0, 'f32', False, False, 400),
]


def main():
    print('== v670 探针分支补充用例  (%d 个 × 2 列) ==' % len(CASES))
    exA = compose(False, 'A')
    exB = compose(True, 'B')
    bad = 0
    for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half)
        oA = os.path.join(OUTD, '%s.%s.A.txt' % (PKG, name))
        oB = os.path.join(OUTD, '%s.%s.B.txt' % (PKG, name))
        rA, eA = ab.run(exA, c, oA, 1)
        rB, eB = ab.run(exB, c, oB, 1)
        if rA is None or rB is None:
            print('  %-22s 运行失败 A=%s B=%s' % (name, eA, eB))
            bad += 1
            continue
        okb = (rA == rB)
        tagline = '' if okb else '  <== A/B 不一致'
        if not okb:
            bad += 1
        print('  %-22s A==B: %-5s 字节=%d%s' % (name, okb, len(rA), tagline))
    print('')
    print('RESULT: %s   (%d 个用例不一致 / 共 %d)' % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
    return 0 if bad == 0 else 1


sys.exit(main())
