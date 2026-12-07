# Ascend 910B 高性能工程套路库 (CANN 9.0.0 实证)

> 收录在 CANN 9.0.0 (`Ascend 910B / dav-c220`) 编译与模拟器/真机环境核验通过的高性能模式，覆盖 **点云抓取、幂律图计算、变长邻域输出、科学仿真（FFT/复数）** 四类算子，并保留 `#ifdef ASCENDC_CPU_DEBUG` 孪生调试兼容性。

---

## 1. Raw `__ubuf__` + 安全对齐搬运封装（消除高层包装开销）

进入 `< 1.3x` 精细打磨区间（尤其微秒级 Small Case 与高频内层循环）时，用 `UbCtx` 让真机直走 `__ubuf__` 硬件原语、CPU 仿真自动回退 `LocalTensor`：

```cpp
struct UbCtx {
#if defined(ASCENDC_CPU_DEBUG) && ASCENDC_CPU_DEBUG == 1
    AscendC::LocalTensor<uint8_t> baseTensor;
#endif
    __ubuf__ uint8_t* ptr;

    template <typename T>
    __aicore__ inline __ubuf__ T* At(uint32_t byteOff) const {
        return reinterpret_cast<__ubuf__ T*>(ptr + byteOff);
    }

#if defined(ASCENDC_CPU_DEBUG) && ASCENDC_CPU_DEBUG == 1
    template <typename T>
    __aicore__ inline AscendC::LocalTensor<T> TensorAt(const __ubuf__ T* p) const {
        const uint32_t off = static_cast<uint32_t>(
            reinterpret_cast<const __ubuf__ uint8_t*>(p) - ptr);
        return baseTensor[off].template ReinterpretCast<T>();
    }
#endif
};
```

### ⚠️ 真机原语安全红线与零分支搬运技巧（严防线上 0 分）
1. **禁止无保护跨页多搬 GM**：对非 32B 对齐 GM 读取，仅当已知**前向不越过输入张量基址 (`srcElemOff * sizeof(T) >= 32`) 且后向不越过张量总字节 (`endAlignedBytes <= totalTensorBytes`)**、并且目标 UB 缓冲区**额外预留了 `+64B` 安全垫**时，才允许向下对齐 32B 用 `copy_gm_to_ubuf` 快读；首尾边界一律走 `copy_gm_to_ubuf_align_b16/b32` 或 `DataCopyPad`！
2. **`IS_PURE` 编译期零分支 32B 搬运**：当 `TilingKey` 已在 Host 编译期保证 `N * stride * sizeof(T) % 32 == 0` 且输出对齐 32B 时，热路径直接走单条 `copy_gm_to_ubuf` / `copy_ubuf_to_gm`，删除 `copy_*_align_b32` 冷分支；并将小块非对齐输入（如 `new_xyz`）统一用零分支 `byteAddr & ~31ULL` 向下对齐搬运，可提早发射 `MTE2`、缩减 `.text` 体积并降低标量寄存器溢出（`ST_XD_XN_IMM [X30+...]`）。
3. **`lenBurst` `uint16_t` 上限**：`copy_gm_to_ubuf` 的 `lenBurst` 最大为 `65535`（约 2 MB），单次超大搬运须循环切块。
4. **向量掩码必恢复**：局部修改 `set_vector_mask(hi, lo)` 处理尾拍后，离开前必须立即恢复 `set_vector_mask(~0ULL, ~0ULL)`；调用 `vbrcb` 前务必保持全开掩码 `(-1, -1)`。

---

## 2. 910B 真实 48-Bank (`1536B` 六相位 + 严格 `256B` 对齐) 零冲突规划

**硬件事实与真机实证**：
- 910B 的 192 KB UB 由 **48 个 Bank**（每行 32B）组成，划分为 **16 个 Bank Group**（`Bank k, k+16, k+32` 同属 Group `k`；Group 周期 `512B`，全 Bank 周期 `1536B`）。
- **两大避坑**：
  1. **严禁用 `+64B / +128B` 非 `256B` 对齐偏移**：真机实测破坏 `256B` Vector Repeat 对齐会导致热循环退化 `+0.2~0.6 ms`！
  2. **避免同相位或同 Group 碰撞**：`0` 与 `512` 虽处不同物理 Bank（`0..7` vs `16..23`），但同属 `Bank Group 0..7`；而 `0`（Group `0..7`）与 `256`（Group `8..15`）既满足 `256B` 对齐，又完全落入不同 Bank Group 与不同物理 Bank！

