# -*- coding: utf-8 -*-
"""判题机拓扑（blockDim=40）下的 cells 臂对拍 —— `_suite_cells.py` 的结构性盲区。

## 为什么必须另建

`build/_suite_cells.py` 用 `ab.run(..., 1)`，即 `bn=1` ⇒ `GetBlockNum()==1` ⇒
`nOwn = nc/blockDim = nc`（80 或 40）。而判题机是 `blockDim = min(AIV核数, m) = 40`
（host L112-114）⇒ `nOwn = nc/40` = **c4 2、c5 1**。`v1032` 的 P-C 段布局按
`cap = 8192/nOwn` 分格段 ⇒ `bn=1` 时 `cap=102`、单格实际行数 56~110 ⇒ 容量闸 fail-closed
回退旧路，**`bn=1` 下 8/8 PASS 等于旧路自比**（不是新分支的证据）。

⇒ 本脚本把 `bn` 显式设成判题机值，`nOwn` 与判题一致，新分支才会真的跑。

用法: python -X utf8 -B build/v1032_pc.py <包名> [bn]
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
PKG = argv[0] if argv else 'v1032-cellgroup'
BN = int(argv[1]) if len(argv) > 1 else 40
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, 'research', '2dtile', '_suite_pc')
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
        '// 自动生成，勿手改（build/v1032_pc.py）  %s  %s  bn=%d' % (PKG, tag, BN),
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
    print('== cells 臂 · 判题机拓扑 bn=%d · %s   (%d 个用例 × 2 列) ==' % (BN, PKG, len(CASES)))
    exA = compose(False, 'A')
    exB = compose(True, 'B')
    bad = 0
    for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half)
        oA = os.path.join(OUTD, '%s.%s.%d.A.txt' % (PKG, name, BN))
        oB = os.path.join(OUTD, '%s.%s.%d.B.txt' % (PKG, name, BN))
        rA, eA = ab.run(exA, c, oA, BN)
        rB, eB = ab.run(exB, c, oB, BN)
        if rA is None or rB is None:
            print('  %-22s 运行失败 A=%s B=%s' % (name, eA[:80], eB[:80]))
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
