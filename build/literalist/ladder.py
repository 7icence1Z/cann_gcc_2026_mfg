# -*- coding: utf-8 -*-
"""Candidate ladder: statement-legal readings that produce different output.

Companion to ``ref.py``.  It does NOT change the reference defaults; it builds a
parameterised twin of the reference loop (``ref_variant``) that can express the
readings which ``radius_ref`` does not expose, and it verifies that the twin is
bit-identical to ``radius_ref`` on all 30 self-test shapes when its switches are
left at the literal defaults.

Run:  python build/literalist/ladder.py

Every case below is "By > 1" (except the single-batch blindness checks), so a
difference here is a real multi-batch difference.  Notation for an output row:
``(row0 slots; row1 slots)`` with -1 as '-'.

Nothing here reads ops/radius, build/*.md, golden or hostsim.
"""

from __future__ import annotations

import numpy as np

from ref import radius_ref, _to_float32, _check_ptr, _query_batch, _threshold
from selftest import SPECS, build as build_spec


# ---------------------------------------------------------------------------
# parameterised twin of the reference (literal defaults -> must equal ref.py)
# ---------------------------------------------------------------------------

def ref_variant(x, y, ptr_x, ptr_y, r, k, ignore_same_index=False, *,
                scan_stop="batch", row0="global", row1="global",
                excl="global", clamp_batch=False, strict_lt=False,
                acc="ltr", ignore_gate="always", r2_mode="float32"):
    X = _to_float32(x, "x")
    Y = _to_float32(y, "y")
    n, d = X.shape
    m = Y.shape[0]
    px = _check_ptr(ptr_x, n, "ptr_x")
    py = _check_ptr(ptr_y, m, "ptr_y")
    k = int(k)
    out = np.full((2, m, k), -1, np.int64)
    if k == 0 or float(r) == 0.0:
        return out

    if r2_mode == "float32":                       # literal default of ref.py
        r2 = np.float32(r) * np.float32(r)
    elif r2_mode == "float64":                     # A4 reading 2: real r*r
        r2 = float(r) * float(r)
    elif r2_mode == "r2_f32":                      # A4 reading 2b: float32(real r*r)
        r2 = np.float32(float(r) * float(r))
    else:
        raise ValueError(r2_mode)

    ign = bool(ignore_same_index)
    if ignore_gate == "ptr_same":                  # A14 proxy: same shape + same ptr
        ign = ign and bool(np.array_equal(px, py))
    elif ignore_gate == "never":                   # A14 bound: flag does nothing
        ign = False
    elif ignore_gate != "always":
        raise ValueError(ignore_gate)

    for i in range(m):
        b = _query_batch(i, py)
        if b < 0:
            continue
        if clamp_batch:                            # A3 reading 2
            b = min(b, px.size - 2)
        if b + 1 >= px.size:
            continue
        xb, xe = int(px[b]), int(px[b + 1])
        if scan_stop == "suffix":                  # A12 reading 2
            xe = n
        elif scan_stop == "all":                   # A12 reading 3
            xb, xe = 0, n
        elif scan_stop == "suffix_filtered":       # A12 reading 4 (no-op)
            xe = n
        elif scan_stop != "batch":
            raise ValueError(scan_stop)
        if xe <= xb:
            continue

        diff = X[xb:xe] - Y[i]
        if acc == "ltr":                           # ref.py default
            d2 = diff[:, 0] * diff[:, 0]
            for t in range(1, d):
                d2 = d2 + diff[:, t] * diff[:, t]
        elif acc == "alt" and d == 3:              # A7: d0^2 + (d1^2 + d2^2)
            d2 = diff[:, 0] * diff[:, 0] + (diff[:, 1] * diff[:, 1] +
                                            diff[:, 2] * diff[:, 2])
        else:
            raise ValueError("acc=%r d=%d" % (acc, d))

        hit = d2 < r2 if strict_lt else d2 <= r2   # A10 reading 2
        gidx = np.arange(xb, xe, dtype=np.int64)
        if scan_stop == "suffix_filtered":
            # A12 reading 4: scan later batches but filter to this batch BEFORE
            # the first-K truncation.  This must reproduce the closed window.
            hit &= (gidx >= int(px[b])) & (gidx < int(px[b + 1]))
        if ign:
            if excl == "global":                   # literal
                hit &= gidx != i
            elif excl == "local":                  # A11 reading 2
                hit &= (gidx - int(px[b])) != (i - int(py[b]))
            else:
                raise ValueError(excl)

        js = np.flatnonzero(hit)[:k]
        c = int(js.size)
        if c == 0:
            continue
        gjs = js + xb
        if row0 == "global":
            out[0, i, :c] = i
        else:                                      # A6 row0 local
            out[0, i, :c] = i - int(py[b])
        if row1 == "global":
            out[1, i, :c] = gjs
        else:                                      # A6 row1 local
            out[1, i, :c] = gjs - int(px[b])
    return out


