# -*- coding: utf-8 -*-
"""cellbatch/hist.py —— 判题 c4 形状的「每格查询数」直方图（只读，几何复算）。

目的：在动内核之前先回答一个能否决整族的问题 ——
    同一个格里的查询到底有几个？
    * 若绝大多数 (core,cell) 迭代只有 1 条查询 ⇒ 同格打包族立即死；
    * 若多数 >= 4 ⇒ 继续。

坐标系与内核逐字对应：
  * 点/查询 -> `ab2dt.case_of`（与 `build/c4sel_count.py` 的 CASES 第一行完全同参）；
  * bbox -> kernel L4605-4652（每核 8 段 × 16 点抽样，40 核取全局 min/max）；
  * 网格 -> kernel L4654-4674（G=32 ⇒ cs=max(span/32, r)，gn=ceil(span/cs) 钳 [1,32]）；
  * 格号 -> kernel L4126-4135 `RadiusCsrCid`（逐维截断 + 夹紧）；
  * 每核查询分区 -> kernel L5065-5081（`Q0i/Q1i = m*bid/40`，二分进 qOff）。
  * 候选池长 al64 -> kernel L5130-5158（3×3 邻域按行合并成 3 run，roundup8 后 roundup64）。

自检（任一不过就打印 FAIL，不写结论）：
  ① Σ 每格查询数 == m == 7585；
  ② al64 直方图必须等于已知实测 `128:11 / 192:154 / 256:891 / 320:2`（1058 次迭代）。
"""
import io
import os
import sys
import zlib
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))

import numpy as np  # noqa: E402
import ab2dt as ab  # noqa: E402

CASE = 'c4-n24025-m7585-k64-f32'
N, M, D, K, R = 24025, 7585, 2, 64, 6.0
G = 32
BN = 40
OUT = os.path.join(HERE, 'HIST.txt')
LOG = []


def log(s=''):
    print(s)
    LOG.append(s)


def cid_of(vals, mn, iv, gn):
    t = (vals.astype(np.float32) - np.float32(mn)) * np.float32(iv)
    # 向量路是 Cast FLOOR（Maxs 0 / Mins gn-1 之前，值域非负 ⇒ 与 C 的 (int32_t) 截断同）
    i = np.trunc(t).astype(np.int64)
    i = np.clip(i, 0, gn - 1)
    return i


