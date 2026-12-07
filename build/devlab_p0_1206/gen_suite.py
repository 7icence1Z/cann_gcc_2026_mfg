"""Generate a comprehensive Radius fixture suite + strict numpy oracle.

Semantics (per data/statements.md L252-L258 and the team's strict batch oracle):
  for each query i (global), b = last index with ptr_y[b] <= i;
  if r <= 0 or b >= bx  -> no hits, all slots (-1,-1);
  else scan j in [ptr_x[b], ptr_x[b+1]) ascending, hit if d2 <= r*r
       (d2 in float32, ordered sum of squares), skipping j == i globally when
       ignore_same_index; keep the first K hits; fill the rest with (-1,-1).
Output layout: slot = i*K + c; row0 = i, row1 = j.

usage: python3 gen_suite.py <outroot>
"""
import json
import sys

import numpy as np

OUT = sys.argv[1]
BINS = OUT + "/bins"

CASES = []


def add(name, x, y, px, py, k, r, dt, ign=False, out_off=0):
    x = np.asarray(x)
    y = np.asarray(y)
    px = [int(v) for v in px]
    py = [int(v) for v in py]
    CASES.append(dict(name=name, n=int(x.shape[0]), m=int(y.shape[0]),
                      d=int(x.shape[1]), k=int(k), r=float(r), dt=dt,
                      ign=bool(ign), out_off=int(out_off),
                      px=px, py=py, xs=x.astype(np.float32), ys=y.astype(np.float32)))


def lattice(n, m, d, seed, G, step=1.0):
    rng = np.random.default_rng(seed)
    x = (rng.integers(0, G, size=(n, d)).astype(np.float32)) * np.float32(step)
    y = (rng.integers(0, G, size=(m, d)).astype(np.float32)) * np.float32(step)
    return x, y


# ---------------- Group A: single batch, ptr=[0,N]/[0,M] ----------------
KD = [1, 4, 8, 16, 32, 64, 128]
for dt in ("fp32", "fp16"):
    for d in (2, 3):
        G = 10 if d == 2 else 6
        for k in KD:
            seed = 10000 + 100 * d + k + (7 if dt == "fp16" else 0)
            x, y = lattice(1024, 75, d, seed, G)
            add(f"A_{dt}_D{d}_K{k}", x, y, [0, 1024], [0, 75], k, 1.5, dt)

# N sweep (single batch, f32 D2 K4, plus a few fp16 D3)
for n in (1, 2, 3, 7, 8, 9, 63, 64, 65, 255, 256, 1023, 1025):
    x, y = lattice(n, 17, 2, 20000 + n, 10)
    add(f"A_N{n}", x, y, [0, n], [0, 17], 4, 1.5, "fp32")
x, y = lattice(65536, 75, 2, 21001, 10)
add("A_N65536_D2_f32_K32", x, y, [0, 65536], [0, 75], 32, 1.5, "fp32")
x, y = lattice(65536, 75, 3, 21002, 20)
add("A_N65536_D3_f16_K32", x, y, [0, 65536], [0, 75], 32, 1.5, "fp16")
x, y = lattice(65535, 40, 3, 21003, 20)
add("A_N65535_D3_f32_K64", x, y, [0, 65535], [0, 40], 64, 1.5, "fp32")

# r sweep
for r in (0.0, -1.0, 0.5, 1.0, 1.5, 2.0, 2.5, 1e-9):
    x, y = lattice(512, 40, 2, 22000 + int(r * 100) if r > 0 else 22999, 10)
    add(f"A_r{r:g}", x, y, [0, 512], [0, 40], 16, r, "fp32")

# ignore_same_index: x and y are the same point set
for dt in ("fp32", "fp16"):
    for d in (2, 3):
        G = 10 if d == 2 else 6
        x, _ = lattice(257, 257, d, 23000 + 10 * d + (3 if dt == "fp16" else 0), G)
        add(f"A_ignT_{dt}_D{d}", x, x, [0, 257], [0, 257], 32, 1.5, dt, ign=True)
x, _ = lattice(257, 257, 2, 23500, 10)
add("A_ignF_f32_D2", x, x, [0, 257], [0, 257], 32, 1.5, "fp32", ign=False)

# unaligned output base (single batch)
for off in (8, 16, 24, 32, 40, 56):
    x, y = lattice(300, 41, 2, 24000 + off, 10)
    add(f"A_unalign_off{off}_K8", x, y, [0, 300], [0, 41], 8, 1.5, "fp32", out_off=off)
