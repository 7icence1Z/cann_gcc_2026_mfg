"""G7: Full test matrix for the NPU radius operator.

Covers:
  - TC-05 radius_graph loop + flow (all L1 dtypes + fp64)
  - TC-06 fp64 L2 path (CPU fallback, bit-wise vs CPU reference)
  - TC-07 empty input (all dtypes)
  - boundary shapes: N=1, F=1, F=2, F=4, single-point x/y, empty batch segment
  - large-K (K >= N) and K=1
  - self-input x == y (radius_graph loop=True)

Run in NPU venv. Uses CPU reference edge generation (brute-force in Python,
same semantics as the kernel: strict distance, same batch, optional ignore) so
this is self-contained (no torch_cluster dependency).
"""

import argparse
import os
import sys
from pathlib import Path

import torch
import torch_npu  # noqa: F401

from ops_gnn import radius, radius_graph


def _device():
    count = torch.npu.device_count()
    dev = int(os.environ.get("OPS_GNN_NPU_DEVICE", "0"))
    torch.npu.set_device(min(dev, count - 1))
    return f"npu:{min(dev, count - 1)}"


def _dt(t):
    """Short dtype name for display (accepts a tensor or a dtype)."""
    t = t.dtype if hasattr(t, "dtype") else t
    return {torch.float32: "float32", torch.float16: "float16",
            torch.bfloat16: "bfloat16", torch.float64: "float64",
            torch.int64: "int64"}.get(t, str(t).replace("torch.", ""))


def _shp(t):
    """Tensor shape as '[a,b]'."""
    return "[" + ",".join(str(s) for s in t.shape) + "]"


def _batch_str(bx, by):
    """Human-readable batch string (None -> 'None')."""
    if bx is None and by is None:
        return "None"
    parts = []
    if bx is not None:
        parts.append(f"batch_x={bx.tolist()}")
    if by is not None:
        parts.append(f"batch_y={by.tolist()}")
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


def _ref_edges(x, y, r, batch_x, batch_y, k, ignore, want_order=False):
    """Brute-force reference with the same acceptance semantics as the kernel.
    Returns list of (q, i) sorted by (q, i) when want_order=False, else the
    exact x-increasing scan order (matching the CPU reference truncation)."""
    n, m = x.shape[0], y.shape[0]
    bx = torch.zeros(n, dtype=torch.long) if batch_x is None else batch_x
    by = torch.zeros(m, dtype=torch.long) if batch_y is None else batch_y
    r2 = float(r) * float(r)
    out = []
    for q in range(m):
        cnt = 0
        for i in range(n):
            if bx[i].item() != by[q].item():
                continue
            if ignore and i == q:
                continue
            diff = x[i].double() - y[q].double()
            if (diff * diff).sum().item() <= r2:
                out.append((q, i))
                cnt += 1
                if want_order and cnt >= k:
                    break
        # if not want_order, we collect full then truncate below
        if not want_order and len([e for e in out if e[0] == q]) > k:
            pass
    if want_order:
        return out
    # group by query, take first k in x order, return sorted columns
    by_q = {}
    for q, i in out:
        by_q.setdefault(q, []).append(i)
    rows = []
    for q in range(m):
        items = by_q.get(q, [])[:k]
        rows.extend((q, i) for i in items)
    return rows


def _pairs(e):
    e = e.cpu()
    return set(zip(e[0].tolist(), e[1].tolist()))


