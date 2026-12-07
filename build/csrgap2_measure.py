# -*- coding: utf-8 -*-
"""csrgap2：`RadiusGlobalCSR` 每查询点访问数的本机实测（不碰任何已有包）。

复刻 `ops/radius/v2335-us4-fma/op_kernel/radius.cpp` 里
  阶段 1（L4427-4496：40 核抽样 bbox -> 全局 bbox -> 格边 c、格数 gn）
  阶段 2（L4538-4575：点/查询逐个进格 cid，L4030-4091 的 cid 算式）
  阶段 5（L4928-4998：每查询的 3x3（D=2）邻域池 real / used / al64 / nsl）
  阶段 5 分派（L4979 / L5418 / L5466：池臂 vs 全扫兜底臂 vs 空格臂）
的纯 numpy 版本，喂的是 ab2dt.case_of 生成的 c4 形状输入。

用法: python -X utf8 -B build/csrgap2_measure.py [n] [m] [k] [r] [half]
输出: 控制台 + build/csrgap2_measure.txt
"""
import importlib.util
import io
import os
import sys
import zlib

import numpy as np

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

argv = sys.argv[1:]
N = int(argv[0]) if len(argv) > 0 else 20480
M = int(argv[1]) if len(argv) > 1 else 7585
KK = int(argv[2]) if len(argv) > 2 else 64
R = float(argv[3]) if len(argv) > 3 else 0.126
HALF = int(argv[4]) if len(argv) > 4 else 400
BN = 40
GMAX = 32
PCAP = 4096
BID_N = 8
SEG_PTS = 16

out = []


def log(s=''):
    print(s)
    out.append(s)


def f32(x):
    return np.float32(x)


