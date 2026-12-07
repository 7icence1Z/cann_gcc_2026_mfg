# 逐字原文：ty-gnn（代号 **T-SIMT**：纯 SIMT 暴力全扫，**契约最接近我们的一份**）

文件：`build/opscomp/ty-gnn/csrc/npu/kernel/radius/radius_kernel_simt.cpp`（223 行）
`build/opscomp/ty-gnn/csrc/npu/kernel/radius/radius_tiling.h`（23 行）
`build/opscomp/ty-gnn/csrc/npu/host/radius/radius.cpp`（118 行）
`build/opscomp/ty-gnn/python/ops_gnn/Radius算子README.md`

## Q1 算法族（文件头注释，逐字）

simt L20-33
```
// radius_kernel_simt.cpp
//
// SIMD+SIMT hybrid radius kernel (Ascend 950PR, arch 3510).
//
// The SIMD entry runs one instance per AIV core and launches a SIMT vector
// function (VF) of `kSimtThreadsPerCore` threads. Each SIMT thread owns one
// query point y[q]; it reads x / y directly from GM through the SIMT DCache,
// computes the Euclidean distance in registers, collects up to
// max_num_neighbors neighbors in ascending x-index order (early exit), and
// writes fixed output slots (identical layout to the scalar kernel so the
// host-side compress path is unchanged).
//
// F == 3 (the benchmarked shape) uses a register-cached y fast path. Other F
// use a generic GM-read path (correctness only, not performance-critical).
```
simt L36-46（线程数 512；**有 grid-stride**）
```
constexpr uint32_t kSimtThreadsPerCore = 512;
...
    for (uint32_t q = coreId * Simt::GetThreadNum() + Simt::GetThreadIdx(); q < ySize;
         q += coreNum * Simt::GetThreadNum()) {
```
simt L167-204（VF_CALL + Dim3 + coreNum=AIV）
```
template <typename T>
__attribute__((aiv)) __global__ __aicore__ void radius_kernel_simt(GM_ADDR x, GM_ADDR y, GM_ADDR ptrX, GM_ADDR ptrY,
                                                                   GM_ADDR out, const RadiusTilingData tiling)
{
    const uint32_t coreId = GetBlockIdx();
    const uint32_t coreNum = GetBlockNum();
    if (coreNum == 0) { return; }
    const float r2 = tiling.r * tiling.r;
    if (tiling.itemLength == 3) {
        Simt::VF_CALL<RadiusQuery3<T>>(Simt::Dim3(kSimtThreadsPerCore), ...);
    } else {
        Simt::VF_CALL<RadiusQueryGeneric<T>>(Simt::Dim3(kSimtThreadsPerCore), ...);
    }
}
...
    auto ascendcPlatform = platform_ascendc::PlatformAscendCManager::GetInstance();
    uint32_t coreNum = ascendcPlatform->GetCoreNumAiv();
    ...
    radius_kernel_simt<T><<<coreNum, nullptr, stream>>>(...);
```

## Q2/Q4 扫描体：x 升序 + `<=` + 满 K 即 break + 空槽填 -1（逐字，**这就是我们的契约**）

