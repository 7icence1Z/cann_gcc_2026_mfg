# 逐字原文：kuaa-gnn / csrc（代号 **K-CSR**：SIMT + 均匀网格 3³ + 稠密 CSR）

文件：`build/opscomp/kuaa-gnn/csrc/npu/kernel/radius/radius_kernel.cpp`（318 行）
`build/opscomp/kuaa-gnn/csrc/npu/host/radius/radius.cpp`（735 行）
`build/opscomp/kuaa-gnn/csrc/npu/kernel/radius/radius_tiling.h`（36 行）

## Q1 算法族（VF 声明 + 每查询一线程 + 线程/块映射）

kernel L36-37
```
template <typename T, int DType>
__simt_vf__ __aicore__ LAUNCH_BOUND(1024) void RadiusKernelSimt(
```

kernel L70-92（**他们自己写的"grid-stride 只用到前 m/1024 个块"的实测**）
```
    // NOTE: the old grid-stride mapping q = blockIdx*threadNum + threadIdxInBlock
    // with totalThreadNum = blockNum*threadNum only uses the first m threads,
    // i.e. the first m/threadNum blocks. For m=8192, threadNum=1024 that is 8 of
    // 56 AIV blocks -> 7/8 of the machine idle (measured: 4226us kernel with 56
    // blocks where only 8 did work). We instead spread queries across ALL blocks:
    // block b owns a contiguous chunk [b*queriesPerBlock, ...), threads stride
    // within that chunk. Every AIV core now participates.
    const int64_t blockIdx = static_cast<int64_t>(AscendC::Simt::GetBlockIdx());
    ...
    const int64_t queriesPerBlock = (tiling.m + blockNum - 1) / blockNum;
    int64_t qStart = blockIdx * queriesPerBlock;
    int64_t qEnd = qStart + queriesPerBlock;
    if (qEnd > tiling.m) qEnd = tiling.m;

    for (int64_t q = qStart + threadIdxInBlock; q < qEnd; q += threadNum) {
```

kernel L265-278（VF_CALL + Dim3{1024}）
```
template <typename T, int DType>
__attribute__((aiv)) __global__ __aicore__ void RadiusKernel(
    ...
{
    AscendC::Simt::VF_CALL<RadiusKernelSimt<T, DType>>(
        AscendC::Simt::Dim3{1024}, x, y, ptr_x, ptr_y, unique_cell_ids,
        cell_offsets, reordered_x, reordered_orig_idx, counts, out_row0,
        out_row1, config_ptr, tiling_ptr);}
```
kernel L294-301（coreNum = AIV 核数）
```
    auto ascendcPlatform = platform_ascendc::PlatformAscendCManager::GetInstance();
    uint32_t coreNum = ascendcPlatform->GetCoreNumAiv();
    if (coreNum == 0) {
        coreNum = 1;
    }
    ...
    RadiusKernel<T, DType><<<coreNum, nullptr, stream>>>(
```

## Q2 cell 参数（host 侧，逐字）

host L93-116
```
    const float cell_size = std::max(static_cast<float>(r), 1e-9f);
    int64_t dims[3];
    for (int d = 0; d < 3; ++d) {
        dims[d] = static_cast<int64_t>(
                      std::floor((static_cast<double>(max_ptr[d]) -
                                  static_cast<double>(min_ptr[d])) /
                                 static_cast<double>(cell_size))) +
                  1;
        dims[d] = std::max<int64_t>(dims[d], 1);
    }
    if (dims[0] > (1LL << 20) || dims[1] > (1LL << 20) || dims[2] > (1LL << 20)) {
        return out;
    }
    const int64_t grid_cell_count = dims[0] * dims[1] * dims[2];
    // Cap the grid: a dense cell_starts array of total_cells int64 costs
    // ~8B*cell each to build and upload. For very fine grids (small r relative
    // to bbox) the grid is too sparse to pay off — fall back to brute-force.
    if (grid_cell_count > (1LL << 31)) {
        return out;
    }
    const int64_t kMaxDenseCells = 4 * 1024 * 1024;  // ~32MB cell_starts
    if (grid_cell_count > kMaxDenseCells) {
        return out;
    }
```

