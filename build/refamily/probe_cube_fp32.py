# -*- coding: utf-8 -*-
# build/refamily/probe_cube_fp32.py -- MINIMAL KILL PROBE for family C (Cube/matmul pair engine).
#
#   The only sub-roofline engine available is the cube (AIC): a 64x64x16 fp32
#   MMAD prices one (query,point) pair at ~0.065 cycle vs 1.28 cycle on the
#   vector unit.  But a matmul cannot compute (x-y)^2 in one step; it can only
#   compute the expansion  d2 = |x|^2 + |y|^2 - 2 x.y ,  which rounds differently.
#
#   This probe answers, in float32, one question only:
#       does the expansion change WHICH points land inside the first-K?
#   If it does (expected), family C survives only as "widened filter + exact
#   recheck", and its price doubles.
#
#   Run: python -X utf8 -B build\refamily\probe_cube_fp32.py
import io
import numpy as np

f32 = np.float32
RNG = np.random.default_rng(20261125)


def exact_d2(X, y):
    """(x-y)^2 accumulated in fp32, same order as RadiusCellExact (Adds,Mul[,Add])."""
    acc = None
    for d in range(X.shape[1]):
        t = (X[:, d] - f32(y[d])).astype(f32) ** f32(2.0)
        acc = t if acc is None else (acc + t).astype(f32)
    return acc


def expand_d2(X, px2, y, py2):
    """|x|^2 + |y|^2 - 2 x.y  in fp32 (what MMAD can actually produce)."""
    dot = None
    for d in range(X.shape[1]):
        t = (X[:, d] * f32(y[d])).astype(f32)
        dot = t if dot is None else (dot + t).astype(f32)
    return (px2 + f32(py2) - f32(2.0) * dot).astype(f32)


def first_k(mask, k):
    idx = np.flatnonzero(mask)[:k]
    if idx.size < k:
        return tuple(idx.tolist()) + (-1,) * (k - idx.size)
    return tuple(idx.tolist())


def run(n, D, rfrac, scale, k=64, m=256):
    """uniform cloud in [0,scale]^D, r chosen so the ball holds ~rho*n points."""
    X = (RNG.random((n, D)) * scale).astype(f32)
    Q = (RNG.random((m, D)) * scale).astype(f32)
    L = float(scale)
    rho = rfrac
    # ball radius from the target density
    from math import pi, gamma
    r = (rho * L ** D / (pi ** (D / 2.0) / gamma(D / 2.0 + 1.0))) ** (1.0 / D)
    r2 = f32(r * r)
    px2 = np.sum(X * X, axis=1).astype(f32)
    diff = 0
    short = 0
    miss_exact = 0          # exact hits that the expansion would DROP (the dangerous direction)
    for i in range(m):
        y = Q[i]
        py2 = f32(np.sum(y * y))
        d_ex = exact_d2(X, y)
        d_ep = expand_d2(X, px2, y, py2)
        a = first_k(d_ex <= r2, k)
        b = first_k(d_ep <= r2, k)
        if a != b:
            diff += 1
        if b[-1] == -1:
            short += 1
        if a != b:
            sa = set(x for x in a if x >= 0)
            sb = set(x for x in b if x >= 0)
            miss_exact += len(sa - sb)
    return diff, short, miss_exact, r


def main():
    out = []
    p = out.append
    p("cube-expansion membership probe  (fp32, k=64)")
    p("n      D  rho     scale  r        queries_diff  short  exact_hits_dropped")
    rows = []
    for D in (2, 3):
        for rho in (0.01, 0.02, 0.05):
            for scale in (1.0, 1000.0):
                n = 20480 if D == 2 else 61440
                d, s, me, r = run(n, D, rho, scale)
                p("%-6d %d  %5.3f   %7.0f  %7.4f  %12d  %5d  %d" % (
                    n, D, rho, scale, r, d, s, me))
                rows.append((D, rho, scale, d, me))
    p("")
    bad = [r for r in rows if r[3] or r[4]]
    p("=> %d of %d configurations differ." % (len(bad), len(rows)))
    if bad:
        p("   Worst case drops %d true hits out of %d queries x 64 slots." % (
            max(r[4] for r in bad), 256))
    p("")
    p("Interpretation:")
    p("  * any nonzero 'exact_hits_dropped' = the expansion cannot be used as the")
    p("    decision rule.  family C then needs 'widened filter (r2*(1+eps)) + exact")
    p("    recheck', which re-introduces the exact pass and halves the win")
    p("    (~1.9x on c4 instead of 3-5x).")
    p("  * a zero column here would NOT prove the device is exact: the device also")
    p("    accumulates inside L0 with its own order [UNVERIFIED].")

    txt = "\n".join(out) + "\n"
    with io.open('build/refamily/probe_cube_out.txt', 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)
    print(txt)


if __name__ == '__main__':
    main()