def kernel_grid(P, Q, r):
    """阶段 1 逐字复刻：40 核各抽 8 段 x 16 点 -> bbox -> 全局 bbox -> (c, iv, gn)。"""
    n = P.shape[0]
    mn = [f32(np.inf)] * 2
    mx = [f32(-np.inf)] * 2
    for bid in range(BN):
        p0 = n * bid // BN
        p1 = n * (bid + 1) // BN
        npt = p1 - p0
        seg_mn = [f32(np.inf)] * 2
        seg_mx = [f32(-np.inf)] * 2
        for b8 in range(BID_N):
            st = p0 + ((npt * b8 // 8) & ~15)
            if p1 - st < 16:
                st = (n - 16) if n >= 16 else 0
            if st + 16 > n or st < 0:
                continue
            blk = P[st:st + 16]
            for d in range(2):
                seg_mn[d] = min(seg_mn[d], blk[:, d].min())
                seg_mx[d] = max(seg_mx[d], blk[:, d].max())
        # 空核（npt==0）写 ±INF 哨兵行，不会进来
        for d in range(2):
            if seg_mn[d] <= seg_mx[d]:
                mn[d] = min(mn[d], seg_mn[d])
                mx[d] = max(mx[d], seg_mx[d])
    span = [f32(mx[d] - mn[d]) for d in range(2)]
    cs, iv, gn = [], [], []
    bad = False
    for d in range(2):
        c = f32(span[d] / f32(GMAX))
        if not (c > f32(r)):
            c = f32(r)
        cs.append(c)
        iv.append(f32(f32(1.0) / c))
        g = f32(span[d] * iv[d])
        gg = int(g)                          # (int32_t)g = 向零截断
        if f32(gg) < g:
            gg += 1
        if gg > GMAX:
            gg = GMAX
        if gg < 1:
            gg = 1
        gn.append(gg)
        if not (span[d] > f32(0.0)) or gg <= 2:
            bad = True
    return (mn, span, cs, iv, gn, bad)


def cid_of(V, mn, iv, gn, gx):
    """L4030-4091 逐字复刻：平面 (v-mn)*iv -> Maxs(0) -> Mins(gn-1) -> trunc -> cx+cy*gx。"""
    px = (V[:, 0].astype(np.float32) - f32(mn[0])) * f32(iv[0])
    py = (V[:, 1].astype(np.float32) - f32(mn[1])) * f32(iv[1])
    cx = np.trunc(np.maximum(px, 0.0)).astype(np.int32)
    cy = np.trunc(np.maximum(py, 0.0)).astype(np.int32)
    np.minimum(cx, np.int32(gn[0] - 1), out=cx)
    np.minimum(cy, np.int32(gn[1] - 1), out=cy)
    return cx.astype(np.int64) + cy.astype(np.int64) * gx


def measure(P, Q, r, tag):
    mn, span, cs, iv, gn, bad = kernel_grid(P, Q, r)
    log('')
    log('=== %s ===' % tag)
    log('  n=%d m=%d r=%.6g' % (P.shape[0], Q.shape[0], r))
    log('  全局 span = (%.6g, %.6g)   格边 c = (%.6g, %.6g)   c/r = (%.3f, %.3f)'
        % (span[0], span[1], cs[0], cs[1], cs[0] / r, cs[1] / r))
    log('  gn = (%d, %d)  =>  S = gx*gy = %d 格   (G 上界 = %d)' % (gn[0], gn[1], gn[0] * gn[1], GMAX))
    if bad:
        log('  [!] 退化网格（与核内 L4495 一致会 return false）')
        return None
    gx, gy = gn[0], gn[1]
    S = gx * gy
    cidP = cid_of(P, mn, iv, gn, gx)
    cidQ = cid_of(Q, mn, iv, gn, gx)
    cTot = np.bincount(cidP, minlength=S).astype(np.int64)
    qTot = np.bincount(cidQ, minlength=S).astype(np.int64)
    occ = int((cTot > 0).sum())
    log('  有点的格 = %d / %d （空/无点格 %.1f%%）   有查询的格 = %d'
        % (occ, S, 100.0 * (S - occ) / S, int((qTot > 0).sum())))
    log('  每格点数：mean %.2f  min %d  max %d'
        % (cTot.mean(), cTot.min(), cTot.max()))

    # 阶段 5 逐格：D=2 的 3x3 邻域 x 方向合并成 run（L4950-4972 逐字复刻）
    real = np.zeros(S, np.int64)      # 3x3 邻域点数（逐查询实际参与比较的点数）
    used = np.zeros(S, np.int64)      # Σ ceil(rlen/8)*8
    nsl = np.zeros(S, np.int64)       # run 数
    for c in range(S):
        cx, cy = c % gx, (c // gx) % gy
        rr = 0
        uu = 0
        ns = 0
        for dy in (-1, 0, 1):
            y0 = cy + dy
            if y0 < 0 or y0 >= gy:
                continue
            xlo = cx - 1 if cx > 0 else 0
            xhi = cx + 1 if cx + 1 < gx else gx - 1
            rlen = 0
            rnz = 0
            for x0 in range(xlo, xhi + 1):
                c1 = int(cTot[x0 + y0 * gx])
                if c1 > 0:
                    rlen += c1
                    rnz += 1
            if rnz <= 0:
                continue
            rr += rlen
            uu += (rlen + 7) & ~7
            ns += 1
        real[c] = rr
        used[c] = uu
        nsl[c] = ns

    al64 = (used + 63) & ~63
    poolOK = (real > 0) & (al64 <= PCAP)     # L4979 向量池臂
    fullscan = (real > 0) & (al64 > PCAP)    # L5418 全扫兜底臂（每查询扫全部 n 点）
    empty = (real == 0)                      # L5466 空格臂（不扫点）

    qcell = cidQ
    qreal = real[qcell]
    qempty = empty[qcell]
    qfull = fullscan[qcell]
    per_q = np.where(qfull, P.shape[0], np.where(qempty, 0, qreal))
    tot = int(per_q.sum())
    log('  ---------------------------------------------------------------')
    log('  每查询扫描点数（阶段 5 实际参与 d2 比较的点数）:')
    log('    mean = %.1f   中位 %d   min %d   max %d'
        % (per_q.mean(), int(np.median(per_q)), per_q.min(), per_q.max()))
    log('    mean / n = %.5f   (等价 n / mean = %.2fx)'
        % (per_q.mean() / P.shape[0], P.shape[0] / max(per_q.mean(), 1e-9)))
    log('    全扫兜底臂（al64 > pcap=%d）的查询 = %d / %d (%.1f%%)'
        % (PCAP, int(qfull.sum()), len(per_q), 100.0 * qfull.mean()))
    log('    空格臂（邻域没有任何点）的查询 = %d (%.2f%%)' % (int(qempty.sum()), 100.0 * qempty.mean()))
    log('    池臂查询 = %d (%.1f%%)；其每查询点数 mean %.1f'
        % (int((~qempty & ~qfull).sum()), 100.0 * (~qempty & ~qfull).mean(),
           qreal[~qempty & ~qfull].mean() if (~qempty & ~qfull).any() else 0.0))
    log('  每查询的 run 数 nsl: mean %.2f (3x3 全满时 = 3)' % nsl[qcell].mean())
    log('  每格池容量 al64 最大 = %d   (pcap = %d)' % (al64.max(), PCAP))

    # 阶段 5 的按查询数分区（L4887-4903）+ Σnq == m 校验 + 每核 ok
    order = np.argsort(cidQ, kind='stable')
    Q0 = [M * b // BN for b in range(BN + 1)]
    log('  ---------------------------------------------------------------')
    log('  判题拓扑 bn=%d：每核 ok（本核拿到的查询数 > 0 且形状门通过） + Σnq' % BN)
    totnq = 0
    oks = []
    for b in range(BN):
        lo, hi = Q0[b], Q0[b + 1]
        nq = hi - lo
        totnq += nq
        oks.append(1 if nq > 0 else 0)
    log('    每核 nq = %d..%d   ok 计数 = %d/%d   Σnq = %d  (m = %d)  %s'
        % (min(Q0[i + 1] - Q0[i] for i in range(BN)),
           max(Q0[i + 1] - Q0[i] for i in range(BN)),
           sum(oks), BN, totnq, M, 'OK' if totnq == M else 'FAIL'))
    log('    每核 ok 向量 = %s' % ''.join(str(x) for x in oks))
    return dict(per_q=per_q, S=S, real=real, empty=empty, qfull=qfull,
                cidQ=cidQ, cidP=cidP, C_deg=cs, gn=gn)


def main():
    fn = 'csrgap2-c4like'
    seed = (zlib.crc32(fn.encode('utf-8')) & 0xFFFF) + 7
    _nm, c = ab.case_of(fn, N, M, 2, KK, R, ign=False, dtype='f32', seed=seed,
                        same=False, half=HALF)
    P = np.asarray(c.x, dtype=np.float32).reshape(N, 2)
    Q = np.asarray(c.y, dtype=np.float32).reshape(M, 2)
    log('=' * 74)
    log('csrgap2 · RadiusGlobalCSR 每查询点访问数 · 本机（复刻 Stage1/2/5 逐字算式）')
    log('输入 = ab2dt.case_of 的 c4 形状：n=%d m=%d D=2 f32 k=%d r=%g half=%d seed=%d'
        % (N, M, KK, R, HALF, seed))
    log('坐标范围 = 0.5 格点云 [-%.1f, %.1f]，即 span ≈ %.1f' % (HALF * 0.5, HALF * 0.5, HALF * 0.5 * 2))
    log('=' * 74)
    res = measure(P, Q, R, 'c4 形状（本机默认 half=%d 的 0.5 格点云）' % HALF)
    if res is None:
        return 1

    # 数据尺度扫描：同一批点按 s 缩放（模拟判题数据的 span 未知）
    log('')
    log('=' * 74)
    log('数据尺度扫描（只缩放坐标 span，模拟「判题 c4 的真实 span 未知」）')
    log('  span 缩小 ⇒ c 被 r 顶住 ⇒ 格变细 ⇒ 邻域池变大 ⇒ al64 越 pcap，落进 L5418 全扫兜底')
    log('%10s %8s %8s %12s %12s %14s' % ('scale', 'span', 'gn', 'mean pts/q', 'pts/n', '全扫臂查询占比'))
    for s in (0.5, 1.0, 2.0, 4.0, 8.0, 16.0):
        Ps = (P * np.float32(s)).astype(np.float32)
        Qs = (Q * np.float32(s)).astype(np.float32)
        mn, span, cs, iv, gn, bad = kernel_grid(Ps, Qs, R)
        if bad:
            log('%10.2f  退化网格' % s)
            continue
        gx, gy = gn[0], gn[1]
        S = gx * gy
        cidP = cid_of(Ps, mn, iv, gn, gx)
        cidQ = cid_of(Qs, mn, iv, gn, gx)
        cTot = np.bincount(cidP, minlength=S).astype(np.int64)
        real = np.zeros(S, np.int64)
        used = np.zeros(S, np.int64)
        for cc in range(S):
            cx, cy = cc % gx, (cc // gx) % gy
            rr = uu = 0
            for dy in (-1, 0, 1):
                y0 = cy + dy
                if y0 < 0 or y0 >= gy:
                    continue
                xlo = cx - 1 if cx > 0 else 0
                xhi = cx + 1 if cx + 1 < gx else gx - 1
                rlen = 0
                rnz = 0
                for x0 in range(xlo, xhi + 1):
                    c1 = int(cTot[x0 + y0 * gx])
                    if c1 > 0:
                        rlen += c1
                        rnz += 1
                if rnz <= 0:
                    continue
                rr += rlen
                uu += (rlen + 7) & ~7
            real[cc] = rr
            used[cc] = uu
        al64 = (used + 63) & ~63
        qr = real[cidQ]
        qf = (qr > 0) & (al64[cidQ] > PCAP)
        pq = np.where(qf, N, qr)
        log('%10.2f %8.4g %8s %12.1f %12.4f %13.1f%%'
            % (s, span[0], '%dx%d' % (gx, gy), pq.mean(), pq.mean() / N, 100.0 * qf.mean()))
    log('')
    log('解析边界：全扫兜底的条件 al64 > pcap=4096 ⇔ 9n/g² > 4096 ⇔ g < sqrt(9n/4096) = %.2f'
        % (np.sqrt(9.0 * N / PCAP)))
    log('        g = min(32, ceil(span/r))  ⇒ 当 span/r <= %.2f（span <= %.3f）时必然全扫'
        % (np.sqrt(9.0 * N / PCAP), np.sqrt(9.0 * N / PCAP) * R))
    return 0


if __name__ == '__main__':
    rc = main()
    with io.open(os.path.join(HERE, 'csrgap2_measure.txt'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(out) + '\n')
    sys.exit(rc)