**实证解法**：所有 Vector 池严格 `256B` 对齐，在 **`1536B` 全周期内分配 6 个独立物理 Bank 相位 (`0, 256, 512, 768, 1024, 1280`)**，且将同一条指令的 `src0` 与 `src1` 配对在奇偶异侧（如 `(0, 256)`、`(512, 768)`、`(1024, 1280)`，`dst` 取第 3 个不重叠相位，out-of-place 发射）：

```cpp
__aicore__ inline uint32_t AlignUpU32(uint32_t v, uint32_t align) {
    return ((v + align - 1U) / align) * align;
}

// 保持严格 256B 对齐，并将偏移落入 1536B (48 Banks) 的指定相位 phase ∈ {0, 256, 512, 768, 1024, 1280}
__aicore__ inline uint32_t AlignToPhase1536(uint32_t off, uint32_t phase) {
    const uint32_t aligned = AlignUpU32(off, 256U);
    const uint32_t cur = aligned % 1536U;
    const uint32_t delta = (cur <= phase) ? (phase - cur) : (1536U - cur + phase);
    return aligned + delta;
}
```

- **小规模编译期常量池步长 & `1024B` 行步长**：当每核查询数有编译期上界（如 `qCount <= 16`）时，直接取 `constexpr kPoolStride = 0x4300U`（`% 1536 == 256`）让 5 池自然落入 `0/256/512/768/1024` 相位，彻底省掉运行时 `AlignToPhase1536` 的 64-bit 魔数除法；每 query 行步长扩至 `1024B`（`% 512 == 0`）可消除奇数 `k` Bank-Group 冲突，同时让单条 `vcmpvs_lt` 一次性产出 32B 对齐掩码。
- **树形归约 ping-pong 缓冲同样需 3-way 错相**：AABB `vmin/vmax` 归约树若 `maxWorkA` 与 `src + kVecW` 撞同一 `1536B` 相位，Level-1 `vmax` 会产生 100% Bank 冲突；须把 `minWorkA / maxWorkA / minWorkB / maxWorkB` 排入 `512 / 1024 / 0 / 256` 等与输入 `(0, 256)` 严格错开的相位。

---

## 3. `ASCENDC_TPL` 多档编译期合体与模块化拆 `.h`

### 3.1 多档编译期特化（兼顾公开榜极速与隐藏集泛化）
把运行时分支提升为 Host `TilingKey` 编译期常量，严禁为了小规模快路径删掉大规模通用路径：
- **档位 A（极小 Shape 减负档）**：`N <= 64` (FP32) / `128` (FP16) 或极小输出规模——**少开核甚至单核运行**（规避多核启动头开销与 512B L2 伪共享）、简化 `TPipe`/队列初始化与 Host Tiling 计算，零循环展开直出。
- **档位 B（全 UB 常驻档）**：工作集 `< ubBudget`（如 `<= 144 KB`），参考数据搬入一次常驻 UB 反复复用。
- **档位 C（通用流式保底档，必留！）**：任意超大 `M / N / E / K`（如千万级图边或 `65536` 矩阵）分 Tile 流式处理，保证隐藏测试集稳定通过。

### 3.2 模块化拆 `.h` 工程结构（CANN 9.0.0 `ASCENDC_TPL` + CANNJudge 实测兼容）
避免把多档 `TilingKey` 策略堆进数千行单文件导致 I-Cache 抖动和 Agent 改东坏西。**只拆平铺 `.h`、不新增 `.cpp`、不改任何 CMake、不移动模板原有 `*_tiling.h`**：

