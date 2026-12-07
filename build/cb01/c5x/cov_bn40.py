# -*- coding: utf-8 -*-
"""[c5x/v1220-cellqy] 新分支覆盖率 + bn=40 每核 ok 计数 + Σnq==m 校验（AGENTS §9 红线 ⑳）。

不编译内核。独立用 numpy 复刻 `RadiusQueryCells` 的**分区**（样本 → lo/hi → cuts → bin →
ticket 分核），再据此回答三件事：

  1. 本地 8 个 cells 用例里，哪些**真的走进** `RadiusCellGroup` 的缓存前导（新分支）；
  2. `bn=40`（判题拓扑）下**每核 ok=0/1**：`ok=1` 表示该核负责的所有格，
     其查询条数 `size <= 512`（⇒ 该格前导 100% 从 `u.ys` 取，一次 GM 标量读都不发）；
  3. `Σ_cells size == m`（每个查询恰好落一个格 ⇒ 不漏不重）。

复刻依据（行号对 ops/radius/v1220-cellqy/op_kernel/radius.cpp）：
  L1724  nc = (n > 32768) ? 40 : 80
  L1726  width = DD==3 ? {5,4,(nc==40)?2:4} : {(nc==40)?8:16,5,1}
  L1729-1738  32 个样本 s*(m-1)/31 → lo/hi
  L1741-1744  cuts[d][b] = lo + step*b
  L1745-1752  freq/peak<=16 → 跳过（保持值均匀切）
  L1753-1759  peak>16 → 插入排序 + cuts[d][b]=sample[d][32b/width]
  L1754       bin[3] = {c%w0, (c/w0)%w1, c/(w0*w1)}
  L1499-1501  格内判据：cuts[d][b] <= y_d < cuts[d][b+1]（首/末边无界）
  L1751-1753  ticket = cell*m/nc，只归 [qs0,qs1) 命中的那个核
  L1759      size = 该格在整条 epoch 里的查询条数（**不是** ticket 窗内的条数）

用法: python -X utf8 -B build/cb01/c5x/cov_bn40.py
"""
import sys
import zlib

import numpy as np

sys.stdout.reconfigure(encoding='utf-8')

# 与 build/_suite_cells.py L59-68 逐字一致（再从 v1260_cov.py L27-35 抄一遍）
CASES = [
    ('cells-c4like-k64',     20000,  6000, 2,  64, 400),
    ('cells-c4like-dense64', 20000,  6000, 2,  64,   4),
    ('cells-c4like-k8',      16384,  6144, 2,   8, 400),
    ('cells-c4like-k128',    24576,  6144, 2, 128, 400),
    ('cells-c4like-d3-k32',  20000,  6000, 3,  32, 400),
    ('cells-c5like-f16-k64', 61440,  5100, 3,  64, 400),
    ('cells-c5like-f16-d2',  61440,  5100, 2,  32, 400),
    ('cells-ign-k16',        20000, 20000, 2,  16, 400),
]


def cloud(rng, m, d, half=400, step=0.5):
    return (rng.integers(-half, half + 1, size=(m, d)) * step).astype(np.float32)


def width_of(n, d):
    nc = 40 if n > 32768 else 80
    if d == 3:
        return nc, [5, 4, (2 if nc == 40 else 4)]
    return nc, [(8 if nc == 40 else 16), 5, 1]


