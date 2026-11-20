# -*- coding: utf-8 -*-
"""Self-test for build/literalist/ref.py.

This script only checks the literal reference against itself:
  * an independent, deliberately dumb scalar transcription of L252-L257
    (`radius_naive`) must agree bit-for-bit with the vectorised reference;
  * structural invariants that follow from the statement must hold;
  * a handful of hand-built probes exercise the degenerate cases
    (r=0, empty batches, boundary equality, ignore_same_index, first-K).
It never reads or compares against ops/radius or any kernel output.
"""

from __future__ import annotations

import numpy as np

from ref import radius_ref, flatten_slots


# ---------------------------------------------------------------------------
# independent scalar transcription of the pseudocode (L252-L257)
# ---------------------------------------------------------------------------

def _naive_batch(i, p):
    for b in range(p.size - 1):
        if p[b] <= i < p[b + 1]:
            return b
    return -1


def radius_naive(x, y, ptr_x, ptr_y, r, k, ignore_same_index=False,
                 threshold_mode="float32"):
    X = np.asarray(x, np.float32)
    Y = np.asarray(y, np.float32)
    px = np.asarray(ptr_x, np.int64)
    py = np.asarray(ptr_y, np.int64)
    n, d = X.shape
    m = Y.shape[0]
    out = np.full((2, m, k), -1, np.int64)
    if k == 0:
        return out
    if threshold_mode == "float32":
        rr = np.float32(r) * np.float32(r)
    else:
        rr = float(r) * float(r)

    for i in range(m):                                  # L252 ascending queries
        if float(r) == 0.0:                             # L271 r=0 -> no hit
            continue
        b = _naive_batch(i, py)
        if b < 0 or b + 1 >= px.size:
            continue
        c = 0
        j = int(px[b])                                  # L253 batch-start scan
        jend = int(px[b + 1])                           # L310 no cross-batch
        while j < jend:
            d2 = np.float32(0.0)
            for t in range(d):                          # L253 left-to-right
                diff = np.float32(X[j, t] - Y[i, t])
                d2 = np.float32(d2 + np.float32(diff * diff))
            if threshold_mode == "float32":
                ok = bool(d2 <= rr)
            else:
                ok = bool(float(d2) <= rr)
            if ok and ignore_same_index and j == i:     # L254 global j == i
                ok = False
            if ok:
                out[0, i, c] = i                        # L257
                out[1, i, c] = j
                c += 1
                if c == k:                              # L255 first-K, early stop
                    break
            j += 1
    return out


# ---------------------------------------------------------------------------
# structural invariants implied by L253-L257 + L308/L310
# ---------------------------------------------------------------------------

def invariant_errors(out, px, py):
    errs = []
    if out.dtype != np.int64:
        errs.append("dtype %r != int64" % (out.dtype,))
    if out.ndim != 3 or out.shape[0] != 2:
        errs.append("shape %r is not (2, M, k)" % (out.shape,))
        return errs
    m, k = out.shape[1], out.shape[2]
    if k == 0:
        return errs
    for i in range(m):
        q, row1 = out[0, i], out[1, i]
        filled = q != -1
        if np.any(filled != (row1 != -1)):
            errs.append("i=%d: row0/row1 disagree about filled" % i)
        idx = np.flatnonzero(filled)
        if idx.size and (idx[-1] + 1 != idx.size or np.any(np.diff(idx) != 1)):
            errs.append("i=%d: filled slots not a prefix" % i)
        if np.any(q[filled] != i):
            errs.append("i=%d: row0 is not i on filled slots" % i)
        if idx.size > 1 and np.any(np.diff(row1[filled]) <= 0):
            errs.append("i=%d: row1 not strictly increasing" % i)
        b = int(np.searchsorted(py, i, side="right")) - 1
        if b >= 0 and b + 1 < px.size:
            lo, hi = int(px[b]), int(px[b + 1])
            if np.any((row1[filled] < lo) | (row1[filled] >= hi)):
                errs.append("i=%d: row1 outside x batch [%d,%d)" % (i, lo, hi))
        elif np.any(filled):
            errs.append("i=%d: filled but has no x batch" % i)
    return errs


# ---------------------------------------------------------------------------
# 30 shapes
# ---------------------------------------------------------------------------

