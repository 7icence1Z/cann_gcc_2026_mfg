"""
Copyright (c) 2026 Huawei Technologies Co., Ltd.
This program is free software, you can redistribute it and/or modify it under the terms and conditions of
CANN Open Software License Agreement Version 2.0 (the "License").
Please refer to the License for details. You may not use this file except in compliance with the License.
THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
See LICENSE in the root of the software repository for the full text of the License.

radius / radius_graph 单元测试（TC-01 ~ TC-09，对照 8月社区任务任务书）。

说明：
- "CPU float64 兜底路径"类用例（TC-01~TC-07 的 CPU 变体）仅依赖 ops_gnn 可导入，
  可在无 NPU 环境离线运行（float64 输入自动走 Python 层 CPU 兜底实现）；
- NPU 用例（TC-01~TC-09 的 NPU 变体、TC-08、TC-09）在无 NPU 环境下自动跳过，
  待阶段二（Ascend 950PR 环境）执行。
"""

import pytest
import torch

import ops_gnn

# ---------------------------------------------------------------------------
# 测试辅助函数（与 torch_cluster test/test_radius.py 保持一致）
# ---------------------------------------------------------------------------


def to_set(edge_index):
    return set([(i, j) for i, j in edge_index.t().tolist()])


def to_degree(edge_index):
    _, counts = torch.unique(edge_index[1], return_counts=True)
    return counts.tolist()


def to_batch(nodes):
    return [int(i / 4) for i in nodes]


def radius_cpu_reference(x, y, r, batch_x=None, batch_y=None,
                         max_num_neighbors=32, ignore_same_index=False):
    """纯 PyTorch CPU 暴力参考实现（对拍真值）。

    语义与参考实现一致：
    - 欧氏平方距离 ``||x - y||^2 < r^2``（严格小于）；
    - 仅在同一 batch 内搜索（batch 须 sorted）；
    - 每个查询点最多 ``max_num_neighbors`` 个邻居，按 x 升序截断（确定性）；
    - ``ignore_same_index=True`` 时跳过 ``j == i`` 的点对。
    """
    x = x.view(-1, 1) if x.dim() == 1 else x
    y = y.view(-1, 1) if y.dim() == 1 else y
    n, m = x.size(0), y.size(0)
    if batch_x is None:
        batch_x = torch.zeros(n, dtype=torch.long)
    if batch_y is None:
        batch_y = torch.zeros(m, dtype=torch.long)
    rows, cols = [], []
    r2 = r * r
    for i in range(m):
        b = int(batch_y[i].item())
        xj = (batch_x == b).nonzero().flatten()
        if xj.numel() == 0:
            continue
        diff = x[xj] - y[i].unsqueeze(0)
        dist2 = (diff * diff).sum(-1)
        hit = xj[dist2 < r2]
        cnt = 0
        for j in hit.tolist():
            if ignore_same_index and j == i:
                continue
            rows.append(i)
            cols.append(j)
            cnt += 1
            if cnt >= max_num_neighbors:
                break
    return torch.stack([torch.tensor(rows, dtype=torch.long),
                        torch.tensor(cols, dtype=torch.long)], dim=0)


def _npu(t):
    return t.to('npu') if t is not None else None


# ---------------------------------------------------------------------------
# 离线可运行：CPU float64 兜底路径（TC-01 ~ TC-07）
# ---------------------------------------------------------------------------


def test_radius_basic_cpu_fallback():
    """TC-01 基础 radius（CPU float64 兜底路径，对照官方 test_radius 用例集合）"""
    x = torch.tensor([[-1, -1], [-1, 1], [1, 1], [1, -1],
                      [-1, -1], [-1, 1], [1, 1], [1, -1]], dtype=torch.float64)
    y = torch.tensor([[0, 0], [0, 1]], dtype=torch.float64)
    batch_x = torch.tensor([0, 0, 0, 0, 1, 1, 1, 1], dtype=torch.long)
    batch_y = torch.tensor([0, 1], dtype=torch.long)

    # 无 batch：y=0 命中 8 点取前 4；y=1 命中 {1,2,5,6}
    edge_index = ops_gnn.radius(x, y, 2, max_num_neighbors=4)
    assert to_set(edge_index) == {(0, 0), (0, 1), (0, 2), (0, 3), (1, 1), (1, 2), (1, 5), (1, 6)}

    # batch 内搜索
    edge_index = ops_gnn.radius(x, y, 2, batch_x, batch_y, max_num_neighbors=4)
    assert to_set(edge_index) == {(0, 0), (0, 1), (0, 2), (0, 3), (1, 5), (1, 6)}

    # 跳过 batch（batch 编号 0, 2）
    batch_x2 = torch.tensor([0, 0, 0, 0, 2, 2, 2, 2], dtype=torch.long)
    batch_y2 = torch.tensor([0, 2], dtype=torch.long)
    edge_index = ops_gnn.radius(x, y, 2, batch_x2, batch_y2, max_num_neighbors=4)
    assert to_set(edge_index) == {(0, 0), (0, 1), (0, 2), (0, 3), (1, 5), (1, 6)}


