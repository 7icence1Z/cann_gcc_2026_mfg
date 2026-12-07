# prim 组 NOTES（cb01 闭关，2026-11-26 00:3x 开）

**领地**：Ascend 910B / CANN 910beta3 的**硬件原语面本身**。交付 = 「这台机器还能做什么我们从来没用过的事」+ **官方定价**。
**号段** v1240–v1249（不要求建包）。**本轮无测量手段**：不上平台、不发炮、不做探针包。

## 0. 第一动作合规

已完整读 `build/cb01/BRIEF.md`（129 行）→ 立刻写盘本文件（BRIEF §2 第 8 条）。

## 1. 三个成本中心（BRIEF/FACTS §22 口径，全部沿用，不重新定价）

| # | 成本中心 | 现行单价 | 出处 |
|---|---|---|---|
| K1 | 距离计算（每对 `(x−p)²` 求和 + 比较） | 理想纯矢量 **0.156 cycle/lane**（≈6.4 lane/cycle，64-lane 指令 ≈10 cycle）；D=2 距离+比较 ≥6 条矢量指令/64 对 ⇒ **理想暴力 ≈0.094 cycle/对** | BRIEF §4；FACTS §22 |
| K2 | 掩码压实 / 命中提取（V→S） | 每查询一次 V→S；`GatherMask` ≈ **1.5 µs/核（≈447 lane × 1~2 cycle × 3.75 查询/核）**；每查询 V→S 结构价 ≈**1240 cycle**，其中矢量算术只占 5.3 ns | BRIEF §4；AGENTS §0.1 |
| K3 | 写回 / 空槽填充 | 逐标量 GM 存 ≈ **24 cycle/次**；判题密度 ≈128 次标量 GM 存/查询 ⇒ 56% 的 cells 臂时间 | AGENTS §0.0 |

**已定价四条单价律（FACTS §22，不许重算）**：GM 标量读 ≈280 cycle、UB 标量访问 ≈8.5、掩码字扫描 ≈15、纯矢量 0.156/lane。

## 2. 本轮要回答的五个问题（BRIEF 派给我的 §1–§5）

1. **Cube/AIC 通路**：`Mmad` 910B 官方吞吐（fp16/fp32、单核 MAC/cycle）、`FixPipe` 有效带宽、AIV 能否读 Cube 输出、`SetAtomicAdd`、`Mmad` tile 形状约束。
   **具体问题**：把 `D² = |x|²+|p|²−2x·p` 用 matmul 算，`m×n` 对距离的**每对 cycle 交货价**是多少？（本科目只有模型结论，从没实测过 Cube）
2. **归约/排序/选择原语**：`PairReduceSum`/`ReduceSum`/`BlockReduce`/`WholeReduceSum`/`GetReduceMaxMinCount`/`Sort32`/`MrgSort`/`Gather`/`GatherMask`/`Gatherb`/`Brcb`/`Transpose`/`CumSum`/`Select`/`Compare`/`Vreducev2`/`SetMaskNorm`/`SetMaskCount`/`SetVectorMask`。
   每条：**910B 是否支持 + 类型 + 官方吞吐（el/cycle）+ 最小长度/对齐约束**。
   **要找的**：能把一次 V→S 变成「每 64 查询一次」，或**一次压出 64 个下标**的原语。
3. **数据搬运面**：`DataCopy` 的 `nd2nz`、`DataCopyPad` 全参数语义（`blockCount`/`blockLen`/`srcStride`/`dstStride` 最细粒度与上限）、`DataCopy` 的 `SetLoopModePara`、MTE2 prefetch/双缓冲官方写法、`SetAtomicAdd<float>`/`SetAtomicMax`、UB bank conflict 官方量化。
4. **官方性能实践文档我们没读过的页**：`soa_layout_efficiency`、`overhead_optimization` 子页、`simd_operator_optimization` 全系列，逐页摘「能直接改代码」的结论。
5. **判决表**：只能选三条新原语上真机，选哪三条；每条：重构哪个成本中心 + 预期省多少 cycle + **可能不可用的三种原因**。