SPECS = [
    dict(seed=1,  n=8,   d=2, m=5,  k=3,  bx=[8],           by=[5],           r=1.0,   ign=False, layout="wide",     note="plain 2-D"),
    dict(seed=2,  n=16,  d=3, m=7,  k=4,  bx=[16],          by=[7],           r=1.5,   ign=True,  layout="wide",     note="plain 3-D, ignore on"),
    dict(seed=3,  n=20,  d=3, m=10, k=2,  bx=[10, 10],      by=[4, 6],        r=0.8,   ign=False, layout="clusters", note="2 batches"),
    dict(seed=4,  n=24,  d=2, m=12, k=5,  bx=[6, 0, 8, 10], by=[3, 0, 4, 5],  r=1.2,   ign=False, layout="dense",    note="empty batches x/y"),
    dict(seed=5,  n=30,  d=3, m=6,  k=32, bx=[30],          by=[6],           r=5.0,   ign=False, layout="dense",    note="K > N, everything hits"),
    dict(seed=6,  n=8,   d=2, m=8,  k=4,  bx=[3, 5],        by=[3, 5],        r=1.0,   ign=True,  layout="clusters", note="same point set, ignore on"),
    dict(seed=7,  n=8,   d=2, m=8,  k=4,  bx=[3, 5],        by=[3, 5],        r=1.0,   ign=False, layout="clusters", note="same point set, ignore off"),
    dict(seed=8,  n=15,  d=3, m=15, k=1,  bx=[5, 5, 5],     by=[5, 5, 5],     r=0.9,   ign=True,  layout="clusters", note="K=1, same set"),
    dict(seed=9,  n=12,  d=2, m=12, k=3,  bx=[12],          by=[12],          r=0.0,   ign=False, layout="wide",     note="r=0 -> all miss"),
    dict(seed=10, n=9,   d=3, m=9,  k=3,  bx=[9],           by=[9],           r=0.0,   ign=True,  layout="wide",     note="r=0 same set, duplicates possible"),
    dict(seed=11, n=5,   d=2, m=4,  k=0,  bx=[5],           by=[4],           r=1.0,   ign=False, layout="wide",     note="K=0 degenerate"),
    dict(seed=12, n=50,  d=3, m=17, k=6,  bx=[50],          by=[17],          r=0.5,   ign=False, layout="wide",     note="sparse, few hits"),
    dict(seed=13, n=18,  d=2, m=9,  k=3,  bx=[9, 9],        by=[4, 5],        r=2.5,   ign=False, layout="clusters", note="r large: cross-batch would leak"),
    dict(seed=14, n=10,  d=3, m=10, k=2,  bx=[4, 6],        by=[3, 3, 4],     r=2.0,   ign=False, layout="clusters", note="Bx < By (batch mapping)"),
    dict(seed=15, n=10,  d=3, m=10, k=2,  bx=[3, 3, 4],     by=[4, 6],        r=2.0,   ign=False, layout="clusters", note="Bx > By (batch mapping)"),
    dict(seed=16, n=1,   d=2, m=1,  k=1,  bx=[1],           by=[1],           r=1.0,   ign=False, layout="dense",    note="1x1"),
    dict(seed=17, n=1,   d=3, m=1,  k=1,  bx=[1],           by=[1],           r=0.0,   ign=False, layout="dense",    note="1x1, r=0"),
    dict(seed=18, n=100, d=2, m=3,  k=50, bx=[100],         by=[3],           r=10.0,  ign=False, layout="dense",    note="K=50 < N=100"),
    dict(seed=19, n=7,   d=3, m=7,  k=7,  bx=[2, 0, 5],     by=[2, 0, 5],     r=2.0,   ign=True,  layout="clusters", note="same set, middle batch empty"),
    dict(seed=20, n=40,  d=3, m=20, k=8,  bx=[20, 20],      by=[10, 10],      r=1.0,   ign=False, layout="wide",     note="2x2 batches"),
    dict(seed=21, n=6,   d=2, m=6,  k=2,  bx=[6],           by=[6],           r=0.5,   ign=True,  layout="dense",    note="same set dense, K=2"),
    dict(seed=22, n=33,  d=3, m=11, k=4,  bx=[11, 11, 11],  by=[11],          r=0.7,   ign=False, layout="clusters", note="Bx=3, By=1"),
    dict(seed=23, n=11,  d=3, m=33, k=4,  bx=[11],          by=[11, 11, 11],  r=0.7,   ign=False, layout="clusters", note="Bx=1, By=3 -> batches 1,2 have no x batch"),
    dict(seed=24, n=25,  d=2, m=25, k=5,  bx=[25],          by=[25],          r=0.3,   ign=False, layout="wide",     note="self pairs, ignore off"),
    dict(seed=25, n=14,  d=3, m=7,  k=3,  bx=[7, 7],        by=[0, 7],        r=1.1,   ign=False, layout="clusters", note="empty y batch 0"),
    dict(seed=26, n=14,  d=3, m=7,  k=3,  bx=[0, 14],       by=[7],           r=1.1,   ign=False, layout="clusters", note="empty x batch 0 -> whole query batch misses"),
    dict(seed=27, n=60,  d=2, m=30, k=10, bx=[10, 20, 30],  by=[10, 20],      r=1.3,   ign=False, layout="clusters", note="3x2 batches"),
    dict(seed=28, n=45,  d=3, m=15, k=4,  bx=[15, 15, 15],  by=[5, 5, 5],     r=0.6,   ign=False, layout="wide",     note="3x3 batches"),
    dict(seed=29, n=80,  d=2, m=8,  k=16, bx=[40, 40],      by=[4, 4],        r=3.0,   ign=False, layout="dense",    note="dense, K truncation"),
    dict(seed=30, n=20,  d=3, m=20, k=5,  bx=[20],          by=[20],          r=100.0, ign=False, layout="dense",    note="r covers everything"),
]


