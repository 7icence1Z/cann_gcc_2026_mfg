"""G5: NPU validation against CPU torch_cluster ground truth.

Runs in the NPU venv (`venv_npu`). Loads gt_data/*.pt written by
`scripts/generate_gt.py` (CPU venv) and checks the NPU `radius` /
`radius_graph` results by SET EQUIVALENCE, which is the acceptance criterion
for neighbor search (over-limit truncation is non-deterministic).

Checks per case:
  - dtype/shape of the returned [2, E] edge tensor
  - for each query, len(got) == min(len(full), K)
  - if len(full) <= K: set(got) == set(full)
  - else: set(got) subset of set(full)   (truncation)
  - radius_graph loop/flow combos reconstruct from the radius edge.
"""

import argparse
import os
from collections import defaultdict
from pathlib import Path

import torch
import torch_npu  # noqa: F401  (registers NPU device)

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
            torch.int64: "int64", torch.long: "int64",
            torch.int32: "int32"}.get(t, str(t).replace("torch.", ""))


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


def _check_edges(edge, c, name):
    """Set-equivalence check against the GT full neighbor sets."""
    edge = edge.cpu()
    assert edge.dtype == torch.long, f"{name}: dtype {edge.dtype}"
    assert edge.shape[0] == 2, f"{name}: shape {edge.shape}"
    full = c["gt_full"]
    m = c["y"].shape[0]
    K = c["max_num_neighbors"]

    accepted = defaultdict(list)
    for q, i in zip(edge[0].tolist(), edge[1].tolist()):
        accepted[q].append(i)

    for q in range(m):
        got = sorted(set(accepted.get(q, [])))
        assert len(got) == len(accepted.get(q, [])), (
            f"{name} q={q}: duplicate neighbor indices")
        assert len(got) <= K, f"{name} q={q}: got {len(got)} > K={K}"
        expected_count = min(len(full[q]), K)
        assert len(got) == expected_count, (
            f"{name} q={q}: got {len(got)} expected {expected_count} "
            f"(full={len(full[q])} K={K})")
        if len(full[q]) <= K:
            assert set(got) == set(full[q]), (
                f"{name} q={q}: SET MISMATCH got={set(got)} full={set(full[q])}")
        else:
            assert set(got).issubset(set(full[q])), (
                f"{name} q={q}: got not subset of full")
    nq = sum(1 for q in range(m) if accepted.get(q, []))
    print("=" * 60)
    print(f"[CASE] {name}")
    print(f"  input:  x{_shp(c['x'])} {_dt(c['x'])}, "
          f"y{_shp(c['y'])} {_dt(c['y'])}, r={c['r']}, K={K}, "
          f"batch={_batch_str(c['batch_x'], c['batch_y'])}")
    print(f"  output: edge_index{_shp(edge)} int64, E={edge.shape[1]}")
    print(f"  精度:   set-equivalent vs CPU torch_cluster (gt_edge) "
          f"-> PASS ({nq}/{m} queries)")
    print("=" * 60)


def _run_case(name, c, dev):
    x = c["x"].to(dev)
    y = c["y"].to(dev)
    r = c["r"]
    K = c["max_num_neighbors"]
    if c["batch_x"] is not None:
        bx = c["batch_x"].to(dev)
        by = c["batch_y"].to(dev)
    else:
        bx = by = None

    edge = radius(x, y, r, bx, by, K, ignore_same_index=c["ignore_same_index"])
    _check_edges(edge, c, name)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gt_dir", default="gt_data")
    ap.add_argument("--dtypes", default="float32,float16,bfloat16",
                    help="dtypes to validate on NPU (skip float64 - that is "
                         "the CPU-fallback path validated separately)")
    args = ap.parse_args()

    dev = _device()
    gt_dir = Path(args.gt_dir)
    wanted = {d.strip() for d in args.dtypes.split(",") if d.strip()}
    files = [f for f in sorted(gt_dir.glob("*.pt"))
             if any(f.stem.endswith(f"__{d}") for d in wanted)]
    assert files, f"no GT files for dtypes {wanted} in {gt_dir}"

    n_pass = 0
    for f in files:
        c = torch.load(f, map_location="cpu", weights_only=False)
        name = f.stem
        if name in ("tc07_empty__float32",
                    "tc07_empty__float16",
                    "tc07_empty__bfloat16"):
            # empty input: NPU Python layer returns [2,0]
            x = c["x"].to(dev)
            y = c["y"].to(dev)
            edge = radius(x, y, c["r"], None, None, c["max_num_neighbors"])
            assert edge.shape == (2, 0), f"{name}: {edge.shape}"
            assert edge.dtype == torch.long
            print("=" * 60)
            print(f"[CASE] {name}")
            print(f"  input:  x{_shp(c['x'])} {_dt(c['x'])}, "
                  f"y{_shp(c['y'])} {_dt(c['y'])}, r={c['r']}, "
                  f"K={c['max_num_neighbors']}, batch=None")
            print("  output: [2,0] LongTensor (empty input)")
            print("  精度:   PASS (empty input -> empty edge_index)")
            print("=" * 60)
            n_pass += 1
            continue

        if name.startswith("tc05_graph__"):
            # radius_graph loop/flow reconstruction (loop=False here)
            x = c["x"].to(dev)
            r = c["r"]
            K = c["max_num_neighbors"]
            full = c["gt_full"]  # ignore_same_index=True (loop=False)
            for flow in ("source_to_target", "target_to_source"):
                edge = radius_graph(x, r, loop=False, max_num_neighbors=K,
                                    flow=flow)
                edge = edge.cpu()
                pairs = set(zip(edge[0].tolist(), edge[1].tolist()))
                if flow == "source_to_target":
                    expected = {(i, q) for q, ns in enumerate(full) for i in ns}
                else:
                    expected = {(q, i) for q, ns in enumerate(full) for i in ns}
                assert pairs == expected, (
                    f"{name} flow={flow}: pairs mismatch "
                    f"({len(pairs)} vs {len(expected)})")
                print("=" * 60)
                print(f"[CASE] {name} (radius_graph)")
                print(f"  input:  x{_shp(c['x'])} {_dt(c['x'])}, r={r}, "
                      f"K={K}, batch=None, loop=False, flow={flow}")
                print(f"  output: edge_index[2,{len(pairs)}] int64, "
                      f"E={len(pairs)}")
                print(f"  精度:   pair-exact vs CPU radius_graph (gt_edge) "
                      f"-> PASS (loop=False flow={flow})")
                print("=" * 60)
            n_pass += 1
            continue

        _run_case(name, c, dev)
        n_pass += 1

    print(f"\nNPU_VALIDATION_OK: {n_pass} cases passed")
    print(_env_summary(dev))


if __name__ == "__main__":
    main()
