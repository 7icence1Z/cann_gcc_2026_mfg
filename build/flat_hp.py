# -*- coding: utf-8 -*-
"""v2292-flat-idx-4k 高压容量测试：c4 级 n/m + 5 档 r，逐核量 nRes/nPool/nqc 的**真实占用**，
再与 kernel 的 csrok/sort32/mrg 和逐字节 diff 对账。

为什么要有它：T95 的 c4 读数说明"进了新臂但触发了 over 回退"。容量上限是**结构量**：
  nRes   = 本核点池 ±r 盒内的点数             上限 RCAP-8 = 4088
  nPool  = 子格盒 ±r（夹到点池）内的点数       上限 PP     = 1024
  nqc    = 本核查询（半开盒）条数              上限 QCAP   = 1024/批（装满先冲 P5，无总量上限）
本脚本用 numpy 逐位复刻 kernel 的 bbox/格分割/谓词（float32 全程），给出逐核真实值，
因此**不依赖探针补丁**、也不会因为 over 提前 continue 而少算。

用法： python -B build/flat_hp.py [--quick]
"""
import io
import os
import sys
import zlib

import numpy as np

ROOT = r'D:\cann_gcc_2026_mfg'
PKG = 'v2292-flat-idx-4k'
ISO = os.path.join(ROOT, 'build', 'v2202_suite', '_iso_hp')
os.makedirs(ISO, exist_ok=True)
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))
import run_suite as RS
import ab2dt as ab

RS.OUTD = ISO

N = 24576
M = 24576
K = 64
SPAN = 400.0            # ab2dt.cloud(half=400) => 坐标落 [-200,200]
RATIOS = [0.01, 0.02, 0.05, 0.10, 0.15]
if '--quick' in sys.argv:
    M = 8192
    RATIOS = [0.02, 0.10]

F = np.float32


def bbox(x, n):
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


def census(c, r):
    """逐核复刻 RadiusFlatIdx2 的 bbox -> 40 格 -> 子格，返回 (nRes, nPool, nq) 三个 40 长数组。"""
    x = np.asarray(c.x, dtype=np.float32)
    y = np.asarray(c.y, dtype=np.float32)
    n = x.shape[0]
    r = F(r)
    mnx, mny, mxx, mxy = bbox(x, n)
    spx, spy = F(mxx - mnx), F(mxy - mny)
    cw = max(F(spx * F(0.125)), r)
    rh = max(F(spy * F(0.2)), r)
    sw, sh = F(cw * F(0.125)), F(rh * F(0.2))
    BIG = F(3.0e38)
    nRes = np.zeros(40, dtype=np.int64)
    nPool = np.zeros(40, dtype=np.int64)
    nq = np.zeros(40, dtype=np.int64)
    for bid in range(40):
        col, rw = bid & 7, bid >> 3
        X0 = F(mnx + cw * F(col)); X1 = F(X0 + cw)
        Y0 = F(mny + rh * F(rw)); Y1 = F(Y0 + rh)
        qx0 = np.float32(-BIG) if col == 0 else X0
        qx1 = BIG if col == 7 else X1
        qy0 = np.float32(-BIG) if rw == 0 else Y0
        qy1 = BIG if rw == 4 else Y1
        px0 = np.float32(-BIG) if col == 0 else F(X0 - r)
        px1 = BIG if col == 7 else F(X1 + r)
        py0 = np.float32(-BIG) if rw == 0 else F(Y0 - r)
        py1 = BIG if rw == 4 else F(Y1 + r)
        # P2：双闭盒（kernel 用 clamp 之和 == 0）
        mres = (x[:, 0] >= px0) & (x[:, 0] <= px1) & (x[:, 1] >= py0) & (x[:, 1] <= py1)
        nRes[bid] = int(mres.sum())
        # P3：左闭右开
        nq[bid] = int(((y[:, 0] >= qx0) & (y[:, 0] < qx1)
                       & (y[:, 1] >= qy0) & (y[:, 1] < qy1)).sum())
        xs = x[mres]; ys = y[mres]
        mx = 0
        for s in range(40):
            scx, scy = s & 7, s >> 3
            cx0 = np.float32(-BIG) if scx == 0 else F(X0 + sw * F(scx))
            cx1 = BIG if scx == 7 else F(X0 + sw * F(scx + 1))
            cy0 = np.float32(-BIG) if scy == 0 else F(Y0 + sh * F(scy))
            cy1 = BIG if scy == 4 else F(Y0 + sh * F(scy + 1))
            bx0 = max(F(cx0 - r), px0); bx1 = min(F(cx1 + r), px1)
            by0 = max(F(cy0 - r), py0); by1 = min(F(cy1 + r), py1)
            cnt = int(((xs >= bx0) & (xs <= bx1) & (ys >= by0) & (ys <= by1)).sum())
            if cnt > mx:
                mx = cnt
        nPool[bid] = mx
    return nRes, nPool, nq


def main():
    exe, cdt = RS.build_exe(PKG, '_hp')
    print('build %s %.2fs' % (os.path.basename(exe), cdt))
    print('RCAP 上限 4088  PP 上限 1024  QCAP 1024/批   (n=%d m=%d k=%d)' % (N, M, K))
    print('-' * 118)
    print('%-6s %-8s %-22s %-22s %-22s %s' % (
        'r_ratio', 'r', 'nRes max/mean (<=4088)', 'nPool max/mean (<=1024)', 'nq max/mean (<=1024/批)', 'kernel'))
    nfail = 0
    for ratio in RATIOS:
        r = F(ratio * SPAN)
        name = 'hp-n%d-m%d-r%g' % (N, M, float(r))
        c = ab.case_of('csr-c4-n24k', N, M, 2, K, float(r), ign=False, dtype='f32',
                       seed=(zlib.crc32(b'csr-c4-n24k') & 0xFFFF) + 7,
                       same=False, bx=1, by=1, half=400)[1]
        nr, np_, nq = census(c, r)
        # 每批 1024：填充按 got 级 slam，最坏 = ceil(nq/1024)
        passes = int(np.ceil(nq.max() / 1024.0))
        out = os.path.join(ISO, 'o_%s.txt' % name)
        raw, err = ab.run(exe, c, out, 40)
        st = RS.parse_all(err or '')
        tag = 'sort32=%d mrg=%d csrok=%d' % (st.get('sort32', 0), st.get('mrg', 0), st.get('csrok', 0))
        if raw is None:
            print('%-6.2f %-8.1f CRASH %s' % (ratio, r, (err or '')[-200:]))
            nfail += 1
            continue
        v = np.array([int(t) for t in raw.split()[1:]], dtype=np.int64)
        g = ab.REF.golden(c, RS.cell_name(c)).reshape(-1)
        nd = int(np.count_nonzero(v != g)) if v.size == g.size else -1
        ok = (nd == 0)
        hot = int((np_ > 1024).sum())
        print('%-6.2f %-8.1f %4d / %5.0f  %s   %4d / %4.0f  %s   %4d / %4.0f  p=%d   %s %s'
              % (ratio, r, nr.max(), nr.mean(), ('OK ' if nr.max() <= 4088 else 'OVR'),
                 np_.max(), np_.mean(), ('OK ' if np_.max() <= 1024 else 'OVR(%d核)' % hot),
                 nq.max(), nq.mean(), passes, tag, 'PASS' if ok else 'FAIL diff=%d' % nd))
        if not ok or st.get('csrok', 0) != 40:
            nfail += 1
    print('RESULT:', 'PASS' if nfail == 0 else 'FAIL %d' % nfail)


if __name__ == '__main__':
    main()
