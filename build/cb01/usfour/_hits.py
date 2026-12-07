# -*- coding: utf-8 -*-
"""
_hits.py —— 判题形状上「每条查询真正取出几个命中」的离线几何普查（**无 NPU、纯 numpy**）。

为什么需要它：`ctable` 里 c2 的 body 1533 被拆成「逐命中链 768（50%）+ d2/Cmp/GMsk 511 + GM 142 + 标量 102」，
而 c1 的 body 1109 无论如何装不下同样一条 768 的命中链 ⇒ 两份拆分**不在同一个口径上**。
若逐命中链的长度依赖密度，则「判题口径」应当是 r ∈ {0.1, 0.126} 的那一档，而不是稠密探针的那一档。
本脚本按 `cov.py` 的 fixture 生成规则（同 seed、同 L/ht 公式）复现判题形状，直接数命中数。

口径（逐字照 `cov.py` L283-287）：
    ht = 0.15*n (r<1) / 0.90*n (r>1) / 0        L = box_side(D, n, r, ht)
    gx,gy ~ U(-L/2, L/2)^D              fp16 用例先 cast 到 fp16 再回 fp32
    seed = crc32("<fam>|r<r>|i<ign>|bn<bn>") & 0xFFFF + 7
命中判据：d2 = Σ(x_d - y_d)^2 <= r^2（fp32 累加，与内核 Adds/Mul 同式）。
first-K：取出数 = min(命中数, k)。
"""
import io
import sys
import zlib

import numpy as np


def box_side(D, n, r, ht):
    if r <= 0.0 or ht <= 0.0:
        return 1.0
    if D == 2:
        return r * np.sqrt(np.pi * n / ht)
    return r * np.cbrt((4.0 / 3.0) * np.pi * n / ht)


def gen(fam, n, m, D, k, dt, bn, r, ign):
    ht = (0.0 if r == 0.0 else (0.90 * n if r > 1.0 else 0.15 * n))
    L = box_side(D, n, r, ht)
    name = '%s|r%s|i%d|bn%d' % (fam, r, 1 if ign else 0, bn)
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
    rng = np.random.default_rng(seed)
    if dt == 'f16':
        r = float(np.float16(r))
    gx = rng.uniform(-L / 2, L / 2, size=(n, D)).astype(np.float32)
    if dt == 'f16':
        gx = gx.astype(np.float16).astype(np.float32)
    if ign:
        gy = gx[:m].copy()
    else:
        gy = rng.uniform(-L / 2, L / 2, size=(m, D)).astype(np.float32)
        if dt == 'f16':
            gy = gy.astype(np.float16).astype(np.float32)
    return gx, gy, r


def count(gx, gy, r, k, ign):
    """返回 (每条查询的命中数, 取出数=min(hits,k), 自配对剔除数)"""
    d2 = np.zeros((gy.shape[0],), dtype=np.int64)
    hits, selfs = [], 0
    r2 = np.float32(r) * np.float32(r)
    for q in range(gy.shape[0]):
        diff = gx - gy[q]
        s = np.zeros((gx.shape[0],), dtype=np.float32)
        for d in range(gx.shape[1]):
            s = s + diff[:, d] * diff[:, d]
        mk = s <= r2
        if ign:
            selfs += int(mk[q])
            mk[q] = False
        hits.append(int(mk.sum()))
    hits = np.array(hits, dtype=np.int64)
    return hits, np.minimum(hits, k), selfs


def main():
    print('d2 累加= fp32；取出数 = min(命中, k)；「判题口径」= r 0.1 / 0.126')
    print()
    fams = [
        ('c1', 448, 75, 3, 32, 'f32', 20),
        ('c7', 448, 75, 3, 32, 'f16', 20),
        ('c2', 448, 20, 2, 32, 'f32', 20),
        ('c8', 448, 20, 2, 32, 'f16', 20),
    ]
    print('%-4s %-6s %-4s %-5s %8s %8s %6s %6s %8s %8s' %
          ('fam', 'r', 'ign', 'k', 'mean_h', 'med_h', 'max_h', 'zero', 'mean_ex', 'chain24'))
    for (fam, n, m, D, k, dt, bn) in fams:
        for ign in (0, 1):
            for r in (0.0, 0.1, 0.126, 2.0):
                gx, gy, rr = gen(fam, n, m, D, k, dt, bn, r, ign)
                h, ex, selfs = count(gx, gy, rr, k, ign)
                print('%-4s %-6s %-4d %-5d %8.2f %8d %6d %6d %8.2f %8.0f' %
                      (fam, str(r), ign, k, h.mean(), int(np.median(h)), h.max(),
                       int((h == 0).sum()), ex.mean(), ex.mean() * 24))
        print()


if __name__ == '__main__':
    main()
