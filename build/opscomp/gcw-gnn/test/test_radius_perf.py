"""
Copyright (c) 2026 Huawei Technologies Co., Ltd.
This program is free software, you can redistribute it and/or modify it under the terms and conditions of
CANN Open Software License Agreement Version 2.0 (the "License").
Please refer to the License for details. You may not use this file except in compliance with the License.
THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
See LICENSE in the root of the software repository for the full text of the License.

radius 性能测试骨架（对照任务书 §7 性能要求）：
- 5 组基准场景：随机 3D 点云 radius_graph 建图；
- 要求 NPU 耗时 ≤ A100 基准 / 0.6（即 ≥ 0.6 倍标杆性能）；
- 数值为任务书给出的 A100（GPU）实测基准，NPU 侧数值待阶段二实测填实。
"""

import time

import pytest
import torch

import ops_gnn

# (点数 N, 搜索半径 r, A100 fp32 基准耗时 ms) —— 任务书 §7 表格
BENCHMARKS = [
    (8192, 0.8, 2.118),
    (16384, 0.5, 3.916),
    (32768, 0.3, 8.446),
    (65536, 0.2, 20.830),
    (65536, 0.3, 20.902),
]

PERF_FACTOR = 0.6   # 性能要求：≥ 0.6 倍标杆性能
REPEAT = 5          # 计时次数，取中位数


@pytest.mark.skipif(not torch.npu.is_available(), reason="NPU is not available")
@pytest.mark.parametrize('n, r, ref_ms', BENCHMARKS)
def test_radius_perf_benchmark(n, r, ref_ms):
    """随机 3D 点云 radius_graph 性能基准"""
    torch.npu.set_device(4)  # 仓库惯例：显式指定测试卡
    torch.manual_seed(42)
    x = torch.rand(n, 3, dtype=torch.float32, device='npu')

    # warmup（触发 kernel 加载与内存分配）
    ops_gnn.radius_graph(x, r, loop=False)
    torch.npu.synchronize()

    times = []
    for _ in range(REPEAT):
        torch.npu.synchronize()
        t0 = time.perf_counter()
        ops_gnn.radius_graph(x, r, loop=False)
        torch.npu.synchronize()
        times.append((time.perf_counter() - t0) * 1000.0)

    median = sorted(times)[len(times) // 2]
    limit = ref_ms / PERF_FACTOR
    print(f"radius_graph N={n} r={r}: NPU {median:.3f}ms (A100 基准 {ref_ms}ms, "
          f"0.6x 上限 {limit:.3f}ms)")
    assert median <= limit, \
        f"N={n} r={r}: NPU {median:.3f}ms 超过 0.6x 标杆性能上限 {limit:.3f}ms"
