# -*- coding: utf-8 -*-
"""[v1260] cells 臂尾槽 DMA 的**覆盖率核算**（AGENTS §9 红钱 ⑳ / §5 第 5 条）。

回答唯一一个问题：**本地 8 个 cells 用例里，到底哪些真的走进了新分支？**

新分支的门是
    tailDma = (a.k <= 256) && ((a.k & 3) == 0)
    并且 c4 = ceil(count/4)*4 < a.k
而 `count` = 该查询在候选集里的真实命中数（受 `a.k` 截断、`ignore_same_index` 扣掉自身）。
⇒ 只要 **hits < k**，该行就必有 `c4 <= hits+3 < k`（当 k>=8 时）⇒ 走 DMA。

本脚本**不编译内核**，只复刻 `build/_suite_cells.py` 的 fixture 生成器（同 seed、同
`ab2dt.cloud`）并用 numpy 暴力数命中，从而**独立于内核**给出「每行是否饱和」。

用法: python -X utf8 -B build/v1260_cov.py
输出: 逐用例的 m / k / 饱和行数 / 进 DMA 行数 / 占比。
"""
import sys
import zlib

import numpy as np

sys.stdout.reconfigure(encoding='utf-8')

# 与 build/_suite_cells.py L59-68 逐字一致
CASES = [
    ('cells-c4like-k64',     20000,  6000, 2,  64, 6.0, False, False, 400),
    ('cells-c4like-dense64', 20000,  6000, 2,  64, 2.0, False, False, 4),
    ('cells-c4like-k8',      16384,  6144, 2,   8, 6.0, False, False, 400),
    ('cells-c4like-k128',    24576,  6144, 2, 128, 6.0, False, False, 400),
    ('cells-c4like-d3-k32',  20000,  6000, 3,  32, 6.0, False, False, 400),
    ('cells-c5like-f16-k64', 61440,  5100, 3,  64, 6.0, False, False, 400),
    ('cells-c5like-f16-d2',  61440,  5100, 2,  32, 6.0, False, False, 400),
    ('cells-ign-k16',        20000, 20000, 2,  16, 6.0, True,  True,  400),
]


def cloud(rng, m, d, half=400, step=0.5):
    # 逐字复刻 build/research/2dtile/ab2dt.py L147-152
    return (rng.integers(-half, half + 1, size=(m, d)) * step).astype(np.float32)


def hits_per_query(gx, gy, r, ign, chunk=256):
    """每个查询的命中点数（不做 K 截断）。"""
    r2 = np.float32(r) * np.float32(r)
    out = np.empty(gy.shape[0], dtype=np.int64)
    for s in range(0, gy.shape[0], chunk):
        e = min(s + chunk, gy.shape[0])
        d2 = ((gx[None, :, :] - gy[s:e, None, :]) ** 2).sum(axis=2)
        h = (d2 <= r2).sum(axis=1).astype(np.int64)
        if ign:
            # 同一点集：查询 q 与点 q 重合 ⇒ 被剔除
            selfd = ((gx[s:e] - gy[s:e]) ** 2).sum(axis=1) <= r2
            h = h - selfd.astype(np.int64)
        out[s:e] = h
    return out


def main():
    print('== [v1260-celltaildma] 本地 cells 用例的新分支覆盖率 ==')
    print('  门: tailDma = (k<=256) && (k&3==0)  且  ceil(count/4)*4 < k')
    print('')
    hdr = '  %-22s %7s %6s %8s %8s %8s %s' % (
        'case', 'm', 'k', 'hits<k', 'hits>=k', 'DMA行%', '结论')
    print(hdr)
    print('  ' + '-' * (len(hdr) - 2))
    tot_dma = 0
    for (name, n, m, d, k, r, ign, same, half) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        rng = np.random.default_rng(seed)
        gx = cloud(rng, n, d, half)
        if same:
            gy = gx.copy()
        else:
            gy = cloud(rng, m, d, half)
        h = hits_per_query(gx, gy, r, ign)
        sat = int((h >= k).sum())
        unsat = int(m - sat)
        # 未饱和 ⇒ count = hits < k ⇒ c4 = ceil(h/4)*4 <= h+3 < k（k>=8 恒成立）
        gate = (k <= 256) and ((k & 3) == 0)
        dma = unsat if gate else 0
        tot_dma += dma
        pct = 100.0 * dma / m
        if not gate:
            concl = '门前置失败(全部走老路)'
        elif dma == 0:
            concl = 'NEW闭包未跑'
        else:
            concl = 'NEW闭包已跑'
        print('  %-22s %7d %6d %8d %8d %7.1f%% %s'
              % (name, m, k, unsat, sat, pct, concl))
    print('')
    print('  合计进入新分支的行数 = %d' % tot_dma)
    print('  （hits 由上式计算，与内核的候选集无关：候选集是命中集的超集，'
          'cells 臂保证不漏命中 ⇒ count == min(hits, k)。）')
    return 0


if __name__ == '__main__':
    sys.exit(main())