```text
op_kernel/
├── furthest_point_sample_tiling.h       # 模板自带：TilingData 结构体（保持在 op_kernel/ 勿移动）
├── tiling_key_furthest_point_sample.h   # 模板自带：ASCENDC_TPL_ARGS_DECL / SEL
├── furthest_point_sample.cpp            # 极简入口（~50 行）：仅 #include + if constexpr 分发
├── fps_utils.h                          # 公共 __aicore__ inline 原语（UbCtx、对齐搬运、归约）
├── fps_kernel_small.h                   # 策略1：极小 N 单拍快路径（150~300 行）
├── fps_kernel_ub_resident.h             # 策略2：中规模全 UB 常驻路径（150~300 行）
└── fps_kernel_large_tile.h              # 策略3：大规模通用流式保底路径（守住 90% 隐藏集）

op_host/
├── furthest_point_sample.cpp            # 模板自带：OpDef 注册 + TilingFunc 分发入口
└── fps_tiling_strategy.h                # 各档位 UB 预算核算与核数/TilingKey 决议辅助
```

入口 `op_kernel/furthest_point_sample.cpp`（严格兼容 CANN 9.0.0 `ASCENDC_TPL` 编译期常量折叠）：
```cpp
#include "kernel_operator.h"
#include "furthest_point_sample_tiling.h"
#include "tiling_key_furthest_point_sample.h"
#include "fps_kernel_small.h"
#include "fps_kernel_ub_resident.h"
#include "fps_kernel_large_tile.h"

template <typename DT_XYZ, bool IS_FAST, bool IS_SINGLE_REP>
__global__ __aicore__ void furthest_point_sample(
    GM_ADDR xyz, GM_ADDR idx, GM_ADDR workspace, GM_ADDR tiling) {
    REGISTER_TILING_DEFAULT(FurthestPointSampleTilingData);
    GET_TILING_DATA_WITH_STRUCT(FurthestPointSampleTilingData, td, tiling);
    if constexpr (IS_FAST && IS_SINGLE_REP) {
        RunFpsSmall<DT_XYZ>(xyz, idx, td);
    } else if constexpr (IS_FAST) {
        RunFpsUbResident<DT_XYZ>(xyz, idx, td);
    } else {
        RunFpsLargeTile<DT_XYZ>(xyz, idx, td);
    }
}
```
> **CANNJudge 后端硬校验约束**（已同步写入 `cannjudge_cli.py --dry-run` 拦截）：新建文件必须平铺在 `op_kernel/` 或 `op_host/` 根层（禁止建子目录），文件名须匹配 `^[\w][\w.-]*\.h$`（**仅限 `.h`，禁用 `.hpp`**），且单题新建文件数不超过 **20 个**；修改特定 Case 时只动对应策略 `.h` 文件，零跨档回归风险。

---

## 4. 点云与几何查询套路（`FPS` / `BallQuery` / `CylinderQuery`）

1. **AoS `[N, 3]` 拆 SoA**：
   - 通用尺寸：预生成一次字节偏移表 `off[i] = i * 3 * sizeof(T)`，以 `base = 0, sizeof(T), 2*sizeof(T)` 做 3 次 `Gather` 拆出连续 `x[], y[], z[]`。
   - 常驻尺寸（`N <= 2048`，须由 `TilingKey` 限定）：用 9 条 `vector_dup` 构造 `0x9249249249249249ULL` 周期位图环配合 `GatherMask` 零 `S_V` 同步提取；极小尺寸（`N <= 128`）则可用 `uint64_t` 成对标量写（编译为 `STP`）把 `mod-3 ring`、`rowOff64` 与 `iota` 搭车同一次 `S_V` 并完全隐藏在 `MTE2` 后，砍掉多条 `MOVEMASK`。
2. **纯 `PIPE_V` 广播替代 64-way Bank-0 冲突 `vgather(zero)`**：
   - 索引不足 `nsample` 需补首个命中值时，禁止对全 0 偏移做逐行 `vgather`（64 通道同读 Bank 0，吞吐跌至 ~15 cyc/rep），也禁止为读首元素在热路径插入 `V_S`。
   - 改为 `1×vgather(rowOff64)` 一次性抽出各 query 首元素（`rowOff64` 搭车 `BuildIota32Raw` 既有 `S_V`），随后在全开掩码 `(-1, -1)` 下用 `vbrcb` 广播到独立相位池，再三操作数异相位 out-of-place `vmax` 合并；注意确保目标池容量 `>= ((qCount + 7) & ~7) * nsample * 4` 字节。
