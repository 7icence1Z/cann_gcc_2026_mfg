# -*- coding: utf-8 -*-
"""cells 臂专用对拍（补充 `build/_suite_vec.py` 的盲区）。

## 为什么需要它

`build/_suite_vec.py` 的 29 个用例里 `m` 最大只有 97（唯一例外是 `fullk*` 的 `m=n`），
而 cells 臂入口 `radius.cpp` L2133 要 `a.m >= 512`，**更前面 L2229 还有一道 `armWorth` 价差闸**：

    n·(0.156 − 6/128) − 1400 − n·128/m > 0

⇒ **常设门禁一次都没跑过 cells 臂**。`v799/v809/v814` 改的全在那条臂里，
29/29 PASS 只证明"能编译"（这一点必须写进 NOTES，别拿它当等价性证据）。

## 用例怎么选（这是本脚本最重要的一段）

`armWorth` 决定了 cells 臂**只服务这一类形状**（m 与 n 都要大）：

| 形状 | `armWorth` | 进臂 |
|---|---|---|
| m=6000, n=20000 | +391 | ✅ 判题 c4 同类（**余量很小**） |
| m=5100, n=61440 | +3760 | ✅ 判题 c5 同类 |
| m=600, n=4097 | −1827 | ❌ 我第一版用例全在这里，白测 |
| m=n=20000, k=16（`ign`） | +654 | ✅ 唯一能进臂的 `ignore_same_index` 形状 |

⇒ 顺带的新事实：**c6（`n<8192`）`armWorth` 恒为负 ⇒ c6 根本不走 cells 臂**，
它那 424 µs 是 `RadiusGridScan` 的账。⇒ 整行写回只可能兑现到 **c4/c5**。

逐条覆盖：稀疏/稠密（`r=6.0` / `2.0`）、`k=8/32/64/128`、D=2/D=3、fp32/fp16、`ignore_same_index`。
`r=0` 进不了臂（L2133 `!(a.r>0.0f)` 直接拒），故不列。

用法: python -X utf8 -B build/_suite_cells.py <包名>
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

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
PKG = argv[0] if argv else 'v735-qcells-ncby-n'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, 'research', '2dtile', '_suite_cells')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

# name                    n      m      d  k    r     dtype  ign   same  half
CASES = [
    ('cells-c4like-k64',    20000,  6000,  2, 64,  6.0, 'f32', False, False, 400),
    ('cells-c4like-dense64', 20000, 6000,  2, 64,  2.0, 'f32', False, False, 4),
    ('cells-c4like-k8',     16384,  6144,  2, 8,   6.0, 'f32', False, False, 400),
    ('cells-c4like-k128',   24576,  6144,  2, 128, 6.0, 'f32', False, False, 400),
    ('cells-c4like-d3-k32', 20000,  6000,  3, 32,  6.0, 'f32', False, False, 400),
    ('cells-c5like-f16-k64', 61440, 5100,  3, 64,  6.0, 'f16', False, False, 400),
    ('cells-c5like-f16-d2', 61440,  5100,  2, 32,  6.0, 'f16', False, False, 400),
    ('cells-ign-k16',       20000, 20000,  2, 16,  6.0, 'f32', True,  True,  400),
]


def compose(vec, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)
    parts = [
        '// 自动生成，勿手改（build/_suite_cells.py）  %s  %s' % (PKG, tag),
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


def main():
    print('== cells 臂套件：%s   (%d 个用例 × 2 列) ==' % (PKG, len(CASES)))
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
        note = '' if ok else '  首个差异 @ offset %d' % next(
            (t for t in range(min(len(rA), len(rB))) if rA[t] != rB[t]), min(len(rA), len(rB)))
        if not ok:
            bad += 1
        print('  %-22s A==B: %-5s%s' % (name, ok, note))
    print('')
    print('RESULT: %s   (%d 个用例不一致 / 共 %d)'
          % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
    return 0 if bad == 0 else 1


sys.exit(main())
