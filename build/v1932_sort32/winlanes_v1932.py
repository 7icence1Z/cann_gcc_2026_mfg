#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""v1932 窗口车道数（**含 8 对齐填充**，与内核逐字同式）＋ NS 扫描。

内核里窗口 lane 数不是"真实候选数"，而是 `csP` 前缀差：
    每格占用 = roundup8(该格点数)（GatherMask 32 B 落盘 ⇒ 起点必须 8 对齐）
    ltot = Σ 3 行 × 3 列 的**填充后**占用
⇒ 窗口 lane 数比真实候选数多 ~3.5 lane/格（9 格 ⇒ +30 lane 上下），
   这是 n=8192 上 31% 查询超 128 车道的**唯一**原因（真实候选只有 89）。

用法：
    python -X utf8 -B build/v1932_sort32/winlanes_v1932.py E-n8192-k8      # 单用例
    python -X utf8 -B build/v1932_sort32/winlanes_v1932.py --scan E-n8192-k8
"""
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import test_v1932_sort32 as T          # noqa: E402

LANES = 128


def geom(x, n, r, TCAP, clamp_k):
    stp = max(1, n >> 6)
    xs = x[0:n:stp, 0][:64]
    ys = x[0:n:stp, 1][:64]
    xmn0, xmx0 = float(xs.min()), float(xs.max())
    ymn0, ymx0 = float(ys.min()), float(ys.max())
    mx, my = (xmn0 + xmx0) * 0.5, (ymn0 + ymx0) * 0.5
    sx, sy = (xmx0 - xmn0) * 1.06, (ymx0 - ymn0) * 1.06
    xmn, ymn = mx - sx * 0.5, my - sy * 0.5
    want = 3.0 * math.sqrt(float(n)) / 8.0
    NS0 = int(math.floor(want))
    if want > NS0:
        NS0 += 1
    NS0 = max(3, min(34, NS0))
    lim = min(sx, sy) / r
    nsLim = 1000000 if lim > 1.0e6 else int(lim)
    if nsLim < NS0:
        NS0 = nsLim
    NS = NS0
    if NS < 3:
        return None
    while NS > 3 and n + clamp_k * NS * NS + LANES > TCAP:
        NS -= 1
    return dict(NS=NS, NS0=NS0, xmn=xmn, ymn=ymn,
                invx=float(NS) / sx, invy=float(NS) / sy, sx=sx, sy=sy)


def binof(v, mn, inv, nsm1):
    t = (float(v) - mn) * inv
    if t < 0.0:
        t = 0.0
    if t > nsm1:
        t = nsm1
    return int(math.floor(t))


def stats(x, y, n, m, g, NS_override=None):
    NS = g['NS'] if NS_override is None else NS_override
    xmn, ymn = g['xmn'], g['ymn']
    invx = NS / g['sx']
    invy = NS / g['sy']
    nsm1 = float(NS - 1)
    NC = NS * NS
    cnt = [0] * NC
    for j in range(n):
        a = binof(x[j, 0], xmn, invx, nsm1)
        b = binof(x[j, 1], ymn, invy, nsm1)
        cnt[b * NS + a] += 1
    occ = [(q + 7) & ~7 for q in cnt]
    cs = [0] * (NC + 1)
    for t in range(NC):
        cs[t + 1] = cs[t] + occ[t]
    lat = []
    for qi in range(m):
        a = binof(y[qi, 0], xmn, invx, nsm1)
        b = binof(y[qi, 1], ymn, invy, nsm1)
        c0, c2 = max(0, a - 1), min(NS - 1, a + 1)
        tot = 0
        for rr in (b, b - 1, b + 1):
            if 0 <= rr < NS:
                tot += cs[rr * NS + c2 + 1] - cs[rr * NS + c0]
        lat.append(tot)
    lat = np.asarray(lat)
    return dict(NS=NS, NC=NC, occ=cs[NC], over=int((lat > LANES).sum()), m=m,
                mean=float(lat.mean()), p50=float(np.percentile(lat, 50)),
                p99=float(np.percentile(lat, 99)), mx=int(lat.max()))


def main():
    a = sys.argv[1:]
    scan = False
    if a and a[0] == '--scan':
        scan = True
        a = a[1:]
    name = a[0] if a else 'E-n8192-k8'
    TCAP = int(a[1]) if len(a) > 1 else 13552
    clamp = float(a[2]) if len(a) > 2 else 5.0
    d = [c for c in T.matrix() + T.frozen() if c['name'] == name][0]
    c = d['case']
    n, m, dim, k, B = T.dims(c)
    x = np.asarray(c.x, dtype=np.float64)
    y = np.asarray(c.y, dtype=np.float64)
    g = geom(x, n, float(c.r), TCAP, clamp)
    if g is None:
        raise SystemExit('kernel would decline (NS<3)')
    s = stats(x, y, n, m, g)
    print('case=%s n=%d m=%d r=%g  NS0=%d → NS=%d NC=%d 占用=%d  TCAP-LANES=%d'
          % (name, n, m, float(c.r), g['NS0'], s['NS'], s['NC'], s['occ'],
             TCAP - LANES))
    print('  ltot(填充后): mean=%.0f p50=%.0f p99=%.0f max=%d  超 %d 车道 = %d/%d = %.1f%%'
          % (s['mean'], s['p50'], s['p99'], s['mx'], LANES, s['over'], m,
             100.0 * s['over'] / m))
    if not scan:
        return
    print('\nNS 扫描（TCAP=%d, 钳 %.1f·NC）：' % (TCAP, clamp))
    for NS in range(3, 35):
        ss = stats(x, y, n, m, g, NS_override=NS)
        fit = (n + ss['occ'] + LANES) <= TCAP
        print('  NS=%2d NC=%4d 占用=%5d 容量=%s ltot mean=%3.0f p99=%3d 超窗=%5.1f%%'
              % (NS, ss['NC'], ss['occ'], 'ok  ' if fit else 'OVER', ss['mean'],
                 int(ss['p99']), 100.0 * ss['over'] / m))


if __name__ == '__main__':
    main()
