# sync_69 · k70（solve/lstsq 支线：XDU 21 头 / njust 中段 / jnu 12 头 / xjtu 主干）待合并条目

> 出处：`XDU_XDU-BTD/code/lstsq/op_kernel/*.h`（简写 XDU·文件:行）、`njust_njust666/code/solve/op_kernel/linalg_solve.cpp`（简写 NJ:行）、`jnu_op-dhltat/code/splineconv/op_kernel/*.h`（简写 JNU·文件:行）、`xjtu_qingmengyaxinghe/code/splineconv/op_kernel/spline_conv.cpp`（简写 XJTU:行）。全文见 `69_solve与lstsq支线补全.md`。
> 注：本段源码无 µs/% 实测数据，R2 条目均为结构性证据（原文注释自证处已标明）。

## R2 死亡名单新增

- "共享 Operations 层有运行时分派"——被证伪：XDU 共享函数体只剩 `{kernel.Xxx(...);return;}` 直通壳（XDU·workspace:69-74、triangular_solve:20-25、refinement:20-33、lu_factorization:20-25），逻辑全在 kernel 类同名方法里；壳层无逻辑可读。
- "广播 MulAddDst 消元全面板启用"——被证伪：仅前三/四列启用（XDU·blocked_lu256:156 `count>=128u&&c<3u`；panel_lu200:179 `count>=104u&&c<4u`），剩余列 counter-mask Axpy 更省——广播不总是更快。
- "masked Gather 只访问掩码内地址"——被证伪（读侧全量）：NJ RootN50_ColumnMajor50:4446-4451 注释自证 "Gather may read all repeat indices even with masked output"，CI 表必须 pad 到 128 词；写掩码≠读掩码。
- "向量归约要折到 1"——被证伪：三家都折到 8 lane 后标量收尾（NJ SmallCrout:625 `span>8`；JNU·support_math FastReduce:19-31；XDU·residual FinishScalarResidual:206），折到 1 是指令浪费。
- "packed DMA 一定快于标量对"——被证伪（JNU 实测回退）：single_edge:23-25 注释 "This matrix resource family regressed under packed feature DMA in stable ABBA. Keep its original paired scalar support arithmetic"——优化被实测否决后保留旧路径。
- "权重先插值再乘特征"——被证伪（溢出风险）：JNU·row_owner:229-237 注释 "Interpolating W first can overflow at max_float even when x@W and the required output are finite"——必须先 x@W 再乘 basis 系数。

## R4 案例库新增（K409-K416，最多 8 条）

- K409 方向性错误：owners 非 2 幂时静默漏边。症状：图算子部分节点输出未写、无任何报错。根因：XJTU:1219 `(target&(owners-1))==owner` 位与认领隐含 owners 为 2 幂，无 static_assert。证据：XJTU KernelSplineResident::ScanRouting 全函数。修法：host 校验 owners 为 2 幂或改取模认领。
- K410 方向性错误：masked Gather 偏移表未 pad 全 repeat 量。症状：随机读越界/读脏数据，仅大 N 触发。根因：NJ:4446-4451 注释自证读侧按 repeat 全量访存， RootN50 用 `RootN50_paddedCI` 扩到 128 词化解。证据：NJ RootN50_ColumnMajor50::Init/Process 对照。修法：所有 Gather 索引表按 repeat 粒度补齐合法地址。
- K411 方向性错误：降级路径少发同步事件。症状：混合核（AIC+AIV）流水在 fallback 分支挂死或读到旧值。根因：NJ D16Identity:1731-1736 注释 "Keep the exact AIC stage/flag counts"——恒等路径也要发满事件；XDU qr_factor_diagnostic 入口（:425-428）CrossCore flag 4/5/6/7 成对同理。证据：NJ Lanen256_CubeLUT16::D16Identity vs D16。修法：降级分支保留原 stage/flag 计数，只替换计算体。
- K412 方向性错误：pivot/perm 表跨 float/int32 编码混用。症状：行置换错乱、解向量错列。根因：XDU 把 pivot 存 float 位型（lu_factorization:65 `piv[j]=float(int32_t(pick))`，读回 triangular_solve:38 `int32_t(piv[j])`），njust 家族用 int32 数组——两族直接互抄必错。证据：XDU·lu_factorization:65 vs NJ Solver pivots（:2255 `pivots=Get<int32_t>()`）。修法：移植前先对表确认置换表编码。
- K413 方向性错误：先插值 W 再乘 x。症状：极端输入下 Inf/NaN，而逐边手算结果正常。根因：JNU·row_owner:229-237 注释自证凸权重和可溢出 max_float，即使最终结果有限。证据：JNU Message（product-before-basis 顺序）与 ContractCanonicalBilinear:34-65 重结合注释。修法：保持 x@W→乘 basis 顺序；重结合需单独精度测试。
- K414 方向性错误：幂迭代阶数编译期定死。症状：病态矩阵残差超门、健康矩阵浪费 3-4 次全幂迭代。根因：XDU 按 H² 实测误差分级选阶（vector256_dispatch:220-227，<2^-12 二阶/<2^-10 三阶/<2^-6 四阶/否则七阶），阶数是运行期数据决策。证据：XDU SelectActualE2 全函数。修法：迭代类算法的轮数由设备侧误差门控，host 只给上限。
- K415 方向性错误：把 njust 两种残差门互换。症状：Jacobi 预条件链误判失败（或 GJ 链放行坏解）。根因：SharedResidualSolve16 用 `rn<=2.5e-9*(bn+1e-20)`（NJ:1985），MatchedJacobi 用 `rmax<=5.0e-5*(bmax+1e-20)`（NJ:3617）——差 4 个数量级，各自绑定算法角色。证据：NJ 两处 Guard 对照。修法：门限与算法角色绑定注释，移植时成对搬运。
- K416 方向性错误：killed-arena 复用后不重载消费者。症状：复用缓冲做残差后，三角求解读旧数据、结果随机错。根因：NJ:1943-1945 注释 "Residual temporaries intentionally retire both resident triangles. Reload all consumers before using them again"——省内存的复用必须把重载计入成本并执行。证据：NJ SharedResidualSolve16::Process（:1945 LoadTriangle+Rx 重载）。修法：复用点之后显式重载全部消费者，或将复用约束写进 static_assert。

