# -*- coding: utf-8 -*-
"""v1938-cells-l2sub 实价律算账（**本机无 NPU ⇒ 全部是模型账，不是实测**）。

## 这个脚本回答的唯一问题

`RadiusCellGroup` 在 flush 时把**整格**的候选表 `packed[0..used)`（`al = (used+63)&~63`）
一股脑喂给 `RadiusCellExact`；`Exact` 的每条 op 都跑 `al` 条 lane，**每查询 7 条 op**。
本包想在 **UB 内做二级子格筛选**：把该格的 `nq` 条查询按其在粗格内的坐标切成 `S` 个
子格，每个子格用**自己的紧致 AABB** 对 `packed` 做一次盒过滤 + `GatherMask` 压成
`subPacked`（顺序保持），然后让这个子格的 `nq_s` 条查询在更短的 `subPacked` 上跑 `Exact`。

⇒ **整个设计只有一个自由量：`al → sub_al` 的缩减比例。** 这个脚本把它量出来，
再按三条价律算净周期。

## 为什么必须模型化而不是实测

本机没有 NPU/CANN（`AGENTS.md §7`）。这个脚本复刻的是 **`op_kernel/radius.cpp` 里已经
逐行读过的分格与候选收集逻辑**（`RadiusQueryCells` L1775-1854 / `RadiusCellGroup`
L1690-1772 / `RadiusCellExact` L1561-1675），**不是** hostsim 的简化模型。

## 两条硬边界（先说清，免得被当成实测）

1. **几何是均匀格点云**（`build/research/2dtile/ab2dt.py::cloud`，0.5 格点），与判题数据
   不同。判题数据的 `r/L` 未知 ⇒ 本脚本对 `r` 做**扫描**，并标出"哪个 `r` 复现判题读数
   `al(c4)≈504..640` / `al(c5)≈1610..2176`"。**缩减比只在该 `r` 上才是判题口径的估计。**
2. **价律有三条在读法在打架**（`FACTS.md §64.7` 的 `max(73,0.036·al)`、任务书的
   `73+0.156·al`、`§63.62.2` 的两点拟合 `101.9+0.2462·al`）。三条全部算一遍，**不许只报
   有利的那条**。

用法: python -X utf8 -B build/v1938_l2sub/sim_shrink.py
"""
import os
import sys

import numpy as np

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))

# ======================= kernel 常量（逐字抄自 op_kernel/radius.cpp）=======================
SLAB = 2048          # RadiusCellUB::slab
CAPACITY = 4096      # RadiusCellUB::capacity（packed 每面 4096 float）
SUB_CAP = {2: 1024, 3: 512}   # 二级子格缓冲容量（面数 × lane × 4 B 必须 ≤ 8/16 KiB 死区，见 ANALYSIS.md）
GRP = 512            # RadiusCellGroup 每批查询上限（L1847）
NSCAN = 7            # Exact 每查询的向量 op 数
TAIL = 310.0         # Exact 每查询的串行尾巴（h 的 UB 标量读 + 5 次标量读），与 al 无关

# 子格过滤 op 数（clamp 形盒测，与 RadiusCellGroup L1702-1713 完全同构）
#   DD=2: Maxs/Mins/Sub/Mul ×2 + Add ×1 = 9 算术，+1 CompareScalar
#         +1 计数探针 GatherMask（把 packed(0) 压进 dist，只为拿 cs，防 subPacked 越界）
#         +3 真压实 GatherMask = 14
#   DD=3: 4+5+5 = 14 算术，+1 CompareScalar +1 探针 +4 真压实 = 20
FILTER_OPS = {2: 14, 3: 20}


# ======================= 价律（每 op 的成本，单位 cycle/op，输入 al）=======================
def law_floor(al):
    """§64.7 地板律：膝点 al≈2028，膝下恒 73。"""
    return max(73.0, 0.036 * al)


def law_task(al):
    """任务书价律 73 + 0.156·al。"""
    return 73.0 + 0.156 * al


def law_fit(al):
    """§63.63.1 的分解：c4 al=504 ⇒ 链价 180.3/op；c5 al=1610 ⇒ 链价 ≈454/op。
    两点 ⇒ price(al) = 55.6 + 0.2475·al（与 §63.62.2 的 101.9+0.2462·al 只差串行尾的分桶口径）。"""
    return 55.6 + 0.2475 * al


