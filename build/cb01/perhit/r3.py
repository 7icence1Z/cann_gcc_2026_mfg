# -*- coding: utf-8 -*-
"""三密度逐字节 A==B（`r in {0.1, 0.126, 2.0}`）—— `build/cb01/perhit` 专用。

为什么单独一个脚本：常设门禁 `build/_suite_vec.py` 的 29 个用例里 `r` 只有 `{0, 2.0, 6.0, 100.0}`
四档，**没有判题真实稀疏档 `0.1 / 0.126`**；而 AGENTS 的硬规则要求任何候选在
`r in {0.1, 0.126, 2.0}` 三密度上 A/B。
本脚本**只做对拍、不产出任何判题包**，与常设门禁同脚手架（`build/research/2dtile/ab2dt.py`）。

A 列 = 不定义 `RADIUS_HAVE_VEC`（逐查询标量链）
B 列 = 定义 `RADIUS_HAVE_VEC`（向量臂）
判据：逐字节相同。

用法： python -B build\\cb01\\perhit\\r3.py v1594-hitpad
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.abspath(os.path.join(HERE, '..', '..'))
ROOT = os.path.abspath(os.path.join(BUILD, '..'))
AB = os.path.join(BUILD, 'research', '2dtile', 'ab2dt.py')

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
VERBOSE = '-v' in sys.argv
PKG = argv[0] if argv else 'v1594-hitpad'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(BUILD, 'research', '2dtile', '_suite')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_r3_%d.txt' % os.getpid())


def compose(vec, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)
    parts = [
        '// r3 density sweep  %s  %s' % (PKG, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_r3_%s_%s.cpp' % (PKG, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_r3_%s_%s.exe' % (PKG, tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (PKG, tag))
    print('  编译 OK: %s_%s.exe' % (PKG, tag))
    return exe


# 四格同形：c1/c7 = D3 k32 m75（c7 是 f16）；c2/c8 = 同形只差多批，这里用单批同形覆盖
SHAPES = [
    ('c1like-d3-k32', 1025, 75, 3, 32, 'f32'),
    ('c7like-d3-k32', 1025, 75, 3, 32, 'f16'),
    ('c2like-d2-k32', 1025, 75, 2, 32, 'f32'),
    ('c8like-d3-k16', 2049, 40, 3, 16, 'f16'),
]
DENS = [0.1, 0.126, 2.0]
CASES = []
for nm, n, m, d, k, dt in SHAPES:
    for r in DENS:
        CASES.append(('%s-r%g' % (nm, r), n, m, d, k, r, dt, False, False, 400))
# 稠密截断档（nh >= k）：与常设门禁同形，确认 r=2.0 之外的那一端也没破
CASES.append(('fullk-d3-k8-r100', 1025, 1025, 3, 8, 100.0, 'f32', False, True, 4))


def main():
    print('== 三密度 A==B: %s   (%d 个用例 × 2 列) ==' % (PKG, len(CASES)))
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
            print('  %-26s 运行失败 A=%s B=%s' % (name, eA, eB))
            bad += 1
            continue
        ok = (rA == rB)
        tag = ''
        if not ok:
            lim = min(len(rA), len(rB))
            p = next((t for t in range(lim) if rA[t] != rB[t]), lim)
            tag = '  首个差异 @ offset %d' % p
            bad += 1
        elif VERBOSE:
            tag = '  字节=%d' % len(rA)
        print('  %-26s A==B: %-5s%s' % (name, ok, tag))
    print('')
    print('RESULT: %s   (%d 个用例不一致 / 共 %d)' % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
    return 0 if bad == 0 else 1


sys.exit(main())