def test_radius_jit_script_cpu_fallback():
    """TC-01 补充：torch.jit.script(radius) / (radius_graph)（CPU float64 路径）"""
    x = torch.tensor([[-1, -1], [-1, 1], [1, 1], [1, -1],
                      [-1, -1], [-1, 1], [1, 1], [1, -1]], dtype=torch.float64)
    y = torch.tensor([[0, 0], [0, 1]], dtype=torch.float64)

    jit = torch.jit.script(ops_gnn.radius)
    edge_index = jit(x, y, 2, max_num_neighbors=4)
    assert to_set(edge_index) == {(0, 0), (0, 1), (0, 2), (0, 3), (1, 1), (1, 2), (1, 5), (1, 6)}

    x4 = torch.tensor([[-1, -1], [-1, 1], [1, 1], [1, -1]], dtype=torch.float64)
    jit_graph = torch.jit.script(ops_gnn.radius_graph)
    edge_index = jit_graph(x4, 2.5, flow='source_to_target')
    assert to_set(edge_index) == {(1, 0), (3, 0), (0, 1), (2, 1), (1, 2), (3, 2), (0, 3), (2, 3)}


def test_radius_batch_cpu_fallback():
    """TC-02 batch（随机多 batch，与 CPU 参考对拍）"""
    torch.manual_seed(0)
    sizes = [5, 7, 4]
    x = torch.cat([torch.randn(s, 3, dtype=torch.float64) for s in sizes])
    y = torch.cat([torch.randn(s, 3, dtype=torch.float64) for s in sizes])
    batch = torch.cat([torch.full((s,), i, dtype=torch.long) for i, s in enumerate(sizes)])
    batch_x, batch_y = batch, batch

    edge_index = ops_gnn.radius(x, y, 0.8, batch_x, batch_y, max_num_neighbors=10)
    truth = radius_cpu_reference(x, y, 0.8, batch_x, batch_y, max_num_neighbors=10)
    assert to_set(edge_index) == to_set(truth)


def test_radius_max_neighbors_cpu_fallback():
    """TC-03 max_num_neighbors 截断（大半径全连接，逐查询点度数 == max）"""
    torch.manual_seed(0)
    x = torch.randn(64, 3, dtype=torch.float64)
    y = torch.randn(64, 3, dtype=torch.float64)

    edge_index = ops_gnn.radius(x, y, 10.0, max_num_neighbors=5)
    truth = radius_cpu_reference(x, y, 10.0, max_num_neighbors=5)
    assert to_set(edge_index) == to_set(truth)
    # 每个查询点恰好截断为 5 个邻居
    _, degrees = torch.unique(edge_index[0], return_counts=True)
    assert set(degrees.tolist()) == {5}


def test_radius_ignore_same_index_cpu_fallback():
    """TC-04 ignore_same_index"""
    torch.manual_seed(0)
    x = torch.randn(16, 2, dtype=torch.float64)

    edge_index = ops_gnn.radius(x, x, 5.0, ignore_same_index=False, max_num_neighbors=16)
    truth = radius_cpu_reference(x, x, 5.0, ignore_same_index=False, max_num_neighbors=16)
    assert to_set(edge_index) == to_set(truth)
    assert all((i, i) in to_set(edge_index) for i in range(16))

    edge_index = ops_gnn.radius(x, x, 5.0, ignore_same_index=True, max_num_neighbors=16)
    truth = radius_cpu_reference(x, x, 5.0, ignore_same_index=True, max_num_neighbors=16)
    assert to_set(edge_index) == to_set(truth)
    assert all((i, i) not in to_set(edge_index) for i in range(16))


def test_radius_graph_cpu_fallback():
    """TC-05 radius_graph loop/flow（对照官方用例边集）"""
    x = torch.tensor([[-1, -1], [-1, 1], [1, 1], [1, -1]], dtype=torch.float64)

    # target_to_source：edge_index 保持 radius 输出（y 索引在前）
    edge_index = ops_gnn.radius_graph(x, 2.5, flow='target_to_source')
    assert to_set(edge_index) == {(0, 1), (0, 3), (1, 0), (1, 2), (2, 1), (2, 3), (3, 0), (3, 2)}

    # source_to_target：交换行列
    edge_index = ops_gnn.radius_graph(x, 2.5, flow='source_to_target')
    assert to_set(edge_index) == {(1, 0), (3, 0), (0, 1), (2, 1), (1, 2), (3, 2), (0, 3), (2, 3)}

    # loop=True：包含自环
    edge_index = ops_gnn.radius_graph(x, 3.0, loop=True)
    s = to_set(edge_index)
    assert all((i, i) in s for i in range(4))

    # loop=False（默认）：无自环
    edge_index = ops_gnn.radius_graph(x, 3.0, loop=False)
    s = to_set(edge_index)
    assert all((i, i) not in s for i in range(4))