LAWS = [('floor(§64.7 73)', law_floor), ('task(73+0.156al)', law_task), ('fit(§63.62.2)', law_fit)]


# ======================= 几何：与 ab2dt.cloud 逐位一致 =======================
def cloud(rng, m, d, half, step=0.5):
    return (rng.integers(-half, half + 1, size=(m, d)) * step).astype(np.float64)


def grid_cuts(y, D, m, width):
    """RadiusQueryCells L1793-1824：32 点采样定 lo/hi，均匀 step 定 cuts；
    若某个 32 点采样桶 peak > 16 则改走**分位数**分支（L1817-1823，逐字建模：
    `cuts[d][b] = sorted_sample[32*b/width[d]]`）。"""
    sidx = [s * (m - 1) // 31 for s in range(32)]
    smp = y[sidx]
    lo, hi = smp.min(axis=0), smp.max(axis=0)
    cuts = []
    for d in range(D):
        w = width[d]
        step = (hi[d] - lo[d]) / w
        if w == 1:
            cuts.append(np.zeros(0))
            continue
        if not (step > 0):
            cuts.append(np.array([lo[d]] * (w - 1)))
            continue
        c = np.array([lo[d] + step * b for b in range(1, w)], dtype=np.float64)
        freq = [0] * w
        for j in range(32):
            p = (smp[j, d] - lo[d]) / step
            b = w - 1 if p >= w else int(p)
            freq[b] += 1
        if max(freq) > 16:
            srt = np.sort(smp[:, d])
            c = np.array([srt[32 * b // w] for b in range(1, w)], dtype=np.float64)
        cuts.append(c)
    return lo, hi, cuts


def cell_bins(y, D, width, cuts):
    """cut(2d)=LT / cut(2d+1)=LT 的补码组合 ⇒ bin_d = #{b: y_d >= cuts[b]}。"""
    bidx = np.zeros((len(y), D), dtype=np.int64)
    for d in range(D):
        if width[d] > 1:
            bidx[:, d] = (y[:, d][:, None] >= cuts[d][None, :]).sum(axis=1)
    return bidx


def width_of(D, nc):
    """L1788-1791 逐字。"""
    if D == 3:
        return (5, 4, 2 if nc == 40 else 4)
    if nc == 80:
        return (10, 8, 1)
    return (8, 5, 1)


# ======================= 候选收集：RadiusCellGroup 的扫描 =======================
def collect(x, lo, hi, r2):
    """扫全部 n 点，返回每次 flush 的 (used, 该次 packed 实际点集)。

    逐字复刻 L1720-1766：`count>0 && used+need>capacity` ⇒ flush 并**重载同一 slab**；
    扫完最后一个 slab 才收尾 flush。
    """
    used = 0
    acc = []
    n = len(x)
    st = 0
    out = []
    while st < n:
        ln = min(SLAB, n - st)
        xs = x[st:st + ln]
        dv = np.maximum(xs - hi, 0.0) + np.minimum(xs - lo, 0.0)
        d2 = (dv * dv).sum(axis=1)
        hit = np.nonzero(d2 <= r2)[0]
        cnt = len(hit)
        need = (cnt + 7) & ~7
        if cnt > 0 and used + need > CAPACITY:
            out.append((used, np.vstack(acc) if acc else np.zeros((0, x.shape[1]))))
            used = 0
            acc = []
            continue                      # L1729：flush 后重载同一 slab
        if cnt:
            acc.append(xs[hit])
        used = (used + cnt + 7) & ~7
        st += ln
    if used:
        out.append((used, np.vstack(acc) if acc else np.zeros((0, x.shape[1]))))
    return out


# ======================= 子格切分 =======================
def sub_split(yg, glo, ghi, split):
    """按每维在 [glo,ghi] 上等分 `split[d]` 段（2 ⇒ 中位面，3 ⇒ 三分面）；
    返回每个子格的成员下标列表（最后一段吃掉右端点）。"""
    D = yg.shape[1]
    sid = np.zeros(len(yg), dtype=np.int64)
    mult = 1
    for d in range(D):
        s = split[d]
        if s > 1:
            span = ghi[d] - glo[d]
            if span > 0:
                b = np.floor((yg[:, d] - glo[d]) / span * s).astype(np.int64)
                b = np.clip(b, 0, s - 1)
            else:
                b = np.zeros(len(yg), dtype=np.int64)
            sid += b * mult
        mult *= s
    out = [[] for _ in range(mult)]
    for q, s in enumerate(sid):
        out[s].append(q)
    return out


def count_in_box(P, lo, hi, r2):
    if len(P) == 0:
        return 0
    dv = np.maximum(P - hi, 0.0) + np.minimum(P - lo, 0.0)
    return int(((dv * dv).sum(axis=1) <= r2).sum())


# ======================= 一个 shape 的全部账 =======================
def run_shape(D, n, m, k, r, half, seed, splits):
    nc = 40 if n > 32768 else 80
    width = width_of(D, nc)
    assert width[0] * width[1] * width[2] == nc, (width, nc)

    rng = np.random.default_rng(seed)
    x = cloud(rng, n, D, half)
    y = cloud(rng, m, D, half)
    lo0, hi0, cuts = grid_cuts(y, D, m, width)
    bins = cell_bins(y, D, width, cuts)
    z = np.zeros(len(y), dtype=np.int64)
    cellid = bins[:, 0] + width[0] * (bins[:, 1] + width[1] * (bins[:, 2] if D == 3 else z))
    cellid = np.clip(cellid, 0, nc - 1)
    r2 = float(r) * float(r)

    probes = y[np.arange(0, m, max(1, m // 200))]
    hmean = float(np.mean([int((((x - p) ** 2).sum(axis=1) <= r2).sum()) for p in probes]))

    res = {}
    for split in splits:
        tot = dict(al=0.0, subal=0.0, nflush=0, nsub=0, nq_sub=0, nq_all=0,
                   scaled=0, kept=0)
        per_law = {nm: [0.0, 0.0, 0.0] for nm, _ in LAWS}   # E0, E1, filter
        for c in range(nc):
            qq = np.nonzero(cellid == c)[0]
            if len(qq) == 0:
                continue
            yq = y[qq]
            for first in range(0, len(qq), GRP):
                yg = yq[first:first + GRP]
                nq = len(yg)
                glo = yg.min(axis=0)
                ghi = yg.max(axis=0)
                for used, P in collect(x, glo, ghi, r2):
                    al = (used + 63) & ~63
                    tot['al'] += al
                    tot['nflush'] += 1
                    tot['nq_all'] += nq
                    plan, left = [], 0
                    S = int(np.prod(split))
                    # kernel 里的两道总门：packedCount >= 256 且 nq >= 8*S
                    if used < 256 or nq < 8 * S:
                        left = nq
                        tot['gate_off'] = tot.get('gate_off', 0) + 1
                        for nm, f in LAWS:
                            per_law[nm][0] += nq * (TAIL + NSCAN * f(al))
                            per_law[nm][1] += nq * (TAIL + NSCAN * f(al))
                        continue
                    for members in sub_split(yg, glo, ghi, split):
                        if len(members) < 4:
                            left += len(members)
                            continue
                        MP = yg[np.array(members)]
                        slo, shi = MP.min(axis=0), MP.max(axis=0)
                        sub_al = (count_in_box(P, slo, shi, r2) + 63) & ~63
                        if sub_al > SUB_CAP[D] or sub_al >= al:
                            left += len(members)
                            tot['scaled'] += 1
                            continue
                        plan.append((len(members), sub_al))
                    tot['nsub'] += len(plan)
                    for nq_s, sub_al in plan:
                        tot['nq_sub'] += nq_s
                        tot['subal'] += sub_al
                        tot['kept'] += nq_s
                        for nm, f in LAWS:
                            per_law[nm][0] += nq_s * (TAIL + NSCAN * f(al))
                            per_law[nm][1] += (nq_s * (TAIL + NSCAN * f(sub_al))
                                               + FILTER_OPS[D] * f(al))
                            per_law[nm][2] += FILTER_OPS[D] * f(al)
                    if left:
                        for nm, f in LAWS:
                            per_law[nm][0] += left * (TAIL + NSCAN * f(al))
                            per_law[nm][1] += left * (TAIL + NSCAN * f(al))
        res[str(split)] = (tot, per_law)
    return dict(D=D, n=n, m=m, k=k, r=r, half=half, nc=nc, width=width,
                h=hmean, res=res)


# ======================= 报表 =======================
# 判题读数锚（任务书口径）：c4 548 µs = 6.6×tbest、c5 223 µs = 3.3×tbest
ANCHOR = {'c4': dict(us=548.0, mult=6.6, f_exact=0.972),
          'c5': dict(us=223.0, mult=3.3, f_exact=0.938)}
T0PREP = 6.471        # t0(20)+prep，与机身无关的常数段（AGENTS §0.1 第 3 条）
LN15 = 0.405465


def score_of(mult):
    import math
    return 100.0 / (1.0 + math.log(mult) / LN15)


def project(tag, rho):
    """把 Exact 的净省 rho 折算成机身倍数 / µs / 单格分 / 均分。"""
    import math
    a = ANCHOR[tag]
    body0 = a['us'] - T0PREP
    R = 1.0 / (1.0 - a['f_exact'] * rho)
    us1 = T0PREP + body0 / R
    mult1 = a['mult'] / R
    return R, us1, score_of(mult1) - score_of(a['mult'])


def main():
    print('=' * 122)
    print('v1938-cells-l2sub · 二级 UB 子格筛选 · 实价律算账（[UNVERIFIED] 模型账，本机无 NPU）')
    print('=' * 122)
    print('kernel 常量: slab=%d capacity=%d GRP=%d  Exact=%d op/查询 + 串行尾 %.0f'
          % (SLAB, CAPACITY, GRP, NSCAN, TAIL))
    print('子格过滤 op 数: DD=2 ⇒ %d 条    DD=3 ⇒ %d 条    sub 缓冲容量 %s lane'
          % (FILTER_OPS[2], FILTER_OPS[3], SUB_CAP))
    print('')

    SHAPES = [('c4', 2, 20000, 8000, 64, 200),
              ('c5', 3, 60000, 5100, 64, 200)]
    RS = [0.126, 2.0, 6.0, 10.0, 14.0, 20.0]
    SPLITS = {2: [(2, 2, 1), (3, 2, 1)], 3: [(2, 2, 2), (2, 2, 1), (3, 2, 2)]}

    for (tag, D, n, m, k, half) in SHAPES:
        nc = 40 if n > 32768 else 80
        print('-' * 122)
        print('【%s】D=%d n=%d m=%d k=%d   nc=%d 宽=%s  nq/格=%.0f'
              % (tag, D, n, m, k, nc, width_of(D, nc), m / nc))
        print('-' * 122)
        for r in RS:
            out = run_shape(D, n, m, k, r, half, seed=20261138 + int(r * 1000),
                            splits=SPLITS[D])
            for spl in SPLITS[D]:
                tot, per_law = out['res'][str(spl)]
                if tot['nflush'] == 0:
                    print('  r=%-6.3f 无 flush' % r)
                    continue
                al_m = tot['al'] / tot['nflush']
                sa_m = (tot['subal'] / tot['nsub']) if tot['nsub'] else 0.0
                shr = (1.0 - sa_m / al_m) if al_m else 0.0
                print('  r=%-6.3f h=%-6.1f split=%-9s flush=%-4d al=%-7.0f sub_al=%-6.0f '
                      '缩减=%4.1f%% 子格=%-4d 回退=%-3d 子格查询=%d/%d'
                      % (r, out['h'], str(spl), tot['nflush'], al_m, sa_m,
                         100.0 * shr, tot['nsub'], tot['scaled'],
                         tot['nq_sub'], tot['nq_all']))
                for nm, _f in LAWS:
                    e0, e1, ft = per_law[nm]
                    if e0 <= 0:
                        continue
                    g = 1.0 - e1 / e0
                    R, us1, ds = project(tag, g)
                    print('         %-18s 净省 %5.1f%%  (过滤=原账 %4.1f%%)  机身%.3f× '
                          '%.1f→%.1f µs  单格%+.2f  %s'
                          % (nm, 100.0 * g, 100.0 * ft / e0, R,
                             ANCHOR[tag]['us'], us1, ds,
                             '**✅ ≥25%**' if g >= 0.25 else '❌ <25%'))
        print('')


if __name__ == '__main__':
    main()
