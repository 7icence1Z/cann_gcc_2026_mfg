# -*- coding: utf-8 -*-
"""快速定点：只算 h(r)，不跑内核。用 KD-tree 粗算 + 精确 fp32 复算。"""
import os
import sys

import numpy as np
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pc  # noqa: E402


def kd_h(name, n, m, d, k, r, side, dtype='f32', seed=1, nq=None):
    nm, c = pc.mk(name, n, m, d, k, r, side, dtype=dtype, seed=seed)
    x, y, _ = pc.eff(c)
    t = cKDTree(x)
    yy = y if nq is None else y[:nq]
    cnt = t.query_ball_point(yy, float(r), return_length=True)
    return nm, float(np.mean(cnt)), int(np.median(cnt)), int(cnt.max())


if __name__ == '__main__':
    print('== c4: D=2 fp32 n=20480 m=25757 k=64，side 反解到 h≈37 ==')
    for side in (70.0, 75.0, 80.0, 85.0, 90.0):
        nm, mean, med, mx = kd_h('c4-s%g' % side, 20480, 600, 2, 64, 2.0, side,
                                 nq=600, seed=11)
        print('   side=%-5g r=2.0  h(mean over 600q)=%7.2f med=%-3d max=%-3d' % (side, mean, med, mx))
    print('')
    print('== c5: D=3 fp16 n=61440 m=5148 k=64，side 反解到 h≈37 ==')
    for side in (34.0, 36.0, 38.0, 40.0, 42.0):
        nm, mean, med, mx = kd_h('c5-s%g' % side, 61440, 600, 3, 64, 2.0, side,
                                 dtype='f16', nq=600, seed=21)
        print('   side=%-5g r=2.0  h(mean over 600q)=%7.2f med=%-3d max=%-3d' % (side, mean, med, mx))