3. **单次 `V_S` 同时拿极值与最小索引**：每拍 `vcmax` 产出 `(val, idx)` 对，二级 `vcmax` 归约后仅做 1 次 `V_S` 读取。
4. **无依赖指令成组发射**：`dx, dy, dz` 三路减法与平方连续发射后只插 1 次 `PipeBarrier<PIPE_V>()`（避免 `BuildIota32Raw` 等辅助函数尾部与调用方形成连续双 `BAR`）；`CylinderQuery` 将 `rot[b,j]` 9 个标量升 FP32 后用 `Muls + Axpy`（或底层 out-of-place `vmuls + vadd`）向量化扫整块参考点。
5. **输出攒批写 GM**：凑够一批查询的 `int32` 索引（尽量对齐 512B）再一次性 `MTE3` 写出；对极小非 32B 对齐行（如 `nsample=4`），先 `vreducev2(0x0F0F0F0F)` 在 UB 拼成 32B 整块再 `copy_ubuf_to_gm`，避免 `copy_ubuf_to_gm_align_b32`（真机慢 `+0.31 ms`）。

---

## 5. 幂律图 CSR 负载均衡与原子归约套路（`SpmmSum` / `SegmentMinCsr`）

赛题随机图为**幂律度分布（含超级 Hub 节点与大量空行）**，单纯按行均分会导致分到 Hub 行的单核耗时占总时间 90%+：

1. **Host / Kernel 按非零元（NNZ）均衡切核**：
   - 总边数 `E` 平均分给 `usedCores`，每核负责全局边区间 `[eStart, eEnd)`。
   - 每核在首尾用二分查找 `rowptr`（注意 `PIPE_S` 读小段或 `DataCopyPad` 搬入索引窗口）定位起始行 `rStart` 与结束行 `rEnd`。
2. **核内分段快速路径 + 边界行原子合并**：
   - **空行 (`rowptr[r] == rowptr[r+1]`)**：`SpmmSum` 输出填 `0`，`SegmentMinCsr` 按赛题规范填 `0` 及对应 `arg_out`（如 `-1` 或规格指定值）。
   - **完全落在本核内部的完整行 `(rStart < r < rEnd)`**：在 UB 内将 `acc[0..K-1]` 按 FP32 累加完毕，直接常规 `DataCopy`/`DataCopyPad` 写回 GM（零原子冲突！）。
   - **跨核切裂的首尾边界行 (`rStart` 与 `rEnd`)**：
     - 方案 A（`SpmmSum` FP32 或 Workspace FP32）：预清零输出/Workspace 后，仅对首尾最多 2 行开启 `AscendC::SetAtomicAdd<float>()` 写回，随即 `AscendC::SetAtomicNone()`！若输入输出为 FP16，先在 FP32 Workspace 上原子归约，再统一 `Cast` 回 FP16，兼顾负载均衡与 FP32 累加精度。
     - 方案 B（需要严格确定性 `arg_out` 索引的 `SegmentMinCsr`）：每个核将首尾跨界行的 `(partialMin, partialArgIdx)` 写入各自独立的 `workspace[coreId]` 槽位，`SyncAll()` + **`DataCacheCleanAndInvalid`** 后由单核/宿主行核做最多 `coreNum` 项的确定性归并（保证相同最小值取最小边/列索引 tie-break！）。

---

## 6. 变长输出两遍扫描套路（`Radius` / `Spspmm`）

当输出张量有效长度依赖输入值（部分模式预分配固定上界或需紧凑写入 COO）时：
1. **Pass 1（并行计数）**：多核切分查询点 `y[i]` 或稀疏行 `A[i,:]`，仅在 UB 计算命中掩码/交集个数 `cnt[i]`，攒批写回 `workspace_counts[i]`。
2. **全局前缀和（Offset 决议）**：`SyncAll()` 后刷 `DCCI`，对 `workspace_counts` 计算前缀和 `offset[i]`（数万元素内单核 Vector 分段累加微秒级完成，百万级可两级块前缀和）。
3. **Pass 2（无锁精准写回）**：各核按已确定的 `[offset[i], offset[i+1])` 并行重算/从缓存写出紧凑 COO 结果（非 32B 对齐分段合并到 UB 凑整 32B 块再写 GM，仅核区间首尾用 `DataCopyPad`）。

