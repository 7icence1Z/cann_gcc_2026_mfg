"""G6: Fixed-seed bit-wise and truncation equivalence vs CPU torch_cluster.

Uses the pre-generated per-dtype GT files (scripts/generate_gt.py) as the CPU
reference, so this script runs entirely in the NPU venv (no torch_cluster
import needed; the reference edges are stored in the .pt payloads).

Two parts:

1. BIT-WISE (non-overflow): when no query exceeds max_num_neighbors, the NPU
   brute-force path scans x in increasing index order, so the output edge list
   must be IDENTICAL (order included) to the CPU reference (gt_edge), which
   also scans x in increasing order. Column-by-column exact compare.

2. TRUNCATION (overflow): task book §8 requires "超限随机截断时 集合等价
   （固定 seed 下 bit-wise）". Upstream torch_cluster truncates DETERMINISTICALLY
   to the first K matches in x-index order (REF_NOTES §3.2); our brute-force
   path replicates that scan, so the NPU output is bit-wise identical to the
   CPU reference gt_edge for ALL L1 dtypes. We assert the column-by-column
   bit-wise equality (which is stronger than set equivalence) and keep the
   subset-of-full-set check as a secondary invariant.

GT cases used:
  - tc01_basic / tc02_batch / tc06_f64  -> non-overflow (bit-wise)
  - tc03_trunc                          -> overflow (bit-wise + subset)
  - extra_grid_random                   -> grid path, K=64 no overflow
"""

import argparse
import os
import sys
from pathlib import Path

import torch
import torch_npu  # noqa: F401

from ops_gnn import radius


def _device():
    count = torch.npu.device_count()
    dev = int(os.environ.get("OPS_GNN_NPU_DEVICE", "0"))
    torch.npu.set_device(min(dev, count - 1))
    return f"npu:{min(dev, count - 1)}"


def _columns(e):
    """Return edge tensor as list of (row0, row1) columns."""
    return list(zip(e[0].tolist(), e[1].tolist()))


def _dt(t):
    """Short dtype name for display (accepts a tensor or a dtype)."""
    t = t.dtype if hasattr(t, "dtype") else t
    return {torch.float32: "float32", torch.float16: "float16",
            torch.bfloat16: "bfloat16", torch.float64: "float64",
            torch.int64: "int64"}.get(t, str(t).replace("torch.", ""))


def _shp(t):
    """Tensor shape as '[a,b]'."""
    return "[" + ",".join(str(s) for s in t.shape) + "]"


def _fmt_batch_list(v):
    """Compact batch tensor display: run-length abbreviate long lists."""
    if v is None:
        return "None"
    items = v.tolist()
    if len(items) <= 12:
        return str(items)
    # run-length encode runs of identical values
    parts, i = [], 0
    while i < len(items):
        j = i
        while j + 1 < len(items) and items[j + 1] == items[i]:
            j += 1
        n = j - i + 1
        parts.append(str(items[i]) if n == 1 else f"{items[i]}*{n}")
        i = j + 1
    return "[" + ",".join(parts) + "]"


def _batch_str(bx, by):
    """Human-readable batch string (None -> 'None')."""
    if bx is None and by is None:
        return "None"
    parts = []
    if bx is not None:
        parts.append(f"batch_x={_fmt_batch_list(bx)}")
    if by is not None:
        parts.append(f"batch_y={_fmt_batch_list(by)}")
    return ", ".join(parts)


