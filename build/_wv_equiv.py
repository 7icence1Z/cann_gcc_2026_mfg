# -*- coding: utf-8 -*-
"""build/_wv_equiv.py —— v363 新臂的**逐槽等价**对拍（纯逻辑，不碰 AscendC）

对照两套模型（同一份 float32 数据、同一份 d2 累加次序）：
  A 标量路径 = `RadiusScanQuery<DD,false>` 的 probe=false 分支（半径两段 + j++ 升序 + 攒满 k 即停）
  B 新臂     = `RadiusWrapScanVec<DD>`（两段区间 + 1024 点块升序 + 掩码字 LSB-first + g∈[lo,hi) 过滤）

只要 A、B 在随机配置上逐槽全等，就说明新臂的**访问序/过滤/截断/空槽**没写错；
掩码位序与 Gather 语义是第 152/153 炮真机证过的形态，不在这里重复证。

用法：python -B build/_wv_equiv.py [轮数]
      环境变量：WV_NMAX=<上界>（默认 3000）缩小 n 取值域，专测小 n（c2/c8 的 `n < 256` 区间）
                WV_FP16=1 把输入先过一遍 float16（模拟 fp16 用例：坐标先变 half 再 Cast 到 fp32 算 d2）
"""
import os
import sys
import numpy as np

WV_NB = 1024
WV_MIN = 256
NMAX = int(os.environ.get('WV_NMAX', '3000'))
FP16 = os.environ.get('WV_FP16', '0') == '1'


def d2_about(a, y):
    """float32 逐位照抄： (x0-y0)^2 + (x1-y1)^2 [+ (x2-y2)^2]"""
    t = a[:, 0] - y[0]
    d2 = t * t
    t = a[:, 1] - y[1]
    d2 = d2 + t * t
    if a.shape[1] == 3:
        t = a[:, 2] - y[2]
        d2 = d2 + t * t
    return d2


def scalar_path(d2, n, kk, xb, xe, xbe, bhead, ign, i, can):
    out = []
    if not can:
        return out
    p0end = xbe if bhead else xe
    p1end = n if bhead else xb
    j = xb
    for ps in (0, 1):
        if len(out) >= kk:
            break
        jend = p0end if ps == 0 else p1end
        while j < jend:
            if d2[j]:
                if not (ign and j == i):
                    out.append(j)
                    if len(out) >= kk:
                        return out
            j += 1
        j = 0
    return out


def vec_path(d2, n, kk, xb, xe, xbe, bhead, ign, i, can):
    out = []
    if not can:
        return out
    p0end = xbe if bhead else xe
    p1end = n if bhead else xb
    for s in (0, 1):
        if len(out) >= kk:
            break
        lo = xb if s == 0 else 0
        hi = p0end if s == 0 else p1end
        if hi <= lo:
            continue
        nbase = (lo // WV_NB) * WV_NB
        while nbase < hi and len(out) < kk:
            valid = min(WV_NB, n - nbase)
            nw = (valid + 31) // 32
            for w in range(nw):
                if len(out) >= kk:
                    break
                for bb in range(32):
                    if len(out) >= kk:
                        break
                    e = w * 32 + bb
                    if e >= valid:
                        break
                    if not d2[nbase + e]:     # 掩码位（段外通道由 Duplicate(FAR) 保证为 0）
                        continue
                    g = nbase + e             # LSB-first：字第 b 位 = 本节第 b 个元素
                    if g < lo or g >= hi:
                        continue
                    if ign and g == i:
                        continue
                    out.append(g)
            nbase += WV_NB
    return out


def one_round(rng, verbose=False):
    D = 3 if rng.random() < 0.6 else 2
    n = int(rng.integers(1, NMAX))
    bx = int(rng.integers(1, 5))
    by = int(rng.integers(1, 5))
    bhead = bool(rng.random() < 0.6)
    ign = bool(rng.random() < 0.5)
    kk = int(rng.choice([1, 4, 8, 32]))
    rr = float(rng.choice([0.0, 0.05, 0.2, 0.6, 1.5]))
    # px: bx+1 单调不减、末项 = n；任取两个下标相等 ⇒ 空 x 批
    cut = sorted(rng.integers(0, n + 1, size=bx - 1).tolist()) if bx > 1 else []
    px = [0] + cut + [n]
    m = int(rng.integers(1, 60))
    mcut = sorted(rng.integers(0, m + 1, size=by - 1).tolist()) if by > 1 else []
    py = [0] + mcut + [m]

    a = rng.integers(-1000, 1000, size=(n, D)).astype(np.float32) / np.float32(200.0)
    y = rng.integers(-1000, 1000, size=(m, D)).astype(np.float32) / np.float32(200.0)
    if FP16:
        # fp16 用例：坐标在 GM 里是 half ⇒ 进 UB 后 Cast 到 float32；d2 仍在 float32 里算
        a = a.astype(np.float16).astype(np.float32)
        y = y.astype(np.float16).astype(np.float32)
    r2 = np.float32(rr * rr)
    can = rr > 0.0 or r2 > 0.0

    dm = []
    for i in range(m):
        dm.append(d2_about(a, y[i]) <= r2)

    qs0 = int(rng.integers(0, m))
    qs1 = int(rng.integers(qs0, m)) + 1
    bn = by
    b = 0
    if bn > 0:
        lo, hi = 0, bn - 1
        while lo < hi:
            mid = (lo + hi + 1) >> 1
            if py[mid] <= qs0:
                lo = mid
            else:
                hi = mid - 1
        b = lo
    bad = 0
    for i in range(qs0, qs1):
        while (b + 1) < bn and py[b + 1] <= i:
            b += 1
        if b < bx:
            xb, xbe = px[b], px[b + 1]
        else:
            b = bx - 1
            xb, xbe = px[b], px[b + 1]
        A = scalar_path(dm[i], n, kk, xb, n, xbe, bhead, ign, i, can)
        B = vec_path(dm[i], n, kk, xb, n, xbe, bhead, ign, i, can)
        if A != B:
            bad += 1
            if verbose:
                print('MISMATCH D=%d n=%d bx=%d by=%d bhead=%d ign=%d k=%d r=%.2f i=%d xb=%d xbe=%d'
                      % (D, n, bx, by, bhead, ign, kk, rr, i, xb, xbe))
                print('  A=%r' % (A[:40],))
                print('  B=%r' % (B[:40],))
    return bad, n * (qs1 - qs0)


def main():
    rounds = int(sys.argv[1]) if len(sys.argv) > 1 else 400
    rng = np.random.default_rng(20261120)
    tot_bad = 0
    tot_pts = 0
    for r in range(rounds):
        bad, pts = one_round(rng, verbose=(r < 3))
        tot_bad += bad
        tot_pts += pts
    print('rounds=%d  mismatched_queries=%d  points_scanned=%d' % (rounds, tot_bad, tot_pts))
    if tot_bad == 0:
        print('RESULT: PASS 逐槽全等（标量路径 == 新臂）')
        return 0
    print('RESULT: FAIL 有 %d 条查询不等' % tot_bad)
    return 1


if __name__ == '__main__':
    sys.exit(main())