## R5 触发器新增（三段式：看到 → 想到 → 证据行号）

- 看到"两核各算全解但只有本核列对"→ 想到：float 位型按 int32 原子 Min/Max 合并，其它列掩码填 INT_MAX/INT_MIN（XDU·workspace:192-255）。
- 看到"求逆结果是否可信"→ 想到：幂和校验——A·A⁻¹ 对角和/因子行和折半后逐行 ∈[0,1e30]（XDU·workspace:60-64、tiny_fallback:135-138），比逐元素检查便宜。
- 看到"免主元求什么时候安全"→ 想到：对角 ≥ 输入最大值/8192 门（XDU·tiny_fallback:98，inputScale 先 ReduceMax）。
- 看到"归一化/防溢出因子"→ 想到：指数域位型造 2^(253-e)（XDU·qr_vector_common:136；NJ:3659），两次移位免 log/pow。
- 看到"迭代类算法轮数"→ 想到：误差分级选阶/轮（XDU vector256_dispatch:213-232 三级门 2^-12/2^-10/2^-6；njust 0.1 变化门 rescue NJ:909-911）。
- 看到"多 RHS 回代逐列循环"→ 想到：8-RHS 打包 MulAddDst，`{stride/8,1,0,8*blocks,8,0}` 填满 64 lane（NJ Solver UpdateRows:2576-2593）。
- 看到"fp32 长求和精度不足"→ 想到：sigma 提取精确归约——公共 2 幂 + 指数上界 +logd+2 + 域校验 (>13&&<254)（NJ RowResidual:3133-3164；SharedDot2:1888-1897；XDU 拆位用 And 0xfffff000 掩码异途同归，residual:28-31）。
- 看到"逐行找占用的输出行补零"→ 想到：CLZ 从高到低枚举占行、区间 CopyPad 补零（JNU·sparse_math:163-187；static_graph:125-150），重复目的地共享一个 bit。
- 看到"int64 标量读慢"→ 想到：拆 2 个 uint32 词视图读（XJTU NodeIndex:1029-1034）。
- 看到"图分核扫描全边表"→ 想到：E/N 比值大时改私有边桶——UB 攒批 (dest<<32)|edge 打包一次下发（JNU·row_owner BuildOwnedEdgeList:303-314 vs Direct:264-288）。
- 看到"残差门验收带 b 范数"→ 想到：rn ≤ c*(bn+1e-20) 相对门（NJ:1985/3617 两档），与 XDU 域检查 [1e-30,1e30]（workspace:44）互补。

## R11 分诊表新增（四段：症状 → grep → 查 → 定位）

- 图算子部分节点输出未写且无报错 → grep `owners-1`（XJTU:1219）→ 查 owners 是否 2 幂、ScanRouting 认领条件 → 若 host 传入非 2 幂即 K409。
- 大 N 随机脏数据、小 N 正常 → grep `paddedCI|Gather(` 于目标文件 → 查 Gather 索引表是否 pad 到 repeat 全量（NJ:4446-4451 范式）→ 未 pad 即 K410。
- fallback 分支挂死或混合核读到旧值 → grep `SetFlag<HardEvent|CrossCoreSetFlag` → 数 fallback 路径的事件计数是否与正常路径一致（NJ:1731-1736）→ 少发即 K411。
- 行置换后解错列 → grep `piv\[|pivots` → 查置换表元素类型是 float 位型还是 int32（XDU·lu_factorization:65 vs NJ:2255）→ 混用即 K412。
- 极端输入出 Inf 但手工验算正常 → grep `Interpolating W first|ContractCanonical` → 查权重插值与特征乘的顺序（JNU·row_owner:229-237）→ 顺序反了即 K413。
- 病态矩阵迭代不收敛/健康矩阵迭代太慢 → grep `errorSquared|0.000244140625|2.5e-9|5.0e-5` → 查选阶/轮数门是编译期还是运行期（XDU:220-227；NJ:909-911/1985/3617）→ 编译期定死即 K414，门互换即 K415。
- 复用缓冲后读旧值 → grep `Reload all consumers|retire both`（NJ:1943-1945）→ 查复用点之后是否显式重载 → 缺重载即 K416。
- XDU 代码读不懂类型 → grep `#define Zq`（lstsq_transport_alias.h:16-27）→ 用解码表还原（Zq5=HardEvent、ZqB=SyncEdge、Zq7=LocalTensor…）→ 62 号 4.2#10 的"构建期注入"说法以此修正。
