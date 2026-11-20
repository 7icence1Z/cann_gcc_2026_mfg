# -*- coding: utf-8 -*-
"""cellrank/topo_sweep —— 批拓扑扫描：closed 族能不能既 fill≈14.6 又 agree∈[0.52,0.70]？

背景（agreement2 的结论）：把多批集锁死成 M=75,K=32,bx=by=2 后，
`closed-attr-global-scan` 的 fill=14.84（真机反演 golden≈14.6，几乎精确命中），
但它的 agree=0.818 —— **高于**上界 0.70。原因是结构性的：
闭合窗的命中列表恒是后缀窗命中列表的**前缀**（两者都从 px[b] 起扫升序），
于是公共前缀必然逐位相同，agree 只能由 |x-y| 的填充差决定
（x≈22, y≈14.6 ⇒ 预言 agree ≈ (2K-2|x-y|)/(2K) ≈ 0.77）。

本脚本枚举**批拓扑**（bx / by / 空批 / 批长偏斜 / x-y 是否同点集 / r），
对每个拓扑先用 r 把闭合窗 fill 标到 14.6，再看 closed-attr-global-scan 的 agree：
  (1) 有没有任何拓扑能把 agree 压到 ≤0.70 而 fill 仍 ≈14.6？
  (2) 空批（ptr 相邻元素相等，契约明写允许、LEDGER 疑为「闭合窗为何空」的头号成因）
      是否就是那条通路？
种子全部写死，可复现。
"""
import importlib.util
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
REF = os.path.join(ROOT, "tools", "ref_api.py")

BASE_CELL = "suffix-attrlocal-global-scan"
GOLD_CELL = "closed-attr-global-scan"
ATTR_CELLS = ["full-attr-global-scan", "full-attrlocal-global-scan",
              "full-attrlocal-local-scan", "closed-attr-global-scan",
              "closed-attrlocal-global-scan", "closed-attrlocal-local-scan",
              "suffix-attr-global-scan", "suffix-attrlocal-global-scan",
              "suffix-attrlocal-local-scan"]

M = 75
K = 32
TARGET_CLOSED_FILL = 14.6
SEED0 = 900000
SEEDS = 6
R_GRID = (0.25, 0.30, 0.35, 0.40, 0.45, 0.50, 0.55, 0.60, 0.65, 0.70, 0.80, 0.90)


def load_ref():
    spec = importlib.util.spec_from_file_location("ref_api", REF)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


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


def build(ref, variant, bx, by, ex, ey, d, r, seed):
    rng = np.random.default_rng(seed)
    if variant == "same":
        n = m = 75
        cx = split_counts(n, bx, rng, ex)
        kw = dict(seed=seed, n=n, m=m, d=d, bx=bx, by=by, k=K, r=r,
                  ignore_same=True, dtype="f32", counts_x=cx.tolist(),
                  same_points=True)
    else:
        n = 75 if variant == "d75" else 48
        cx = split_counts(n, bx, rng, ex)
        cy = split_counts(M, by, rng, ey)
        kw = dict(seed=seed, n=n, m=M, d=d, bx=bx, by=by, k=K, r=r,
                  ignore_same=True, dtype="f32", counts_x=cx.tolist(),
                  counts_y=cy.tolist())
    return ref.Case(ref.gen_case(**kw))


def fills(ref, cases):
    gf = cf = 0
    q = 0
    for c in cases:
        a = ref.golden(c, ref.MATRIX_BY_NAME[BASE_CELL])
        b = ref.golden(c, ref.MATRIX_BY_NAME[GOLD_CELL])
        gf += int((a[0] != -1).sum())
        cf += int((b[0] != -1).sum())
        q += c.m
    return gf / float(q), cf / float(q)


def agrees(ref, cases, names):
    c0 = cases[0]
    tot = int(ref.golden(c0, ref.MATRIX_BY_NAME[BASE_CELL]).size)
    # 用最小公倍数式的统一权重：这里直接累加 matched 与 total
    matched = {nm: 0 for nm in names}
    total = 0
    for c in cases:
        want = ref.golden(c, ref.MATRIX_BY_NAME[BASE_CELL])
        total += int(want.size)
        for nm in names:
            g = ref.golden(c, ref.MATRIX_BY_NAME[nm])
            if g.shape == want.shape:
                matched[nm] += int((g == want).sum())
    return {nm: matched[nm] / float(total) for nm in names}


