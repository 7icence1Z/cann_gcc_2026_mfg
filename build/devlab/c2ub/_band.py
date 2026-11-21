"""c4 int8 three-state: what fraction of pairs lands in `code == 0`?

lead's criterion (2026-11-21): remote CPU gate says >10% => the exact-recompute
sweep eats the 3.4x.  This script answers it by simulation, NOT on an NPU --
it is a *semantic/statistical* result (AGENTS: simulation proves semantics only,
never performance), so it is labelled [UNVERIFIED] wherever it is quoted.

The band is set by DYNAMIC RANGE, not by fp32 precision:

    code == 0  <=>  |2^n * (d^2 - r^2)| < 0.5
                 <=>  |d^2 - r^2| < 0.5 * 2^-n

and n is capped by int8 range, not by fp32 eps:

    2^n * max|d^2 - r^2| <= 127   =>   n = floor(log2(127 / max|d^2-r^2|))

so a wider candidate window (larger max_d/r) costs band width.  Everything below
is expressed that way, because that is the only free variable in the real c4.
"""
import math

import numpy as np

R_REF = 0.0758          # measured mean K-th-neighbour radius on c4
K = 64                  # neighbours that define the radius
N_PTS = 35000           # density that reproduces r ~ R_REF in the unit cube
N_Q = 200


def band_frac(d2, r2):
    """fraction of pairs whose scaled |d^2-r^2| rounds to 0, at the best legal n."""
    dev = np.abs(d2 - r2)
    mx = float(dev.max())
    if mx <= 0.0:
        return 0.0, 0.0, 0.0
    n = math.floor(math.log2(127.0 / mx))
    n = max(n, 0)
    h = 0.5 * (2.0 ** -n)
    return float(np.mean(dev < h)), float(n), mx


def main():
    rng = np.random.default_rng(20261121)
    pts = rng.random((N_PTS, 3))

    fracs, ns, ratios, rs = [], [], [], []
    qidx = rng.choice(N_PTS, N_Q, replace=False)
    for qi in qidx:
        q = pts[qi]
        d = pts - q
        d2 = np.einsum("ij,ij->i", d, d)
        order = np.argpartition(d2, K)[:K]
        r2 = float(np.max(d2[order]))
        win = order                                   # the candidate window
        f, n, mx = band_frac(d2[win], r2)
        fracs.append(f)
        ns.append(n)
        if r2 > 0:
            ratios.append(math.sqrt(mx / r2))
            rs.append(math.sqrt(r2))

    fracs = np.array(fracs)
    ns = np.array(ns)
    ratios = np.array(ratios)
    rs = np.array(rs)

    print(f"points/cube      : {N_PTS}")
    print(f"neighbours K     : {K}")
    print(f"window           : the K candidate pairs per query")
    print()
    print(f"mean K-NN radius : {rs.mean():.4f}   (target {R_REF})")
    print(f"max_d / r        : mean {ratios.mean():.2f}  p90 {np.percentile(ratios,90):.2f}"
          f"  max {ratios.max():.2f}")
    print(f"chosen n         : mean {ns.mean():.1f}  median {np.median(ns):.0f}"
          f"  range [{ns.min()},{ns.max()}]")
    print()
    print(">>> code == 0 fraction over all pairs: "
          f"mean {100*fracs.mean():.4f}%   p90 {100*np.percentile(fracs,90):.4f}%"
          f"   max {100*fracs.max():.4f}%")
    print(f"    lead's kill threshold: 10%  ->  margin {10.0/max(fracs.mean()*100,1e-12):.0f}x")
    print()

    # parametric: what if the real window is wider than the K-NN set?
    print("sensitivity to window width (max_d/r), holding r = 0.0758:")
    for ratio in (1.0, 1.5, 2.0, 3.0, 5.0, 10.0):
        r2 = R_REF ** 2
        mx = (ratio ** 2 - 1.0) * r2        # |d^2-r^2| at the window's far edge
        n = max(math.floor(math.log2(127.0 / mx)), 0) if mx > 0 else 24
        h = 0.5 * (2.0 ** -n)
        # |d^2-r^2| < h around r, uniform-in-ball density 3r^2/R^3 with R = ratio*r
        Rc = ratio * R_REF
        dens = 3.0 * R_REF ** 2 / Rc ** 3
        f = dens * 2.0 * (h / (2.0 * R_REF))
        print(f"  max_d/r={ratio:5.1f}  max|d2-r2|={mx:9.5f}  n={n:2d}"
              f"  half-band={h:.3e}  |d-r|<{h/(2*R_REF):.3e}  band={100*f:7.4f}%")


if __name__ == "__main__":
    main()