def cuts_of(gy, d, width, m):
    """复刻 L1729-1759。返回 (cuts[width] 列表, 是否 spread)。"""
    w = width[d]
    lo = np.float32(0.0)
    hi = np.float32(0.0)
    sample = np.empty(32, dtype=np.float32)
    for s in range(32):
        v = np.float32(gy[s * (m - 1) // 31, d])
        sample[s] = v
        if s == 0 or v < lo:
            lo = v
        if s == 0 or v > hi:
            hi = v
    step = np.float32((hi - lo) / np.float32(w))
    if not (step > 0):
        return None, False
    cuts = [np.float32(-np.inf)] * w + [np.float32(np.inf)]
    cuts = [None] * (w + 1)
    cuts[0] = np.float32(-np.inf)
    cuts[w] = np.float32(np.inf)
    for b in range(1, w):
        cuts[b] = np.float32(lo + step * np.float32(b))
    freq = [0] * 16
    peak = 0
    for j in range(32):
        pos = np.float32((sample[j] - lo) / step)
        b = w - 1 if pos >= w else int(pos)
        freq[b] += 1
        if freq[b] > peak:
            peak = freq[b]
    if peak <= 16:
        return cuts, True
    smp = list(sample)
    for j in range(1, 32):
        v = smp[j]
        pos = j
        while pos and smp[pos - 1] > v:
            smp[pos] = smp[pos - 1]
            pos -= 1
        smp[pos] = v
    for b in range(1, w):
        cuts[b] = np.float32(smp[32 * b // w])
    return cuts, True


def bin_of(gy, d, cuts, w):
    """格号 = #{k>=1 : cuts[k] <= y}（首边无界、末边无界），钳到 w-1。"""
    b = np.zeros(gy.shape[0], dtype=np.int64)
    for k in range(1, w):
        b += (np.float32(cuts[k]) <= gy[:, d]).astype(np.int64)
    return np.minimum(b, w - 1)


def main():
    print('== [v1220-cellqy] 新分支覆盖率 / bn=40 每核 ok / Σnq==m ==')
    print('   新分支门: RadiusCellGroup 的 first==0 块 且 RadiusCellRows 里 found<512')
    print('   ok=1 ⟺ 该核负责的每一格 size<=512（该格前导 100% 走 UB 缓存）')
    print('')
    for (name, n, m, d, k, half) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        rng = np.random.default_rng(seed)
        gx = cloud(rng, n, d, half)
        gy = cloud(rng, m, d, half)
        nc, width = width_of(n, d)
        if m < 512 or m > 65536 or n < 1024 or k <= 0 or (k & 7):
            print('  %-22s 内层闸拒（m/n/k）⇒ 不进 cells 臂' % name)
            continue
        arm = (float(n) * (0.156 - 6.0 / 128.0) - 1400.0
               - float(n) * 128.0 / float(m)) > 0.0
        cuts_all = []
        ok_cuts = True
        for dd in range(d):
            c, sp = cuts_of(gy, dd, width, m)
            if not sp:
                ok_cuts = False
            cuts_all.append(c)
        if not (arm and ok_cuts):
            print('  %-22s armWorth=%s cuts=%s ⇒ 不进 cells 臂' % (name, arm, ok_cuts))
            continue
        cell = np.zeros(m, dtype=np.int64)
        for dd in range(d):
            cell += bin_of(gy, dd, cuts_all[dd], width[dd]) * int(
                np.prod(width[:dd]))
        size = np.bincount(cell, minlength=nc)
        assert size.shape[0] == nc, (size.shape, nc)
        nsum = int(size.sum())
        # ticket → 核。内核判据是 `qs0 <= ticket < qs1`，而 qs_b = m*b/bn（整数除法）⇒
        # 归属 = 满足 qs_b <= ticket 的**最大** b（`qs` 非降，用 searchsorted 精确复刻）。
        # ⚠️ 不能写成 `ticket*bn//m`：那是浮点式的反解，nc==bn 时会错位（本脚本第一版就错了）。
        bn = 40
        qs = np.array([m * b // bn for b in range(bn + 1)], dtype=np.int64)
        ticket = np.array([c * m // nc for c in range(nc)], dtype=np.int64)
        owner = np.searchsorted(qs, ticket, side='right') - 1
        assert owner.min() >= 0 and owner.max() < bn, (owner, qs, ticket)
        assert np.all(ticket >= qs[owner]) and np.all(ticket < qs[owner + 1]), (owner, qs, ticket)
        # 每核 ok
        okn = [1] * bn
        for c in range(nc):
            if size[c] > 512:
                okn[owner[c]] = 0
        cached = int(np.minimum(size, 512).sum())
        print('  %-22s n=%6d m=%5d D=%d k=%3d nc=%2d width=%s'
              % (name, n, m, d, k, nc, width))
        print('      armWorth=+%.0f   Σsize=%d (==m: %s)  size∈[%d,%d]  前导缓存行 %d/%d = %.1f%%'
              % (float(n) * (0.156 - 6.0 / 128.0) - 1400.0 - float(n) * 128.0 / float(m),
                 nsum, 'OK' if nsum == m else '**FAIL**',
                 int(size.min()), int(size.max()), cached, m, 100.0 * cached / m))
        print('      bn=40 每核 ok : %s   (ok=1 核数 %d/%d)'
              % (''.join(str(x) for x in okn), sum(okn), bn))
        # 每核负责的格号 + size
        line = []
        for b in range(bn):
            cs = [c for c in range(nc) if owner[c] == b]
            line.append('%d:%s' % (b, ','.join('%d(%d)' % (c, size[c]) for c in cs)))
        print('      每核 格(size) : ' + ' '.join(line[:20]))
        print('                      ' + ' '.join(line[20:]))
        print('')
    return 0


if __name__ == '__main__':
    sys.exit(main())
