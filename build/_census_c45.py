# -*- coding: utf-8 -*-
"""c4/c5 形状的空间格裁剪普查（纯 CPU，零额度）。

问题：判题 c4/c5 是 D=3 单批、n ∈ [16384,24576) / [57344,65536)、m*K < 262144（v534/v535 实测量出）。
我们实测这些格跑在 **≈0.5 cycle/对**（grid 臂），tbest 折合 **≈0.04 cycle/对** ⇒ 差 13×。
唯一能解释 13× 的机制是**跳过对子**（空间格裁剪）。本脚本量三件事：
  ① 每个查询的候选数（3D 格，格宽 = r，扫 27 邻格）vs 暴力 n ⇒ **裁剪比**；
  ② 命中数（= 槽里非 -1 的行数）；
  ③ 建格成本的对子当量（O(n) 每核一次，用「对子数 / 建格点数 = 每核查询数」换算）。

判据：若 ① 的裁剪比 ≥ 8，则建格 + 裁剪的理论上限 ≥ 4×（c4 1332 → ≤333 µs ⇒ 均分 +x），值得开工。
"""
from __future__ import annotations

import numpy as np

FILL = 0.12125          # c1 golden 的填充率；驱动与判题一致把它当命中率
RNG = np.random.default_rng(20261122)


def census(n: int, m: int, k: int, fp16: bool, trials: int = 3) -> dict:
    hits = max(1, int(FILL * k + 0.5))
    r = (3.0 * hits / (4.0 * np.pi * n)) ** (1.0 / 3.0)
    out = []
    for _ in range(trials):
        x = RNG.random((n, 3), dtype=np.float32)
        y = RNG.random((m, 3), dtype=np.float32)
        # 3D 格：格宽 = r，锚在 0
        gi = np.floor(x / r).astype(np.int64)
        nb = gi.max(axis=0) + 2
        lin = (gi[:, 0] + 1) + (gi[:, 1] + 1) * nb[0] + (gi[:, 2] + 1) * nb[0] * nb[1]
        order = np.argsort(lin, kind="stable")
        lins = lin[order]
        counts = np.bincount(lins, minlength=int(nb[0] * nb[1] * nb[2]) * 2)
        starts = np.concatenate(([0], np.cumsum(counts)))
        cell = np.floor(y / r).astype(np.int64)
        cand = np.zeros(m, dtype=np.int64)
        # 27 邻格
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    c = cell + np.array([dx, dy, dz])
                    li = (c[:, 0] + 1) + (c[:, 1] + 1) * nb[0] + (c[:, 2] + 1) * nb[0] * nb[1]
                    ok = (li >= 0) & (li < counts.shape[0])
                    cand += np.where(ok, counts[np.clip(li, 0, counts.shape[0] - 1)], 0)
        # 真实命中（用同一 r）
        d2 = ((x[None, :, :] - y[:, None, :]) ** 2).sum(axis=2) if n * m <= 4_000_000 else None
        if d2 is not None:
            real = (d2 <= (r * r)).sum(axis=1)
            del d2
        else:
            real = np.full(m, -1)
        out.append((float(cand.mean()), float(cand.max()), float(real.mean()) if d2 is not None else -1.0))
        del x, y, gi, lin, order, lins, counts, starts, cell, cand
    cands = np.array([o[0] for o in out])
    reals = np.array([o[2] for o in out])
    return {
        "n": n, "m": m, "k": k, "fp16": fp16, "r": r, "hits_target": hits,
        "cand_mean": float(cands.mean()), "cand_max": float(max(o[1] for o in out)),
        "real_mean": float(reals.mean()),
        "prune": float(n / cands.mean()) if cands.mean() > 0 else float("inf"),
        "ncell": int(np.prod(nb)),
    }


SHAPES = [
    (20000, 4096, 64, False, "c4-like n 中位 m 上界"),
    (24576, 4096, 64, False, "c4-like n 上界"),
    (16384, 4096, 64, False, "c4-like n 下界"),
    (60000, 1024, 64, True, "c5-like"),
    (65536, 1024, 64, True, "c5-like n 上界"),
    (8000, 4096, 64, False, "c6-like n 上界"),
]

if __name__ == "__main__":
    print("%-26s %6s %6s %5s %8s %9s %9s %8s %8s" % ("shape", "n", "m", "k", "r", "cand/查询", "真命中", "裁剪比", "格数"))
    for n, m, k, f, tag in SHAPES:
        d = census(n, m, k, f)
        print("%-26s %6d %6d %5d %8.4f %9.1f %9.2f %8.1f %8d" % (tag, n, m, k, d["r"], d["cand_mean"], d["real_mean"], d["prune"], d["ncell"]))