## 3. 方法与纪律

- **一律逐字摘录 + 官方 URL**，标 `[DOC]`；官方没给的数字**不编**，写 `NOT GIVEN IN DOC`。
- 判题机历史读数标 `[REAL]` 并给 sid（本报告只引用，不新造）；其余 `[UNVERIFIED]` / `[DOC]`。
- **禁止**：发平台、探针包、改既有文件、git 写、声称实测。
- 官方文档入口两条：`https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_XXXX.html`（API 参考，编号需搜）；
  `https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/...`（性能实践，master 分支）。

## 4. 我打算怎么证伪自己（BRIEF §7 第 3 条）

**每条定价都可能错在四个地方**，报告里逐条写：
1. **把"接口存在"当"接口可用"** —— 910beta3 里不少接口是 `Atlas A2 训练/推理` 支持、`Atlas 200I/500` 不支持，而**判题机是哪一档未确认**。⇒ 每条都抄支持表原文。
2. **把"理论峰值"当"有效吞吐"** —— Cube 的 MAC/cycle 是峰值，`FixPipe` 带宽是理论；两者相乘前必须扣掉 `L0C` 容量、`nZ` 排布、`FixPipe` 逐元素 `Cast`。⇒ 给峰值的同时给「需要什么条件才拿到」。
3. **把 AIV 当 AIC 用** —— Cube 输出在 `L0C`，要变成 AIV 可读必须经 `FixPipe` 落 `UB` 或 `GM`；**AIV 不能直接读 `L0C`**（待逐字核）。一次 `L0C→UB` 的搬运是否计入 MTE 带宽上限，决定整条路线的净收益。
4. **把 `GatherMask` 语义当成"能压出 64 个下标"** —— 它压的是**数据**不是下标；`Gatherb` 才是带位图的数据收集。我们真正要的「下标列表」可能只有 `Sort32`/`MrgSort` 的副产物或 `SetAtomicAdd` 的 GM 自发序能提供。⇒ 这一条是本次最可能翻盘的地方。

## 5. 时间线

- [x] 00:3x 读 BRIEF、写 NOTES
- [x] 01:0x 官方 API 参考：Cube/FixPipe/Mmad 页
- [x] 01:3x 归约/排序/选择原语全表（含 Scatter/Gatherb/GetCmpMask/GetReduceRepeatMaxMinSpr/Sort32/MrgSort/RpSort16/RegTensor/Histograms）
- [x] 02:0x 数据搬运面 + UB bank conflict（2201 版，逐字量化）
- [x] 02:3x 性能实践文档（simd_operator_optimization 全 34 页目录 + 4 页逐字：summary/core_count/mask_reuse/low_latency/bank_conflict）
- [x] 03:0x 判决表 + PRICING.tsv + REPORT.md 落盘（REPORT 61 421 B / 740 行；PRICING 51 行 × 9 列；均 LF、零控制字符）

### 5.1 收口时的三条自我更正（写在这里，别再犯）

1. **我以为"官方一定给了 `Mmad` 吞吐"** —— 逐字读完才发现 **API 参考全系列都不给吞吐**。
   下次任何"官方吞吐"需求，**先去性能实践文档找（给了 4 cycle/掩码调用、2–5× 归约延迟），API 参考只给语义与约束。**
2. **我以为 `soa_layout_efficiency` 存在**（BRIEF 点名）——`404 NoSuchKey`，官方目录树也无此项。**不存在就是不存在，不许硬凑。**
3. **我以为 Cube 只是"贵"** —— 真结论是 **`FixpipeParamsV220` 在 A2 上只有 CO1→GM，AIV 读不到 Cube 结果**。
   ⇒ **凡是"某个单元很快、为什么不用"的题，先去查那个单元的输出能不能到下一个单元手里。** 这比算吞吐重要一个数量级。

## 6. 交付

- `build/cb01/prim/REPORT.md`（≥30 KB，每条带 URL）
- `build/cb01/prim/PRICING.tsv`（机器可读定价表）
- 回报 ≤30 行给 root