def test_radius_float64_bitwise_cpu_fallback():
    """TC-06 float64 L2 路径：结果与 CPU 参考 bit-wise 一致（含顺序）"""
    torch.manual_seed(0)
    x = torch.randn(32, 3, dtype=torch.float64)
    y = torch.randn(32, 3, dtype=torch.float64)
    edge_index = ops_gnn.radius(x, y, 0.7, max_num_neighbors=8)
    truth = radius_cpu_reference(x, y, 0.7, max_num_neighbors=8)
    assert torch.equal(edge_index, truth)


def test_radius_empty():
    """TC-07 空输入：返回 [2, 0] LongTensor"""
    x = torch.randn(0, 3)
    y = torch.randn(5, 3)
    edge_index = ops_gnn.radius(x, y, 1.0)
    assert edge_index.shape == (2, 0)
    assert edge_index.dtype == torch.long
    edge_index = ops_gnn.radius(y, x, 1.0)
    assert edge_index.shape == (2, 0)
    edge_index = ops_gnn.radius_graph(x, 1.0)
    assert edge_index.shape == (2, 0)


# ---------------------------------------------------------------------------
# NPU 用例（TC-01 ~ TC-09；无 NPU 环境自动跳过）
# ---------------------------------------------------------------------------


@pytest.mark.skipif(not torch.npu.is_available(), reason="NPU is not available")
def test_radius_basic_npu():
    """TC-01 基础 radius（NPU，对照官方 test_radius 用例集合）"""
    x = torch.tensor([[-1, -1], [-1, 1], [1, 1], [1, -1],
                      [-1, -1], [-1, 1], [1, 1], [1, -1]], dtype=torch.float32)
    y = torch.tensor([[0, 0], [0, 1]], dtype=torch.float32)
    batch_x = torch.tensor([0, 0, 0, 0, 1, 1, 1, 1], dtype=torch.long)
    batch_y = torch.tensor([0, 1], dtype=torch.long)

    edge_index = ops_gnn.radius(_npu(x), _npu(y), 2, max_num_neighbors=4).cpu()
    assert to_set(edge_index) == {(0, 0), (0, 1), (0, 2), (0, 3), (1, 1), (1, 2), (1, 5), (1, 6)}

    edge_index = ops_gnn.radius(_npu(x), _npu(y), 2, _npu(batch_x), _npu(batch_y),
                                max_num_neighbors=4).cpu()
    assert to_set(edge_index) == {(0, 0), (0, 1), (0, 2), (0, 3), (1, 5), (1, 6)}


@pytest.mark.skipif(not torch.npu.is_available(), reason="NPU is not available")
def test_radius_batch_npu():
    """TC-02 batch（NPU 随机多 batch，与 CPU 参考集合对拍）"""
    torch.manual_seed(0)
    sizes = [16, 24, 20]
    x = torch.cat([torch.randn(s, 3) for s in sizes])
    y = torch.cat([torch.randn(s, 3) for s in sizes])
    batch = torch.cat([torch.full((s,), i, dtype=torch.long) for i, s in enumerate(sizes)])
    r, maxk = 0.8, 8

    edge_index = ops_gnn.radius(_npu(x), _npu(y), r, _npu(batch), _npu(batch),
                                max_num_neighbors=maxk).cpu()
    truth = radius_cpu_reference(x, y, r, batch, batch, max_num_neighbors=maxk)
    assert to_set(edge_index) == to_set(truth)


@pytest.mark.skipif(not torch.npu.is_available(), reason="NPU is not available")
def test_radius_max_neighbors_npu():
    """TC-03 max_num_neighbors 截断（NPU 全连接）"""
    torch.manual_seed(0)
    x = torch.randn(128, 3)
    y = torch.randn(128, 3)
    r, maxk = 10.0, 6

    edge_index = ops_gnn.radius(_npu(x), _npu(y), r, max_num_neighbors=maxk).cpu()
    _, degrees = torch.unique(edge_index[0], return_counts=True)
    assert set(degrees.tolist()) == {maxk}