def main():
    ref = load_ref()
    assert GOLD_CELL in ref.MATRIX_NAMES and BASE_CELL in ref.MATRIX_NAMES
    variants = ["same", "d48", "d75"]
    rows = []
    combos = 0
    for variant in variants:
        for bx in (2, 3, 4, 6):
            bys = (bx,) if variant == "same" else sorted(
                set([bx, bx + 1, max(1, bx - 1)]))
            for by in bys:
                for ex in (0, 1, 2):
                    for ey in (0, 1) if variant != "same" else (0,):
                        if ex >= bx:
                            continue
                        if ey >= by:
                            continue
                        combos += 1
                        # 1) 用 r 把闭合窗 fill 标到 TARGET_CLOSED_FILL
                        best = None
                        for r in R_GRID:
                            cs = [build(ref, variant, bx, by, ex, ey, 2, r,
                                        SEED0 + 1000 * combos + j)
                                  for j in range(SEEDS)]
                            sf, cf = fills(ref, cs)
                            sc = abs(cf - TARGET_CLOSED_FILL)
                            if best is None or sc < best[0]:
                                best = (sc, r, sf, cf)
                        _, r, sf, cf = best
                        # 2) 在该 r 上算 9 个 attr 格的一致率
                        cs = [build(ref, variant, bx, by, ex, ey, 2, r,
                                    SEED0 + 1000 * combos + j) for j in range(SEEDS)]
                        ag = agrees(ref, cs, ATTR_CELLS)
                        rows.append(dict(variant=variant, bx=bx, by=by, ex=ex,
                                         ey=ey, r=r, fill_suffix=sf,
                                         fill_closed=cf, agree=ag))
                        print("  %-4s bx=%d by=%d ex=%d ey=%d r=%.2f fS=%.1f "
                              "fC=%.1f  closed-attr-g=%.4f closed-attrl-l=%.4f"
                              % (variant, bx, by, ex, ey, r, sf, cf,
                                 ag[GOLD_CELL],
                                 ag["closed-attrlocal-local-scan"]), flush=True)
    out = dict(target_closed_fill=TARGET_CLOSED_FILL, m=M, k=K,
               seed0=SEED0, seeds=SEEDS, rows=rows)
    with open(os.path.join(HERE, "topo_sweep.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)

    # ---- 结论：按 fill 是否贴合 14.6 分组
    near = [r for r in rows if abs(r["fill_closed"] - TARGET_CLOSED_FILL) <= 1.5]
    print("\n=== 填充数命中 14.6±1.5 的拓扑 %d 个（共 %d）==="
          % (len(near), len(rows)))
    near.sort(key=lambda r: r["agree"][GOLD_CELL])
    for rr in near[:20]:
        print("  %-4s bx=%d by=%d ex=%d ey=%d r=%.2f fS=%.1f fC=%.1f "
              "closed-attr-g=%.4f"
              % (rr["variant"], rr["bx"], rr["by"], rr["ex"], rr["ey"], rr["r"],
                 rr["fill_suffix"], rr["fill_closed"], rr["agree"][GOLD_CELL]))
    if near:
        lo = min(rr["agree"][GOLD_CELL] for rr in near)
        hi = max(rr["agree"][GOLD_CELL] for rr in near)
        print("在 fill≈14.6 的拓扑里，closed-attr-global-scan 的 agree 范围 = "
              "[%.4f, %.4f]" % (lo, hi))
    allo = min(rows, key=lambda rr: rr["agree"][GOLD_CELL])
    print("\n全部拓扑里 agree 的最低点: %-4s bx=%d by=%d ex=%d ey=%d r=%.2f "
          "fS=%.1f fC=%.1f agree=%.4f"
          % (allo["variant"], allo["bx"], allo["by"], allo["ex"], allo["ey"],
             allo["r"], allo["fill_suffix"], allo["fill_closed"],
             allo["agree"][GOLD_CELL]))
    # 空批是否是通路？
    for variant in variants:
        sub = [x for x in rows if x["variant"] == variant and x["ex"] > 0]
        if sub:
            print("  变体 %-4s：带空批拓扑的 closed agree 最低 = %.4f"
                  % (variant, min(x["agree"][GOLD_CELL] for x in sub)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