simt L74-101
```
        const float y0 = (float)y[(int64_t)q * 3 + 0];
        const float y1 = (float)y[(int64_t)q * 3 + 1];
        const float y2 = (float)y[(int64_t)q * 3 + 2];
        uint32_t count = 0;
        const uint64_t base = (uint64_t)q * effMaxNum;
        const uint64_t row1 = (uint64_t)ySize * effMaxNum;
        for (uint32_t j = xStart; j < xEnd; j++) {
            if (ignoreSameIndex && j == q) {
                continue;
            }
            const float dx = (float)x[(int64_t)j * 3 + 0] - y0;
            const float dy = (float)x[(int64_t)j * 3 + 1] - y1;
            const float dz = (float)x[(int64_t)j * 3 + 2] - y2;
            const float d2 = dx * dx + dy * dy + dz * dz;
            if (d2 <= r2) {
                out[base + count] = (int64_t)q;
                out[row1 + base + count] = (int64_t)j;
                count++;
                if (count == maxNumNeighbors) {
                    break;
                }
            }
        }
        for (uint32_t c = count; c < effMaxNum; c++) {
            out[base + c] = (int64_t)-1;
            out[row1 + base + c] = (int64_t)-1;
        }
```
simt L49-72 / L128-137（batch 二分定位；**空 batch 段先写满 -1**）
```
        if (ptrYLen > 0) {
            const uint32_t segNum = ptrYLen - 1;
            ...
            xStart = (uint32_t)ptrX[lo];
            xEnd = (uint32_t)ptrX[lo + 1];
            // 空 batch 段：先写满该 q 行 -1 再跳过，避免输出槽残留垃圾被 compress 误读。
            if (xStart >= xEnd) {
                ...
                for (uint32_t c = 0; c < effMaxNum; c++) {
                    out[base + c] = (int64_t)-1;
                    out[row1 + base + c] = (int64_t)-1;
                }
                continue;
            }
        }
```
simt L151-163（generic 路径同语义，`dist <= r2`）
```
            if (dist <= r2) {
                out[base + count] = (int64_t)q;
                out[row1 + base + count] = (int64_t)j;
                count++;
                if (count == maxNumNeighbors) { break; }
            }
```

## Q5 32 B 槽宽对齐（host，逐字）

host L59-64
```
    // Slot width padded to a multiple of 4 int64 (32 bytes) so that every
    // per-y output write is 32-byte aligned and DMA-safe (cache line rule).
    uint32_t effMaxNum = (maxNum + 3) / 4 * 4;
    if (effMaxNum < 4) {
        effMaxNum = 4;
    }
```
host L70-72
```
    // Fixed-slot output. The kernel writes valid indices and -1 for every slot
    // (including empty batch segments), so no host-side fill is needed.
    torch::Tensor out = torch::empty({2, outDim}, x.options().dtype(at::kLong));
```
host L113-117（**压缩在 host，用 torch**）
```
    // Drop invalid (-1) slots and return a compact [2, E] LongTensor.
    auto edge = out.index({at::indexing::Slice(0, 2), at::indexing::Slice()});
    auto valid = edge[0].ne(-1);
    auto idx = torch::nonzero(valid).squeeze(1);
    return edge.index_select(1, idx);
```
host L29-32（**y 缓存在定长寄存器数组**）
```
    // MEMORY-SAFETY: the kernel caches y in a fixed-size register array.
    constexpr int64_t kMaxItemLength = 256;
```

## Q6 实测性能（README，950PR，ms）

`Radius算子README.md` L97-108
```
## 5. 性能数据（任务书 §7，Ascend 950PR）

| N=8K  r=0.8 | 0.673ms | 0.572ms | 3.530ms | 3.782ms | 达标 |
| N=16K r=0.5 | 0.588ms | 0.609ms | 6.527ms | 7.373ms | 达标 |
| N=32K r=0.3 | 1.103ms | 1.263ms | 14.077ms | 16.803ms | 达标 |
| N=64K r=0.2 | 2.874ms | 3.014ms | 34.717ms | 47.363ms | 达标 |
| N=64K r=0.3 | 1.241ms | 1.281ms | 34.837ms | 47.450ms | 达标 |
```
（列序：fp32 / fp16 / 0.6× 上限 fp32 / 0.6× 上限 fp16 / 判定；见该表表头 L100-102。）

## Q7 他们写下的语义选择（README，逐字）

`Radius算子README.md` L87-91
```
- 超出 `max_num_neighbors` 时取前 N 个（确定性，与 `torch_cluster` 1.6.0 及当前 master 实际实现一致）。
...
> 说明：任务书 §2/§8 描述"邻居数超限时随机采样"，但 `torch_cluster` 1.6.0 与当前 master 的
```
（同段：他们主动选择了**确定性截断**，与官方任务书的"随机采样"相反。）