def _env_summary(dev):
    try:
        model = torch.npu.get_device_name(0)
    except Exception:
        model = "?"
    cann = (os.environ.get("ASCEND_HOME_PATH") or
            os.environ.get("ASCEND_TOOLKIT_HOME") or
            "/usr/local/Ascend/cann-9.1.0-beta.3")
    cann = cann.rstrip("/").split("/")[-1]
    return (f"ENV: NPU={model} device={dev} | CANN={cann} | "
            f"torch={torch.__version__} | torch_npu={torch_npu.__version__}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gt_dir", default="gt_data")
    args = ap.parse_args()

    dev = _device()
    gt_dir = Path(args.gt_dir)

    # ---- Part 1: bit-wise exact on non-overflow cases (brute-force path) ----
    # extra_grid_random uses the spatial-grid path, which intentionally returns
    # cell-major ordering (set-equivalent, not bit-wise). It is checked for
    # set-equivalence in Part 3. The remaining cases go through the brute-force
    # path whose scan order matches the CPU reference exactly.
    bitwise_cases = ["tc01_basic", "tc02_batch", "tc06_f64", "extra_1d"]
    n_bitwise = 0
    for base in bitwise_cases:
        for dtype_tag in ("float32", "float16"):
            f = gt_dir / f"{base}__{dtype_tag}.pt"
            if not f.exists():
                continue
            c = torch.load(f, map_location="cpu", weights_only=False)
            x = c["x"].to(dev)
            y = c["y"].to(dev)
            bx = None if c["batch_x"] is None else c["batch_x"].to(dev)
            by = None if c["batch_y"] is None else c["batch_y"].to(dev)
            e = radius(x, y, c["r"], bx, by, c["max_num_neighbors"],
                       ignore_same_index=c["ignore_same_index"]).cpu()
            ref = c["gt_edge"]
            got = _columns(e)
            refc = _columns(ref)
            name = f"{base}__{dtype_tag}"
            n_equal = sum(1 for g, r_ in zip(got, refc) if g == r_)
            total = max(len(got), len(refc))
            print("=" * 60)
            print(f"[CASE] {name}")
            print(f"  input:  x{_shp(c['x'])} {_dt(c['x'])}, "
                  f"y{_shp(c['y'])} {_dt(c['y'])}, r={c['r']}, "
                  f"K={c['max_num_neighbors']}, "
                  f"batch={_batch_str(c['batch_x'], c['batch_y'])}")
            print(f"  output: edge_index[2,{len(got)}] int64, E={len(got)}")
            if got == refc:
                print(f"  精度:   bit-wise vs CPU torch_cluster (gt_edge) "
                      f"-> PASS (exact, {n_equal}/{total} columns equal)")
                n_bitwise += 1
            else:
                print(f"  精度:   bit-wise vs CPU torch_cluster (gt_edge) "
                      f"-> FAIL (got {len(got)} ref {len(refc)}; "
                      f"{n_equal}/{total} columns equal)")
                print(f"  got[:10]={got[:10]}")
                print(f"  ref[:10]={refc[:10]}")
            print("=" * 60)

    # ---- Part 2: truncation bit-wise + subset (overflow), all L1 dtypes ----
    n_trunc = 0
    trunc_dtypes = ("float32", "float16", "bfloat16")
    for dtype_tag in trunc_dtypes:
        f = gt_dir / f"tc03_trunc__{dtype_tag}.pt"
        if not f.exists():
            print(f"[TRUNC-SKIP] {dtype_tag}: GT file missing")
            continue
        c = torch.load(f, map_location="cpu", weights_only=False)
        x = c["x"].to(dev)
        y = c["y"].to(dev)
        e = radius(x, y, c["r"], None, None,
                   c["max_num_neighbors"]).cpu()
        got = _columns(e)
        refc = _columns(c["gt_edge"])
        full = sorted(set(c["gt_full"][0]))

        # (a) bit-wise: NPU truncation is deterministic scan-order first-K,
        #     identical to the CPU reference (task doc §8 fixed-seed bit-wise).
        ok_bitwise = (got == refc)
        # (b) count: exactly K accepted
        ok_count = len(got) == c["max_num_neighbors"]
        # (c) subset: every accepted neighbor is a true in-radius neighbor
        got_idx = sorted(set(e[1].tolist()))
        ok_subset = set(got_idx).issubset(set(full))

        status = "OK" if (ok_bitwise and ok_count and ok_subset) else "FAIL"
        n_equal = sum(1 for g, r_ in zip(got, refc) if g == r_)
        total = max(len(got), len(refc))
        print("=" * 60)
        print(f"[CASE] tc03_trunc__{dtype_tag} (overflow truncation)")
        print(f"  input:  x{_shp(c['x'])} {_dt(c['x'])}, "
              f"y{_shp(c['y'])} {_dt(c['y'])}, r={c['r']}, "
              f"K={c['max_num_neighbors']}, batch=None")
        print(f"  output: edge_index[2,{len(got)}] int64, E={len(got)} "
              f"(full set={len(full)}, truncated to K={c['max_num_neighbors']})")
        print(f"  精度:   bit-wise {n_equal}/{total} cols equal -> "
              f"{'OK' if ok_bitwise else 'FAIL'} | "
              f"count={ok_count} (E==K) | subset={ok_subset} "
              f"(got⊆full {len(full)})")
        print(f"  结果:   {status}")
        print("=" * 60)
        if not ok_bitwise:
            print(f"  got[:10]={got[:10]}")
            print(f"  ref[:10]={refc[:10]}")
        n_trunc += 1 if (ok_bitwise and ok_count and ok_subset) else 0

    # determinism note: truncation is deterministic scan-order (matches CPU);
    # run again and confirm identical output.
    c = torch.load(gt_dir / "tc03_trunc__float32.pt",
                   map_location="cpu", weights_only=False)
    x = c["x"].to(dev)
    y = c["y"].to(dev)
    e2 = radius(x, y, c["r"], None, None, c["max_num_neighbors"]).cpu()
    ok2 = (_columns(e2) == _columns(c["gt_edge"]))
    print("=" * 60)
    print(f"[CASE] tc03_trunc__float32 (determinism rerun)")
    print(f"  input:  x{_shp(c['x'])} {_dt(c['x'])}, "
          f"y{_shp(c['y'])} {_dt(c['y'])}, r={c['r']}, "
          f"K={c['max_num_neighbors']}, batch=None")
    print(f"  output: edge_index[2,{len(_columns(e2))}] int64, "
          f"E={len(_columns(e2))}")
    print(f"  精度:   rerun bit-wise vs gt_edge -> "
          f"{'PASS' if ok2 else 'FAIL'} (deterministic)")
    print("=" * 60)

    # ---- Part 3: grid-path set equivalence (non-overflow, ordering differs) ----
    # The spatial-grid path returns cell-major ordering; acceptance is
    # neighbor-SET equivalence (task doc §8), not edge ordering. Check the
    # grid-path case as a set.
    n_grid = 0
    for dtype_tag in ("float32", "float16"):
        f = gt_dir / f"extra_grid_random__{dtype_tag}.pt"
        if not f.exists():
            continue
        c = torch.load(f, map_location="cpu", weights_only=False)
        x = c["x"].to(dev)
        y = c["y"].to(dev)
        e = radius(x, y, c["r"], None, None, c["max_num_neighbors"]).cpu()
        got_set = set(_columns(e))
        ref_set = set(_columns(c["gt_edge"]))
        ok_set = (got_set == ref_set)
        print("=" * 60)
        print(f"[CASE] extra_grid_random__{dtype_tag} (grid path)")
        print(f"  input:  x{_shp(c['x'])} {_dt(c['x'])}, "
              f"y{_shp(c['y'])} {_dt(c['y'])}, r={c['r']}, "
              f"K={c['max_num_neighbors']}, batch=None")
        print(f"  output: edge_index[2,{len(got_set)}] int64, "
              f"E={len(got_set)} (cell-major order)")
        print(f"  精度:   set-equivalent vs CPU gt_edge -> "
              f"{'PASS' if ok_set else 'FAIL'} "
              f"(only-in-got={len(got_set - ref_set)} "
              f"only-in-ref={len(ref_set - got_set)})")
        print("=" * 60)
        n_grid += 1 if ok_set else 0

    n_pass = n_bitwise + n_trunc + (1 if ok2 else 0) + n_grid
    n_total = (len(bitwise_cases) * 2 + len(trunc_dtypes) + 1 +
               len(("float32", "float16")))
    print(f"\nG6_RESULT: {n_pass}/{n_total} check-groups green")
    print(_env_summary(dev))
    sys.exit(0 if n_pass == n_total else 1)


if __name__ == "__main__":
    main()