host L75-77（**进网格的闸：D≠3 / n<8 / m<8 / K>64 一律退回暴力**）
```
    if (feature_dim != 3 || n < 8 || m < 8 || max_num_neighbors > 64) {
        return out;
    }
```

host L118-136（cell id 编码 + 排序键）
```
    auto cell0 = ((x_f32.select(1, 0) - min_ptr[0]) / cell_size)
                     .floor()
                     .clamp(0, dims[0] - 1)
                     .to(torch::kLong);
    ...
    auto cell_t = cell0 * (dims[1] * dims[2]) + cell1 * dims[2] + cell2;
    ...
    // Build a compact int64 sort key tensor: key = (batch*cellcount + cell)*n
    // + original_index, then torch::sort (vectorized). Original index is
    // recovered from key % n. n < 2^31 so the encoding is lossless.
```

host L304-313（**空 cell ⇒ start==end，不需要 -1**）
```
    // Offsets via device bincount + cumsum: offsets[k] = sum of cell counts
    // < k (empty cells contribute 0, so start==end -> kernel skips them). This
    // is bit-identical to the CPU first_of/backward-fill construction but runs
    // on the device (~0.07ms vs ~0.86ms at 8K under the CPU quota).
    torch::Tensor cell_counts =
        torch::bincount(cell_t, {}, static_cast<int64_t>(grid_cell_count));
    auto offsets_tensor =
        torch::zeros({grid_cell_count + 1},
                     torch::TensorOptions().dtype(torch::kLong).device(x_dev.device()));
    offsets_tensor.narrow(0, 1, grid_cell_count).copy_(torch::cumsum(cell_counts, 0));
```

## Q3 27 邻域枚举 + cell id + CSR 取范围 + AABB 预筛（kernel）

kernel L157-192
```
            const int8_t kOffX[27] = {0, -1, 1, 0, 0, 0, 0, -1, -1, 1, 1,
                                      -1, -1, 1, 1, 0, 0, 0, 0, -1, -1,
                                      -1, -1, 1, 1, 1, 1};
            const int8_t kOffY[27] = {0, 0, 0, -1, 1, 0, 0, -1, 1, -1, 1,
                                      0, 0, 0, 0, -1, -1, 1, 1, -1, -1,
                                      1, 1, -1, -1, 1, 1};
            const int8_t kOffZ[27] = {0, 0, 0, 0, 0, -1, 1, 0, 0, 0, 0,
                                      -1, 1, -1, 1, -1, 1, -1, 1, -1, 1,
                                      -1, 1, -1, 1, -1, 1};
            int64_t top[64];
            int64_t topLen = 0;
            ...
            for (int64_t oi = 0; oi < 27; ++oi) {
                int64_t probeX = cellX + kOffX[oi];
                ...
                if (probeX < 0 || probeX >= dim0) continue;
                ...
                // AABB min-distance check: whole cell cannot contain a neighbor.
                float cx0 = o0 + (float)probeX * cs, cx1 = cx0 + cs;
                ...
                float bd2 = dx * dx + dy * dy + dz * dz;
                if (bd2 > r2) continue;
                int64_t cellId = (probeX * dim1 + probeY) * dim2 + probeZ;
                int64_t key = batchKey + cellId;
                int64_t start = cell_offsets[key];
                int64_t end = cell_offsets[key + 1];
```
kernel L128-140（查询点 → cell 索引与钳位）
```
            float y0 = RadiusToFloat<T, DType>(y[q * featureDim]);
            ...
            int64_t cellX = static_cast<int64_t>((y0 - origin0) / cellSize);
            ...
            if (cellX < 0) cellX = 0;
            if (cellX >= dim0) cellX = dim0 - 1;
```

## Q4 first-K：升序数组投递 + **升序 break** + 写回（kernel）

