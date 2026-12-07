# 逐字原文：gcw-gnn（代号 **G-TIER**：SIMT 双 tier + 全 device 建索引 + 蓄水池/确定性双截断）

文件：`build/opscomp/gcw-gnn/csrc/npu/kernel/radius/radius_kernel.cpp`（371 行）
`build/opscomp/gcw-gnn/csrc/npu/kernel/radius/radius_tiling.h`（33 行）
`build/opscomp/gcw-gnn/csrc/npu/host/radius/radius.cpp`（278 行）
`build/opscomp/gcw-gnn/test/test_radius_perf.py`（61 行）

## Q1 算法族（文件头注释，逐字）

kernel L18-24
```
constexpr uint32_t RADIUS_THREADS_PER_BLOCK = 1024;

// 搜索核（SIMT）：
// 线程映射：每查询点一线程，i = blockIdx * threadNum + threadIdx；
// - Tier1 暴力（useGrid=0）：遍历 i 所在 batch（ptrX[b]..ptrX[b+1]）内全部 x 点；
// - Tier2 网格（useGrid=1）：仅遍历查询点所在 cell 及相邻 3^gridDim 个 cell 内的候选 x 点。
// 命中数 ≤ maxK 时按扫描序写入候选槽位；useReservoir=1 时超限走蓄水池随机采样。
```
kernel L26-39（VF 声明 + 线程映射 **无 grid-stride** —— 单轮到底，`m` 超出 `blockNum×threadNum` 的查询不会被任何线程处理）
```
__simt_vf__ __aicore__ LAUNCH_BOUND(1024) void RadiusSearchKernelSimt(
    __gm__ T* x, __gm__ T* y, __gm__ int64_t* ptrX, __gm__ int64_t* ptrY,
    __gm__ int64_t* candCol, __gm__ int64_t* counts,
    __gm__ int64_t* keySorted, __gm__ int64_t* perm, __gm__ int64_t* cellOffsets,
    const RadiusTilingData tiling)
{
    const uint32_t blockIdx = AscendC::Simt::GetBlockIdx();
    const uint32_t threadIdx = AscendC::Simt::GetThreadIdx();
    const uint32_t threadNum = AscendC::Simt::GetThreadNum();
    const uint32_t i = blockIdx * threadNum + threadIdx;
    const uint32_t m = tiling.numY;
    if (i >= m) {
        return;
    }
```
（对照：K-CSR L70-76 把"只用到前 `m/threadNum` 个块"当成必修坑写下来了；T-SIMT L45-46 有 `q += coreNum*1024` 跨步。**只有 G-TIER 是单轮。**）
kernel L289-300（coreNum = min(AIV, numY)）
```
// 分核：满 AIV 核优先，核数不超过处理元素数。
uint32_t GetLaunchCoreNum(uint32_t count)
{
    auto ascendcPlatform = platform_ascendc::PlatformAscendCManager::GetInstance();
    uint32_t coreNum = ascendcPlatform->GetCoreNumAiv();
    if (coreNum > count) { coreNum = count; }
    if (coreNum == 0) { coreNum = 1; }
    return coreNum;
}
```

## Q2 cell 参数（tiling.h，逐字）

tiling.h L26-32
```
    // ---- Tier2 均匀网格参数（useGrid=1 时有效）----
    uint32_t gridDim;          // 实际网格维度 min(F, 3)
    int64_t  totalCells;       // 每 batch 网格 cell 总数
    float    invCellSize;      // 1/r（cell 边长 = r）
    float    gridMin[3];       // 各维坐标最小值（网格原点）
    int64_t  gridExtents[3];   // 各维 cell 数
    int64_t  gridStride[3];    // 各维线性编码 stride（row-major）
```
tiling.h L19-25（**两种截断语义就写在结构体注释里**）
```
    uint32_t numExamples;      // B：batch 段数（ptr 段数 - 1）
    float    radiusSquared;    // r²（fp32）
    uint32_t maxNumNeighbors;  // 每查询点最大邻居数
    uint32_t ignoreSameIndex;  // 0/1：跳过 j == i 点对
    uint32_t useReservoir;     // 0：确定性截断（命中达上限即停止扫描）；1：蓄水池随机采样
    uint32_t useGrid;          // 0：Tier1 暴力；1：Tier2 均匀网格加速
    uint32_t seed;             // PRNG 种子（useReservoir=1 时有效，固定 seed 可复现）
```
host L44-51 / L56-79（建索引的闸 + 边长=r 的取整公式）
```
    constexpr int64_t kGridMinPoints = 4096;    // 点数下限（小输入走 Tier1，保证官方用例确定性）
    constexpr int64_t kMaxTotalCells = 1 << 20; // 每 batch 网格 cell 数上限
    constexpr int64_t kMaxKeySpace = 1LL << 31; // key/offsets 索引空间上限
    ...
    if (dim > 3 || n < kGridMinPoints) {
        return false;
    }
```
```
    // 网格原点与各维 cell 数（cell 边长 = r；+2 安全余量容忍浮点舍入）
    ...
        int64_t nc = static_cast<int64_t>(std::floor((mx - mn) / r)) + 2;
```