# ---------------------------------------------------------------------------
# printing helpers
# ---------------------------------------------------------------------------

def fmt(out, i):
    r0 = ",".join(str(int(v)) for v in out[0, i])
    r1 = ",".join(str(int(v)) for v in out[1, i])
    return "(%s; %s)" % (r0.replace("-1", "-"), r1.replace("-1", "-"))


def show(label, out, qs):
    print("   %-26s %s" % (label, "  ".join("i=%d %s" % (i, fmt(out, i)) for i in qs)))


def case(title, **kw):
    print("\n[%s]" % title)
    print("   n=%d m=%d d=%d ptr_x=%s ptr_y=%s r=%s k=%d ign=%d" % (
        len(kw["x"]), len(kw["y"]), len(kw["x"][0]), kw["px"].tolist(),
        kw["py"].tolist(), kw["r"], kw["k"], int(kw["ign"])))
    for name, fn in kw["runs"]:
        show(name, fn(), kw["qs"])


def R(data, **over):
    """radius_ref with case data and overrides."""
    def f():
        return radius_ref(data["x"], data["y"], data["px"], data["py"],
                          data["r"], data["k"], data["ign"], **over)
    return f


def V(data, **over):
    def f():
        return ref_variant(data["x"], data["y"], data["px"], data["py"],
                           data["r"], data["k"], data["ign"], **over)
    return f


# ---------------------------------------------------------------------------
# cases
# ---------------------------------------------------------------------------