def main():
    seed = (zlib.crc32(CASE.encode('utf-8')) & 0xFFFF) + 7
    name, c = ab.case_of(CASE, N, M, D, K, R, ign=False, dtype='f32',
                         seed=seed, same=False, bx=1, by=1, half=400)
    gx = np.asarray(c.x, dtype=np.float32).reshape(-1, D)
    gy = np.asarray(c.y, dtype=np.float32).reshape(-1, D)
    assert gx.shape == (N, D) and gy.shape == (M, D), (gx.shape, gy.shape)

    # ---- 阶段 1：40 核 × 8 段 × 16 点抽样 bbox（kernel L4605-4652）----
    bbox = np.full((BN, 4), np.nan, dtype=np.float32)
    for bid in range(BN):
        p0, p1 = N * bid // BN, N * (bid + 1) // BN
        npt = p1 - p0
        mnx = mny = np.inf
        mxx = mxy = -np.inf
        for b8 in range(8):
            st = p0 + ((npt * b8) // 8 & ~15)
            if p1 - st < 16:
                st = N - 16 if N >= 16 else 0
            if st + 16 > N or st < 0:
                continue
            blk = gx[st:st + 16]
            mnx = min(mnx, float(blk[:, 0].min()))
            mxx = max(mxx, float(blk[:, 0].max()))
            mny = min(mny, float(blk[:, 1].min()))
            mxy = max(mxy, float(blk[:, 1].max()))
        bbox[bid] = (mnx, mxx, mny, mxy)
    gmn = np.array([np.nanmin(bbox[:, 0]), np.nanmin(bbox[:, 2])], dtype=np.float32)
    gmx = np.array([np.nanmax(bbox[:, 1]), np.nanmax(bbox[:, 3])], dtype=np.float32)

    # ---- 阶段 1b：网格（kernel L4654-4674）----
    cs = np.zeros(2, dtype=np.float32)
    iv = np.zeros(2, dtype=np.float32)
    gn = np.zeros(2, dtype=np.int64)
    for d in range(D):
        span = np.float32(gmx[d] - gmn[d])
        cc = np.float32(span / np.float32(G))
        if not (cc > np.float32(R)):
            cc = np.float32(R)
        cs[d] = cc
        iv[d] = np.float32(1.0) / cc
        g = np.float32(span * iv[d])
        gg = int(g)
        if np.float32(gg) < g:
            gg += 1
        gg = min(gg, G)
        gg = max(gg, 1)
        gn[d] = gg
        if not (span > 0) or gg <= 2:
            raise SystemExit('bad grid (kernel returns false)')
    vx = cid_of(gx[:, 0], gmn[0], iv[0], gn[0])
    vy = cid_of(gx[:, 1], gmn[1], iv[1], gn[1])
    pcid = vx + vy * gn[0]
    qx = cid_of(gy[:, 0], gmn[0], iv[0], gn[0])
    qy = cid_of(gy[:, 1], gmn[1], iv[1], gn[1])
    qcid = qx + qy * gn[0]
    S = int(gn[0] * gn[1])

    cntP = np.bincount(pcid, minlength=S).astype(np.int64)
    cntQ = np.bincount(qcid, minlength=S).astype(np.int64)

    log('=' * 100)
    log('[cellbatch] c4 形状 %s  seed=%d  n=%d m=%d d=%d k=%d r=%.1f  bn=%d' %
        (CASE, seed, N, M, D, K, R, BN))
    log('  bbox = [%.4f, %.4f] x [%.4f, %.4f]   span=(%.4f, %.4f)' %
        (gmn[0], gmx[0], gmn[1], gmx[1], gmx[0] - gmn[0], gmx[1] - gmn[1]))
    log('  grid  gn=(%d, %d)  C=S=%d   cs=(%.6f, %.6f)  iv=(%.6f, %.6f)' %
        (gn[0], gn[1], S, cs[0], cs[1], iv[0], iv[1]))
    log('  点落格：非空格 %d / %d，每格点数 mean=%.2f' %
        (int((cntP > 0).sum()), S, cntP.sum() / float(S)))

    # ---- 每核查询分区（kernel L5065-5081）：全部查询按格号升序重排后的前缀 ----
    qOff = np.zeros(S + 1, dtype=np.int64)
    for cc in range(S):
        qOff[cc + 1] = qOff[cc] + cntQ[cc]
    qtot = 0
    for bid in range(BN):
        Q0 = M * bid // BN
        Q1 = M * (bid + 1) // BN
        cB = int(np.searchsorted(qOff[1:], Q0, side='right'))   # 首个 qOff[c+1] > Q0
        cE = int(np.searchsorted(qOff[:-1], Q1, side='left'))   # 首个 qOff[c] >= Q1
        for cc in range(cB, cE):
            lo2 = max(int(qOff[cc]), Q0)
            hi2 = min(int(qOff[cc + 1]), Q1)
            qn = hi2 - lo2
            if qn <= 0:
                continue
            qtot += qn
            ALL_QN.append(qn)
            ALL_CELL.append(cc)
            ALL_BID.append(bid)

    # ---- al64 / real / nsl（每格，与核号无关）----
    cell_al = {}
    for cc in set(ALL_CELL):
        cx, cy = cc % gn[0], (cc // gn[0]) % gn[1]
        used = real = 0
        for dy in (-1, 0, 1):
            y0 = cy + dy
            if y0 < 0 or y0 >= gn[1]:
                continue
            xlo = max(cx - 1, 0)
            xhi = min(cx + 1, gn[0] - 1)
            rlen = int(cntP[xlo + y0 * gn[0]:xhi + 1 + y0 * gn[0]].sum())
            if rlen <= 0:
                continue
            used += (rlen + 7) & ~7
            real += rlen
        cell_al[cc] = ((used + 63) & ~63, real)

    log('  Σqn = %d  (m = %d)  %s' % (qtot, M, 'OK' if qtot == M else '*** FAIL ***'))
    log('  (core,cell) 迭代数（qn>0）= %d' % len(ALL_QN))
    log('  有查询的格数 = %d / %d' % (int((cntQ > 0).sum()), S))

    hist = Counter(ALL_QN)
    log('')
    log('--- 每 (core,cell) 查询数直方图（内核 Stage-5 的 1058 次迭代）---')
    tot = len(ALL_QN)
    cum = 0
    log('  %-6s %8s %8s %8s %8s' % ('qn', '次数', '占比', '累计占比', '累计查询'))
    for q in sorted(hist):
        cum += hist[q]
        log('  %-6d %8d %7.2f%% %7.2f%% %8d' %
            (q, hist[q], 100.0 * hist[q] / tot, 100.0 * cum / tot,
             sum(k * v for k, v in hist.items() if k <= q)))
    log('  qn>=4 的迭代 = %d / %d = %.2f%%（覆盖查询 %d / %d = %.2f%%）' %
        (sum(v for k, v in hist.items() if k >= 4), tot,
         100.0 * sum(v for k, v in hist.items() if k >= 4) / tot,
         sum(k * v for k, v in hist.items() if k >= 4), M,
         100.0 * sum(k * v for k, v in hist.items() if k >= 4) / M))
    log('  qn==1 的迭代 = %d / %d = %.2f%%' %
        (hist.get(1, 0), tot, 100.0 * hist.get(1, 0) / tot))
    log('  mean qn = %.3f  median qn = %d  max qn = %d' %
        (sum(ALL_QN) / float(tot), int(np.median(ALL_QN)), max(ALL_QN)))

    # 整格（不按核切）的直方图，作为"若不分核"的对照
    full = Counter(int(x) for x in cntQ[cntQ > 0])
    log('')
    log('--- 整格查询数直方图（1019 个有查询的格，未按核切）---')
    for q in sorted(full):
        log('  qn=%-4d %6d' % (q, full[q]))
    log('  mean = %.3f' % (M / float((cntQ > 0).sum())))

    # al64 直方图（自检 ②）—— 按 (core,cell) 迭代计（共享格会各算一次，与真值口径一致）
    alh = Counter(cell_al[cc][0] for cc in ALL_CELL)
    log('')
    log('--- al64 直方图（真值应 = 128:11 / 192:154 / 256:891 / 320:2）---')
    line = '  ' + '  '.join('%d:%d' % (k, alh[k]) for k in sorted(alh))
    log(line)
    known = {128: 11, 192: 154, 256: 891, 320: 2}
    ok2 = dict(alh) == known
    log('  自检② %s' % ('OK' if ok2 else '*** FAIL ***'))
    realmin = min(v[1] for v in cell_al.values())
    log('  real 最小 = %d（spOK 需 real>=64）  al64<=1024(nmax) 全真 = %s' %
        (realmin, all(v[0] <= 1024 for v in cell_al.values())))
    log('  自检① %s' % ('OK' if qtot == M else '*** FAIL ***'))

    with io.open(OUT, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LOG) + '\n')
    log('')
    log('写出 %s' % OUT)


ALL_QN = []
ALL_CELL = []
ALL_BID = []

if __name__ == '__main__':
    main()
