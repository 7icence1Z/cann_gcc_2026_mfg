# -*- coding: utf-8 -*-
"""`build/_suite_vec.py` 的**门禁侧等价重放**（v2101 专用，不改冻结文件）。

为什么需要这个文件
------------------
`build/_suite_vec.py`（29 用例 A/B 对拍）是 AGENTS 里规定的常设门禁，但它硬编码
`ab.SHIM = build/research/2dtile/shim2dt.h`，而该 shim **停在 v2093 之前**：
  * 缺 `Cast(LocalTensor<float>, LocalTensor<int32_t>, …)`（`RadiusSortCalib` 用）
  * 缺 `Sort32` / `MrgSort` / `MrgSortSrcList`（v2032 格首排池用）
⇒ 任何 v2098 之后的包（`RADIUS_HAVE_VEC` 段里有 CSR 排序臂 + 4 条显式模板实例化
   `template bool RadiusGlobalCSR<…>`，见内核 L4666–4669，**强制实例化整条 CSR 体**）
在该 shim 下都编不过。**实测：父包 `v2098-us4-break6` 与更早的 `v2099` 与本包报同一个错**
（`no matching function for call to 'Cast(... LocalTensor<int>& ...)'` / `'MrgSort' was not declared`）
⇒ 是冻结工具链的漂移，不是本包的改动。

本文件做的事：**逐字照抄 `_suite_vec.py` 的 29 个用例、A/B 两列组成与判据**，只把 shim
换成「真机跑过的 v2098 那一版 shim + v2094 门禁的排序桩」：
    SHIM     = build/v2098_us4/shim2098.h          （shim2dt.h 逐字 + HardEvent 三枚举）
    SORTSTUB = build/v2094_gate/_sortstub.h        （v1932 排序族桩 + Cast(float←int32)）
三份都是**只读冻结文件**（本文件不写它们一个字节）。排序桩只在 A/B 两列都真正调用到它时才
影响结果，而本套件全部 29 例都是 `bn=1` 的走查路径（CSR 臂 `USE_CSR=0` 不实例化到运行）。

判据与 `_suite_vec.py` 完全一致：29 个用例 A 列（标量链）与 B 列（向量臂）落盘**逐字节相同**。

用法：
    python -X utf8 -B build/v2101_gate/suite2101.py v2101-us4-nbb6k
    python -X utf8 -B build/v2101_gate/suite2101.py v2098-us4-break6   # 基线对照
退出码 0 = 29/29 逐字节相同。
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
SHIM = os.path.join(ROOT, 'build', 'v2098_us4', 'shim2098.h')
SORTSTUB = os.path.join(ROOT, 'build', 'v2094_gate', '_sortstub.h')

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
VERBOSE = '-v' in sys.argv
PKG = argv[0] if argv else 'v2101-us4-nbb6k'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, '_suite')
os.makedirs(OUTD, exist_ok=True)
# 并行安全：用例文件与输出全部带 PID 前缀（`_suite_vec.py` L45–48 踩过的坑）
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())


def compose(vec, tag):
    with io.open(SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(SORTSTUB, encoding='utf-8') as f:
        sortstub = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)
    parts = [
        '// 自动生成，勿手改（build/v2101_gate/suite2101.py）  %s  %s' % (PKG, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim, sortstub,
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


# === 逐字照抄 build/_suite_vec.py L84–120 的 29 个用例（顺序、name、seed 口径全同）===
CASES = [
    # name                 n      m    d  k   r     dtype  ign  same half
    ('n256-d2-k8',         256,   33,  2, 8,  6.0,  'f32', False, False, 400),
    ('n257-d3-k32',        257,   97,  3, 32, 6.0,  'f32', False, False, 400),
    ('n1025-d2-k8',        1025,  33,  2, 8,  6.0,  'f32', False, False, 400),
    ('n1025-d3-k8',        1025,  33,  3, 8,  6.0,  'f32', False, False, 400),
    ('n1025-d3-f16-k32',   1025,  97,  3, 32, 6.0,  'f16', False, False, 400),
    ('n2048-d2-k8',        2048,  33,  2, 8,  6.0,  'f32', False, False, 400),
    ('n2049-d2-k16',       2049,  33,  2, 16, 6.0,  'f32', False, False, 400),
    ('n4097-d2-k8',        4097,  40,  2, 8,  6.0,  'f32', False, False, 400),
    ('n4097-d3-k8',        4097,  40,  3, 8,  6.0,  'f32', False, False, 400),
    ('n4097-d2-f16-k8',    4097,  40,  2, 8,  6.0,  'f16', False, False, 400),
    ('n4097-d3-k64',       4097,  40,  3, 64, 6.0,  'f32', False, False, 400),
    ('n16385-d2-k32',      16385, 33,  2, 32, 6.0,  'f32', False, False, 400),
    ('dense-d2-n4097',     4097,  33,  2, 8,  2.0,  'f32', False, False, 4),
    ('dense-d3-n1025',     1025,  97,  3, 8,  2.0,  'f32', False, False, 4),
    ('dense-f16-d2-n4097', 4097,  33,  2, 8,  2.0,  'f16', False, False, 4),
    ('fullk8-d2-n4097',    4097,  4097, 2, 8, 100.0, 'f32', False, True,  4),
    ('fullk64-d3-n1025',   1025,  1025, 3, 64, 100.0, 'f32', False, True,  4),
    ('r0-d2-n4097',        4097,  40,  2, 8,  0.0,  'f32', False, False, 400),
    ('r0-d3-n1025',        1025,  97,  3, 8,  0.0,  'f32', False, False, 400),
    ('ign-d2-n1025',       1025,  1025, 2, 16, 6.0, 'f32', True,  True,  400),
    ('ign-d3-n1025-f16',   1025,  1025, 3, 8,  6.0, 'f16', True,  True,  400),
    ('f16-d3-n4097-k32',   4097,  97,  3, 32, 6.0,  'f16', False, False, 400),
    ('f16-d2-n2049-k4',    2049,  33,  2, 4,  6.0,  'f16', False, False, 400),
    ('sparse-k64-d2-n2049',  2049, 33, 2, 64, 6.0,  'f32', False, False, 400),
    ('sparse-k128-d2-n2049', 2049, 33, 2, 128, 6.0, 'f32', False, False, 400),
    ('m75-k64-d2-n256',    256,  75, 2, 64, 6.0,  'f32', False, False, 400),
    ('m75-k128-d2-n256',   256,  75, 2, 128, 6.0, 'f32', False, False, 400),
    ('packmix-d2-n4097',   4097, 33, 2, 16, 6.0, 'f32', False, False, 200),
    ('packofl-d2-n4097',   4097, 33, 2, 16, 6.0, 'f32', False, False, 100),
]
assert len(CASES) == 29, len(CASES)


def main():
    print('== [v2101 替代门禁] 套件：%s   (%d 个用例 × 2 列) ==' % (PKG, len(CASES)))
    print('   SHIM     = %s' % os.path.relpath(SHIM, ROOT))
    print('   SORTSTUB = %s' % os.path.relpath(SORTSTUB, ROOT))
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
        ok = (rA == rB)
        tagline = ''
        if not ok:
            lim = min(len(rA), len(rB))
            p = next((t for t in range(lim) if rA[t] != rB[t]), lim)
            tagline = '  首个差异 @ offset %d' % p
            bad += 1
        elif VERBOSE:
            tagline = '  字节=%d' % len(rA)
        print('  %-22s A==B: %-5s%s' % (name, ok, tagline))
    print('')
    print('RESULT: %s   (%d 个用例不一致 / 共 %d)' % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
    return 0 if bad == 0 else 1


sys.exit(main())
