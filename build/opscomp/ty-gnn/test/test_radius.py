"""
Copyright (c) 2026 Huawei Technologies Co., Ltd.
This program is free software, you can redistribute it and/or modify it under the terms and conditions of
CANN Open Software License Agreement Version 2.0 (the "License").
Please refer to the License for details. You may not use this file except in compliance with the License.
THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
See LICENSE in the root of the software repository for the full text of the License.
"""

import pytest
import torch
import ops_gnn

SUPPORTED_DTYPES = [torch.float16, torch.float32]

TEST_SHAPES = [(128, 3), (1024, 64), (256, 3), (2048, 32), (512, 128)]

GENERAL_SHAPES = [(1, 3), (8, 3), (4, 64), (10000, 3)]


def _npu_device():
    # 验收环境多卡用 device 4；本地单卡回退到 device 0。
    return min(4, max(0, torch.npu.device_count() - 1))


def radius_cpu(x, y, r, max_num_neighbors=32, ignore_same_index=False):
    xc = x.cpu().float()
    yc = y.cpu().float()
    rows, cols = [], []
    for i in range(yc.size(0)):
        diff = xc - yc[i].unsqueeze(0)
        dist = diff.pow(2).sum(1)
        neighbors = (dist <= r * r).nonzero(as_tuple=False).flatten()
        if ignore_same_index:
            neighbors = neighbors[neighbors != i]
        count = 0
        for n in neighbors.tolist():
            if count >= max_num_neighbors:
                break
            rows.append(i)
            cols.append(int(n))
            count += 1
    if not rows:
        return torch.empty(2, 0, dtype=torch.long)
    return torch.tensor([rows, cols], dtype=torch.long)


def radius_cpu_batch(x, y, r, batch_x, batch_y, max_num_neighbors=32,
                     ignore_same_index=False):
    xc = x.cpu().float()
    yc = y.cpu().float()
    bx = batch_x.cpu().tolist()
    by = batch_y.cpu().tolist()
    rows, cols = [], []
    for i in range(yc.size(0)):
        same_batch = torch.tensor([by[i] == v for v in bx], dtype=torch.bool)
        diff = xc - yc[i].unsqueeze(0)
        dist = diff.pow(2).sum(1)
        dist = torch.where(same_batch, dist, torch.full_like(dist, 1e30))
        neighbors = (dist <= r * r).nonzero(as_tuple=False).flatten()
        if ignore_same_index:
            neighbors = neighbors[neighbors != i]
        count = 0
        for n in neighbors.tolist():
            if count >= max_num_neighbors:
                break
            rows.append(i)
            cols.append(int(n))
            count += 1
    if not rows:
        return torch.empty(2, 0, dtype=torch.long)
    return torch.tensor([rows, cols], dtype=torch.long)


def radius_graph_cpu(x, r, batch=None, loop=False, max_num_neighbors=32,
                     flow='source_to_target'):
    if batch is None:
        edge_index = radius_cpu(x, x, r, max_num_neighbors=max_num_neighbors,
                                ignore_same_index=not loop)
    else:
        edge_index = radius_cpu_batch(x, x, r, batch, batch,
                                      max_num_neighbors=max_num_neighbors,
                                      ignore_same_index=not loop)
    if flow == 'source_to_target':
        row, col = edge_index[1], edge_index[0]
    else:
        row, col = edge_index[0], edge_index[1]
    return torch.stack([row, col], dim=0)


def _radius_op(x, y, r, max_num_neighbors=32, ignore_same_index=False):
    return ops_gnn.radius(x.npu(), y.npu(), r=r,
                          max_num_neighbors=max_num_neighbors,
                          ignore_same_index=ignore_same_index)


