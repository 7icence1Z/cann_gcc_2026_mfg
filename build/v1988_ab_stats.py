# -*- coding: utf-8 -*-
"""v1987 vs v1988 · `cells-c4like-k64`（bn=40，判题 c4 拓扑）的执行器用量对照。

只读 shim 自带的 STAT/ST2/ST3 计数器（DC 字节数、DMA 调用数、Gather、CompareScalar、GatherMask），
用来给改动 A（双格共享载入）一个**可复核的机制读数**：共享之后每核少搬多少 y/x，向量 op 是否变多。

用法： python -B build/v1988_ab_stats.py
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath('.')
HERE = os.path.join(ROOT, 'build')
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')
spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
OUTD = os.path.join(HERE, 'research', '2dtile', '_dbg')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_stats_case.txt')

CASES = [
    ('cells-c4like-k64', 20000, 6000, 2, 64, 6.0, 'f32', False, False, 400),
    ('cells-c4like-dense64', 20000, 6000, 2, 64, 2.0, 'f32', False, False, 4),
]


def compose(pkg, tag):
    """直接借用 ab2dt 的试过上百次的组合器：把 PKG[1] 指向目标包即可（col=1 ⇒ 定义 RADIUS_HAVE_VEC）。"""
    ab.PKG[1] = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    ab.VECCOL[1] = True
    return ab.compose(1, 8, False, False)


print('== cells 臂 · bn=40 · 改动 A 机制读数（c4 拓扑）==')
for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
    _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, half=half)
    print('  --- %s  (n=%d m=%d k=%d r=%.2f) ---' % (name, n, m, k, r))
    base = None
    for pkg in ('v1987-all8-newrecord', 'v1988-c4c6-boost'):
        exe = compose(pkg, pkg[:5])
        o = os.path.join(OUTD, '_stats_%s_%s.txt' % (pkg, name))
        rr, ee = ab.run(exe, c, o, 40)
        st = ab.parse_stat(ee)
        keys = ['dc', 'get', 'set', 'vec', 'gath', 'dcCalls', 'sf', 'wait', 'bar', 'getGM',
                'cmp', 'gmsk', 'cvi']
        row = {kk: st.get(kk, 0) for kk in keys}
        if base is None:
            base = row
            print('    %-22s %s' % (pkg, ' '.join('%s=%d' % (kk, row[kk]) for kk in keys)))
        else:
            print('    %-22s %s' % (pkg, ' '.join('%s=%d' % (kk, row[kk]) for kk in keys)))
            print('    %-22s %s' % ('Δ(child-parent)', ' '.join(
                '%s=%+d(%.2fx)' % (kk, row[kk] - base[kk],
                                   (row[kk] / base[kk]) if base[kk] else 0.0) for kk in keys)))