x, y = lattice(300, 41, 2, 24501, 10)
add("A_unalign_off40_K1", x, y, [0, 300], [0, 41], 1, 1.5, "fp32", out_off=40)
x, y = lattice(300, 41, 2, 24502, 10)
add("A_unalign_off56_K32", x, y, [0, 300], [0, 41], 32, 1.5, "fp32", out_off=56)

# larger M
x, y = lattice(4096, 300, 2, 25001, 10)
add("A_M300_K8", x, y, [0, 4096], [0, 300], 8, 1.5, "fp32")
x, y = lattice(64, 1, 2, 25002, 10)
add("A_M1_K64", x, y, [0, 64], [0, 1], 64, 1.5, "fp32")

# ---------------- Group B: multi batch ----------------
def multi(name, n, m, d, bx, by, k, r, dt, seed, G, ign=False, out_off=0,
          px=None, py=None, same_set=False):
    if same_set:
        x, _ = lattice(n, n, d, seed, G)
        y = x.copy()
        m = n
        px = [0, n] if px is None else px
        py = [0, m] if py is None else py
    else:
        x, y = lattice(n, m, d, seed, G)
        if px is None:
            px = [(n * i) // bx for i in range(bx + 1)]
        if py is None:
            py = [(m * i) // by for i in range(by + 1)]
    add(name, x, y, px, py, k, r, dt, ign=ign, out_off=out_off)


multi("B_3x3_f32_D2_K4", 300, 60, 2, 3, 3, 4, 1.5, "fp32", 31001, 10)
multi("B_3x3_f16_D3_K8", 300, 60, 3, 3, 3, 8, 1.5, "fp16", 31002, 6)
multi("B_3x3_f16_D2_K32", 300, 60, 2, 3, 3, 32, 1.5, "fp16", 31003, 10)
multi("B_3x3_f32_D3_K1", 300, 60, 3, 3, 3, 1, 1.5, "fp32", 31004, 6)
multi("B_1x4_f32_D2_K8", 200, 61, 2, 1, 4, 8, 1.5, "fp32", 32001, 10)
multi("B_1x4_f32_D3_K4", 200, 61, 3, 1, 4, 4, 1.5, "fp32", 32002, 6)
multi("B_4x1_f32_D2_K8", 200, 61, 2, 4, 1, 8, 1.5, "fp32", 33001, 10)
multi("B_4x1_f16_D3_K4", 200, 61, 3, 4, 1, 4, 1.5, "fp16", 33002, 6)
multi("B_2x5_f32_D2_K16", 220, 63, 2, 2, 5, 16, 1.5, "fp32", 34001, 10)

# empty x batches: windows b0=[0,0), b1=[0,5), b2=[5,5), b3=[5,n)
multi("B_emptyx_f32_D2_K8", 64, 12, 2, 4, 4, 8, 1.5, "fp32", 35001, 10,
      px=[0, 0, 5, 5, 64], py=[0, 2, 4, 6, 12])
multi("B_emptyx_f16_D3_K4", 64, 12, 3, 4, 4, 4, 1.5, "fp16", 35002, 6,
      px=[0, 0, 5, 5, 64], py=[0, 2, 4, 6, 12])

# empty y batches: py = [0,0,4,4,m]
multi("B_emptyy_f32_D2_K8", 64, 12, 2, 4, 3, 8, 1.5, "fp32", 36001, 10,
      px=[0, 7, 21, 40, 64], py=[0, 0, 4, 4, 12])

# r = 0 / r < 0 multi-batch
multi("B_r0_f32_D2_K8", 100, 30, 2, 3, 3, 8, 0.0, "fp32", 37001, 10)
multi("B_r0_f16_D3_K4", 100, 30, 3, 3, 3, 4, 0.0, "fp16", 37002, 6)
multi("B_rneg_f32_D2_K8", 100, 30, 2, 3, 3, 8, -2.0, "fp32", 37003, 10)

# ignore_same_index multi-batch, same point set (px == py)
multi("B_ignT_f32_D2_K8", 90, 90, 2, 3, 3, 8, 1.5, "fp32", 38001, 10,
      ign=True, same_set=True, px=[0, 30, 30, 90], py=[0, 30, 30, 90])
multi("B_ignT_f32_D3_K4", 90, 90, 3, 3, 3, 4, 1.5, "fp32", 38002, 6,
      ign=True, same_set=True, px=[0, 30, 30, 90], py=[0, 30, 30, 90])
multi("B_ignF_f32_D2_K8", 90, 90, 2, 3, 3, 8, 1.5, "fp32", 38003, 10,
      ign=False, same_set=True)

# unaligned out base, multi batch
for off in (8, 40, 56):
    multi(f"B_unalign_off{off}_K4", 180, 40, 2, 3, 3, 4, 1.5, "fp32", 39000 + off, 10,
          out_off=off)

# large N multi batch
multi("B_N65536_f32_D2_K32", 65536, 40, 2, 2, 2, 32, 1.5, "fp32", 40001, 10,
      px=[0, 30000, 65536], py=[0, 10, 40])
multi("B_N65536_f16_D3_K4", 65536, 40, 3, 2, 2, 4, 1.5, "fp16", 40002, 20,
      px=[0, 30000, 65536], py=[0, 10, 40])

# TC1 signature M=75 K=32 multi batch
multi("B_TC1_M75_K32_f32", 500, 75, 2, 3, 3, 32, 1.5, "fp32", 41001, 10)

# K = 1 / 128 multi batch
multi("B_3x3_f32_D2_K1", 300, 60, 2, 3, 3, 1, 1.5, "fp32", 42001, 10)
multi("B_3x3_f32_D2_K128", 300, 60, 2, 3, 3, 128, 1.5, "fp32", 42002, 10)


def oracle(c):
    d = c["d"]
    dt = np.float16 if c["dt"] == "fp16" else np.float32
    x = np.asarray(c["xs"], dtype=np.float32).astype(dt).astype(np.float32)
    y = np.asarray(c["ys"], dtype=np.float32).astype(dt).astype(np.float32)
    px, py = c["px"], c["py"]
    m, k, r = c["m"], c["k"], c["r"]
    bx = len(px) - 1
    r2 = np.float32(np.float32(r) * np.float32(r)) if r > 0 else np.float32(0.0)
    out = np.full((2, m * k), -1, np.int64)
    filled = 0
    margin = np.inf
    for i in range(m):
        b = int(np.searchsorted(py, i, side="right") - 1)
        if r <= 0 or b >= bx:
            continue
        j0, j1 = px[b], px[b + 1]
        if j1 <= j0:
            continue
        dx = x[j0:j1] - y[i]
        d2 = dx[:, 0] * dx[:, 0]
        d2 = d2 + dx[:, 1] * dx[:, 1]
        if d >= 3:
            d2 = d2 + dx[:, 2] * dx[:, 2]
        margin = min(margin, float(np.min(np.abs(d2 - r2))))
        idx = np.nonzero(d2 <= r2)[0] + j0
        if c["ign"]:
            idx = idx[idx != i]
        h = idx[:k]
        if len(h):
            out[0, i * k:i * k + len(h)] = i
            out[1, i * k:i * k + len(h)] = h
            filled += len(h)
    c["fill"] = filled / float(m * k)
    c["margin"] = None if not np.isfinite(margin) else margin
    return out


import os
os.makedirs(BINS, exist_ok=True)
meta = []
for c in CASES:
    out = oracle(c)
    d = BINS + "/" + c["name"]
    os.makedirs(d, exist_ok=True)
    npdt = np.float16 if c["dt"] == "fp16" else np.float32
    np.array(c["xs"], np.float32).astype(npdt).tofile(d + "/x.bin")
    np.array(c["ys"], np.float32).astype(npdt).tofile(d + "/y.bin")
    np.array(c["px"], np.int64).tofile(d + "/ptrx.bin")
    np.array(c["py"], np.int64).tofile(d + "/ptry.bin")
    out.tofile(d + "/ref.bin")
    r = {k: c[k] for k in ("name", "n", "m", "d", "k", "r", "dt", "ign", "out_off",
                           "fill", "margin")}
    meta.append(r)
    print("CASE %-28s n=%-6d m=%-4d d=%d K=%-3d r=%-6g %s ign=%d off=%d fill=%.3f margin=%.3g"
          % (c["name"], c["n"], c["m"], c["d"], c["k"], c["r"], c["dt"],
             c["ign"], c["out_off"], c["fill"], -1 if r["margin"] is None else r["margin"]))
with open(OUT + "/cases.json", "w") as f:
    json.dump(meta, f, indent=1)
print("TOTAL_CASES", len(meta))
