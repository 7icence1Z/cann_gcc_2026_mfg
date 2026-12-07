# -*- coding: utf-8 -*-
"""多批（seg）用例到底对应 radius_ref 的哪一格 golden？—— 一次性的口径探针。

## 为什么需要它

本地套件（`_suite_vec` / `_suite_seg` / `_suite_cells`）**只做 A/B 逐字节对拍**，没有一格拿
`tools/radius_ref.py` 的 golden 比过；`build/mprobe_ab.py` L53-59 还明写了一条警告：
**多批（`bx>1`）用例基线内核的语义与 golden 单元 `full-none-global-scan` 本就不等价**，
所以那条路一直"只做 A/B、不比 golden"。

要给 `v1931` 的 fp16 多批新臂（`RadiusRunSegVec<DD,true>`）配一道**真 golden** 门禁，
就必须先知道多批语义对应哪一格。本脚本就是回答这个问题：把标量链（A 列，不定义
`RADIUS_HAVE_VEC`）的输出与 `radius_ref` 全部 67 格逐一比对，打印命中的格名。

一旦命中的格唯一且稳定，正式门禁 `test_v1931.py` 就用它当多批的 golden。
"""
import importlib.util
import io
import os
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
PKG = 'v1931-c3-and-hidden'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
OUTD = os.path.join(ROOT, 'build', 'v1931_c3hidden', '_probe')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

CASES = [
    ('f16-b2-dense', 1025, 33, 2, 8, 2.0, 'f16', False, 4, [0, 512, 1025], [0, 17, 33], 1),
    ('f16-b3-d3-dense', 4097, 65, 3, 16, 2.0, 'f16', False, 4, [0, 1024, 2600, 4097],
     [0, 20, 41, 65], 2),
    ('f16-b2-sparse', 20480, 28, 2, 64, 6.0, 'f16', False, 400, [0, 10240, 20480],
     [0, 14, 28], 1),
    ('f32-b2-dense', 1025, 33, 2, 8, 2.0, 'f32', False, 4, [0, 512, 1025], [0, 17, 33], 1),
    # ---- 以下是"口径最容易写错"的边角：单点批、空批、by>bx 钳末批、ign-same、未对齐批起点 ----
    ('f16-single-pt-batch', 4097, 33, 2, 8, 6.0, 'f16', False, 400, [0, 1, 4097], [0, 16, 33], 1),
    ('f16-empty-batch', 4097, 33, 2, 8, 6.0, 'f16', False, 400, [0, 0, 4097, 4097],
     [0, 16, 33], 1),
    ('f16-clamp-by4', 4097, 97, 3, 32, 6.0, 'f16', False, 400, [0, 2048, 4097],
     [0, 25, 48, 73, 97], 1),
    ('f16-ign-same-b2', 2048, 2048, 2, 16, 6.0, 'f16', True, 400, [0, 1024, 2048],
     [0, 1024, 2048], 1),
    ('f16-b3-unaligned', 4097, 64, 3, 32, 2.0, 'f16', False, 4, [0, 1000, 2593, 4097],
     [0, 21, 43, 64], 3),
]


def compose_a():
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    parts = [ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
             'using namespace AscendC;', '// A 列：标量链（不定义 RADIUS_HAVE_VEC）',
             ab.SIM.extract_core(KERNEL), drv]
    tu = os.path.join(OUTD, '_tu_A.cpp')
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_A.exe')
    s = ab.subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                          capture_output=True, text=True, encoding='utf-8', errors='replace')
    if s.returncode != 0:
        sys.stderr.write((s.stdout or '') + (s.stderr or ''))
        raise SystemExit('编译失败')
    return exe


def main():
    exe = compose_a()
    names = [c['name'] for c in ab.REF._build_matrix()]
    print('radius_ref 共 %d 格' % len(names))
    common = None
    for (name, n, m, d, k, r, dt, ign, half, px, py, bn) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        rng = ab.np.random.default_rng(seed)
        gx = ab.cloud(rng, n, d, half)
        gy = gx.copy() if (ign and n == m) else ab.cloud(rng, m, d, half)
        c = ab.REF._mk_case(gx, gy, r, k, px, py, ignore_same=ign, dtype=dt)
        o = os.path.join(OUTD, '%s.A.txt' % name)
        raw, err = ab.run(exe, c, o, bn)
        if raw is None:
            print('  %-20s 运行失败 %s' % (name, err))
            continue
        got = ab.REF.load_out(o).reshape(2, m * k)
        hit = []
        for nm in names:
            try:
                g = ab.REF.golden(c, nm)
            except Exception:                                        # noqa: BLE001
                continue
            if g.shape == got.shape and bool((g == got).all()):
                hit.append(nm)
        common = set(hit) if common is None else (common & set(hit))
        print('  %-20s 命中 %2d 格： %s' % (name, len(hit), hit))
    print('')
    print('全部用例都命中的格（= 内核多批语义的真 golden）：')
    for nm in sorted(common or []):
        print('   ', nm)
    return 0


sys.exit(main())