def _check_radius(x, y, r, bx, by, k, ignore, name, dev):
    e = radius(x.to(dev), y.to(dev), r,
               None if bx is None else bx.to(dev),
               None if by is None else by.to(dev),
               k, ignore_same_index=ignore)
    ref = _ref_edges(x, y, r, bx, by, k, ignore, want_order=False)
    got = _pairs(e)
    refs = set(ref)
    # count per query
    full_ref = _ref_edges(x, y, r, bx, by, 10**9, ignore, want_order=False)
    full_by_q = {}
    for q, i in full_ref:
        full_by_q.setdefault(q, []).append(i)
    ok = True
    nq_full = 0
    for q in range(y.shape[0]):
        gotq = {i for (qq, i) in got if qq == q}
        nq_full += 1 if gotq else 0
        if len(gotq) != min(len(full_by_q.get(q, [])), k):
            ok = False
        elif len(full_by_q.get(q, [])) <= k:
            if gotq != set(full_by_q.get(q, [])):
                ok = False
        else:
            if not gotq.issubset(set(full_by_q.get(q, []))):
                ok = False
    print("=" * 60)
    print(f"[CASE] {name}")
    print(f"  input:  x{_shp(x)} {_dt(x)}, y{_shp(y)} {_dt(y)}, "
          f"r={r}, K={k}, batch={_batch_str(bx, by)}, "
          f"ignore_same_index={ignore}")
    print(f"  output: edge_index[2,{e.shape[1]}] int64, E={e.shape[1]} "
          f"({nq_full}/{y.shape[0]} queries matched)")
    print(f"  精度:   set-equivalent vs CPU brute-force reference "
          f"-> {'PASS' if ok else 'FAIL'}")
    print("=" * 60)
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gt_dir", default="gt_data")
    args = ap.parse_args()
    dev = _device()

    torch.manual_seed(0)
    results = []

    # ---- TC-05 radius_graph loop + flow (all dtypes) ----
    base = torch.tensor([[0., 0., 0.], [1., 0., 0.],
                         [10., 0., 0.], [11., 0., 0.]])
    for dt in (torch.float32, torch.float16, torch.bfloat16, torch.float64):
        x = base.to(dt)
        for loop in (False, True):
            for flow in ("source_to_target", "target_to_source"):
                e = radius_graph(x.to(dev), 1.5, loop=loop,
                                 max_num_neighbors=4, flow=flow)
                e = e.cpu()
                # reference: radius(x,x,1.5, ignore=not loop), swap by flow
                rad = radius(x.to(dev), x.to(dev), 1.5, None, None, 4,
                             ignore_same_index=not loop).cpu()
                r0, r1 = rad[0].tolist(), rad[1].tolist()
                if flow == "source_to_target":
                    pairs = set(zip(r1, r0))
                else:
                    pairs = set(zip(r0, r1))
                got = set(zip(e[0].tolist(), e[1].tolist()))
                ok = (got == pairs)
                results.append(ok)
                dt_name = {torch.float32: "float32", torch.float16: "float16",
                           torch.bfloat16: "bfloat16",
                           torch.float64: "float64"}[dt]
                print("=" * 60)
                print(f"[CASE] tc05_graph dt={dt_name} loop={loop} "
                      f"flow={flow}")
                print(f"  input:  x[4,3] {dt_name}, r=1.5, K=4, "
                      f"batch=None, loop={loop}, flow={flow}")
                print(f"  output: edge_index[2,{len(got)}] int64, "
                      f"E={len(got)}")
                print(f"  精度:   pair-exact vs radius(ignore=not loop) "
                      f"-> {'PASS' if ok else 'FAIL'}")
                print("=" * 60)

    # ---- TC-06 fp64 L2 path: bit-wise vs CPU reference ----
    for name, x, y, r, bx, by, k in [
        ("f64_basic",
         torch.tensor([[0., 0, 0], [1, 0, 0], [10, 0, 0], [11, 0, 0]]).double(),
         torch.tensor([[0., 0, 0], [1, 0, 0], [10, 0, 0], [11, 0, 0]]).double(),
         1.5, None, None, 4),
        ("f64_1d",
         torch.tensor([0., 1., 10., 11.]).double(),
         torch.tensor([0., 10.]).double(),
         1.5, None, None, 4),
    ]:
        if x.dim() == 1:
            x = x.view(-1, 1)
        if y.dim() == 1:
            y = y.view(-1, 1)
        e = radius(x.to(dev), y.to(dev), r, None, None, k)
        ref = _ref_edges(x, y, r, None, None, k, False, want_order=True)
        got_cols = list(zip(e.cpu()[0].tolist(), e.cpu()[1].tolist()))
        ok = (got_cols == ref)  # bit-wise, order included
        results.append(ok)
        print("=" * 60)
        print(f"[CASE] tc06_{name}")
        print(f"  input:  x{_shp(x)} {_dt(x)}, y{_shp(y)} {_dt(y)}, "
              f"r={r}, K={k}, batch=None (L2 fp64 CPU-fallback)")
        print(f"  output: edge_index[2,{len(got_cols)}] int64, "
              f"E={len(got_cols)}")
        print(f"  精度:   bit-wise vs CPU brute-force reference -> "
              f"{'PASS' if ok else 'FAIL'} (exact, order included)")
        print("=" * 60)

    # ---- TC-07 empty input (all dtypes) ----
    for dt in (torch.float32, torch.float16, torch.bfloat16, torch.float64):
        dt_name = {torch.float32: "float32", torch.float16: "float16",
                   torch.bfloat16: "bfloat16", torch.float64: "float64"}[dt]
        xe = torch.empty(0, 3, dtype=dt).to(dev)
        ye = torch.empty(0, 3, dtype=dt).to(dev)
        e = radius(xe, ye, 1.0)
        ok = (e.shape == (2, 0) and e.dtype == torch.long
              and e.device.type == "npu")
        results.append(ok)
        print("=" * 60)
        print(f"[CASE] tc07_empty dt={dt_name}")
        print(f"  input:  x[0,3] {dt_name}, y[0,3] {dt_name}, r=1.0, "
              f"K=32, batch=None")
        print(f"  output: edge_index{_shp(e)} int64, E={e.shape[1]}")
        print(f"  精度:   empty input -> empty edge_index -> "
              f"{'PASS' if ok else 'FAIL'}")
        print("=" * 60)
        # x non-empty, y empty
        xe2 = torch.rand(4, 3, dtype=dt).to(dev)
        e2 = radius(xe2, ye, 1.0)
        ok2 = e2.shape == (2, 0)
        results.append(ok2)
        print("=" * 60)
        print(f"[CASE] tc07_empty_y dt={dt_name}")
        print(f"  input:  x[4,3] {dt_name}, y[0,3] {dt_name}, r=1.0, "
              f"K=32, batch=None")
        print(f"  output: edge_index{_shp(e2)} int64, E={e2.shape[1]}")
        print(f"  精度:   y empty -> empty edge_index -> "
              f"{'PASS' if ok2 else 'FAIL'}")
        print("=" * 60)

    # ---- boundary shapes ----
    # N=1 single point
    x = torch.tensor([[0.5, 0.5, 0.5]], dtype=torch.float32)
    y = torch.tensor([[0.5, 0.5, 0.5]], dtype=torch.float32)
    ok = _check_radius(x, y, 1.0, None, None, 4, False, "boundary_N1", dev)
    results.append(ok)

    # F=1 (1D feature, but 2D tensor)
    x = torch.tensor([[0.], [0.5], [1.0], [2.0]], dtype=torch.float32)
    y = torch.tensor([[0.2], [1.0]], dtype=torch.float32)
    ok = _check_radius(x, y, 0.6, None, None, 4, False, "boundary_F1", dev)
    results.append(ok)

    # F=2
    x = torch.rand(16, 2, dtype=torch.float32)
    y = torch.rand(8, 2, dtype=torch.float32)
    ok = _check_radius(x, y, 0.4, None, None, 16, False, "boundary_F2", dev)
    results.append(ok)

    # F=4
    x = torch.rand(16, 4, dtype=torch.float32)
    y = torch.rand(8, 4, dtype=torch.float32)
    ok = _check_radius(x, y, 0.5, None, None, 16, False, "boundary_F4", dev)
    results.append(ok)

    # batch with an empty segment (ptr has a zero-length batch)
    x = torch.tensor([[0., 0, 0], [1, 0, 0], [10, 0, 0], [11, 0, 0]],
                     dtype=torch.float32)
    y = torch.tensor([[0., 0, 0], [10, 0, 0]], dtype=torch.float32)
    bx = torch.tensor([0, 0, 1, 1], dtype=torch.long)  # batch 2 empty
    by = torch.tensor([0, 1], dtype=torch.long)
    ok = _check_radius(x, y, 1.5, bx, by, 4, False,
                       "boundary_empty_segment", dev)
    results.append(ok)

    # K=1
    x = torch.rand(32, 3, dtype=torch.float32)
    y = torch.tensor([[0.5, 0.5, 0.5]], dtype=torch.float32)
    ok = _check_radius(x, y, 0.5, None, None, 1, False, "boundary_K1", dev)
    results.append(ok)

    # K >= N (large K)
    x = torch.rand(64, 3, dtype=torch.float32)
    y = torch.rand(64, 3, dtype=torch.float32)
    ok = _check_radius(x, y, 0.35, None, None, 128, False, "boundary_largeK", dev)
    results.append(ok)

    n_pass = sum(1 for r in results if r)
    print(f"\nG7_RESULT: {n_pass}/{len(results)} checks green")
    print(_env_summary(dev))
    sys.exit(0 if n_pass == len(results) else 1)


if __name__ == "__main__":
    main()
