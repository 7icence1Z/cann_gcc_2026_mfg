#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""T15-B 触发器概率实测：`[0, NBT)` 前缀窗里能否凑满 `k` 条命中？

被检验的机制（build/t15_c6c3/BLUEPRINT.md §7.2）：
    每查询先算**前缀 NBT 个点**的精确 fp32 距离，若窗内命中数 >= k，
    就用 GatherMask 压实 + Cast(int64) + DataCopyPad 直接写满一行，跳过其余块。

它成立的**充要条件**是：前缀窗内的命中数 >= k，即窗内局部密度 >= k/NBT。
本脚本用判题 c3 的真实形状（n=16384 / m=1500 / D=2 / fp16 / k=64 / 均匀云）
以及 h=37 的**实测命中均值**（ops/radius/v1710-idrow2/NOTES.md: NHS=56130 ⇒ h=37.42）
直接量出这个条件成立的概率，不做任何性能推断。

用法： python -X utf8 -B build/v2086_gate/probe_trigger.py
"""
import numpy as np

N = 16384
M = 1500
H_TARGET = 56130.0 / 1500.0          # 判题机实测：NHS / m = 37.42 条命中/查询
NBT_LIST = (512, 1024, 2048, 4096)
K_LIST = (8, 16, 32, 64, 96, 128)
SEED = 20261130


def make_cloud(rng, cnt, d, mode):
    """mode: 'uniform' = 判题口径（[-1,1]^d 均匀）；'lattice' = ab2dt 的 0.5 格点云。"""
    if mode == "uniform":
        return rng.uniform(-1.0, 1.0, size=(cnt, d)).astype(np.float64)
    half, step = 400.0, 0.5
    axis = np.arange(-half, half + 1e-9, step)
    cells = len(axis) ** d
    pick = rng.choice(cells, size=cnt, replace=False)
    out = np.empty((cnt, d), dtype=np.float64)
    for c in range(d):
        out[:, c] = axis[pick % len(axis)]
        pick = pick // len(axis)
    return out


def radius_for_h(h, n, d, mode):
    """按密度反解 r：h = n * V_d(r) / V(d)。"""
    if mode == "uniform":
        vol = 2.0 ** d
    else:
        vol = 800.0 ** d
    if d == 2:
        unit = np.pi
    else:
        unit = 4.0 / 3.0 * np.pi
    return (h * vol / (n * unit)) ** (1.0 / d)


def analyse(px, py, r, ks=NBT_LIST):
    n = px.shape[0]
    r2 = r * r
    maxhit = np.zeros(M, dtype=np.int64)
    hit_at = {k: np.full(M, -1, dtype=np.int64) for k in K_LIST}
    prefix_hit = {(b, k): 0 for b in NBT_LIST for k in K_LIST}
    for q in range(M):
        d2 = ((px - py[q]) ** 2).sum(axis=1)
        mask = d2 <= r2
        idx = np.nonzero(mask)[0]
        maxhit[q] = idx.shape[0]
        cs = np.zeros(n + 1, dtype=np.int64)
        cs[idx + 1] = 1
        cs = np.cumsum(cs)
        for k in K_LIST:
            pos = np.searchsorted(cs[1:], k)      # 第 k 条命中的点序号（0 基）
            if cs[-1] >= k:
                hit_at[k][q] = int(pos)
        for b in NBT_LIST:
            c = int(cs[min(b, n)])
            for k in K_LIST:
                if c >= k:
                    prefix_hit[(b, k)] += 1
    return maxhit, hit_at, prefix_hit


def report(tag, maxhit, hit_at, prefix_hit, r, dense=False):
    print("\n===== %s =====  r=%.6f  h(实测均值)=%.2f  h(max)=%d  h(min)=%d"
          % (tag, r, maxhit.mean(), maxhit.max(), maxhit.min()))
    q = np.percentile(maxhit, [50, 90, 99])
    print("  命中数分位：p50=%.0f p90=%.0f p99=%.0f" % (q[0], q[1], q[2]))
    tot = M
    for b in NBT_LIST:
        bits = []
        for k in K_LIST:
            bits.append("k=%d:%d" % (k, prefix_hit[(b, k)]))
        print("  前缀窗 [0,%5d) 凑满 k 的查询数 /%d ：%s" % (b, tot, "  ".join(bits)))
    for k in K_LIST:
        pos = hit_at[k]
        done = pos >= 0
        if done.sum() == 0:
            print("  k=%3d：没有任何查询凑满 → 第 k 条命中的位置不存在" % k)
            continue
        pp = pos[done]
        print("  k=%3d：凑满的查询 %4d/%d，第 k 条命中出现在点序号 p50=%s p90=%s p99=%s"
              % (k, done.sum(), tot,
                 np.percentile(pp, 50), np.percentile(pp, 90), np.percentile(pp, 99)))


def main():
    rng = np.random.default_rng(SEED)
    print("=" * 96)
    print("T15-B 前缀触发律：前缀窗 [0,NBT) 内凑满 k 条命中的概率（判题 c3 形状）")
    print("=" * 96)
    # --- ① 判题口径：均匀云 + h=37.42 反解 r ---
    for mode in ("uniform", "lattice"):
        for d, tag in ((2, "D=2"),):
            px = make_cloud(rng, N, d, mode)
            py = make_cloud(rng, M, d, mode)
            r = radius_for_h(H_TARGET, N, d, mode)
            maxhit, hit_at, ph = analyse(px, py, r)
            report("c3 判题形状 n=%d m=%d %s %s" % (N, M, tag, mode), maxhit, hit_at, ph, r)
    # --- ② 稠密对照：同一个内核在"前缀能凑满"的密度下确实会走快路 ---
    for h in (2048.0,):
        px = make_cloud(rng, N, 2, "uniform")
        py = make_cloud(rng, M, 2, "uniform")
        r = radius_for_h(h, N, 2, "uniform")
        maxhit, hit_at, ph = analyse(px, py, r)
        report("稠密对照 n=%d m=%d D=2 uniform h=%.0f" % (N, M, h), maxhit, hit_at, ph, r)
    # --- ③ 判题 c3 若 k 只有 32（蓝图口径）：仍需前缀 512 内 32 条 ---
    print("\n" + "=" * 96)
    print("结论（充要条件）：前缀窗快路要求 窗内命中数 >= k。")
    print("  c3 判题密度 h/n = 37.42/16384 = %.4f%%；[0,512) 窗期望命中 = %.2f 条。"
          % (100.0 * H_TARGET / N, H_TARGET * 512.0 / N))
    print("  要凑满 k=64 需要在 512 点内出现 64 条命中 ⇒ 窗内密度需 12.50%%（= 75.0 × 平均密度）")
    print("  要凑满 k=32 需要在 512 点内出现 32 条命中 ⇒ 窗内密度需  6.25%%（= 37.5 × 平均密度）")
    print("  要凑满 k=8  需要在 512 点内出现  8 条命中 ⇒ 窗内密度需  1.56%%（=  9.4 × 平均密度）")
    print("=" * 96)


if __name__ == "__main__":
    main()
