# -*- coding: utf-8 -*-
"""v1593-ybulk 三密度 A/B（`r ∈ {0.1, 0.126, 2.0}`）—— 父包 vs 本包逐字节。

## 为什么必须做、以及它的**证据等级**

`AGENTS §0.0`：密度是判题口径的第一变量（`v741-gridnocheck` 在 `r=2.0` 上"快 2.35×"，判题机 `−1.58 分`，
因为判题数据是稀疏的 10~20%）。⇒ 任何候选必须在三密度上 A/B。

⚠️ **两条必须明写的限制**：
1. `ab2dt.cloud` 的点是 **0.5 格点**的（`AGENTS §0.8` 第 5 条）⇒ `r=0.1` 与 `r=0.126` 在 0.5 格点上
   覆盖的格点集合**逐点相同** ⇒ 这两档**不是两条独立证据**，是同一档跑两遍（用来抓"实现依赖 r 的
   非整数部分"这类 bug，能抓到的概率很低，但成本也低）。
2. 本脚本跑的是**网格臂** shape（`m ≤ 1 600`、`armWorth < 0`）——本包改的那条码只在网格臂里。
   cells 臂的三密度 A/B 由 `build/v1032_pc.py` 与 `_golden_cmp` 的 8 格覆盖（本包对它们**零改动**）。

用法: python -B build/cb01/cliff/_v1593_dens.py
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
OUTD = os.path.join(ROOT, 'build', 'research', '2dtile', '_v1593_dens2')
os.makedirs(OUTD, exist_ok=True)

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())


def compose(pkg, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    parts = ['// 自动生成，勿手改（build/cb01/cliff/_v1593_dens.py）  %s' % pkg,
             ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim, 'using namespace AscendC;',
             '#define RADIUS_HAVE_VEC 1', core, drv]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % pkg)
    print('  编译 OK: %s' % tag)
    return exe


# 形状（网格臂）              n      m     d  k   dtype  bn
SHAPES = [
    ('grid-m75-d2',         4097,   75,  2,  8, 'f32', 20),
    ('grid-m75-d3-f16',    16384,   75,  3, 32, 'f16', 20),
    ('grid-m1500-d2-f16',  16384, 1500,  2, 64, 'f16', 40),
    ('grid-m20-seg-d2',     1025,   20,  2, 16, 'f32', 20),
    ('grid-m20-seg-d3-f16', 1025,   20,  3,  8, 'f16', 20),
]
DENS = [0.1, 0.126, 2.0]
HALF = {0.1: 400, 0.126: 400, 2.0: 4}   # 与 `_suite_vec` 的稀疏/稠密切法一致（`half` = 每格点数）

print('== v1593-ybulk 三密度 A/B（父包 v940-c2vec vs 本包，逐字节）==')
exP = compose('v940-c2vec', 'P')
exC = compose('v1593-ybulk', 'C')
bad = 0
print('')
print('  %-22s %7s %3s %-12s %s' % ('shape', 'r', 'bn', '结果', '输出大小'))
for (name, n, m, d, k, dt, bn) in SHAPES:
    for r in DENS:
        seed = (zlib.crc32(('%s|%s' % (name, r)).encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=False, dtype=dt, seed=seed,
                            same=False, half=HALF[r])
        oP = os.path.join(OUTD, '%s.r%s.P.txt' % (name, r))
        oC = os.path.join(OUTD, '%s.r%s.C.txt' % (name, r))
        rP, eP = ab.run(exP, c, oP, bn)
        rC, eC = ab.run(exC, c, oC, bn)
        if rP is None or rC is None:
            print('  %-22s %7s %3d %-12s P=%s C=%s'
                  % (name, r, bn, '运行失败', (eP or '')[:40], (eC or '')[:40]))
            bad += 1
            continue
        eq = (rP == rC)
        if not eq:
            bad += 1
        print('  %-22s %7s %3d %-12s %d B%s'
              % (name, r, bn, 'A==B' if eq else '不同!', len(rP),
                 '' if r == 0.126 else ''))
print('')
print('  注：`r=0.1` 与 `r=0.126` 在 0.5 格点上命中集合逐点相同 ⇒ **不是两条独立证据**（`AGENTS §0.8` 第 5 条）。')
print('RESULT: %s   (%d 个不一致 / 共 %d)'
      % ('PASS' if bad == 0 else 'FAIL', bad, len(SHAPES) * len(DENS)))
sys.exit(0 if bad == 0 else 1)
