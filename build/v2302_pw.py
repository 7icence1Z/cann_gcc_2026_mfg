# -*- coding: utf-8 -*-
"""`v2302-flat-idx-dynnb` 的**机制触发普查**：真机上 `pw` / `nbMax` 到底取多少。

它不跑 kernel，只按 `RadiusFlatIdx2` 的**同一套几何**（`radius.cpp` P1–P5 的 40 格 / 8x5 子格 /
`±r` 池盒 / `RCAP` 候选前缀）用 numpy 逐核逐子格复算 `nPool`，再按包内公式
    pw    = clamp64((nPool+7)&~7)   ∈ [64, 1024]
    nbMax = min(8, 2048/pw, 512/kk8)
得出分布。**这是"新变量真被走到、且不等于常量 PP"的唯一证据**（AGENTS §9 盲点 ⑳）。

用法：`python -X utf8 -B build/v2302_pw.py [--n=24576,16384] [--r=0.02,0.05,0.09]`
"""
import sys

import numpy as np

N_LIST = [24576, 16384]
R_LIST = [0.02, 0.05, 0.09, 0.126]
K = 64
for _a in sys.argv[1:]:
    if _a.startswith('--n='):
        N_LIST = [int(x) for x in _a[4:].split(',')]
    elif _a.startswith('--r='):
        R_LIST = [float(x) for x in _a[4:].split(',')]

F = np.float32
BIG = F(3.0e38)
PP, PBLK, RCAP = 1024, 512, 4096
KK8 = K                                   # kk8 = kk（D=2 f32 k=64，见 kk8 = kk）


def bbox(x, n):
    """kernel P1：8 块 16 点对齐抽样（复刻 `Radius` 的 bbox 原语）。"""
    mnx = mny = F(3.4e38)
    mxx = mxy = F(-3.4e38)
    for b8 in range(8):
        st = ((n * b8) // 8) & ~15
        if st + 16 > n:
            st = (n - 16) if n >= 16 else 0
        w = x[st:st + 16]
        mnx = min(mnx, F(w[:, 0].min()))
        mxx = max(mxx, F(w[:, 0].max()))
        mny = min(mny, F(w[:, 1].min()))
        mxy = max(mxy, F(w[:, 1].max()))
    return F(mnx), F(mny), F(mxx), F(mxy)


def census(x, r):
    n = x.shape[0]
    r = F(r)
    mnx, mny, mxx, mxy = bbox(x, n)
    cw = max(F(F(mxx - mnx) * F(0.125)), r)
    rh = max(F(F(mxy - mny) * F(0.2)), r)
    sw, sh = F(cw * F(0.125)), F(rh * F(0.2))
    rows = []
    for bid in range(40):
        col, rw = bid & 7, bid >> 3
        X0 = F(mnx + cw * F(col)); X1 = F(X0 + cw)
        Y0 = F(mny + rh * F(rw)); Y1 = F(Y0 + rh)
        px0 = BIG * F(-1) if col == 0 else F(X0 - r)
        px1 = BIG if col == 7 else F(X1 + r)
        py0 = BIG * F(-1) if rw == 0 else F(Y0 - r)
        py1 = BIG if rw == 4 else F(Y1 + r)
        mres = ((x[:, 0] >= px0) & (x[:, 0] <= px1)
                & (x[:, 1] >= py0) & (x[:, 1] <= py1))
        xs = x[mres]
        nRes = int(xs.shape[0])
        resTrunc = nRes + 8 > RCAP
        if nRes > RCAP - 8:
            xs = xs[:RCAP - 8]
            nRes = xs.shape[0]
        for s in range(40):
            scx, scy = s & 7, s >> 3
            cx0 = BIG * F(-1) if scx == 0 else F(X0 + sw * F(scx))
            cx1 = BIG if scx == 7 else F(X0 + sw * F(scx + 1))
            cy0 = BIG * F(-1) if scy == 0 else F(Y0 + sh * F(scy))
            cy1 = BIG if scy == 4 else F(Y0 + sh * F(scy + 1))
            u0, u1 = F(cx0 - r), F(cx1 + r)
            v0, v1 = F(cy0 - r), F(cy1 + r)
            bx0 = u0 if u0 > px0 else px0
            bx1 = u1 if u1 < px1 else px1
            by0 = v0 if v0 > py0 else py0
            by1 = v1 if v1 < py1 else py1
            mp = ((xs[:, 0] >= bx0) & (xs[:, 0] <= bx1)
                  & (xs[:, 1] >= by0) & (xs[:, 1] <= by1))
            nPool = int(mp.sum())
            np8 = (nPool + 7) & ~7
            poolTrunc = np8 > PP
            if poolTrunc:
                np8 = PP
            pw = (np8 + 63) & ~63
            pw = 64 if pw < 64 else (PP if pw > PP else pw)
            nbMax = 2048 // pw
            nbMax = 8 if nbMax > 8 else nbMax
            nbMax = (512 // KK8) if nbMax > (512 // KK8) else nbMax
            nbMax = 1 if nbMax < 1 else nbMax
            rows.append((bid, s, nRes, nPool, resTrunc, poolTrunc, pw, nbMax))
    return rows


def main():
    for n in N_LIST:
        rng = np.random.default_rng(7)
        x = rng.uniform(-200.0, 200.0, size=(n, 2)).astype(np.float32)
        for r in R_LIST:
            rows = census(x, r)
            pws = np.array([t[6] for t in rows])
            nbs = np.array([t[7] for t in rows])
            pools = np.array([t[3] for t in rows])
            trunc = sum(1 for t in rows if t[5])
            print('n=%-6d r=%-6g 子格数=%d  nPool: med=%d p90=%d max=%d'
                  % (n, r, len(rows), int(np.median(pools)), int(np.percentile(pools, 90)),
                     int(pools.max())))
            print('        pw  : med=%d max=%d   分布 %s'
                  % (int(np.median(pws)), int(pws.max()),
                     {int(k): int(v) for k, v in zip(*np.unique(pws, return_counts=True))}))
            print('        nbMax: med=%d max=%d 分布 %s   池截断格=%d'
                  % (int(np.median(nbs)), int(nbs.max()),
                     {int(k): int(v) for k, v in zip(*np.unique(nbs, return_counts=True))},
                     trunc))
            print('        ⇒ 每批查询数 8/2 = %.2fx；每查询 GatherMask lane 1024→med %.1f ⇒ %.1fx'
                  % (np.median(nbs) / 2.0, float(np.median(pws)), 1024.0 / float(np.median(pws))))
    return 0


if __name__ == '__main__':
    sys.exit(main())