def _gen(rng, total, sizes, layout, d):
    chunks = []
    for b, sz in enumerate(sizes):
        if sz == 0:
            continue
        if layout == "clusters":
            # centres 10 apart: cross-batch points are far outside any small r
            centre = np.full(d, 10.0 * b, np.float32)
            chunks.append(centre + rng.normal(0.0, 0.35, (sz, d)))
        elif layout == "dense":
            chunks.append(rng.normal(0.0, 0.05, (sz, d)))
        elif layout == "wide":
            chunks.append(rng.uniform(-3.0, 3.0, (sz, d)))
        else:
            raise ValueError(layout)
    if not chunks:
        return np.zeros((0, d), np.float32)
    return np.vstack(chunks).astype(np.float32)


def build(spec):
    rng = np.random.default_rng(spec["seed"])
    d = spec["d"]
    n, m = spec["n"], spec["m"]
    px = np.cumsum([0] + spec["bx"]).astype(np.int64)
    if spec.get("same"):
        assert spec["by"] == spec["bx"] and n == m
        x = _gen(rng, n, spec["bx"], spec["layout"], d)
        y = x.copy()
    else:
        x = _gen(rng, n, spec["bx"], spec["layout"], d)
        y = _gen(rng, m, spec["by"], spec["layout"], d)
    py = np.cumsum([0] + spec["by"]).astype(np.int64)
    assert px[-1] == n and py[-1] == m
    return x, y, px, py


# ---------------------------------------------------------------------------
# printing helpers
# ---------------------------------------------------------------------------

def fmt_pairs(out, i, k, limit=6):
    pairs = ["(%d,%d)" % (out[0, i, s], out[1, i, s]) for s in range(min(k, limit))]
    if k > limit:
        pairs.append("...")
    return " ".join(pairs)