@pytest.mark.skipif(not torch.npu.is_available(), reason="NPU is not available")
def test_radius_ignore_same_index_npu():
    """TC-04 ignore_same_index（NPU）"""
    torch.manual_seed(0)
    x = torch.randn(32, 2)

    edge_index = ops_gnn.radius(_npu(x), _npu(x), 5.0, ignore_same_index=True,
                                max_num_neighbors=32).cpu()
    s = to_set(edge_index)
    assert all((i, i) not in s for i in range(32))
    edge_index = ops_gnn.radius(_npu(x), _npu(x), 5.0, ignore_same_index=False,
                                max_num_neighbors=32).cpu()
    s = to_set(edge_index)
    assert all((i, i) in s for i in range(32))


@pytest.mark.skipif(not torch.npu.is_available(), reason="NPU is not available")
def test_radius_graph_npu():
    """TC-05 radius_graph loop/flow（NPU）"""
    x = torch.tensor([[-1, -1], [-1, 1], [1, 1], [1, -1]], dtype=torch.float32)

    edge_index = ops_gnn.radius_graph(_npu(x), 2.5, flow='target_to_source').cpu()
    assert to_set(edge_index) == {(0, 1), (0, 3), (1, 0), (1, 2), (2, 1), (2, 3), (3, 0), (3, 2)}

    edge_index = ops_gnn.radius_graph(_npu(x), 2.5, flow='source_to_target').cpu()
    assert to_set(edge_index) == {(1, 0), (3, 0), (0, 1), (2, 1), (1, 2), (3, 2), (0, 3), (2, 3)}

    # 官方补充：max_num_neighbors=1 时每个点度数为 1
    x8 = torch.tensor([[-1, -1], [-1, 1], [1, 1], [1, -1],
                       [-1, -1], [-1, 1], [1, 1], [1, -1]], dtype=torch.float32)
    batch = torch.tensor([0, 0, 0, 0, 1, 1, 1, 1], dtype=torch.long)
    edge_index = ops_gnn.radius_graph(_npu(x8), 100, batch=_npu(batch),
                                      flow='source_to_target', max_num_neighbors=1).cpu()
    assert set(to_degree(edge_index)) == {1}
    assert to_batch(edge_index[0]) == batch.tolist()


@pytest.mark.skipif(not torch.npu.is_available(), reason="NPU is not available")
@pytest.mark.parametrize('dtype', [torch.float16, torch.bfloat16, torch.float32])
def test_radius_dtypes_npu(dtype):
    """TC-08 dtype 遍历（NPU fp16/bf16/fp32，官方精确值用例无边界敏感）"""
    x = torch.tensor([[-1, -1], [-1, 1], [1, 1], [1, -1],
                      [-1, -1], [-1, 1], [1, 1], [1, -1]], dtype=dtype)
    y = torch.tensor([[0, 0], [0, 1]], dtype=dtype)
    batch_x = torch.tensor([0, 0, 0, 0, 1, 1, 1, 1], dtype=torch.long)
    batch_y = torch.tensor([0, 1], dtype=torch.long)

    edge_index = ops_gnn.radius(_npu(x), _npu(y), 2, max_num_neighbors=4).cpu()
    assert to_set(edge_index) == {(0, 0), (0, 1), (0, 2), (0, 3), (1, 1), (1, 2), (1, 5), (1, 6)}

    edge_index = ops_gnn.radius(_npu(x), _npu(y), 2, _npu(batch_x), _npu(batch_y),
                                max_num_neighbors=4).cpu()
    assert to_set(edge_index) == {(0, 0), (0, 1), (0, 2), (0, 3), (1, 5), (1, 6)}


@pytest.mark.skipif(not torch.npu.is_available(), reason="NPU is not available")
def test_radius_over_limit_npu():
    """TC-09 超限场景：确定性 + 半径/batch/度数约束（随机数据）"""
    torch.manual_seed(1)
    x = torch.randn(256, 3)
    y = torch.randn(256, 3)
    r, maxk = 1.0, 8  # 高密度：大量查询命中数 > maxk

    edge_index = ops_gnn.radius(_npu(x), _npu(y), r, max_num_neighbors=maxk).cpu()
    edge_index2 = ops_gnn.radius(_npu(x), _npu(y), r, max_num_neighbors=maxk).cpu()
    assert torch.equal(edge_index, edge_index2)  # 确定性截断：两次调用结果一致

    # 每查询点度数不超过 maxk
    _, degrees = torch.unique(edge_index[0], return_counts=True)
    assert int(degrees.max()) <= maxk
    # 无重复边
    assert len(set(edge_index.t().tolist())) == edge_index.size(1)
    # 所有边满足严格 < r² 且为有效索引
    diff = x[edge_index[1]] - y[edge_index[0]]
    dist2 = (diff * diff).sum(-1)
    assert bool((dist2 < r * r).all())
    assert edge_index.ge(0).all()
