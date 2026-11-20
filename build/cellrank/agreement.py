# -*- coding: utf-8 -*-
"""cellrank/agreement —— 47 个语义格 vs v115 格（suffix-attrlocal-global-scan）
的**逐元素一致率**。

方法论（用户指定，不要改成别的做法）：

  对格 A（候选 golden）与格 B（我们的包 = suffix-attrlocal-global-scan），
  在随机用例上算  agree = 逐元素相同数 / (2*M*K)。
  若 A 真是 golden，则 B 在真机上的 precision 应当 ≈ agree。

  ⇒ 只需要 A 同时满足
       (i)  多批 agree ∈ [0.52, 0.70]
       (ii) 单批 agree == 1.0（用例 1 是单批且已 Pass，任何在单批上与 v115
            不一致的格都会把用例 1 打挂 ⇒ 直接淘汰）
     两条的格。

一致率是纯本地的、与判题出题漂移无关、可复现（种子全部写死在本文件里）。
"""
import importlib.util
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
REF = os.path.join(ROOT, "tools", "ref_api.py")

# ---------------------------------------------------------------------------
# 固定种子（写进报告，保证可复现）
# ---------------------------------------------------------------------------
MULTI_SEED0 = 10000      # 多批用例的种子 = MULTI_SEED0 + i, i in [0, MULTI_N)
MULTI_N = 200
SINGLE_SEED0 = 50000     # 单批用例的种子 = SINGLE_SEED0 + i, i in [0, SINGLE_N)
SINGLE_N = 100

BASE_CELL = "suffix-attrlocal-global-scan"   # v115 的语义格
BAND = (0.52, 0.70)


def load_ref():
    spec = importlib.util.spec_from_file_location("ref_api", REF)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------------------
# 用例生成（自己写计数拆分，保证空批 / px≠py / by>bx 都能造出来）
# ---------------------------------------------------------------------------

def split_counts(total, b, rng, empties=0):
    """把 total 个点确定性地拆成 b 批（至少 1 个点给非空批）。"""
    total = int(total)
    b = int(b)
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
    w = rng.random(L) + 0.2
    w = w / w.sum()
    extra = np.floor(w * rest).astype(np.int64)
    cl = cl + extra
    cl[0] += rest - int(extra.sum())
    for p, v in zip(live, cl.tolist()):
        counts[p] = v
    return counts


