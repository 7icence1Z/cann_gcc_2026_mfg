"""
Copyright (c) 2026 Huawei Technologies Co., Ltd.
This program is free software, you can redistribute it and/or modify it under the terms and conditions of
CANN Open Software License Agreement Version 2.0 (the "License").
Please refer to the License for details. You may not use this file except in compliance with the License.
THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
See LICENSE in the root of the software repository for the full text of the License.
"""

from typing import List, Optional

import torch

from .typing import Tensor, OptTensor


@torch.jit.script
def _radius_cpu_fallback(
    x: torch.Tensor,
    y: torch.Tensor,
    r: float,
    batch_x: torch.Tensor,
    batch_y: torch.Tensor,
    max_num_neighbors: int,
    ignore_same_index: bool,
) -> torch.Tensor:
    r"""纯 PyTorch CPU 兜底实现（L2 float64 路径使用）。

    语义与 torch_cluster 参考实现保持一致：
    - 欧氏平方距离 ``||x - y||^2 < r^2``（严格小于）；
    - 仅在同一 batch 内搜索（``batch_x``/``batch_y`` 须 sorted）；
    - 每个查询点最多返回 ``max_num_neighbors`` 个邻居（按 x 升序截断）；
    - ``ignore_same_index=True`` 时跳过 ``j == i`` 的点对。

    该函数仅用于 L2 float64 路径，不做性能考核。
    """
    if x.numel() == 0 or y.numel() == 0:
        return torch.empty(2, 0, dtype=torch.long)

    num_examples: int = int(batch_y.max()) + 1
    arange = torch.arange(num_examples + 1, dtype=torch.long)
    ptr_x = torch.bucketize(arange, batch_x)
    ptr_y = torch.bucketize(arange, batch_y)

    rows: List[int] = []
    cols: List[int] = []
    r2: float = r * r
    m: int = y.size(0)

    for i in range(m):
        # 定位查询点 i 所属 example（batch_y 已 sorted，取满足 ptr_y[e] <= i 的最大 e）
        b: int = 0
        for e in range(num_examples):
            if i >= int(ptr_y[e].item()):
                b = e
        x_start: int = int(ptr_x[b].item())
        x_end: int = int(ptr_x[b + 1].item())
        if x_end <= x_start:
            continue
        # 同 batch 内向量化距离计算（严格 < r^2）
        diff = x[x_start:x_end] - y[i].unsqueeze(0)
        dist2 = (diff * diff).sum(-1)
        hit_idx = (dist2 < r2).nonzero().view(-1) + x_start
        count: int = 0
        for t in range(hit_idx.numel()):
            j: int = int(hit_idx[t].item())
            if ignore_same_index and j == i:
                continue
            rows.append(i)
            cols.append(j)
            count += 1
            if count >= max_num_neighbors:
                break

    row = torch.tensor(rows, dtype=torch.long)
    col = torch.tensor(cols, dtype=torch.long)
    return torch.stack([row, col], dim=0)


