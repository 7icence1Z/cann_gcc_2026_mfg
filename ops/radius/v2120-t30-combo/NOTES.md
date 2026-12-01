# v2120-t30-combo

- **血统**：父包 `v2116-t29-combo`（继承自 `v2102-c3-csr-unlock`，T26 39.060）
  - 父包 md5：
    - `op_host/radius.cpp`: `0fecb0d80f030b3da24c74daea503df4`
    - `op_kernel/radius_tiling.h`: `1036a15004028cf2b3069319c56a7618`
    - `op_kernel/radius.cpp`: `f215457a977a5f2d7104b04cf551a31f`
    - `op_kernel/tiling_key_radius.h`: `afada4ae46bf3485043760dd0bd40bde`
- **合并变量（全部正交）**：
  1. `op_host/radius.cpp` <- `v2119-us4-sub5`：`thin_h` 拆成 `thin0` (c1/c7，与 v2115 逐字一致) + `thin1` (c2/c8，`needC=200`)，压低 c2/c8 blockDim。
  2. `op_kernel/radius.cpp` <- `v2117-c4-2x-stage3` (M1)：Stage 5 邻域按 x 行合并为连续 run（DD=2 每格 9->3 run，DD=3 每格 27->9 run），削减 3x 池 DMA 次数。
  3. `op_kernel/radius.cpp` <- `v2118-c3c5-fp16-fast` (A1+A2+A3)：`f16s` 格数起步档按 `sqrt(n/k)` 选取（c3 32->16）；`f16s` 池装填按组 bulk DMA + 单道 barrier + 批量 Cast；`myf` 写游标折叠扩展至 `DD==3` 与 `DD==2 && FP16`。
  4. `op_kernel/radius.cpp` 编译时间根治（解决 T29 600s Compile Error）：
     - `KernelRadius<DT_X, SMALL_US, USE_CSR>::Process()` 的 `RadiusGlobalCSR` 与 `RadiusRunSegs` 分发改用 `if constexpr (sizeof(DT_X) == 2u)`（每个 tiling key 只编译对应 FP16/FP32，模板实例减半），并合并重复的 `RadiusGlobalCSR<2, false>` 调用点；
     - `RadiusRunRange` 改用 `if constexpr (!FP16)`；
     - `RadiusUbDirect` 改用 `if constexpr (DD != 2 || FP16)`；
     - 显式实例化 `RadiusGlobalCSR<..., RadiusCsrNoSync>` 用 `#ifdef RADIUS_CPU_SHIM` 隔离出真机 TU；
     - 重型模板函数（`RadiusGridScan` / `RadiusTile4Scan` / `RadiusQueryCells` / `RadiusSmallDirect` / `RadiusUbDirect` / `RadiusGlobalCSR`）加 `__attribute__((noinline))`。
- **非已封方向 / 否定变量记录**：
  - 不涉及已闭线（造表向量化、FMA、fp16 打包、块级 AABB、一维 F2 桶、标量 qgrid、写端预填/攒批）。
  - 否掉方向/保留：沿用 `v2116` 与 `v2117/v2118/v2119` 经验证的路线；未采用高风险的大规模 Stage 5 跨核重排或未测原语。
- **预期增益与预登记判据 `[UNVERIFIED]`**：
  - 预期 `[UNVERIFIED]`：真机编译在 600s 内通过并 8/8 Pass；综合 c1/c2/c7/c8 (`v2111`+`v2115`+`v2119`)、c3/c5 (`v2112`+`v2118`+M1)、c4 (`v2113`+M1)、c6 (`v2114`+M1) 多格提速，预期均分相对 T26 (39.060) 明显抬升（>+2.0 分）。
  - 预登记判据：若 8/8 Pass 且编译通过，逐格记录实测 us 并与 T26 基线对比，作为下一轮 (T31) 大提速基线；若仍有任意格未达预期或退化，定位具体变量并拆分迭代。
- **提交记录**：未发（T30 待发）。
