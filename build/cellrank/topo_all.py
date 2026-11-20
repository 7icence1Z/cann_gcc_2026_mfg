# -*- coding: utf-8 -*-
"""cellrank/topo_all —— 把**全部 47 格**放到「填充数自洽的批拓扑集合」上跑一遍。

为什么要做这一步（2026-11-17 13:2x lead 的紧急更正）：
  真机证据 v175 = v115 的 kernel + 只多一个 ~1 ms 自旋，门禁 S6 确认语义仍是
  `suffix-attrlocal-global-scan`，而用例 2 读数 = **0.3875** ⇒ 同一语义的读数实测跨度
  已是 0.3875 – 0.70。所以：
    * 判据(i) 单批 agree == 1.0 保留（硬筛子：它保证用例 1 不打挂）；
    * 判据(ii) 的带**放宽到 [0.39, 0.70]**，越接近 0.55–0.65 越可信；
    * 「预测不出 <0.5」不再作为淘汰理由 —— 能在多批上掉到 0.5 以下的格现在更符合实测。
  单批上的 agree 与窗宽无关，所以真正能区分窗/剔除的是**多批**；而多批 agree 强烈依赖
  批拓扑（bx / by / 空批 / 批长偏斜）。真机只给了两个与拓扑无关的锚点：
      v115 后缀窗 fill ≈ 22/查询、golden fill ≈ 14.6/查询
  ⇒ 只保留「两个锚点都对得上」的拓扑，在这批拓扑上量每一格的 agree。

所有种子写死，可复现。
"""
import importlib.util
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SPEC = importlib.util.spec_from_file_location(
    "ref_api", os.path.join(ROOT, "tools", "ref_api.py"))
ref = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ref)

BASE = "suffix-attrlocal-global-scan"
M, K = 75, 32
SEED0 = 900000
SEEDS = 6
BAND = (0.39, 0.70)
CORE = (0.55, 0.65)
FS_LO, FS_HI = 18.0, 26.0
FC_LO, FC_HI = 12.0, 17.5


def split_counts(total, b, rng, empties=0, skew=0.2):
    total, b = int(total), int(b)
    ne = min(int(empties), max(0, b - 1))
    perm = rng.permutation(b)
    empty_pos = set(int(p) for p in perm[:ne].tolist())
    live = [p for p in range(b) if p not in empty_pos]
    counts = np.zeros(b, dtype=np.int64)
    if not live:
        counts[0] = total
        return counts
    L = len(live)
    if total < L:
        for p in live[:total]:
            counts[p] = 1
        return counts
    cl = np.ones(L, dtype=np.int64)
    rest = total - L
    w = rng.random(L) + skew
    w = w / w.sum()
    add = np.floor(w * rest).astype(np.int64)
    cl = cl + add
    cl[0] += rest - int(add.sum())
    for p, v in zip(live, cl.tolist()):
        counts[p] = v
    return counts


def build(variant, bx, by, ex, ey, d, r, seed):
    rng = np.random.default_rng(seed)
    if variant == "same":
        n = m = 75
        kw = dict(seed=seed, n=n, m=m, d=d, bx=bx, by=by, k=K, r=r,
                  ignore_same=True, dtype="f32",
                  counts_x=split_counts(n, bx, rng, ex).tolist(),
                  same_points=True)
    else:
        n = 75 if variant == "d75" else 48
        kw = dict(seed=seed, n=n, m=M, d=d, bx=bx, by=by, k=K, r=r,
                  ignore_same=True, dtype="f32",
                  counts_x=split_counts(n, bx, rng, ex).tolist(),
                  counts_y=split_counts(M, by, rng, ey).tolist())
    return ref.Case(ref.gen_case(**kw))


def main():
    sw = json.load(open(os.path.join(HERE, "topo_sweep.json"), encoding="utf-8"))
    topo = []
    for idx, row in enumerate(sw["rows"]):
        if (FS_LO <= row["fill_suffix"] <= FS_HI
                and FC_LO <= row["fill_closed"] <= FC_HI):
            row = dict(row)
            row["combo"] = idx + 1          # topo_sweep 里 combos 从 1 起，与行序一一对应
            topo.append(row)
    print("填充数自洽（fS∈[%.1f,%.1f] fC∈[%.1f,%.1f]）的拓扑 %d 个"
          % (FS_LO, FS_HI, FC_LO, FC_HI, len(topo)))

    names = list(ref.MATRIX_NAMES)
    agg = {nm: [] for nm in names}
    fillagg = {nm: [] for nm in names}
    for ti, row in enumerate(topo):
        cases = [build(row["variant"], row["bx"], row["by"], row["ex"],
                       row["ey"], 2, row["r"],
                       SEED0 + 1000 * row["combo"] + j) for j in range(SEEDS)]
        tot = 0
        for c in cases:
            tot += int(ref.golden(c, ref.MATRIX_BY_NAME[BASE]).size)
        acnt = {nm: 0 for nm in names}
        fcnt = {nm: 0 for nm in names}
        for c in cases:
            want = ref.golden(c, ref.MATRIX_BY_NAME[BASE])
            for nm in names:
                g = ref.golden(c, ref.MATRIX_BY_NAME[nm])
                acnt[nm] += int((g == want).sum())
                fcnt[nm] += int((g[0] != -1).sum())
        qtot = sum(c.m for c in cases)
        for nm in names:
            agg[nm].append(acnt[nm] / float(tot))
            fillagg[nm].append(fcnt[nm] / float(qtot))
        print("  拓扑 %2d/%d %-4s bx=%d by=%d ex=%d ey=%d r=%.2f  done"
              % (ti + 1, len(topo), row["variant"], row["bx"], row["by"],
                 row["ex"], row["ey"], row["r"]), flush=True)

    out = dict(band=BAND, core=CORE, n_topo=len(topo), seeds=SEEDS,
               seed0=SEED0, per_cell={})
    for nm in names:
        a = agg[nm]
        f = fillagg[nm]
        out["per_cell"][nm] = dict(
            agree=a, fill=float(np.mean(f)),
            amin=float(min(a)), amax=float(max(a)), amean=float(np.mean(a)),
            n_band=sum(1 for x in a if BAND[0] <= x <= BAND[1]),
            n_core=sum(1 for x in a if CORE[0] <= x <= CORE[1]),
            n_topo=len(a), n_below_05=sum(1 for x in a if x < 0.50))
    json.dump(out, open(os.path.join(HERE, "topo_all.json"), "w",
                        encoding="utf-8"), ensure_ascii=False, indent=1)
    print("\nwrote topo_all.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