def radius(
    x: Tensor,
    y: Tensor,
    r: float,
    batch_x: OptTensor = None,
    batch_y: OptTensor = None,
    max_num_neighbors: int = 32,
    num_workers: int = 1,
    batch_size: Optional[int] = None,
    ignore_same_index: bool = False,
) -> Tensor:
    r"""Finds for each element in :obj:`y` all points in :obj:`x` within
    distance :obj:`r`.

    Args:
        x (Tensor): Node feature matrix
            :math:`\mathbf{X} \in \mathbb{R}^{N \times F}`.
        y (Tensor): Node feature matrix
            :math:`\mathbf{Y} \in \mathbb{R}^{M \times F}`.
        r (float): The radius.
        batch_x (LongTensor, optional): Batch vector
            :math:`\mathbf{b} \in {\{ 0, \ldots, B-1\}}^N`, which assigns each
            node to a specific example. :obj:`batch_x` needs to be sorted.
            (default: :obj:`None`)
        batch_y (LongTensor, optional): Batch vector
            :math:`\mathbf{b} \in {\{ 0, \ldots, B-1\}}^M`, which assigns each
            node to a specific example. :obj:`batch_y` needs to be sorted.
            (default: :obj:`None`)
        max_num_neighbors (int, optional): The maximum number of neighbors to
            return for each element in :obj:`y`.
            If the number of actual neighbors is greater than
            :obj:`max_num_neighbors`, returned neighbors are picked randomly.
            (default: :obj:`32`)
        num_workers (int): Number of workers to use for computation. Has no
            effect in case :obj:`batch_x` or :obj:`batch_y` is not
            :obj:`None`, or the input lies on the NPU. (default: :obj:`1`)
        batch_size (int, optional): The number of examples :math:`B`.
            Automatically calculated if not given. (default: :obj:`None`)
        ignore_same_index (bool, optional): If :obj:`True`, each element in
            :obj:`y` ignores the point in :obj:`x` with the same index.
            (default: :obj:`False`)

    Returns:
        LongTensor: The :obj:`edge_index` of shape :obj:`[2, E]`, where
        :obj:`edge_index[0]` contains indices into :obj:`y` (query points) and
        :obj:`edge_index[1]` contains indices into :obj:`x` (neighbors).

    .. code-block:: python

        import torch
        from ops_gnn import radius

        x = torch.Tensor([[-1, -1], [-1, 1], [1, -1], [1, 1]])
        batch_x = torch.tensor([0, 0, 0, 0])
        y = torch.Tensor([[-1, 0], [1, 0]])
        batch_y = torch.tensor([0, 0])
        assign_index = radius(x, y, 1.5, batch_x, batch_y)
    """
    if x.numel() == 0 or y.numel() == 0:
        return torch.empty(2, 0, dtype=torch.long, device=x.device)

    x = x.view(-1, 1) if x.dim() == 1 else x
    y = y.view(-1, 1) if y.dim() == 1 else y
    x, y = x.contiguous(), y.contiguous()

    # L2：float64 走 CPU 兜底实现（bit-wise 与 CPU 参考一致，不做性能考核）
    if x.dtype == torch.float64:
        if batch_x is None:
            batch_x = x.new_zeros(x.size(0), dtype=torch.long)
        if batch_y is None:
            batch_y = y.new_zeros(y.size(0), dtype=torch.long)
        out = _radius_cpu_fallback(x.cpu(), y.cpu(), r, batch_x.cpu(),
                                   batch_y.cpu(), max_num_neighbors,
                                   ignore_same_index)
        return out.to(x.device)

    if batch_size is None:
        batch_size = 1
        if batch_x is not None:
            assert x.size(0) == batch_x.numel()
            batch_size = int(batch_x.max()) + 1
        if batch_y is not None:
            assert y.size(0) == batch_y.numel()
            batch_size = max(batch_size, int(batch_y.max()) + 1)

    assert batch_size > 0

    ptr_x: OptTensor = None
    ptr_y: OptTensor = None
    if batch_size > 1:
        assert batch_x is not None
        assert batch_y is not None
        arange = torch.arange(batch_size + 1, device=x.device)
        ptr_x = torch.bucketize(arange, batch_x)
        ptr_y = torch.bucketize(arange, batch_y)

    return torch.ops.torch_cluster.radius(x, y, ptr_x, ptr_y, r,
                                          max_num_neighbors, num_workers,
                                          ignore_same_index)


def radius_graph(
    x: Tensor,
    r: float,
    batch: OptTensor = None,
    loop: bool = False,
    max_num_neighbors: int = 32,
    flow: str = 'source_to_target',
    num_workers: int = 1,
    batch_size: Optional[int] = None,
) -> Tensor:
    r"""Computes graph edges to all points within a given distance.

    Args:
        x (Tensor): Node feature matrix
            :math:`\mathbf{X} \in \mathbb{R}^{N \times F}`.
        r (float): The radius.
        batch (LongTensor, optional): Batch vector
            :math:`\mathbf{b} \in {\{ 0, \ldots, B-1\}}^N`, which assigns each
            node to a specific example. :obj:`batch` needs to be sorted.
            (default: :obj:`None`)
        loop (bool, optional): If :obj:`True`, the graph will contain
            self-loops. (default: :obj:`False`)
        max_num_neighbors (int, optional): The maximum number of neighbors to
            return for each element.
            If the number of actual neighbors is greater than
            :obj:`max_num_neighbors`, returned neighbors are picked randomly.
            (default: :obj:`32`)
        flow (string, optional): The flow direction when used in combination
            with message passing (:obj:`"source_to_target"` or
            :obj:`"target_to_source"`). (default: :obj:`"source_to_target"`)
        num_workers (int): Number of workers to use for computation. Has no
            effect in case :obj:`batch` is not :obj:`None`, or the input lies
            on the NPU. (default: :obj:`1`)
        batch_size (int, optional): The number of examples :math:`B`.
            Automatically calculated if not given. (default: :obj:`None`)

    Returns:
        LongTensor: The :obj:`edge_index` of shape :obj:`[2, E]`.

    .. code-block:: python

        import torch
        from ops_gnn import radius_graph

        x = torch.Tensor([[-1, -1], [-1, 1], [1, -1], [1, 1]])
        batch = torch.tensor([0, 0, 0, 0])
        edge_index = radius_graph(x, r=1.5, batch=batch, loop=False)
    """
    assert flow in ['source_to_target', 'target_to_source']

    edge_index = radius(x, x, r, batch, batch, max_num_neighbors,
                        num_workers, batch_size, not loop)

    if flow == 'source_to_target':
        row, col = edge_index[1], edge_index[0]
    else:
        row, col = edge_index[0], edge_index[1]

    return torch.stack([row, col], dim=0)
