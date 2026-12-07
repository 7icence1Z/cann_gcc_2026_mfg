"""
Copyright (c) 2026 Huawei Technologies Co., Ltd.
This program is free software, you can redistribute it and/or modify it under the terms and conditions of
CANN Open Software License Agreement Version 2.0 (the "License").
Please refer to the License for details. You may not use this file except in compliance with the License.
THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
See LICENSE in the root of the software repository for the full text of the License.
"""

import os
from collections import defaultdict

import pytest
import torch

try:
    import torch_npu  # noqa: F401
except ImportError:
    torch_npu = None

from ops_gnn import radius, radius_graph


def _device():
    if torch_npu is None or not torch.npu.is_available():
        pytest.skip("NPU is not available")
    count = torch.npu.device_count()
    dev_id = min(int(os.environ.get("OPS_GNN_NPU_DEVICE", "4")), count - 1)
    torch.npu.set_device(dev_id)
    return f"npu:{dev_id}"


@pytest.fixture(scope="module")
def device():
    return _device()


def _full_neighbors(x, y, r, batch_x, batch_y, ignore_same_index):
    x = x.view(-1, 1) if x.dim() == 1 else x
    y = y.view(-1, 1) if y.dim() == 1 else y
    n, m, f = x.shape[0], y.shape[0], x.shape[1]
    bx = torch.zeros(n, dtype=torch.long) if batch_x is None else batch_x
    by = torch.zeros(m, dtype=torch.long) if batch_y is None else batch_y
    full = [[] for _ in range(m)]
    r2 = float(r) * float(r)
    for q in range(m):
        idx = torch.arange(n, dtype=torch.long)
        mask = bx == by[q].item()
        if ignore_same_index:
            mask = mask & (idx != q)
        if mask.sum().item() == 0:
            continue
        valid_idx = torch.nonzero(mask).flatten()
        diff = x[valid_idx].double() - y[q].double()
        dist2 = (diff * diff).sum(dim=-1)
        full[q] = valid_idx[dist2 <= r2].tolist()
    return full


def _check_edges(edge, x, y, r, batch_x, batch_y, max_num_neighbors,
                 ignore_same_index):
    edge = edge.cpu()
    assert edge.dtype == torch.long
    assert edge.shape[0] == 2
    x = x.cpu()
    y = y.cpu()
    bx = None if batch_x is None else batch_x.cpu()
    by = None if batch_y is None else batch_y.cpu()
    full = _full_neighbors(x, y, r, bx, by, ignore_same_index)
    accepted = defaultdict(list)
    for q, i in zip(edge[0].tolist(), edge[1].tolist()):
        accepted[q].append(i)
    m = y.shape[0]
    for q in range(m):
        got = sorted(set(accepted.get(q, [])))
        assert len(got) == len(accepted.get(q, []))
        assert len(got) <= max_num_neighbors
        assert len(got) == min(len(full[q]), max_num_neighbors)
        if len(full[q]) <= max_num_neighbors:
            assert set(got) == set(full[q])
        else:
            assert set(got).issubset(set(full[q]))


def test_basic_radius(device):
    x = torch.tensor(
        [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [10.0, 0.0, 0.0], [11.0, 0.0, 0.0]],
        device=device,
    )
    y = x.clone()
    edge = radius(x, y, 1.5, max_num_neighbors=4)
    _check_edges(edge, x, y, 1.5, None, None, 4, False)


def test_batch_radius(device):
    x = torch.tensor(
        [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [10.0, 0.0, 0.0], [11.0, 0.0, 0.0]],
        device=device,
    )
    y = torch.tensor([[0.0, 0.0, 0.0], [10.0, 0.0, 0.0]], device=device)
    batch_x = torch.tensor([0, 0, 1, 1], device=device)
    batch_y = torch.tensor([0, 1], device=device)
    edge = radius(x, y, 1.5, batch_x, batch_y, max_num_neighbors=4)
    _check_edges(edge, x, y, 1.5, batch_x, batch_y, 4, False)


def test_max_num_neighbors_truncation(device):
    torch.manual_seed(7)
    x = torch.rand(128, 3, device=device)
    y = torch.tensor([[0.5, 0.5, 0.5]], device=device)
    edge = radius(x, y, 0.6, max_num_neighbors=5)
    _check_edges(edge, x, y, 0.6, None, None, 5, False)
    # Exact-order assertion matching the official test_radius.py (torch.equal):
    # the kernel must emit neighbors in x-index ascending order, identical to the
    # CPU reference's scan order. Catches any cell-major ordering regression that
    # set-equivalence in _check_edges would miss.
    full = _full_neighbors(x.cpu(), y.cpu(), 0.6, None, None, False)
    exp_row = []
    exp_col = []
    for q, nb in enumerate(full):
        for i in nb[:5]:
            exp_row.append(q)
            exp_col.append(i)
    expected = torch.tensor([exp_row, exp_col], dtype=torch.long)
    assert torch.equal(edge.cpu(), expected), \
        "radius truncation output must be exact x-index ascending order" 


def test_ignore_same_index(device):
    x = torch.tensor(
        [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [10.0, 0.0, 0.0], [11.0, 0.0, 0.0]],
        device=device,
    )
    y = x.clone()
    edge = radius(x, y, 1.5, max_num_neighbors=4, ignore_same_index=True)
    _check_edges(edge, x, y, 1.5, None, None, 4, True)