def main():
    print("=" * 78)
    print("twin harness check: ref_variant(defaults) == radius_ref on 30 SPECS")
    print("=" * 78)
    bad = 0
    for spec in SPECS:
        x, y, px, py = build_spec(spec)
        a = radius_ref(x, y, px, py, spec["r"], spec["k"], spec["ign"])
        b = ref_variant(x, y, px, py, spec["r"], spec["k"], spec["ign"])
        if not np.array_equal(a, b):
            bad += 1
            print("  MISMATCH spec seed=%d" % spec["seed"])
    print("  %d/30 identical" % (30 - bad))
    if bad:
        raise SystemExit("twin harness diverges; fix before trusting the ladder")

    # -- S: single batch (Bx=By=1) blindness -------------------------------
    rng = np.random.default_rng(101)
    S = dict(x=rng.normal(0, 0.05, (8, 2)).astype(np.float32),
             y=rng.normal(0, 0.05, (5, 2)).astype(np.float32),
             px=np.array([0, 8], np.int64), py=np.array([0, 5], np.int64),
             r=1.0, k=3, ign=1, qs=[0, 1, 2])
    base = R(S)()

    print("\n" + "=" * 78)
    print("S. single batch: which switches are invisible?")
    print("=" * 78)
    checks = [
        ("A12 suffix", V(S, scan_stop="suffix")()),
        ("A12 full", V(S, scan_stop="all")()),
        ("A6 row1 local", V(S, row1="local")()),
        ("A6 both local", V(S, row0="local", row1="local")()),
        ("A6 row0 local", V(S, row0="local")()),
        ("A11 local excl", V(S, excl="local")()),
        ("A3 clamp", V(S, clamp_batch=True)()),
        ("A14 ptr-gate", V(S, ignore_gate="ptr_same")()),
        ("A14 never", V(S, ignore_gate="never")()),
        ("A10 strict <", V(S, strict_lt=True)()),
        ("A13 distance", R(S, rank="distance")()),
    ]
    for name, o in checks:
        diff = int(np.count_nonzero(o != base))
        print("  %-16s diffs=%-4d %s" % (name, diff, "INVISIBLE" if diff == 0 else "VISIBLE"))
    print("  (S is dense and ign=1, so A14-never is visible even on one batch: the")
    print("   fan-out of j==i is not a multi-batch effect; see M4.)")

    # -- M1: 4 points / 2 queries, k > per-batch hits ----------------------
    M1 = dict(x=np.array([[0, 0], [1, 0], [0.5, 0], [1.5, 0]], np.float32),
              y=np.array([[0, 0], [0.5, 0]], np.float32),
              px=np.array([0, 2, 4], np.int64), py=np.array([0, 1, 2], np.int64),
              r=2.0, k=3, ign=0, qs=[0, 1])
    case("M1  A12 suffix/full + A6 row1/both  (n=4,m=2,px=[0,2,4],py=[0,1,2],r=2,k=3)", **M1, runs=[
        ("literal", R(M1)),
        ("A12.2 suffix [px[b],N)", V(M1, scan_stop="suffix")),
        ("A12.3 full [0,N)", V(M1, scan_stop="all")),
        ("A12.4 suffix+filter", V(M1, scan_stop="suffix_filtered")),
        ("A6-L1 row1 local", V(M1, row1="local")),
        ("A6-L2 both local", V(M1, row0="local", row1="local")),
        ("A6-L3 row0 local", V(M1, row0="local")),
    ])

    # -- M2: local exclusion needs ptr_x[b] != ptr_y[b] --------------------
    M2 = dict(x=np.array([[0, 0], [1, 0], [2, 0], [3, 0], [4, 0], [5, 0]], np.float32),
              y=np.array([[0, 0], [1, 0], [2, 0], [3, 0], [4, 0], [5, 0]], np.float32),
              px=np.array([0, 3, 6], np.int64), py=np.array([0, 2, 4, 6], np.int64),
              r=10.0, k=3, ign=1, qs=[0, 2, 3])
    case("M2  A11 local exclusion  (n=m=6,px=[0,3,6],py=[0,2,4,6],r=10,k=3,ign=1)", **M2, runs=[
        ("literal global j==i", R(M2)),
        ("A11 local (j-xb)==(i-yb)", V(M2, excl="local")),
    ])

    # -- M3: clamp when b >= Bx -------------------------------------------
    M3 = dict(x=np.zeros((4, 2), np.float32), y=np.zeros((4, 2), np.float32),
              px=np.array([0, 4], np.int64), py=np.array([0, 2, 4], np.int64),
              r=1.0, k=2, ign=0, qs=[0, 2, 3])
    case("M3  A3 clamp b>=Bx  (n=m=4,px=[0,4],py=[0,2,4],r=1,k=2)", **M3, runs=[
        ("literal (b>=Bx -> no cand)", R(M3)),
        ("A3 clamp to last x batch", V(M3, clamp_batch=True)),
    ])

    # -- M4: A14 cannot be landed without a value test --------------------
    M4 = dict(x=np.zeros((4, 2), np.float32),
              y=np.array([[0, 0], [1, 0], [2, 0], [3, 0]], np.float32),
              px=np.array([0, 4], np.int64), py=np.array([0, 4], np.int64),
              r=10.0, k=3, ign=1, qs=[0])
    M4b = dict(x=np.zeros((4, 2), np.float32), y=np.zeros((4, 2), np.float32),
               px=np.array([0, 4], np.int64), py=np.array([0, 1, 4], np.int64),
               r=10.0, k=3, ign=1, qs=[0])
    print("\n[M4  A14 'only when x,y are the same point set' has no cheap test]")
    print("   M4a x!=y (values differ), ptr equal -> the literal A14.1 still excludes j==i:")
    for name, o in [("literal (always excl)", R(M4)()),
                    ("A14.2 'not same set'", V(M4, ignore_gate="never")()),
                    ("ptr-gate proxy", V(M4, ignore_gate="ptr_same")())]:
        show(name, o, M4["qs"])
    print("   M4b x==y (true same set), ptr differs -> the proxy WRONGLY keeps j==i:")
    for name, o in [("literal (always excl)", R(M4b)()),
                    ("A14.2 'same set -> excl'", V(M4b, ignore_gate="always")()),
                    ("ptr-gate proxy", V(M4b, ignore_gate="ptr_same")())]:
        show(name, o, M4b["qs"])
    print("   -> no ptr/shape test implements A14.2: M4a needs 'not same' (proxy says same),")
    print("      M4b needs 'same' (proxy says not same). Only a value comparison would do,")
    print("      and that is not in the operator contract (host cannot read device values).")

    # -- M5..M7: boundary-only switches -----------------------------------
    M5 = dict(x=np.array([[0.1, 0.0]], np.float32), y=np.zeros((1, 2), np.float32),
              px=np.array([0, 1], np.int64), py=np.array([0, 1], np.int64),
              r=0.1, k=1, ign=0, qs=[0])
    print("\n[M5  A4 threshold rounding  (x=[[0.1,0]],y=[[0,0]],r=0.1,k=1)]")
    for name, o in [("literal float32(r)^2", R(M5)()),
                    ("A4.2 float64 r*r", R(M5, threshold_mode="float64")()),
                    ("A4.2b float32(real r*r)", V(M5, r2_mode="r2_f32")())]:
        show(name, o, M5["qs"])
    d2 = np.float32(np.float32(0.1) * np.float32(0.1))
    print("   d2=%r  float32(r)^2=%r  float32(r*r)=%r  r*r(float64)=%r" % (
        float(d2), float(np.float32(0.1) ** 2),
        float(np.float32(0.1 * 0.1)), float(0.1 * 0.1)))

    M6 = dict(x=np.array([[1.0, 0.0]], np.float32), y=np.zeros((1, 2), np.float32),
              px=np.array([0, 1], np.int64), py=np.array([0, 1], np.int64),
              r=1.0, k=1, ign=0, qs=[0])
    print("\n[M6  A10 strict '<'  (x=[[1,0]],y=[[0,0]],r=1,k=1: d2==r*r)]")
    for name, o in [("literal <=", R(M6)()),
                    ("A10.2 strict <", V(M6, strict_lt=True)())]:
        show(name, o, M6["qs"])

    e = np.float32(2.0 ** -12)
    M7 = dict(x=np.array([[1.0, e, e]], np.float32), y=np.zeros((1, 3), np.float32),
              px=np.array([0, 1], np.int64), py=np.array([0, 1], np.int64),
              r=1.0, k=1, ign=0, qs=[0])
    print("\n[M7  A7 accumulation order  (x=[[1,2^-12,2^-12]],y=0,r=1,k=1)]")
    for name, o in [("literal ((d0^2+d1^2)+d2^2)", R(M7)()),
                    ("A7 d0^2+(d1^2+d2^2)", V(M7, acc="alt")())]:
        show(name, o, M7["qs"])
    print("   the two float32 sums straddle 1.0 exactly: 1.0 vs 1+2^-23.")

    # -- M8: A13 distance (explicitly forbidden) --------------------------
    M8 = dict(x=np.array([[1.0, 0.0], [0.0, 0.0], [0.5, 0.0]], np.float32),
              y=np.zeros((1, 2), np.float32),
              px=np.array([0, 3], np.int64), py=np.array([0, 1], np.int64),
              r=2.0, k=2, ign=0, qs=[0])
    print("\n[M8  A13 distance top-K (L255/L310 forbid it; control only)]")
    for name, o in [("literal first-K by j", R(M8)()),
                    ("A13 by distance", R(M8, rank="distance")())]:
        show(name, o, M8["qs"])

    # -- P: what precision does a pure label shift predict? ---------------
    rng2 = np.random.default_rng(7)
    n, m, k = 200, 40, 4
    P = dict(x=rng2.uniform(0, 1, (n, 2)).astype(np.float32),
             y=rng2.uniform(0, 1, (m, 2)).astype(np.float32),
             px=np.array([0, 100, 200], np.int64),
             py=np.array([0, 16, 40], np.int64),
             r=10.0, k=k, ign=0, qs=[])
    base = R(P)()
    l1 = V(P, row1="local")()
    l2 = V(P, row0="local", row1="local")()
    E = 2 * m * k
    f0 = (16 * k) / (m * k)
    print("\n[P  precision signature of a pure label shift: n=200,m=40,By=2,"
          "split 16/24,K=4,r=10 -> 100% fill]")
    print("   f0 = 16/40 = %.2f   E = 2*M*K = %d" % (f0, E))
    print("   if golden = L1 and we are global : p = %.4f  (closed form (1+f0)/2 = %.4f)" % (
        np.count_nonzero(base == l1) / E, (1 + f0) / 2))
    print("   if golden = L2 and we are global : p = %.4f  (closed form f0 = %.4f)" % (
        np.count_nonzero(base == l2) / E, f0))
    print("   a label shift keeps the fill pattern, so empty slots match too:")
    print("   p(L1) = (1 + f0*fill)/2, p(L2) = f0*fill; at fill=0.99375 -> %.4f / %.4f" % (
        (1 + f0 * 0.99375) / 2, f0 * 0.99375))

    # -- visibility scan over the 30 self-test shapes ---------------------
    print("\n" + "=" * 78)
    print("visibility scan: on how many of the 30 SPECS does each switch change output?")
    print("=" * 78)
    variants = [
        ("A12 suffix", lambda x, y, px, py, r, k, ig: ref_variant(x, y, px, py, r, k, ig, scan_stop="suffix")),
        ("A12 full", lambda x, y, px, py, r, k, ig: ref_variant(x, y, px, py, r, k, ig, scan_stop="all")),
        ("A6-L1", lambda x, y, px, py, r, k, ig: ref_variant(x, y, px, py, r, k, ig, row1="local")),
        ("A6-L2", lambda x, y, px, py, r, k, ig: ref_variant(x, y, px, py, r, k, ig, row0="local", row1="local")),
        ("A6-L3", lambda x, y, px, py, r, k, ig: ref_variant(x, y, px, py, r, k, ig, row0="local")),
        ("A11", lambda x, y, px, py, r, k, ig: ref_variant(x, y, px, py, r, k, ig, excl="local")),
        ("A3", lambda x, y, px, py, r, k, ig: ref_variant(x, y, px, py, r, k, ig, clamp_batch=True)),
        ("A14-never", lambda x, y, px, py, r, k, ig: ref_variant(x, y, px, py, r, k, ig, ignore_gate="never")),
        ("A14-ptrgate", lambda x, y, px, py, r, k, ig: ref_variant(x, y, px, py, r, k, ig, ignore_gate="ptr_same")),
        ("A10 strict", lambda x, y, px, py, r, k, ig: ref_variant(x, y, px, py, r, k, ig, strict_lt=True)),
        ("A4 float64", lambda x, y, px, py, r, k, ig: ref_variant(x, y, px, py, r, k, ig, r2_mode="float64")),
        ("A7 alt", lambda x, y, px, py, r, k, ig: (ref_variant(x, y, px, py, r, k, ig, acc="alt")
                                                    if len(x[0]) == 3 else None)),
        ("A13 dist", lambda x, y, px, py, r, k, ig: radius_ref(x, y, px, py, r, k, ig, rank="distance")),
    ]
    for name, fn in variants:
        hits, elems, seeds, denom = 0, 0, [], 0
        for spec in SPECS:
            x, y, px, py = build_spec(spec)
            base = radius_ref(x, y, px, py, spec["r"], spec["k"], spec["ign"])
            o = fn(x, y, px, py, spec["r"], spec["k"], spec["ign"])
            if o is None:
                continue
            denom += 1
            d = int(np.count_nonzero(o != base)) if o.shape == base.shape else -1
            if d != 0:
                hits += 1
                elems += max(d, 0)
                seeds.append(spec["seed"])
        print("  %-12s %2d/%2d shapes differ, %6d elements  seeds=%s" % (
            name, hits, denom, elems, seeds[:6] + (["..."] if len(seeds) > 6 else [])))

    print("\n(all numbers above come from ref.py / ref_variant only; no kernel, no golden)")


if __name__ == "__main__":
    main()