## Q3 3^d 邻域枚举（三进制分解，逐字）

kernel L86-116（**注意：`keyDelta` 累加的是 `delta*stride`；空 cell 用 `start<0` 哨兵；
cell 内遍历用 `keySorted[j] == globalCell` 而不是 `cellOffsets[cell+1]`**）
```
        const int64_t base = b * tiling.totalCells;
        int64_t combos = 1;
        for (uint32_t d = 0; d < tiling.gridDim; d++) {
            combos *= 3;
        }
        bool done = false;
        // 枚举 [-1, 0, 1]^gridDim 邻居 cell（含自身）
        for (int64_t c = 0; c < combos && !done; c++) {
            int64_t remain = c;
            int64_t keyDelta = 0;
            bool valid = true;
            for (uint32_t d = 0; d < tiling.gridDim; d++) {
                const int64_t delta = (remain % 3) - 1;
                remain /= 3;
                const int64_t idx = cellIdx[d] + delta;
                if (idx < 0 || idx >= tiling.gridExtents[d]) {
                    valid = false;
                    break;
                }
                keyDelta += delta * tiling.gridStride[d];
            }
            if (!valid) {
                continue;
            }
            const int64_t globalCell = base + cellId + keyDelta;
            const int64_t start = cellOffsets[globalCell];
            if (start < 0) {
                continue;  // 空 cell
            }
            int64_t j = start;
            while (j < static_cast<int64_t>(tiling.numX) && keySorted[j] == globalCell && !done) {
```
```
kernel L73-85（查询点 → cell，负值向 -inf 取整 + 钳位）
```
            const float rel = (static_cast<float>(yPtr[d]) - tiling.gridMin[d]) * tiling.invCellSize;
            int64_t idx = (rel >= 0.0f) ? static_cast<int64_t>(rel) : static_cast<int64_t>(rel - 1.0f);
            if (idx < 0) { idx = 0; }
            if (idx >= tiling.gridExtents[d]) { idx = tiling.gridExtents[d] - 1; }
            cellIdx[d] = idx;
            cellId += idx * tiling.gridStride[d];
```

## Q4 截断：确定性 vs 蓄水池（两套并存）

kernel L66-68（种子由查询号与批号散列）
```
    uint32_t count = 0;  // 已写入的有效槽位数（<= maxK）
    uint32_t hits = 0;   // 命中总数（仅 useReservoir=1 时使用）
    uint32_t seed = tiling.seed ^ (i * 2654435761u) ^ (static_cast<uint32_t>(b) * 2246822519u);
```
（正文 L125-135 一带的命中处理：`count < maxK` 直写；`useReservoir` 时按
 `% hits` 抽签替换已写槽位 —— 原文见 kernel L125-137。）

## Q5 host：全设备建索引（min/max/cell/sort/index_select/bincount/cumsum）

host L38-39
```
// Tier2 均匀网格决策与索引构建（全部使用 torch 算子，跨 stream 需在 CellOffset 核前同步）。
// 返回是否启用网格；启用时填充 tiling 网格字段并生成 keySorted/perm/cellOffsets 三个索引张量。
```
host L96-99（文档）
```
  - Tier1 暴力搜索：遍历同 batch 全部 x 点（小输入/高维/大半径默认）
  - Tier2 均匀网格 ...
  - **输出组装**：搜索核写候选 → host 侧 `torch.cumsum` 前缀和 → SIMT 压缩核 scatter 为 `[2, E]`
```

## Q6 实测性能：**没有**（只有 A100 标杆与一份 pytest 骨架）

`test/test_radius_perf.py` L23-33
```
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
```
`docs/zh/radius.md` L112-122
```
## 性能数据

> 待阶段二（Ascend 950PR 环境）实测填实；性能要求：所有用例 ≥ 0.6 倍 A100 标杆（任务书 §7）。

| N=8K,  r=0.8   | 2.118 ms       | TBD |
...
```
