#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""v1932 几何核对：内核式 bbox/NS + 某条查询的命中点落格 vs 手臂读的 3x3 窗口。"""
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))
import test_v1932_sort32 as T          # noqa: E402


def main():
    qi = int(sys.argv[1]) if len(sys.argv) > 1 else 21
    name = sys.argv[2] if len(sys.argv) > 2 else 'G-n256-k8'
    d = [c for c in T.matrix() if c['name'] == name][0]
    c = d['case']
    n, m, dim, k, B = T.dims(c)
    x = np.asarray(c.x, dtype=np.float64)
    y = np.asarray(c.y, dtype=np.float64)
    r = float(c.r)
    stp = max(1, n >> 6)
    xs = x[0:n:stp, 0][:64]
    ys = y[0:n:stp, 0][:64]
    xmn0, xmx0 = xs.min(), xs.max()
    ymn0, ymx0 = ys.min(), ys.max()
    mx, my = (xmn0 + xmx0) * 0.5, (ymn0 + ymx0) * 0.5
    sx, sy = (xmx0 - xmn0) * 1.06, (ymx0 - ymn0) * 1.06
    xmn, ymn = mx - sx * 0.5, my - sy * 0.5
    want = 3.0 * math.sqrt(float(n)) / 8.0
    NS = int(math.floor(want))
    if want > NS:
        NS += 1
    NS = max(3, min(34, NS))
    NS = max(3, min(NS, int(min(sx, sy) / r)))
    invx, invy = NS / sx, NS / sy
    print('n=%d r=%g NS=%d bbox x[%g,%g] y[%g,%g]  cell=(%g,%g)'
          % (n, r, NS, xmn, xmn + sx, ymn, ymn + sy, sx / NS, sy / NS))
    qx, qy = float(y[qi, 0]), float(y[qi, 1])
    qbx = min(NS - 1, max(0, int((qx - xmn) * invx)))
    qby = min(NS - 1, max(0, int((qy - ymn) * invy)))
    print('query %d at (%g,%g) bucket (%d,%d)' % (qi, qx, qy, qbx, qby))
    r2 = np.float32(np.float32(r) * np.float32(r))
    hits = []
    for j in range(n):
        if j == qi:
            continue
        dx = np.float32(np.float32(x[j, 0]) - np.float32(qx))
        dy = np.float32(np.float32(x[j, 1]) - np.float32(qy))
        d2 = np.float32(np.float32(dx * dx) + np.float32(dy * dy))
        if d2 <= r2:
            bx = min(NS - 1, max(0, int((x[j, 0] - xmn) * invx)))
            by = min(NS - 1, max(0, int((x[j, 1] - ymn) * invy)))
            hits.append((j, float(d2), bx, by))
    hits.sort(key=lambda t: t[0])
    print('hits = %d (k=%d)  first-k = %s'
          % (len(hits), k, [h[0] for h in hits[:k]]))
    ins, out = [], []
    for h in hits:
        if qbx - 1 <= h[2] <= qbx + 1 and qby - 1 <= h[3] <= qby + 1:
            ins.append(h[0])
        else:
            out.append((h[0], h[2], h[3], round(math.sqrt(h[1]), 2)))
    print('in 3x3 window  : %s' % ins[:20])
    print('OUT of window  : %s' % out[:20])
    # 该查询的 3x3 窗内点数
    cnt = 0
    for j in range(n):
        bx = min(NS - 1, max(0, int((x[j, 0] - xmn) * invx)))
        by = min(NS - 1, max(0, int((x[j, 1] - ymn) * invy)))
        if qbx - 1 <= bx <= qbx + 1 and qby - 1 <= by <= qby + 1:
            cnt += 1
    print('window candidates = %d  (lanes cap 128)' % cnt)


if __name__ == '__main__':
    main()
