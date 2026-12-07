"""v414-faith data + numpy oracle (float64 accumulate, float32 cross-check).

Output contract copied from data/statements.md L257/L269 (the judge's wording):
    out is ONE (2, E) int64 tensor, E = M * max_num_neighbors
    out[0, i*K + c] = query index  i
    out[1, i*K + c] = reference index j
    miss -> (-1, -1) in both rows;  first-K in ascending scan order.

Grid quantisation: every coordinate is (i + 0.5) / 256, exactly representable
in float32 and float16.  Therefore every d2 is an exact multiple of 2^-16 in
both dtypes, the f32 and f64 decisions cannot differ, and the margin
min|d2 - r2| stays > 1e-6 for BOTH radii (r=0.002 and r=0.02).

Run on the devlab machine:
    python3 oracle.py /workspace/dsh/harness/v414-faith
"""
import json
import os
import sys

import numpy as np

NBITS = 256
GRID = 1.0 / NBITS

SHAPES = [
    # name, n, m, k, d, dtype
    ("c4", 131071, 190, 64, 2, np.float32),
    ("c5", 131071, 190, 64, 3, np.float16),
]
RADII = [("r0002", 0.002), ("r0020", 0.02)]

# Multi-batch probe cell (task C): bx = by = 2, so v373's `seg` gate opens and
# the shell runs the batched scalar/wrap path instead of the grid vector arm.
# No numpy golden yet -> the driver reports bad=-1 and only cross-arm hashes.
MB = [
    # name, n, m, k, d, dtype, px, py, radius
    ("mb", 4093, 40, 32, 2, np.float32, [0, 2046, 4093], [0, 20, 40], 0.02),
]


def make_xy(rng, n, m, d):
    ip = rng.integers(0, NBITS, size=(n, d), dtype=np.int64)
    iq = rng.integers(0, NBITS, size=(m, d), dtype=np.int64)
    # float64 first (exact), then narrow: no double rounding issue for /256 grid
    x = ((ip + 0.5) * GRID).astype(np.float64)
    y = ((iq + 0.5) * GRID).astype(np.float64)
    return x, y


def oracle(x, y, r, k=64, chunk=16):
    """Return (ref (2,E) int64, stats)."""
    m, d = y.shape
    e = m * k
    ref = np.full((2, e), -1, dtype=np.int64)
    minm = np.inf
    hits = np.zeros(m, dtype=np.int64)
    bad32 = 0
    r32 = np.float32(r)
    r2_64 = float(np.float32(r32 * r32))          # exactly what the host stores
    for i0 in range(0, m, chunk):
        i1 = min(m, i0 + chunk)
        dx = x[None, :, :] - y[i0:i1, None, :]     # (q, n, d) float64
        d2_64 = np.zeros((i1 - i0, x.shape[0]), dtype=np.float64)
        for c in range(d):
            d2_64 += dx[:, :, c] * dx[:, :, c]
        d2_32 = np.zeros_like(d2_64, dtype=np.float32)
        for c in range(d):
            t = dx[:, :, c].astype(np.float32)
            d2_32 = (d2_32 + (t * t).astype(np.float32)).astype(np.float32)
        dec64 = d2_64 <= r2_64
        dec32 = d2_32 <= np.float32(r2_64)
        bad32 += int(np.count_nonzero(dec64 != dec32))
        minm = min(minm, float(np.min(np.abs(d2_64 - r2_64))))
        for q in range(i1 - i0):
            i = i0 + q
            js = np.nonzero(dec64[q])[0][:k].astype(np.int64)
            hits[i] = int(dec64[q].sum())
            if js.size:
                ref[0, i * k:i * k + js.size] = i
                ref[1, i * k:i * k + js.size] = js
    stats = {
        "hits_min": int(hits.min()),
        "hits_mean": float(hits.mean()),
        "hits_max": int(hits.max()),
        "hits_total": int(hits.sum()),
        "queries_full": int((hits >= k).sum()),
        "min_margin": minm,
        "f32_f64_decision_diff": int(bad32),
    }
    return ref, stats


