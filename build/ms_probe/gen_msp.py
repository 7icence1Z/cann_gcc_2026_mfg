# -*- coding: utf-8 -*-
"""ms_probe 夹具生成器（**在 devlab 真机上跑**，不本地跑）。

    python3 gen_msp.py <dir> <m> <K> <n> <D> <r> <fp32|fp16>

与 `_v549ab/gen_fx2.py` 的差别：**r 由命令行给死**（不按 hits 反算）。
这一条正是本探针的全部要害 —— 同一 (m,K,n,D) 只改 r，就能把「每查询要扫几个 2048 块」
从 1 抬到 8，从而把 `RadiusGridScan` 的**每块每查询成本 b** 直接测出来（见 fit_msp.py）。

语义（逐条对齐 v574 内核 `!seg` 单批路，`IGN=0`）：
  * 命中 = 全数组 [0,n) 里 d2 <= r2 的 j，**升序取前 K 个**（题面 L255：按扫描序、不按距离）；
  * 空槽两行都写 (-1,-1)；
  * 内核早退：某查询凑满 K 后不再扫后面的块 ⇒ blocks_i = h_i[K-1]//NB + 1（凑不满则 ceil(n/NB)）；
  * **d2 逐位按内核的 fp32 次序算**（Adds→Mul→Adds→Mul→Add，不用 FMA、不落 float64）
    ⇒ ref.bin 与内核逐槽相同，verify 应是 PASS。

输出（stdout，给 fit_msp.py 解析）：
    MSP dir=.. m=.. K=.. n=.. D=.. dtype=.. r=.. nb=.. blocks=.. qfull=.. slots=.. empty=.. worst=.. hmin=.. hmax=..
"""
import pathlib
import sys

import numpy as np

NB = 2048          # = GrdChunk<2>::NB（DD=2 且 k>=64）


def d2_of(x, y, D):
    """内核 L1240-1249 的逐位同形：t=(x-y); d2=t*t; t=(x1-y1); d2+=t*t; ...（全程 fp32）"""
    t = (x[:, 0] - y[0]).astype(np.float32)
    d2 = (t * t).astype(np.float32)
    for k in range(1, D):
        t = (x[:, k] - y[k]).astype(np.float32)
        d2 = (d2 + t * t).astype(np.float32)
    return d2


def main():
    d = sys.argv[1]
    m, K, n, D = (int(sys.argv[i]) for i in range(2, 6))
    r = float(sys.argv[6])
    dt = sys.argv[7]
    h16 = dt == "fp16"
    r2 = float(np.float32(r) * np.float32(r))
    nb = (n + NB - 1) // NB
    px = np.array([0, n], np.int64)
    py = np.array([0, m], np.int64)
    rs = np.random.RandomState(20261122)
    x = rs.rand(n, D).astype(np.float32)
    y = rs.rand(m, D).astype(np.float32)
    if h16:
        x = x.astype(np.float16).astype(np.float32)   # 与内核 RadiusHalf2Float 后的值逐位相同
        y = y.astype(np.float16).astype(np.float32)
    out = np.full((2, m * K), -1, np.int64)
    blocks = 0
    qfull = 0
    slots = 0
    hmin, hmax = 1 << 30, 0
    worst = np.inf
    for i in range(m):
        d2 = d2_of(x, y[i], D)
        w = float(np.min(np.abs(d2.astype(np.float64) - r2)))
        if w < worst:
            worst = w
        h = np.nonzero(d2 <= r2)[0]
        nh = int(h.size)
        hmin = min(hmin, nh)
        hmax = max(hmax, nh)
        if nh > K:
            qfull += 1
        hh = h[:K]
        out[0, i * K:i * K + hh.size] = i
        out[1, i * K:i * K + hh.size] = hh
        slots += int(hh.size)
        blocks += (int(h[K - 1]) // NB + 1) if nh >= K else nb
    o = pathlib.Path(d)
    o.mkdir(parents=True, exist_ok=True)
    if h16:
        x.astype(np.float16).tofile(str(o / "x.bin"))
        y.astype(np.float16).tofile(str(o / "y.bin"))
    else:
        x.tofile(str(o / "x.bin"))
        y.tofile(str(o / "y.bin"))
    px.tofile(str(o / "ptrx.bin"))
    py.tofile(str(o / "ptry.bin"))
    out.tofile(str(o / "ref.bin"))
    (o / "meta.txt").write_text("%d %d %d %d 1 1 %.6f %s\n" % (m, K, n, D, r, dt))
    print("MSP dir=%s m=%d K=%d n=%d D=%d dtype=%s r=%.6f nb=%d blocks=%d qfull=%d slots=%d empty=%d worst=%.3e hmin=%d hmax=%d"
          % (d, m, K, n, D, dt, r, nb, blocks, qfull, slots, m * K - slots, worst, hmin, hmax))
    print("  -> 每查询平均扫 %.2f 块（上限 %d 块）" % (blocks / float(m), nb))


if __name__ == "__main__":
    main()
