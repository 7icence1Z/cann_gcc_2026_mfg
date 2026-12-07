"""
Copyright (c) 2026 Huawei Technologies Co., Ltd.
This program is free software, you can redistribute it and/or modify it under the terms and conditions of
CANN Open Software License Agreement Version 2.0 (the "License").
Please refer to the License for details. You may not use this file except in compliance with the License.
THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
See LICENSE in the root of the software repository for the full text of the License.
"""

from typing import Optional

import torch

from . import _pybind
from .typing import Tensor

__all__ = ['radius', 'radius_graph']


def radius(
    x: Tensor,
    y: Tensor,
    r: float,
    batch_x: Optional[Tensor] = None,
    batch_y: Optional[Tensor] = None,
    max_num_neighbors: int = 32,
    num_workers: int = 1,
    batch_size: Optional[int] = None,
    ignore_same_index: bool = False,
) -> Tensor:
    r"""Finds for each element in :obj:`y` all points in :obj:`x` within
    distance :obj:`r`.

    The output :obj:`edge_index` is a :math:`[2, E]` LongTensor where the
    first row contains the query indices into :obj:`y` and the second row the
    neighbor indices into :obj:`x`, i.e. :math:`\text{edge\_index} = [y; x]`.

    Args:
        x (Tensor): Node feature matrix :math:`\mathbf{X} \in \mathbb{R}^{N \times F}`.
        y (Tensor): Node feature matrix :math:`\mathbf{Y} \in \mathbb{R}^{M \times F}`.
        r (float): The radius.
        batch_x (LongTensor, optional): Batch vector assigning each node in
            :obj:`x` to a specific example. Needs to be sorted.
            (default: :obj:`None`)
        batch_y (LongTensor, optional): Batch vector assigning each node in
            :obj:`y` to a specific example. Needs to be sorted.
            (default: :obj:`None`)
        max_num_neighbors (int, optional): The maximum number of neighbors to
            return for each element in :obj:`y`. Neighbors are returned in
            ascending order of :obj:`x` indices. (default: :obj:`32`)
        num_workers (int, optional): Kept for API compatibility, ignored on
            NPU. (default: :obj:`1`)
        batch_size (int, optional): The number of examples :math:`B`.
            Automatically calculated if not given. (default: :obj:`None`)
        ignore_same_index (bool, optional): If :obj:`True`, each element in
            :obj:`y` ignores the point in :obj:`x` with the same index.
            (default: :obj:`False`)

    Returns:
        LongTensor: The edge index :math:`[2, E]` on the same device as
        :obj:`x`.

    Example:
        >>> import torch
        >>> import ops_gnn
        >>> x = torch.Tensor([[-1, -1], [-1, 1], [1, -1], [1, 1]], device='npu')
        >>> y = torch.Tensor([[-1, 0], [1, 0]], device='npu')
        >>> batch_x = torch.tensor([0, 0, 0, 0], device='npu')
        >>> batch_y = torch.tensor([0, 0], device='npu')
        >>> edge_index = ops_gnn.radius(x, y, 1.5, batch_x, batch_y)
    """
    if x.numel() == 0 or y.numel() == 0:
        return torch.empty(2, 0, dtype=torch.long, device=x.device)

    # L2 (float64): downcast to float32 for NPU compute.
    # Precision strategy is documented in the README.
    need_sync = False
    if x.dtype == torch.float64 or y.dtype == torch.float64:
        x = x.float()
        y = y.float()
        need_sync = True

    x = x.view(-1, 1) if x.dim() == 1 else x
    y = y.view(-1, 1) if y.dim() == 1 else y
    x, y = x.contiguous(), y.contiguous()

    if batch_size is None:
        batch_size = 1
        if batch_x is not None:
            assert x.size(0) == batch_x.numel()
            batch_size = max(batch_size, int(batch_x.max()) + 1)
        if batch_y is not None:
            assert y.size(0) == batch_y.numel()
            batch_size = max(batch_size, int(batch_y.max()) + 1)
    assert batch_size > 0

    ptr_x = torch.tensor([])
    ptr_y = torch.tensor([])
    if batch_size > 1:
        assert batch_x is not None
        assert batch_y is not None
        arange = torch.arange(batch_size + 1, device=x.device)
        ptr_x = torch.bucketize(arange, batch_x)
        ptr_y = torch.bucketize(arange, batch_y)
        need_sync = True

    # The dtype-conversion / bucketize kernels are submitted through the GE
    # engine stream, which is not ordered with the custom radius kernel's
    # current-stream launch (host-side aclrt sync is insufficient). Sync so the
    # SIMT kernel reads up-to-date x/y/ptr, not stale buffers. Only the fp64
    # downcast and batch ptr-computation paths are affected; the plain fp32
    # path keeps its zero-sync hot path.
    if need_sync and x.is_npu:
        torch.npu.synchronize()

    return _pybind.radius(x, y, ptr_x, ptr_y, r, max_num_neighbors,
                          ignore_same_index)


def radius_graph(
    x: Tensor,
    r: float,
    batch: Optional[Tensor] = None,
    loop: bool = False,
    max_num_neighbors: int = 32,
    flow: str = 'source_to_target',
    num_workers: int = 1,
    batch_size: Optional[int] = None,
) -> Tensor:
    r"""Computes graph edges to all points within a given distance.

    Args:
        x (Tensor): Node feature matrix :math:`\mathbf{X} \in \mathbb{R}^{N \times F}`.
        r (float): The radius.
        batch (LongTensor, optional): Batch vector assigning each node to a
            specific example. Needs to be sorted. (default: :obj:`None`)
        loop (bool, optional): If :obj:`True`, the graph will contain
            self-loops. (default: :obj:`False`)
        max_num_neighbors (int, optional): The maximum number of neighbors to
            return for each element. (default: :obj:`32`)
        flow (string, optional): The flow direction when used in combination
            with message passing (:obj:`"source_to_target"` or
            :obj:`"target_to_source"`). (default: :obj:`"source_to_target"`)
        num_workers (int, optional): Kept for API compatibility, ignored on
            NPU. (default: :obj:`1`)
        batch_size (int, optional): The number of examples :math:`B`.
            Automatically calculated if not given. (default: :obj:`None`)

    Returns:
        LongTensor: The edge index :math:`[2, E]` on the same device as
        :obj:`x`.

    Example:
        >>> import torch
        >>> import ops_gnn
        >>> x = torch.Tensor([[-1, -1], [-1, 1], [1, -1], [1, 1]], device='npu')
        >>> batch = torch.tensor([0, 0, 0, 0], device='npu')
        >>> edge_index = ops_gnn.radius_graph(x, 1.5, batch=batch, loop=False)
    """
    assert flow in ['source_to_target', 'target_to_source']
    edge_index = radius(x, x, r, batch, batch,
                        max_num_neighbors, num_workers, batch_size, not loop)
    if flow == 'source_to_target':
        row, col = edge_index[1], edge_index[0]
    else:
        row, col = edge_index[0], edge_index[1]

    return torch.stack([row, col], dim=0)
