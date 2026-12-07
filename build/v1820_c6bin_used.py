# -*- coding: utf-8 -*-
# =====================================================================
# [v1820-c6bin] ③ 每查询候选 `used` 的几何真值（numpy 复算；**不是桩读数、不是真机读数**）
#
# 复算的是**已实现的那一版**（NB1=12 一级桶 × 8 二级子桶 = NBIN=96 槽、只在 x 上分箱）：
#   · bbox：只采 chunk 0 的 32 个点（lane 0,16,…,496）→ min/max → 以中点为心外扩到 1.10 倍
#   · 点侧槽号：L1 `q_p = round(x·invw8 + bk0)` 夹 [0,11] ⇒ b；L2 `sub = round(x·invw + sub0 − 8b)` 夹 [0,7]
#   · 查询侧槽号：标量 `RadiusBinSlot`（先 (x−xmin)·invw 再两次 round、逐级 clamp）
#   · used(q) = base[hi+1] − base[lo]，lo/hi = 槽号(qx∓r) 各外扩 1 槽再夹到 [0,95]
# float32 的 round 用内核里那个 +8388608 技巧逐位复现。
#
# 用法：python -X utf8 -B build/v1820_c6bin_used.py
# =====================================================================
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(HERE))
sys.path.insert(0, os.path.join(ROOT, 'tools'))

import numpy as np

try:
    sys.stdout.reconfigure(errors='replace')
except Exception:
    pass

from v1820_bin_geom import cloud, OUTD

NB1, NB2, NBIN = 12, 8, 96
RND = np.float32(8388608.0)


def rt(x):
    """内核里的 round-half-even 技巧：((v + 2^23) − 2^23)，全程 float32。"""
    return np.float32((np.float32(x) + RND) - RND)


def bbox(x):
    """内核口径的 bbox：chunk 0 的 32 个采样点，再以中点为心外扩到 1.10 倍。"""
    xs = np.asarray(x[:512:16], dtype=np.float32)
    xmin = float(xs.min())
    xmax = float(xs.max())
    c = np.float32(0.5) * np.float32(xmin + xmax)
    w = np.float32(xmax - xmin)
    if w > 0:
        xmin = float(c - np.float32(0.55) * w)
        xmax = float(c + np.float32(0.55) * w)
    if not (xmax > xmin):
        xmax = xmin + 1.0
    span = float(np.float32(xmax) - np.float32(xmin))
    if not (span > 1e-20):
        span = 1e-20
    invw = float(np.float32(NBIN) / np.float32(span))
    return np.float32(xmin), np.float32(invw)


def slot_point(x, xmin, invw):
    """点侧（建表）槽号：与 L1/L2 两条折叠链逐位同形。"""
    invw8 = np.float32(invw * np.float32(0.125))
    bk0 = np.float32(-(xmin * invw8) - np.float32(0.5))
    sub0 = np.float32(-(xmin * invw) - np.float32(0.5))
    qp = rt(np.float32(x * invw8) + bk0)                     # ≈ floor(v/8)
    b = np.clip(qp, 0, NB1 - 1).astype(np.int32)
    q = rt(np.float32(x * invw) + (sub0 - np.float32(8.0) * b.astype(np.float32)))
    sub = np.clip(q, 0, NB2 - 1).astype(np.int32)
    return b * NB2 + sub


def slot_query(x, xmin, invw):
    """查询侧：标量 `RadiusBinSlot` 逐行。"""
    v = np.float32((np.float32(x) - xmin) * invw)
    f = rt(v - np.float32(0.5))
    f = np.where(np.isnan(f) | ~(f > -1.0), np.float32(0.0), f)
    f = np.where(~(f < float(NBIN)), np.float32(NBIN - 1), f)
    q = f.astype(np.int32)
    g = rt((v - np.float32(4.0)) * np.float32(0.125))
    g = np.where(~(g > -0.5), np.float32(0.0), g)
    g = np.where(~(g < float(NB1) + 0.5), np.float32(NB1 - 1), g)
    b = g.astype(np.int32)
    sub = np.clip(q - 8 * b, 0, NB2 - 1)
    return b * NB2 + sub


def stats(name, n, m, r, half, seed, bn=40):
    rng = np.random.default_rng(seed)
    pts = cloud(rng, n, 2, half)
    qry = cloud(rng, m, 2, half)
    xmin, invw = bbox(pts[:, 0])
    sp = slot_point(pts[:, 0], xmin, invw)
    cnt = np.bincount(sp, minlength=NBIN).astype(np.int64)
    base = np.concatenate(([0], np.cumsum(cnt)))
    lo = np.clip(slot_query(qry[:, 0] - np.float32(r), xmin, invw) - 1, 0, NBIN - 1)
    hi = np.clip(slot_query(qry[:, 0] + np.float32(r), xmin, invw) + 1, 0, NBIN - 1)
    used = base[hi + 1] - base[lo]
    pcs = used.min(), int(np.median(used)), int(np.percentile(used, 90)), used.max()
    over = int((used > 512).sum())
    # 每核（bn=40）逐核分位：真实形状是 m/bn 条查询
    per = []
    for b in range(bn):
        s, e = m * b // bn, m * (b + 1) // bn
        if e <= s:
            continue
        per.append(int(np.percentile(used[s:e], 90)))
    s = ('  %-28s n=%-5d m=%-6d r=%-5.2f half=%-4d | used %4d / %4d / %4d / %4d   '
         '>512 %5.2f%%  core-p90 max %4d  bbox=[%.1f,%.1f] invw=%.4f' %
         (name, n, m, r, half, pcs[0], pcs[1], pcs[2], pcs[3],
          100.0 * over / max(1, m), max(per) if per else -1,
          xmin, xmin + NBIN / invw, invw))
    print(s)
    return s


def main():
    os.makedirs(OUTD, exist_ok=True)
    L = ['# [v1820-c6bin] ③ 每查询候选 used 几何真值（NBIN=96，1.10× 外扩 bbox）', '',
         '| 用例 | n | m | r | half | used min/med/p90/max | >512 |', '|---|---|---|---|---|---|---|']
    rows = [
        ('c6-sparse-real (判题口径)', 8192, 43264, 3.5, 400, 18202),
        ('c6-sparse-real n4097',      4097, 43264, 3.5, 400, 18205),
        ('c6-ab-n8191-m1200',         8191, 1200,  3.5, 400, 18202),
        ('c6-mid r6 half40',          5000, 1000,  6.0, 40,  18206),
    ]
    out = []
    for nm, n, m, r, half, seed in rows:
        out.append(stats(nm, n, m, r, half, seed))
    L += ['', '```'] + out + ['```', '',
          '> 交叉校验：A/B 计价在 `n=8191` 量到的 **7.175 op/查询** ⇒ 约 2.5% 的查询发第二块 512-lane',
          '> ⇒ `p97.5(used) ≈ 512`，与本表 `>512` 的比例同量级。']
    io.open(os.path.join(OUTD, 'used.log'), 'w', encoding='utf-8', newline='\n').write('\n'.join(L) + '\n')


if __name__ == '__main__':
    main()