kernel L142-156
```
            // Each query is handled by exactly one thread (strided loop), so
            // slot claiming needs NO atomics. The dense offset table
            // (cell_offsets[cell_id]) gives O(1) access to each cell's point
            // range - no GM binary search.
            //
            // ORDER-CORRECT + FAST (sorted-array top-K with ascending break):
            // like the max-heap, keep the K smallest in-radius x-indices in a
            // SORTED ASCENDING ARRAY instead of a heap. ...
            // same cell-ascending early-break as the heap max, so dense queries
            // still stop scanning a cell early. After all cells the array is
            // already sorted -> emit directly = CPU reference order (official
            // test_radius.py torch.equal).
```
kernel L194-235（遍历 + 逐轴早拒 + 插入）
```
                for (int64_t p = start; p < end; ++p) {
                    int64_t idx = reordered_orig_idx[p];
                    if (topLen >= maxNeighbors && idx >= topMax) {
                        break;  // cell ascending: remaining points can't improve
                    }
                    // per-axis early reject (query coords y0/y1/y2 in registers)
                    float xv0 = RadiusToFloat<T, DType>(reordered_x[p * featureDim]);
                    float d0 = xv0 - y0;
                    if (d0 > cs || d0 < -cs) continue;
                    ...
                    float dist2 = d0 * d0 + d1 * d1;
                    if (dist2 > r2) continue;
                    ...
                    if (tiling.ignore_same_index != 0 && idx == q) {
                        continue;
                    }
                    // linear insert into sorted ascending top array
                    if (topLen < maxNeighbors) { ... } else if (idx < top[topLen - 1]) { ... }
                }
```
kernel L237-242（写回：只写 topLen 个，其余不写、由 host 按 counts 压实）
```
            // top is already ascending = CPU reference order
            for (int64_t i = 0; i < topLen; ++i) {
                out_row0[q * maxNeighbors + i] = q;
                out_row1[q * maxNeighbors + i] = top[i];
            }
            counts[q] = topLen;
```
kernel L244-260（**暴力分支**：x 升序 + 收满即停 + `dist2 > r2 continue` ⇒ 保留 `<=`）
```
            // Brute-force scan of the query's batch with early-exit.
            int64_t kept = 0;
            for (int64_t i = xStart; i < xEnd && kept < maxNeighbors; ++i) {
                ...
                if (dist2 > tiling.r2) continue;
                if (tiling.ignore_same_index != 0 && i == q) continue;
                out_row0[q * maxNeighbors + kept] = q;
                out_row1[q * maxNeighbors + kept] = i;
                ++kept;
            }
            counts[q] = kept;
```

## Q5 SIMT 相关坑（他们写在注释里的）

kernel L46-54（**结构体不能整体拷贝初始化**）
```
    // Tiling arrives through GM, never as a by-value SIMT argument: aggregate
    // staging through VF_CALL proved unreliable on first launches (950PR,
    // CANN 9.1.0-beta.3). Each thread reads the 96-byte struct once.
    //
    // NOTE: aggregate copy-initialization from a __gm__ pointer
    // (const RadiusTilingData t = *reinterpret_cast<__gm__ RadiusTilingData*>(p))
    // is rejected by the bisheng SIMT compiler ("no matching constructor for
    // RadiusTilingData"), so the local struct is populated field-by-field.
```

## Q6 host 侧实测时间（他们自己写的）

host L83-85
```
    // Compute cells in the input precision (float32) to avoid the to(double)
    // pass (saves ~1ms at N=8K). min/max and cell indices are exact in fp32
    // for the benchmark scale.
```
host L133-136
```
    // Build a compact int64 sort key tensor: key = (batch*cellcount + cell)*n
    // + original_index, then torch::sort (vectorized). ...
    // Vectorized tensor ops avoid the slow scalar C++ fill loop (was ~1ms at N=8K).
```
host L338-346（**cgroup CFS 限流 ⇒ 整进程冻结 ~78ms**）
```
// The sandbox container is capped at a fixed CPU quota ...
// cpu.cfs_quota_us = 3.2M us / 100ms period = 32 cores). torch's default
// intra-op pool spawns 128 threads; a burst of min/max/sort on the host grid
// path overshoots the quota and the whole process is frozen for ~78ms (cgroup
// CFS throttling) every few calls.
```
host L677-686（**D2H 16 MB ≈ 2ms + CPU masked_select ≈ 5ms**）
```
    // Compact the dense m*K buffers into [2, E] on the DEVICE, then D2H-copy
    // only the compressed result (E int64 rows) instead of the full m*K buffer
    // (64K*32*8B = 16MB at N=64K). row0[q*K+p] is always q, so it is rebuilt
    // from counts with repeat_interleave (no out_row0 read at all); out_row1
    // is compressed with masked_select. ...
    // This removes ~2ms of 16MB D2H + ~5ms of CPU masked_select at N=64K
```