---

## 7. 科学仿真套路：AIC Cube 2D FFT 与复数向量化（`3180~3201`）

1. **`FourierTransform2D` & `FusedPropStep` — AIC Cube `Matmul` 矩阵乘化**：
   - 二维 DFT 满足可分离性：$Y = F_N \cdot X \cdot F_M^T$，其中 $(F_N)_{k,n} = e^{-2\pi i kn/N}$。
   - 将复数拆分为实虚部分块矩阵乘：$(A_r + i A_i)(B_r + i B_i) = (A_r B_r - A_i B_i) + i(A_r B_i + A_i B_r)$。
   - 对中小及中等尺寸 $N, M$（例如 $N, M \le 2048$），在 AIV 用 `Sin` / `Cos` 动态生成旋转因子矩阵写入 Workspace，直接调用 **AIC Cube `Matmul`（FP32 / HF32 视赛题 `atol/rtol` 精度门槛选型）** 完成两次矩阵乘；在 **`FusedPropStep`** 中，正变换结果保留在 Workspace/L2，AIV（包裹 `#if !defined(__DAV_C220_CUBE__)`）顺手完成频域乘传递函数 `h`，紧接着 AIC 执行逆变换矩阵乘，省去传统三算子间的外部调度与重复搬运！超大 $N$ 可结合 Four-Step FFT（$N = N_1 \times N_2$）拆成两次小矩阵乘 + Twiddle 逐点乘，全程吃满 Cube 算力。
2. **复数 `[re, im]` 交错存储零额外 UB 解交织 / 重交织**：
   - `complex64` 在内存中等价于 `float[2*L]`（偶下标 `re`、奇下标 `im`）。
   - **解交织（零掩码张量开销）**：直接调内置奇偶模式 `GatherMask(reDst, src, static_cast<uint8_t>(1), true, 2*L, gmParams, cnt)` 提取偶下标 `re[]`，`static_cast<uint8_t>(2)` 提取奇下标 `im[]`（已在 `tikicpulib::Ascend910B1` 实跑确认：`pattern=1` 为 `[0,2,4...]`，`pattern=2` 为 `[1,3,5...]`）！
   - **重交织写回**：若需将 `outRe[], outIm[]` 交错拼回 `[re, im]`，可用步长 `Gather` 或双通道掩码 `Select` 合并连续写出。
3. **复数数值稳定性红线（防隐藏测例 `NaN` 0 分）**：
   - **`ComplexAbs`**：注意 CANN 9.0.0 的 `Hypot` 仅限 `3510+`（910B 不可用），而直接算 `re*re + im*im` 在 `|re| > 1.8e19f` 时溢出为 `Inf`！910B 上应先求 `m = Max(Abs(re), Abs(im))`，做缩放 `m * Sqrt((re/m)^2 + (im/m)^2)`，并用 `Compares` + `Select` 处理 `m == 0` 置 `0`。
   - **`ComplexDiv`**：直接算 `(ac+bd)/(c^2+d^2)` 在大/小分母下必溢出！必须用 **向量化 Smith 公式**：比较 `|c| >= |d|`，当 `|c| >= |d|` 时令 `r = d / c, denom = c + d * r`，`outRe = (a + b * r) / denom, outIm = (b - a * r) / denom`；反之对称令 `r = c / d`，用 `Compare` + `Select` 全向量无分支合并两路结果，与 CPU `torch.div` 极值语义完全一致。
   - **`ComplexExp`**：910B 上 `SinCos` 不可用（仅限 `3510+`），实部用 `Exp(ea, a, count)`，虚部用 `Sin(sinB, b, tmp, count)` 与 `Cos(cosB, b, tmp, count)`，再做两次 `Mul` 得 `ea*cosB` 与 `ea*sinB`。

---

## 8. 910B1 模拟器四象限归因（瓶颈不明时按需运行）

执行 `kernel_audit.py <dir> --sim-cmd "<aclnn_runner>"` 查看 `*_instr_exe.csv` 周期占比后对号入座：

