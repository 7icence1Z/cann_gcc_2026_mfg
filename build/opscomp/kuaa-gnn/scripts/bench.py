# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.

"""G8: Performance benchmark for the NPU radius operator.

Measures end-to-end `radius(x, x, r)` latency for the official benchmark
matrix (random 3D coordinates, N in {8K,16K,32K,64K}, r per task doc) and
compares against the A100 baseline / 0.6 budget:

    budget_ms = A100_ms / 0.6   (i.e. NPU must be <= 1.6667x A100)

| N     | r   | fp32 A100 | fp16 A100 | fp32 budget | fp16 budget |
|-------|-----|-----------|-----------|-------------|-------------|
| 8K    | 0.8 | 2.118     | 2.269     | 3.530       | 3.782       |
| 16K   | 0.5 | 3.916     | 4.424     | 6.527       | 7.373       |
| 32K   | 0.3 | 8.446     | 10.082    | 14.077      | 16.803      |
| 64K   | 0.2 | 20.830    | 28.418    | 34.717      | 47.363      |
| 64K   | 0.3 | 20.902    | 28.470    | 34.837      | 47.450      |

Method: warmup 20, then 100 timed iterations, MEAN reported via perf_counter
(matching the official self_test_case run_benchmark.py). The op is
host-synchronous (aclrtSynchronizeStream inside), so the sync brackets the full
latency including host-side grid build + H2D copies.
"""

import argparse
import os
import sys
import time

import torch
import torch_npu  # noqa: F401

from ops_gnn import radius

MATRIX = [
    # (n, r, fp32_a100_ms, fp16_a100_ms)
    (8192, 0.8, 2.118, 2.269),
    (16384, 0.5, 3.916, 4.424),
    (32768, 0.3, 8.446, 10.082),
    (65536, 0.2, 20.830, 28.418),
    (65536, 0.3, 20.902, 28.470),
]


def _device():
    count = torch.npu.device_count()
    dev = int(os.environ.get("OPS_GNN_NPU_DEVICE", "0"))
    torch.npu.set_device(min(dev, count - 1))
    return f"npu:{min(dev, count - 1)}"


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


def bench_one(x, r, k, warmup=20, iters=100):
    """Return mean latency in ms for radius(x, x, r), matching the official
    run_benchmark.py methodology (perf_counter, warmup20, iters100, mean)."""
    # warmup
    for _ in range(warmup):
        _ = radius(x, x, r, max_num_neighbors=k)
    torch.npu.synchronize()

    times = []
    t0 = time.perf_counter()
    for _ in range(iters):
        _ = radius(x, x, r, max_num_neighbors=k)
    torch.npu.synchronize()
    total_ms = (time.perf_counter() - t0) * 1e3
    return total_ms / iters


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--iters", type=int, default=100)
    ap.add_argument("--warmup", type=int, default=20)
    ap.add_argument("--dtypes", default="float32,float16",
                    help="comma-separated dtypes to bench")
    ap.add_argument("--quick", action="store_true",
                    help="single row (N=8K) sanity run")
    args = ap.parse_args()

    dev = _device()
    dtype_names = [d.strip() for d in args.dtypes.split(",") if d.strip()]

    print("=" * 70)
    print("BENCH: radius(x, x, r) | random 3D coords x[N,3] | "
          f"K=32 | warmup={args.warmup} | iters={args.iters}")
    print(_env_summary(dev))
    print("=" * 70)
    print(f"{'N':>7} {'r':>5} {'dtype':>8} {'mean_ms':>10} "
          f"{'budget_ms':>10} {'ratio':>7} {'verdict':>8}")
    print("-" * 70)

    n_fail = 0
    n_total = 0
    rows = MATRIX[:1] if args.quick else MATRIX

    for n, r, a100_fp32, a100_fp16 in rows:
        for dtype_name in dtype_names:
            dt = {"float32": torch.float32, "float16": torch.float16}[dtype_name]
            a100 = a100_fp32 if dtype_name == "float32" else a100_fp16
            budget = a100 / 0.6
            torch.manual_seed(0)
            # Official benchmark (self_test_case/ops-gnn run_benchmark.py) uses
            # torch.randn (standard normal) for "random 3D coordinates". Use the
            # same distribution so our numbers are comparable to the A100 table.
            x = torch.randn(n, 3, dtype=dt, device=dev)
            med = bench_one(x, r, 32, warmup=args.warmup, iters=args.iters)
            ratio = med / budget
            verdict = "PASS" if med <= budget else "FAIL"
            n_total += 1
            if med > budget:
                n_fail += 1
            print(f"{n:>7} {r:>5} {dtype_name:>8} {med:>10.3f} "
                  f"{budget:>10.3f} {ratio:>7.2f} {verdict:>8}")

    print("-" * 70)
    print(f"BENCH_RESULT: {n_total - n_fail}/{n_total} rows within budget")
    sys.exit(1 if n_fail else 0)


if __name__ == "__main__":
    main()