def test_radius_graph_loop_flow(device):
    x = torch.tensor(
        [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [10.0, 0.0, 0.0], [11.0, 0.0, 0.0]],
        device=device,
    )

    edge = radius_graph(x, 1.5, loop=False, max_num_neighbors=4,
                        flow="source_to_target")
    row, col = edge[0].tolist(), edge[1].tolist()
    full = _full_neighbors(x.cpu(), x.cpu(), 1.5, None, None, True)
    expected = set()
    for q, neighbors in enumerate(full):
        for i in neighbors:
            expected.add((i, q))  # source_to_target swaps radius rows
    assert set(zip(row, col)) == expected

    edge_t = radius_graph(x, 1.5, loop=False, max_num_neighbors=4,
                          flow="target_to_source")
    row_t, col_t = edge_t[0].tolist(), edge_t[1].tolist()
    expected_t = {(q, i) for q, neighbors in enumerate(full) for i in neighbors}
    assert set(zip(row_t, col_t)) == expected_t

    edge_loop = radius_graph(x, 1.5, loop=True, max_num_neighbors=4,
                             flow="source_to_target")
    row_l, col_l = edge_loop[0].tolist(), edge_loop[1].tolist()
    full_loop = _full_neighbors(x.cpu(), x.cpu(), 1.5, None, None, False)
    expected_loop = set()
    for q, neighbors in enumerate(full_loop):
        for i in neighbors:
            expected_loop.add((i, q))
    assert set(zip(row_l, col_l)) == expected_loop


def test_empty_input(device):
    x = torch.empty(0, 3, device=device)
    y = torch.empty(0, 3, device=device)
    edge = radius(x, y, 1.0)
    assert edge.shape == (2, 0)
    assert edge.dtype == torch.long
    assert edge.device.type == "npu"

    x2 = torch.rand(4, 3, device=device)
    edge2 = radius(x2, torch.empty(0, 3, device=device), 1.0)
    assert edge2.shape == (2, 0)


def test_1d_input(device):
    x = torch.tensor([0.0, 1.0, 10.0, 11.0], device=device)
    y = torch.tensor([0.0, 10.0], device=device)
    edge = radius(x, y, 1.5, max_num_neighbors=4)
    _check_edges(edge, x.view(-1, 1), y.view(-1, 1), 1.5, None, None, 4, False)


def test_grid_path_random(device):
    # n=m=64 -> the host builds the CSR grid (grid requires n>=8 and m>=8);
    # validates compressed-cell binary search against the brute-force oracle.
    torch.manual_seed(11)
    x = torch.rand(64, 3, device=device)
    y = torch.rand(64, 3, device=device)
    edge = radius(x, y, 0.35, max_num_neighbors=64)
    _check_edges(edge, x, y, 0.35, None, None, 64, False)


def test_grid_path_batched(device):
    # 3 sorted batches in the SAME coordinate range: a batch-isolation break
    # in the cell key would surface as cross-batch neighbors within r.
    torch.manual_seed(13)
    x = torch.rand(96, 3, device=device)
    y = torch.rand(96, 3, device=device)
    batch_x = torch.repeat_interleave(torch.arange(3, device=device), 32)
    batch_y = batch_x.clone()
    edge = radius(x, y, 0.4, batch_x, batch_y, max_num_neighbors=32)
    _check_edges(edge, x, y, 0.4, batch_x, batch_y, 32, False)


def test_grid_path_truncation(device):
    # Dense queries in a crowded region: every query overflows K=7, so the
    # FCFS truncation path fires under the grid kernel (subset equivalence).
    torch.manual_seed(19)
    x = torch.rand(256, 3, device=device)
    y = torch.rand(64, 3, device=device) * 0.2 + 0.4
    edge = radius(x, y, 0.9, max_num_neighbors=7)
    _check_edges(edge, x, y, 0.9, None, None, 7, False)


def test_grid_path_ignore_same_index(device):
    torch.manual_seed(17)
    x = torch.rand(96, 3, device=device)
    edge = radius(x, x, 0.4, max_num_neighbors=96, ignore_same_index=True)
    _check_edges(edge, x, x, 0.4, None, None, 96, True)


@pytest.mark.parametrize("dtype", [torch.float32, torch.float16, torch.bfloat16])
def test_dtypes(device, dtype):
    x = torch.tensor(
        [
            [0.0, 0.0, 0.0],
            [0.5, 0.0, 0.0],
            [1.0, 0.0, 0.0],
            [0.0, 0.5, 0.0],
            [0.0, 0.0, 0.5],
            [2.0, 2.0, 2.0],
        ],
        device=device,
        dtype=dtype,
    )
    y = x.clone()
    edge = radius(x, y, 0.75, max_num_neighbors=10)
    _check_edges(edge, x, y, 0.75, None, None, 10, False)


def test_float64_cpu_fallback(device):
    x = torch.tensor(
        [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [10.0, 0.0, 0.0], [11.0, 0.0, 0.0]],
        device=device,
        dtype=torch.float64,
    )
    y = x.clone()
    edge = radius(x, y, 1.5, max_num_neighbors=4)
    _check_edges(edge, x, y, 1.5, None, None, 4, False)