| 周期占比信号 | 主导瓶颈 | 优先动作 |
| :--- | :--- | :--- |
| **`MTE2` / `MTE3` 最高** | **访存受限** | ① 每核 GM 起始尽量 **512B 对齐**；② 合并连续长 Burst 消灭碎块搬运；③ 跨阶段复用 UB 拉大 Tile（UB 紧时优先大块 Single Buffer 或单侧双缓冲）；④ 高频小数据常驻 UB，中间量不落 GM |
| **`VECTOR` 最高** | **算力 / Bank 冲突** | ① `BlockReduce+WholeReduce` 或 raw intrinsic 替高阶 API；② 算术降级（乘倒数替 `Div`、Host 预算常数/平方、砍多余 `Cast`）；③ `256B` 对齐 + `1536B` 六相位 out-of-place；④ 可矩阵化算子换道 AIC Cube |
| **`SCALAR` 偏高 (`> 25%`)** | **标量发射瓶颈** | ① 消内层循环非 2 幂 `/` 与 `%`，改加法递推并把步长/偏移预计算甩给 Host；② 砍 `GetValue/SetValue` 与高频 `V_S`/`S_V`；③ 给未内联设备子函数补 `__aicore__ inline` |
| **各项均低但总耗时高** | **同步气泡 / 负载失衡 / 小 Shape 开销** | ① 消多余 `PipeBarrier` 与 `WAIT_FLAG`、无依赖指令成组发射；② 幂律图按工作量/边数均衡切核；③ 小 Shape 切极简 `TilingKey` 少开核/单核运行，避开 512B L2 伪共享 |

### 8.1 910B 真机 vs 模拟器实证红线（避开“模拟器变快、真机变慢”的坑）
1. **读 Tiling 坚持 `GET_TILING_DATA_WITH_STRUCT`（`MTE2` 批量搬运）**：禁止用标量 `tSrc[i]` 逐字读 GM 替代，多核（`20c`）下会触发 `~1400c` 标量 `LDP` cache miss，真机实测慢 `+0.17~0.36 ms`。
2. **`dav_c220` 硬件指令真实吞吐**：`VMLA` 与 `VAXPY` 均为 **`2 cyc/rep`**（与 `VMUL+VADD` 持平）；欧氏距离做 `vaxpy` 代数展开无吞吐优势，且大坐标/半径边界存在浮点相消风险（易破 `atol=0`）。
3. **模拟器两项系统误差**：
   - **低估 `V_S` 与 `align_b32` 代价**：即使热路径末尾仅插 **1 次 `V_S`**，真机仍稳慢 `+0.16~0.23 ms`；`copy_ubuf_to_gm_align_b32` 稳慢 `+0.31 ms`；
   - **冷 I-Cache 偏移**：模拟器单次运行存在冷 I-Cache miss（每次 `~0.14~0.18 us`），定位关键路径时要同时看 `trace.json` 时间轴，区分真实算力/Bank 冲突与 `CACHEMISS` / `ST_XD_XN_IMM [X30+...]`（寄存器溢出写栈）。
4. **多核分块早停先算最慢核木桶**：均匀分布点云在多查询（`M >= 32`）下高概率出现角点查询扫满全量 `N`，动手写早停前先用脚本核算 `max_core` 工作量占比；若最慢核仍 `> 70%`，早停收益会被 `V_S` 与分块开销吃光。

---

## 9. 隐藏测例 5 类边界必测清单

本地 `cpu_sim_test` 需覆盖以下边界，防止公开 Case 全过但隐藏集翻车：
1. **非对齐质数尺寸**：`N = 1, 7, 31, 65, 129, 1023`，`K = 1, 3, 15, 33, 257`（测 32B/256B 尾块掩码与 `DataCopyPad`）。
2. **超大尺寸分块路径**：超出单核 UB 容量触发多 Tile 外循环与通用保底档位，确认无写死上界越界。
3. **极端数据分布**：全空行、单超级 Hub 行（95% 边集中在 1 行）、全命中/0 命中、阈值恰相等点（`<` vs `<=` 与最小索引 tie-break）。
4. **尾核空载与首尾页边界**：有效任务数 `< GetCoreNumAiv()` 时无 `SyncAll` 死锁，且无越过张量首尾的对齐多读。
5. **FP16 / 复数极值精度**：FP16 按需先升 FP32 计算；复数模长/除法测 `1e20f` 与 `1e-20f` 不出 `NaN/Inf`。