def main():
    print("literal Radius reference self-test: 30 shapes")
    print("ref.py defaults: scan_stop=batch, row_coord=global, rank=scan,"
          " threshold_mode=float32, fill=(-1,-1)")
    print()

    n_naive_bad = 0
    n_invariant_bad = 0
    for idx, spec in enumerate(SPECS, 1):
        x, y, px, py = build(spec)
        out = radius_ref(x, y, px, py, spec["r"], spec["k"], spec["ign"])
        ref_naive = radius_naive(x, y, px, py, spec["r"], spec["k"], spec["ign"])
        same = np.array_equal(out, ref_naive)
        errs = invariant_errors(out, px, py)
        if not same:
            n_naive_bad += 1
        if errs:
            n_invariant_bad += 1

        m, k = out.shape[1], out.shape[2]
        if k:
            filled = int(np.count_nonzero(out[0] != -1))
            total = m * k
            fill = "%d/%d (%.1f%%)" % (filled, total, 100.0 * filled / total)
            allmiss = [i for i in range(m) if np.all(out[0, i] == -1)]
            miss = "%d/%d" % (len(allmiss), m)
            if allmiss:
                miss += " idx=" + ",".join(str(i) for i in allmiss[:10])
                if len(allmiss) > 10:
                    miss += ",..."
        else:
            fill = "n/a (k=0)"
            miss = "n/a (k=0)"

        print("[%02d] n=%d m=%d d=%d k=%d Bx=%d By=%d r=%g ign=%d  %s"
              % (idx, len(x), m, x.shape[1], k, len(px) - 1, len(py) - 1,
                 spec["r"], int(spec["ign"]), spec["note"]))
        print("     fill=%s  all-empty-queries=%s  naive=%s  invariants=%s"
              % (fill, miss, "match" if same else "MISMATCH",
                 "ok" if not errs else "; ".join(errs[:3])))
        for i in range(min(3, m)):
            print("     q%d: %s" % (i, fmt_pairs(out, i, k) if k else "-"))
        if len(x) and len(y) and k:
            print("     out flat (2,E) row0[:8]=%s row1[:8]=%s"
                  % (flatten_slots(out)[0, :8].tolist(),
                     flatten_slots(out)[1, :8].tolist()))
        print()

    print("summary: naive-vs-ref %d/%d match; invariant violations %d/%d"
          % (len(SPECS) - n_naive_bad, len(SPECS), n_invariant_bad, len(SPECS)))
    print()

    # ------------------------------------------------------------------
    # hand-built probes (reference self-consistency only)
    # ------------------------------------------------------------------
    print("structural probes (no kernel/golden involved)")
    ok = 0
    total_probe = 0

    def check(name, cond, detail=""):
        nonlocal ok, total_probe
        total_probe += 1
        ok += int(bool(cond))
        print("  %-58s %s %s" % (name, "PASS" if cond else "FAIL", detail))

    # P1: one batch -> batch window, suffix window and full scan are identical.
    rng = np.random.default_rng(101)
    x = rng.normal(0, 1, (40, 3)).astype(np.float32)
    y = rng.normal(0, 1, (9, 3)).astype(np.float32)
    o_b = radius_ref(x, y, [0, 40], [0, 9], 0.8, 5)
    o_s = radius_ref(x, y, [0, 40], [0, 9], 0.8, 5, scan_stop="suffix")
    o_a = radius_ref(x, y, [0, 40], [0, 9], 0.8, 5, scan_stop="all")
    check("single batch: batch window == suffix == full scan",
          np.array_equal(o_b, o_s) and np.array_equal(o_b, o_a))

    # P2: one batch -> global and batch-local ids coincide (ptr starts at 0).
    o_l = radius_ref(x, y, [0, 40], [0, 9], 0.8, 5, row_coord="local")
    check("single batch: global ids == local ids", np.array_equal(o_b, o_l))

    # P3: two batches, dense -> the window choice changes actual values.
    a = rng.normal(0, 0.05, (100, 3)).astype(np.float32)
    b = rng.normal(0, 0.05, (100, 3)).astype(np.float32)
    x2 = np.vstack([a, b])
    q = rng.normal(0, 0.05, (20, 3)).astype(np.float32)
    py2 = np.array([0, 10, 20], np.int64)
    ob = radius_ref(x2, q, [0, 100, 200], py2, 1.0, 3)
    oa = radius_ref(x2, q, [0, 100, 200], py2, 1.0, 3, scan_stop="all")
    differ = int(np.count_nonzero(ob != oa))
    # full scan: for queries of batch 1 (i >= 10) the first K ascending j are
    # j = 0..K-1, i.e. cross-batch indices from batch 0.
    cross = int(np.count_nonzero((oa[0, 10:] != -1) & (oa[1, 10:] < 100)))
    check("two batches: batch vs full scan differ", differ > 0,
          "differing elements=%d" % differ)
    check("two batches: full scan leaks cross-batch pairs", cross > 0,
          "cross-batch filled slots=%d" % cross)
    check("two batches: literal ref has no cross-batch pair",
          invariant_errors(ob, np.array([0, 100, 200]), py2) == [])

    # P4: d2 == r*r is a hit (<=), d2 just above is not.
    xb = np.array([[2.0, 0.0], [0.5, 0.0], [2.001, 0.0]], np.float32)
    yb = np.array([[0.0, 0.0]], np.float32)
    ob = radius_ref(xb, yb, [0, 3], [0, 1], 2.0, 5)
    check("boundary d2 == r*r is a hit (L253 '<=')", ob[1, 0, 0] == 0 and
          ob[1, 0, 1] == 1 and np.all(ob[1, 0, 2:] == -1),
          "row1=%s" % ob[1, 0].tolist())
    ob64 = radius_ref(xb, yb, [0, 3], [0, 1], 2.0, 5, threshold_mode="float64")
    check("boundary identical in float32/float64 r*r", np.array_equal(ob, ob64))

    # P5: r=0 overrides '<=' even for a coincident point (L271).
    xz = np.array([[0.0, 0.0], [0.0, 0.0]], np.float32)
    yz = np.array([[0.0, 0.0]], np.float32)
    oz = radius_ref(xz, yz, [0, 2], [0, 1], 0.0, 2)
    check("r=0 with duplicate point: all (-1,-1)", np.all(oz == -1))
    oz1 = radius_ref(xz, yz, [0, 2], [0, 1], 1.0, 2)
    check("r>0 with duplicate point: d2=0 hits", oz1[1, 0, 0] == 0 and oz1[1, 0, 1] == 1)

    # P6: ignore_same_index removes exactly the global self pair.
    xs = np.array([[0.0, 0.0], [1.0, 0.0]], np.float32)
    ys = xs.copy()
    o_on = radius_ref(xs, ys, [0, 2], [0, 2], 2.0, 2, True)
    o_off = radius_ref(xs, ys, [0, 2], [0, 2], 2.0, 2, False)
    check("ignore on: self pair absent",
          np.array_equal(o_on[1, 0], np.array([1, -1])) and
          np.array_equal(o_on[1, 1], np.array([0, -1])),
          "row1(0)=%s row1(1)=%s" % (o_on[1, 0].tolist(), o_on[1, 1].tolist()))
    check("ignore off: self pair present", o_off[1, 0, 0] == 0 and o_off[1, 1, 0] == 0,
          "row1(0)=%s row1(1)=%s" % (o_off[1, 0].tolist(), o_off[1, 1].tolist()))

    # P7: first-K is scan order, not distance order (L255/L310).
    xk = np.array([[1.0, 0.0], [0.0, 0.0], [0.5, 0.0]], np.float32)
    yk = np.array([[0.0, 0.0]], np.float32)
    o_scan = radius_ref(xk, yk, [0, 3], [0, 1], 2.0, 2)
    o_dist = radius_ref(xk, yk, [0, 3], [0, 1], 2.0, 2, rank="distance")
    check("first-K by scan keeps j=0,1", o_scan[1, 0].tolist() == [0, 1],
          "row1=%s" % o_scan[1, 0].tolist())
    check("distance order would keep j=1,2", o_dist[1, 0].tolist() == [1, 2],
          "row1=%s" % o_dist[1, 0].tolist())

    # P8: fewer hits than K -> hits prefix, rest (-1,-1).
    xf = np.array([[0.1, 0.0], [9.0, 0.0]], np.float32)
    yf = np.array([[0.0, 0.0]], np.float32)
    of = radius_ref(xf, yf, [0, 2], [0, 1], 1.0, 5)
    check("hits < K: prefix filled, rest -1",
          of[1, 0].tolist() == [0, -1, -1, -1, -1])

    # P9: By > Bx -> query batches with no x batch are all empty.
    xe = np.array([[0.0, 0.0]] * 4, np.float32)
    ye = np.array([[0.0, 0.0]] * 4, np.float32)
    oe = radius_ref(xe, ye, [0, 4], [0, 2, 4], 10.0, 2)
    check("By>Bx: queries in batch 1 get no candidates",
          np.all(oe[:, 2:, :] == -1) and oe[0, 0, 0] == 0 and oe[0, 1, 0] == 1)

    print()
    print("probes: %d/%d passed" % (ok, total_probe))
    if n_naive_bad or n_invariant_bad:
        raise SystemExit("self-test FAILED")
    if ok != total_probe:
        raise SystemExit("probe FAILED")


if __name__ == "__main__":
    main()
