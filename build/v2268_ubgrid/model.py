# -*- coding: utf-8 -*-
"""v2268 c6 UB 细网格 + 批查询：UB 方程与每查询 cycle 账（纯模型，无平台）。

事实基线（FACTS §66 + §63.49.2 真机插桩）：
  c6: D=2 f32 !seg n∈[4096,8192] m≈20480(=40×512) k≤32 k%8!=0 ignSame=0 blockDim=40
  现状 181.770 µs ⇒ 327,868 cycle/核(1 µs=1803.75) ⇒ 640 cycle/查询（512 查询/核）
  计价律：向量 op 0.156 cycle/lane；串行 op 发射 ≈73 cycle；UB 标量 7.4；GM 标量 73
  判题 tbest(c6)=38.86 µs ⇒ 137 cycle/查询
本脚：点集 = c.x (n,2)，查询集 = c.y (m,2)。
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'v2260_merge'))
import run  # noqa: E402

CYC_US = 1803.75
LANE = 0.156
M = 20480
BN = 40
NQ = M // BN
T_CUR = 181.770
CYC_CUR = T_CUR * CYC_US
PER_Q_CUR = CYC_CUR / NQ
BUCKETS = [2048, 1024, 512, 256, 128, 64]


def build(n=8192, r=6.0, half=400, seed=7):
    return run.ab.case_of('probe', n, M, 2, 16, r, ign=False, dtype='f32', seed=seed,
                          nohit=False, same=False, bx=1, by=1, half=half)[1]


def stats(c, r):
    x = np.asarray(c.x, dtype=np.float64)
    y = np.asarray(c.y, dtype=np.float64)
    n = x.shape[0]
    qs = np.linspace(0, y.shape[0] - 1, NQ).astype(np.int64)
    qx = y[qs, 0]
    qy = y[qs, 1]
    px, py = x[:, 0], x[:, 1]
    order = np.argsort(px, kind='stable')
    xr = px[order]
    lo = np.searchsorted(xr, qx - r, 'left')
    hi = np.searchsorted(xr, qx + r, 'right')
    s_min = (hi - lo).astype(np.float64)
    out = {'S_min': float(s_min.mean())}
    # 命中数（全量，用于写回价）
    h = np.array([int((((px - qx[i]) ** 2 + (py - qy[i]) ** 2) < r * r).sum()) for i in range(0, NQ, 16)])
    out['hits'] = float(h.mean())
    out['hmax'] = int(h.max())
    for B in BUCKETS:
        nb = int(np.ceil(n / float(B)))
        idx = np.minimum(np.arange(nb + 1) * B, n)
        idx[-1] = n
        xs0 = xr[np.minimum(idx[:-1], n - 1)]
        xs1 = xr[np.minimum(idx[1:] - 1, n - 1)]
        b0 = np.searchsorted(xs1, qx - r, 'left')
        b1 = np.searchsorted(xs0, qx + r, 'right') - 1
        b0 = np.clip(b0, 0, nb - 1)
        b1 = np.clip(b1, b0, nb - 1)
        span = (idx[b1 + 1] - idx[b0]).astype(np.float64)
        out['S_%d' % B] = float(span.mean())
        out['k_%d' % B] = float((b1 - b0 + 1).mean())
    return out


def main():
    print('现状: %.3f µs => %.0f cycle/核 => %.1f cycle/查询 (nq=%d)' % (T_CUR, CYC_CUR, PER_Q_CUR, NQ))
    print('tbest 38.86 µs => %.1f cycle/查询\n' % (38.86 * CYC_US / NQ))
    print('%-5s %-5s %-10s %s' % ('r', 'half', 'hits', ' '.join('S%-7d' % b for b in BUCKETS)))
    rows = {}
    for r, half in ((2.0, 400), (4.0, 400), (6.0, 400), (10.0, 400), (6.0, 100), (2.0, 100), (6.0, 40)):
        c = build(r=r, half=half)
        st = stats(c, r)
        rows[(r, half)] = st
        print('%-5.1f %-5d %-10s %s' % (r, half, '%.0f/%d' % (st['hits'], st['hmax']),
                                        ' '.join('%-8d' % int(st['S_%d' % b]) for b in BUCKETS)))
    print('\n=== cycle 账：ops=4, 批内摊平发射, 建表 L=log2(n/B) 层 × 4n lane-op, 写回+固定价 100 cyc/查询 ===')
    for key in ((6.0, 400), (4.0, 400), (2.0, 400)):
        st = rows[key]
        print('\n-- r=%.1f half=%d (S_min=%d) --' % (key[0], key[1], int(st['S_min'])))
        for B in BUCKETS:
            S = st['S_%d' % B]
            L = int(np.ceil(np.log2(8192.0 / B)))
            build_cyc = L * 4 * 8192 * LANE
            per_q = 4 * S * LANE + build_cyc / NQ + 100.0
            tot = per_q * NQ / CYC_US
            print('  B=%-5d L=%d 建表=%6.0f cyc(%4.1f µs) 扫描=%5.0f 合计=%5.0f cyc/查询 => %6.1f µs (x%.2f)'
                  % (B, L, build_cyc, build_cyc / CYC_US, 4 * S * LANE, per_q, tot, T_CUR / tot))
    print('\n反解：<60 µs 需 <%.0f cyc/查询；<130 µs 需 <%.0f' % (60 * CYC_US / NQ, 130 * CYC_US / NQ))


if __name__ == '__main__':
    main()