def make_multi(ref, i):
    """多批用例：d=2/3、by≥bx（含 by>bx）、空批、px≠py、IGN=0/1、f32/f16。"""
    seed = MULTI_SEED0 + i
    rng = np.random.default_rng(seed * 7919 + 13)
    d = 2 + (i % 2)
    k = 32
    m = (48, 64, 96)[i % 3]
    bx = (1, 2, 3, 4)[i % 4]
    by = bx + (0, 1, 2)[(i // 4) % 3]
    n = m * (2, 3, 4)[(i // 3) % 3]
    dtype = "f16" if i % 5 == 4 else "f32"
    ign = (i % 2 == 1)
    r = (1.0, 0.8, 0.6)[(i // 6) % 3]
    same = (i % 14 == 7)          # 同点集 + IGN=1（索引剔除真正生效的场景）
    if same:
        n = m
        by = bx
    ex = (0, 1, 2)[(i // 9) % 3] if bx > 1 else 0
    ey = (0, 1)[(i // 11) % 2] if by > 1 else 0
    cx = split_counts(n, bx, rng, ex)
    kw = dict(seed=seed, n=n, m=m, d=d, bx=bx, by=by, k=k, r=r,
              ignore_same=ign, dtype=dtype, counts_x=cx.tolist())
    if same:
        kw["same_points"] = True
    else:
        cy = split_counts(m, by, rng, ey)
        kw["counts_y"] = cy.tolist()
    return ref.gen_case(**kw), dict(seed=seed, d=d, k=k, m=m, n=n, bx=bx, by=by,
                                    dtype=dtype, ign=ign, r=r, same=same,
                                    ex=ex, ey=ey, kind="multi")


def make_single(ref, i):
    """单批用例（用例 1 的形态）：bx=by=1、px=[0,n]、py=[0,m]。"""
    seed = SINGLE_SEED0 + i
    d = 2 + (i % 2)
    k = (16, 32)[(i // 2) % 2]
    m = (48, 64, 96)[i % 3]
    n = (64, 96, 128)[(i // 3) % 3]
    dtype = "f16" if i % 6 == 5 else "f32"
    ign = (i % 2 == 1)
    same = (i % 4 == 0)
    if same:
        n = m
    r = (1.0, 0.75, 0.5)[(i // 5) % 3]
    kw = dict(seed=seed, n=n, m=m, d=d, bx=1, by=1, k=k, r=r,
              ignore_same=ign, dtype=dtype)
    if same:
        kw["same_points"] = True
    return ref.gen_case(**kw), dict(seed=seed, d=d, k=k, m=m, n=n, bx=1, by=1,
                                    dtype=dtype, ign=ign, r=r, same=same,
                                    kind="single")


# ---------------------------------------------------------------------------
# 一致率
# ---------------------------------------------------------------------------

def suite_agree(ref, cases, names, base_out):
    """返回 {格名: (matched, total)}。"""
    matched = {nm: 0 for nm in names}
    total = 0
    base = ref.MATRIX_BY_NAME[BASE_CELL]
    for idx, c in enumerate(cases):
        want = ref.golden(c, base)
        total += int(want.size)
        for nm in names:
            g = ref.golden(c, ref.MATRIX_BY_NAME[nm])
            if g.shape != want.shape:
                continue                      # 形状不符 ⇒ 0 命中
            matched[nm] += int((g == want).sum())
        if (idx + 1) % 25 == 0:
            print("    ... %d/%d 用例" % (idx + 1, len(cases)), flush=True)
    return matched, total


def main(argv=None):
    ref = load_ref()
    names = list(ref.MATRIX_NAMES)
    print("格数 %d；基线格 %s" % (len(names), BASE_CELL), flush=True)
    assert BASE_CELL in names, BASE_CELL

    print("[1/2] 造多批用例 %d 个 ..." % MULTI_N, flush=True)
    multi, multi_meta = [], []
    for i in range(MULTI_N):
        c, meta = make_multi(ref, i)
        multi.append(ref.Case(c))
        multi_meta.append(meta)
    print("    多批用例: %d 个，2E 合计 %d" % (len(multi), sum(2 * c.E for c in multi)),
          flush=True)

    print("[2/2] 造单批用例 %d 个 ..." % SINGLE_N, flush=True)
    single, single_meta = [], []
    for i in range(SINGLE_N):
        c, meta = make_single(ref, i)
        single.append(ref.Case(c))
        single_meta.append(meta)
    print("    单批用例: %d 个，2E 合计 %d" % (len(single), sum(2 * c.E for c in single)),
          flush=True)

    print("算多批一致率 ...", flush=True)
    mm, mt = suite_agree(ref, multi, names, "multi")
    print("算单批一致率 ...", flush=True)
    sm, st = suite_agree(ref, single, names, "single")

    rows = []
    for nm in names:
        a_single = sm[nm] / float(st) if st else 0.0
        a_multi = mm[nm] / float(mt) if mt else 0.0
        c = ref.MATRIX_BY_NAME[nm]
        # 「与 0.52-0.70 带的贴合度」：带内 = 0，带外 = 到带的距离
        lo, hi = BAND
        if lo <= a_multi <= hi:
            band_dist = 0.0
        elif a_multi < lo:
            band_dist = lo - a_multi
        else:
            band_dist = a_multi - hi
        ok1 = (band_dist == 0.0)
        ok2 = (abs(a_single - 1.0) < 1e-15)
        rows.append(dict(
            name=nm, cell=c,
            single=a_single, multi=a_multi,
            single_matched=sm[nm], multi_matched=mm[nm],
            ok_band=bool(ok1), ok_single=bool(ok2), ok_both=bool(ok1 and ok2),
            band_dist=band_dist,
            frac_wrong=1.0 - a_multi,
        ))
    # 排序：先满足两条判据的，再按与带的距离；同分时单批高者优先
    rows.sort(key=lambda r: (not r["ok_both"], r["band_dist"],
                             -r["single"], -r["multi"]))
    for rk, r in enumerate(rows, 1):
        r["rank"] = rk

    out = dict(
        base_cell=BASE_CELL,
        band=list(BAND),
        seeds=dict(multi_seed0=MULTI_SEED0, multi_n=MULTI_N,
                   single_seed0=SINGLE_SEED0, single_n=SINGLE_N),
        multi_elements=mt, single_elements=st,
        rows=rows,
    )
    os.makedirs(HERE, exist_ok=True)
    with open(os.path.join(HERE, "agreement.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    with open(os.path.join(HERE, "cases_multi.json"), "w", encoding="utf-8") as f:
        json.dump(multi_meta, f, indent=1)
    with open(os.path.join(HERE, "cases_single.json"), "w", encoding="utf-8") as f:
        json.dump(single_meta, f, indent=1)

    print("\n%-34s %9s %9s  %-6s %-6s %-6s" %
          ("cell", "single", "multi", "band", "s1", "BOTH"))
    for r in rows:
        print("%-34s %9.5f %9.5f  %-6s %-6s %-6s" %
              (r["name"], r["single"], r["multi"],
               "Y" if r["ok_band"] else "-",
               "Y" if r["ok_single"] else "-",
               "***" if r["ok_both"] else ""))
    nb = [r for r in rows if r["ok_both"]]
    print("\n满足两条判据的格 %d 个: %s" %
          (len(nb), ", ".join(r["name"] for r in nb)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