def main():
    root = sys.argv[1]
    os.makedirs(root, exist_ok=True)
    for name, n, m, k, d, dt in SHAPES:
        ddir = os.path.join(root, "data_" + name)
        os.makedirs(ddir, exist_ok=True)
        rng = np.random.default_rng(4140 + d)
        x, y = make_xy(rng, n, m, d)
        xb = x.astype(dt)
        yb = y.astype(dt)
        xb.tofile(os.path.join(ddir, "x.bin"))
        yb.tofile(os.path.join(ddir, "y.bin"))
        dtname = "float16" if dt is np.float16 else "float32"
        # the kernel sees the dtype-rounded values => oracle must too
        xk = xb.astype(np.float64)
        yk = yb.astype(np.float64)
        for tag, r in RADII:
            ref, st = oracle(xk, yk, r, k)
            ref.tofile(os.path.join(ddir, "ref_%s.bin" % tag))
            line = ("%s %s n=%d m=%d k=%d d=%d %s | hits min/mean/max=%d/%.3f/%d "
                    "full_q=%d | min|d2-r2|=%.3e | f32!=f64 %d" % (
                        name, tag, n, m, k, d, dtname, st["hits_min"],
                        st["hits_mean"], st["hits_max"], st["queries_full"],
                        st["min_margin"], st["f32_f64_decision_diff"]))
            print(line)
            with open(os.path.join(ddir, "stats_%s.txt" % tag), "w") as f:
                f.write(json.dumps(st, indent=1) + "\n")
            if st["f32_f64_decision_diff"] != 0:
                raise SystemExit("FATAL: f32/f64 decisions differ")
            if st["min_margin"] <= 1e-6:
                raise SystemExit("FATAL: margin %.3e <= 1e-6" % st["min_margin"])
        with open(os.path.join(ddir, "meta.txt"), "w") as f:
            f.write("name %s\nn %d\nm %d\nk %d\nd %d\ndtype %s\n" % (
                name, n, m, k, d, dtname))
            f.write("px %s\npy %s\n" % (" ".join(str(v) for v in [0, n]),
                                         " ".join(str(v) for v in [0, m])))
            for tag, r in RADII:
                f.write("radius %s %.17g\n" % (tag, r))
        with open(os.path.join(ddir, "meta.json"), "w") as f:
            json.dump({"name": name, "n": n, "m": m, "k": k, "d": d,
                       "dtype": dtname, "radii": dict(RADII)}, f, indent=1)
        print("wrote", ddir, "x", xb.nbytes, "y", yb.nbytes)


def mb_cell(root):
    for name, n, m, k, d, dt, px, py, r in MB:
        ddir = os.path.join(root, "data_" + name)
        os.makedirs(ddir, exist_ok=True)
        rng = np.random.default_rng(4340 + d)
        x, y = make_xy(rng, n, m, d)
        xb, yb = x.astype(dt), y.astype(dt)
        xb.tofile(os.path.join(ddir, "x.bin"))
        yb.tofile(os.path.join(ddir, "y.bin"))
        np.asarray(px, dtype=np.int64).tofile(os.path.join(ddir, "ptr_x.bin"))
        np.asarray(py, dtype=np.int64).tofile(os.path.join(ddir, "ptr_y.bin"))
        dtname = "float16" if dt is np.float16 else "float32"
        with open(os.path.join(ddir, "meta.txt"), "w") as f:
            f.write("name %s\nn %d\nm %d\nk %d\nd %d\ndtype %s\n" % (
                name, n, m, k, d, dtname))
            f.write("px %s\npy %s\n" % (" ".join(str(v) for v in px),
                                         " ".join(str(v) for v in py)))
            f.write("radius r0020 %.17g\n" % r)
        print("wrote", ddir, "bx=%d by=%d (no ref: cross-arm hash only)" % (
            len(px) - 1, len(py) - 1))


if __name__ == "__main__":
    main()
    mb_cell(sys.argv[1])