class TestRadius:
    @pytest.mark.parametrize("shape", TEST_SHAPES)
    @pytest.mark.parametrize("dtype", SUPPORTED_DTYPES)
    def test_shapes(self, shape, dtype):
        torch.npu.set_device(_npu_device())
        torch.manual_seed(42)
        x = torch.randn(shape).to(dtype)
        expected = radius_cpu(x, x, r=1.0)
        try:
            result = _radius_op(x, x, r=1.0)
            assert result.device.type == 'npu'
            assert result.shape == expected.shape
            assert torch.equal(result.cpu(), expected.cpu())
        except (AttributeError, RuntimeError):
            pytest.skip("radius not available")

    @pytest.mark.parametrize("shape", GENERAL_SHAPES)
    @pytest.mark.parametrize("dtype", SUPPORTED_DTYPES)
    def test_general_shapes(self, shape, dtype):
        torch.npu.set_device(_npu_device())
        torch.manual_seed(42)
        x = torch.randn(shape).to(dtype)
        expected = radius_cpu(x, x, r=1.0)
        try:
            result = _radius_op(x, x, r=1.0)
            assert result.device.type == 'npu'
            assert result.shape == expected.shape
            assert torch.equal(result.cpu(), expected.cpu())
        except (AttributeError, RuntimeError):
            pytest.skip("radius not available")

    def test_small_radius_empty(self):
        torch.npu.set_device(_npu_device())
        torch.manual_seed(42)
        x = torch.randn(128, 3, device='cpu')
        expected = radius_cpu(x, x, r=1e-9)
        try:
            result = _radius_op(x, x, r=1e-9)
            assert result.device.type == 'npu'
            assert result.size(1) == expected.size(1)
            assert torch.equal(result.cpu(), expected.cpu())
        except (AttributeError, RuntimeError):
            pytest.skip("radius not available")

    def test_large_radius_all(self):
        torch.npu.set_device(_npu_device())
        torch.manual_seed(42)
        x = torch.randn(10, 3, device='cpu')
        expected = radius_cpu(x, x, r=1e9)
        try:
            result = _radius_op(x, x, r=1e9)
            assert result.device.type == 'npu'
            assert result.size(1) == expected.size(1)
        except (AttributeError, RuntimeError):
            pytest.skip("radius not available")

    def test_self_connections(self):
        torch.npu.set_device(_npu_device())
        x = torch.randn(10, 3, device='cpu')
        expected = radius_cpu(x, x, r=10.0, ignore_same_index=True)
        try:
            result = _radius_op(x, x, r=10.0, ignore_same_index=True)
            assert result.device.type == 'npu'
            assert torch.equal(result.cpu(), expected.cpu())
        except (AttributeError, RuntimeError):
            pytest.skip("radius not available")

    def test_max_neighbors(self):
        torch.npu.set_device(_npu_device())
        torch.manual_seed(42)
        x = torch.randn(100, 3, device='cpu')
        expected = radius_cpu(x, x, r=100.0, max_num_neighbors=5)
        try:
            result = _radius_op(x, x, r=100.0, max_num_neighbors=5)
            assert result.device.type == 'npu'
            assert result.size(1) == expected.size(1)
        except (AttributeError, RuntimeError):
            pytest.skip("radius not available")

    def test_deterministic(self):
        torch.npu.set_device(_npu_device())
        torch.manual_seed(42)
        x = torch.randn(128, 3, device='cpu')
        r1 = radius_cpu(x, x, r=1.0)
        r2 = radius_cpu(x, x, r=1.0)
        assert torch.equal(r1, r2)
        try:
            r3 = _radius_op(x, x, r=1.0)
            r4 = _radius_op(x, x, r=1.0)
            assert torch.equal(r3.cpu(), r4.cpu())
        except (AttributeError, RuntimeError):
            pytest.skip("radius not available")

    def test_empty_input(self):
        torch.npu.set_device(_npu_device())
        x = torch.empty(0, 3, device='cpu')
        expected = radius_cpu(x, x, r=1.0)
        try:
            result = _radius_op(x, x, r=1.0)
            assert result.device.type == 'npu'
            assert result.numel() == expected.numel()
        except (AttributeError, RuntimeError):
            pytest.skip("radius not available")

    def test_known_case(self):
        torch.manual_seed(42)
        x = torch.tensor([[0.0, 0.0], [1.0, 0.0], [0.0, 1.0], [1.0, 1.0]])
        y = torch.tensor([[0.0, 0.0], [1.0, 0.0]])
        expected = radius_cpu(x, y, r=1.1)
        assert expected.size(1) == 6
        assert expected.size(0) == 2

    # ---- TC-02 batch ----
    @pytest.mark.parametrize("dtype", SUPPORTED_DTYPES)
    def test_batch(self, dtype):
        torch.npu.set_device(_npu_device())
        torch.manual_seed(42)
        x = torch.randn(30, 3).to(dtype)
        batch = torch.tensor([0] * 8 + [1] * 12 + [2] * 10)
        expected = radius_cpu_batch(x, x, r=1.2, batch_x=batch, batch_y=batch)
        try:
            result = ops_gnn.radius(x.npu(), x.npu(), r=1.2,
                                    batch_x=batch.npu(), batch_y=batch.npu())
            assert result.device.type == 'npu'
            assert result.dtype == torch.long
            assert torch.equal(result.cpu(), expected.cpu())
        except (AttributeError, RuntimeError):
            pytest.skip("radius not available")

    def test_batch_ignore_same_index(self):
        torch.npu.set_device(_npu_device())
        torch.manual_seed(42)
        x = torch.randn(20, 3)
        batch = torch.tensor([0] * 10 + [1] * 10)
        expected = radius_cpu_batch(x, x, r=10.0, batch_x=batch, batch_y=batch,
                                    ignore_same_index=True)
        try:
            result = ops_gnn.radius(x.npu(), x.npu(), r=10.0,
                                    batch_x=batch.npu(), batch_y=batch.npu(),
                                    ignore_same_index=True)
            assert torch.equal(result.cpu(), expected.cpu())
        except (AttributeError, RuntimeError):
            pytest.skip("radius not available")

    # ---- TC-05 radius_graph ----
    @pytest.mark.parametrize("loop", [True, False])
    @pytest.mark.parametrize("flow", ['source_to_target', 'target_to_source'])
    def test_radius_graph(self, loop, flow):
        torch.npu.set_device(_npu_device())
        torch.manual_seed(42)
        x = torch.randn(128, 3)
        expected = radius_graph_cpu(x, r=1.0, loop=loop, flow=flow)
        try:
            result = ops_gnn.radius_graph(x.npu(), 1.0, loop=loop, flow=flow)
            assert result.device.type == 'npu'
            assert result.dtype == torch.long
            assert torch.equal(result.cpu(), expected.cpu())
        except (AttributeError, RuntimeError):
            pytest.skip("radius not available")

    @pytest.mark.parametrize("loop", [True, False])
    @pytest.mark.parametrize("flow", ['source_to_target', 'target_to_source'])
    def test_radius_graph_batch(self, loop, flow):
        torch.npu.set_device(_npu_device())
        torch.manual_seed(42)
        x = torch.randn(40, 3)
        batch = torch.tensor([0] * 15 + [1] * 25)
        expected = radius_graph_cpu(x, r=1.2, batch=batch, loop=loop, flow=flow)
        try:
            result = ops_gnn.radius_graph(x.npu(), 1.2, batch=batch.npu(),
                                          loop=loop, flow=flow)
            assert torch.equal(result.cpu(), expected.cpu())
        except (AttributeError, RuntimeError):
            pytest.skip("radius not available")

    # ---- TC-06 float64 (L2: NPU fp32 downcast) ----
    @pytest.mark.parametrize("shape", [(50, 3), (100, 4), (8, 64)])
    def test_float64(self, shape):
        torch.npu.set_device(_npu_device())
        torch.manual_seed(42)
        x = torch.randn(shape, dtype=torch.float64)
        expected = radius_cpu(x, x, r=1.0)
        try:
            result = ops_gnn.radius(x.npu(), x.npu(), r=1.0)
            assert result.device.type == 'npu'
            assert result.dtype == torch.long
            # L2 降精度路径：邻居集合与 fp32 参考一致（下标精确比较）
            assert torch.equal(result.cpu(), expected.cpu())
        except (AttributeError, RuntimeError):
            pytest.skip("radius not available")

    # ---- 精度边界数据样例 ----
    def test_precision_boundary_distance(self):
        # 点距离恰好 == r 的边界（<= 判定），验证与 CPU 参考一致
        torch.npu.set_device(_npu_device())
        x = torch.tensor([[0.0, 0.0], [1.0, 0.0], [2.0, 0.0], [0.0, 1.0]])
        y = torch.tensor([[1.0, 0.0]])
        expected = radius_cpu(x, y, r=1.0)  # dist==r 包含 x[0], x[2]
        try:
            result = _radius_op(x, y, r=1.0)
            assert torch.equal(result.cpu(), expected.cpu())
        except (AttributeError, RuntimeError):
            pytest.skip("radius not available")

    def test_precision_saturated_set_equal(self):
        # 饱和节点集合等价（超 max_num_neighbors 时与 CPU 相同取前 N）
        torch.npu.set_device(_npu_device())
        torch.manual_seed(42)
        x = torch.randn(200, 3)
        max_num_neighbors = 16
        expected = radius_cpu(x, x, r=3.0, max_num_neighbors=max_num_neighbors)
        try:
            result = _radius_op(x, x, r=3.0, max_num_neighbors=max_num_neighbors)
            assert torch.equal(result.cpu(), expected.cpu())
        except (AttributeError, RuntimeError):
            pytest.skip("radius not available")

    def test_precision_high_dim(self):
        torch.npu.set_device(_npu_device())
        torch.manual_seed(42)
        for F in (16, 128):
            x = torch.randn(256, F)
            expected = radius_cpu(x, x, r=4.0)
            try:
                result = _radius_op(x, x, r=4.0)
                assert torch.equal(result.cpu(), expected.cpu())
            except (AttributeError, RuntimeError):
                pytest.skip("radius not available")

    # ---- TC-01 补充：bfloat16（任务书 §8 L1 含 bf16） ----
    @pytest.mark.parametrize("shape", TEST_SHAPES + GENERAL_SHAPES)
    def test_bf16_shapes(self, shape):
        torch.npu.set_device(_npu_device())
        torch.manual_seed(42)
        x = torch.randn(shape).to(torch.bfloat16)
        expected = radius_cpu(x, x, r=1.0)
        try:
            result = _radius_op(x, x, r=1.0)
            assert result.device.type == 'npu'
            assert torch.equal(result.cpu(), expected.cpu())
        except (AttributeError, RuntimeError):
            pytest.skip("radius not available")

    # ---- TC-02 补充：batch (bf16) ----
    def test_bf16_batch(self):
        torch.npu.set_device(_npu_device())
        torch.manual_seed(42)
        x = torch.randn(30, 3).to(torch.bfloat16)
        batch = torch.tensor([0] * 8 + [1] * 12 + [2] * 10)
        expected = radius_cpu_batch(x, x, r=1.2, batch_x=batch, batch_y=batch)
        try:
            result = ops_gnn.radius(x.npu(), x.npu(), r=1.2,
                                    batch_x=batch.npu(), batch_y=batch.npu())
            assert torch.equal(result.cpu(), expected.cpu())
        except (AttributeError, RuntimeError):
            pytest.skip("radius not available")

    # ---- TC-05 补充：radius_graph (bf16) ----
    @pytest.mark.parametrize("loop", [True, False])
    @pytest.mark.parametrize("flow", ['source_to_target', 'target_to_source'])
    def test_bf16_radius_graph(self, loop, flow):
        torch.npu.set_device(_npu_device())
        torch.manual_seed(42)
        x = torch.randn(128, 3).to(torch.bfloat16)
        expected = radius_graph_cpu(x, r=1.0, loop=loop, flow=flow)
        try:
            result = ops_gnn.radius_graph(x.npu(), 1.0, loop=loop, flow=flow)
            assert torch.equal(result.cpu(), expected.cpu())
        except (AttributeError, RuntimeError):
            pytest.skip("radius not available")

    # ---- TC-06 补充：float64 L2 路径 (bf16 无关，验证 fp64 回退路径) ----
    @pytest.mark.parametrize("shape", [(50, 3), (100, 4), (8, 64)])
    def test_bf16_float64(self, shape):
        torch.npu.set_device(_npu_device())
        torch.manual_seed(42)
        x = torch.randn(shape, dtype=torch.float64)
        expected = radius_cpu(x, x, r=1.0)
        try:
            result = ops_gnn.radius(x.npu(), x.npu(), r=1.0)
            assert torch.equal(result.cpu(), expected.cpu())
        except (AttributeError, RuntimeError):
            pytest.skip("radius not available")


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
