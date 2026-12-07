# `DataCopyPad` 解交错：合法性与语义判决（usfour，2026-11-26 08:2x）

> 主线 §3 的问题：`qyplane` 用 `blockLen=4 B`、GM 基址 `+4/+8 B`（非 32 B 对齐）的 `DataCopyPad`，
> `AGENTS §0.5-5` 把「`DataCopyPad` 长度够但基址非 32 B 对齐」列为已读死 ⇒ 若命中，`v1520`/`v1521` 都要叫停。
> **判决：基址那条不是雷（官方原文明确「GlobalTensor 起始地址无地址对齐约束」），但同一页上还有一条更硬的约束把这条路整条打死。**

## 0. 一句话

| 问题 | 判决 | 依据 |
|---|---|---|
| GM 基址 `+4/+8 B`（非 32 B）能搬吗？ | **能**，`AGENTS §0.5-5` 那条说的是 **UB→GM 的 LocalTensor 基址**，不适用于 GM 基址 | 官方原文 §1 `[VERIFIED by 官方原文]` |
| `srcStride = 8/4 B`（非 32 B 倍数）能行吗？ | **能**，GM 侧 stride 单位就是**字节**，接口本来就叫「非对齐搬运」 | 官方表4 `[VERIFIED by 官方原文]` |
| **`blockLen = 4 B` 搬到 UB 后是"紧排 4 B/块"吗？** | **不是。默认 `PaddingMode::Normal` 每块都补到 32 B**（`dstStride=0` 也不紧凑），补的 dummy = **该块第一个元素**；A2 **不支持**选 `Compact` 模式 | 官方原文 §2 `[VERIFIED by 官方原文]` |
| ⇒ `qyplane`（`blockCount=nq, blockLen=4`，读 `qy0.GetValue(q)`） | **语义错，真机会 WA**（`nq=1` 的 c2/c8 恰好对，c1/c7 的 `nq=4` 错） | 推论 `[UNVERIFIED 推断，依据=官方原文]` |
| ⇒ 主线 §2「点侧一条 strided `DataCopyPad` 替掉 `DataCopy`+`DD×Gather`」 | **同样错**，而且 UB 会涨 2.67×（2048 点 × 32 B × DD） | 推论 `[UNVERIFIED 推断]` |

**⇒ 主线 §4 走 (b) 分支：叫停。** 但停的**不是**「地址对齐」，是「**32 B/块的补位**」——换 `blockLen` 也救不回来（见 §4 唯一合法变体）。

## 1. 官方原文：地址对齐（这一条把主线 §3 的雷排掉）

出处：`https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0265.html`（`DataCopyPad(ISASI)`，2026-11-26 08:2x 自抓正文，HTTP 200）

> **表3 接口参数说明**
> - `dst`：「`LocalTensor` 的起始地址需要保证 32 字节对齐。**`GlobalTensor` 的起始地址无地址对齐约束。**」
> - `src`：「`LocalTensor` 的起始地址需要保证 32 字节对齐。**`GlobalTensor` 的起始地址无地址对齐约束。**」
>
> **表4 `DataCopyExtParams`**
> - `blockLen`：「该指令**支持非对齐搬运**，每个连续传输数据块长度单位为**字节**，取值范围 `[1, 2097151]`，`blockLen` 必须是 `sizeof(T)` 的整数倍」
> - `srcStride`：「**如果源操作数的逻辑位置为 GM，则单位为字节**」
> - `dstStride`：「如果目的操作数的逻辑位置为 VECIN/VECOUT，则单位为 dataBlock(**32 字节**)」
> - `blockCount ∈ [1, 4095]`

⇒ `qyplane` 的 `gqy[qbase*DD+1u]`（8 B 偏移）**合规**；`srcStride=(DD-1)*4` **合规**；UB 侧 `qy0/qy1/qy2` 都是 32 B 对齐的 `LocalTensor` 基址 ⇒ **`AGENTS §0.5-5` 那条对本次调用不成立** `[VERIFIED by 官方原文]`。

**`AGENTS §0.5-5` 那句的真正出处**（本仓读数，已反查到原始上下文）：

- `2_roxy/TRANSCRIPT.md` L227–228：*「**UB→GM** 的 `DataCopyPad`，UB 源基址必须 32 B 对齐。第 162 炮 `v372` 之所以没踩到，是因为它的 UB 源恒在偏移 0。它注释里『长度不是 32 B 倍数也照跑』说的是**长度**，不是**基址**。」*
- `2_roxy/EVIDENCE_H1.md` L1650–1652：*「`v382` 用 `DataCopyPad(og[lo4], ub[(uint32_t)(lo4 - s)], cp)`：UB 源按 `(lo4-s)` 个槽偏移 ⇒ **铁律：UB→GM 的 `DataCopyPad`，UB 源基址必须 32 B 对齐**」*
⇒ **方向是 UB→GM（写），约束的是 LocalTensor；GM→UB（读）的 GM 基址官方明说无约束。** 原始读数只支持「写方向」。`[VERIFIED by 本仓读数]`

## 2. 官方原文：32 B/块补位（这一条把这条路整条打死）

同页，`PaddingMode` 定义（`mode` 是函数模板参数，默认 `PaddingMode::Normal`）：

> `Normal = 0,  // 默认模式，与原有数据搬运格式保持一致，**每次数据搬运都会补齐至32字节对齐**`
> `Compact,     // 紧凑模式，允许单次搬运不对齐，**统一在整块数据末尾补齐至32字节对齐**`

**表1「不同产品型号对函数原型的支持度」**：`Atlas A2 训练/推理系列产品 … 是否支持设置数据搬运模式 mode：**否**`
⇒ 我们判题机是 910B2 / A2 档 ⇒ **只能 `Normal`**，拿不到 `Compact`。

GM→VECIN/VECOUT 参数解释（逐字）：

> - 「当 `blockLen+leftPadding+rightPadding` 满足 32 字节对齐时，若 `isPad` 为 false，左右两侧填充的数据值会默认为随机值；否则为 `paddingValue`。」
> - 「当 **`blockLen+leftPadding+rightPadding` 不满足 32 字节对齐**时，框架会填充一些假数据 dummy，保证左右填充的数据和 `blockLen`、假数据为 **32 字节对齐**。**若 `leftPadding`、`rightPadding` 都为 0：dummy 会默认填充待搬运数据块的第一个元素值**」
>
> 配置示例3：`blockLen=48, srcStride=-48, dstStride=1` ⇒「`blockLen+leftPadding+rightPadding` 不满足 32 字节对齐，`leftPadding/rightPadding` 均为 0：**dummy 会默认填充待搬运数据块的第一个元素值**」
> `Normal` 模式示例：`blockLen=48, rightPadding=16, dstStride=0` ⇒「目的操作数相邻数据块之间无间隔，**注意数据块包含 leftPadding/rightPadding 数据**。**目的操作数的总长度为 192 字节**」（= 3 块 × 64 B）

⇒ **`blockLen=4`、`dstStride=0`（无 pad）在 UB 里得到的是「每 4 B 有效 + 28 B 重复该块首元素」的 32 B 块**，
`qy0` 的实际布局是 `qy0[8*q] = y0(q)`，而 `qy0.GetValue(q)`（`v1520` L1272–1274 与 QT 段）读到的是
`qy0[1..7]` = `y0(0)` 的复制 ⇒ **`q=0` 对，`q≥1` 全错**。
`dstStride=0` 不是"紧凑"，是"块与块之间无**额外**间隔"——块内部那 28 B dummy 照样在。`[VERIFIED by 官方原文]`

## 3. 本仓反查：这个形态从来没有上过机（所以从来没被证伪）

| 包 | `NRC_GM_PLANE` | 上过机？ | 证据 |
|---|---|---|---|
| `v336-norecheck` | **1** | **否** | `build/shotlog.tsv` 无该变体任何一行 |
| `v380-notab` | **1** | **否** | 同上（`v380-lown`/`v380-p6lazy` 是另两个包） |
| `v440-soadma` | **1** | **否** | 同上 |
| `v340-gridgm` | **0** | 是（c1 `Pass` 49.077 / c2 `Pass` 13.700，`6aff622185ad43bbe032d092`） | **但跑的是 B 路 `DataCopy`+`Gather`**，对 A 路零信息 |
| `v940-c2vec`（现行基准，33.595） | **0** | 是 | L882 自述：*「1 = 平面里直接算（strided `DataCopyPad`，`blockLen = 4 B`，**未经真机验证**；快一点…）」* |

⇒ **`blockLen=4` strided `DataCopyPad` 在本仓历史上一次也没被执行过**；`v940` L1169–1175、`v340` L1106–1112、
`v1520` 的 `qyplane` L1251–1282 三处是同一个从未验证的形态（前两处还在 `#if 0` 里）。
另注：`v340` L921 的注释把「`DataCopy`+`DD×Gather`」标注为「**已上机证过**」的搬运方式 ⇒ 方向是**反的**：
被证过的是现在这条路，不是 DMA 路。`[VERIFIED by 本仓读数]`

## 4. 唯一合法的"DMA 解交错"变体（= 另一个算法，不是一个补丁）

要让 DMA 把交错点阵拆开，`blockLen` 必须 ≥ 整个点（`DD*sizeof(T)`：D=3 fp32 = 12 B / D=2 = 8 B / fp16 D=3 = 6 B），
此时每点正好补成**一个 32 B DataBlock**，值是「`DD` 个分量 + dummy」⇒ 这**不是 SoA 平面**，是
`docs/research/us_engineering.md` §3 的 **V-1024「一点 = 一个 DataBlock」**形态（该文已标 §3.5「探针③ 12 B×1024 DMA 吞吐」为生死线、从未测）。

代价（本仓价表）：

| 项 | 现值（3 平面 + `Gather`） | 一点一 DataBlock |
|---|---|---|
| UB（D=3，`bulk=2048`） | `3 × 2048 × 4` = **24 KB** | `2048 × 32` = **64 KB/平面**；3 平面 = **192 KB ⇒ 超 UB** |
| 下游 | `CompareScalar` + `GatherMask`（`al` 元素宽） | 必须 `BlockReduceSum`（8 lane→1 值），`al` 变 `al/8`，**且归约是二叉树序 ⇒ 与 `dx²+dy²+dz²` 不同序，必须重验精度** |
| 结论 | — | **不是一个包，是一条新算法线**，且 `bulk` 要降到 1024 才放得下（块访问次数翻倍） |

⇒ **主线 §2 的"同一个调用替掉解交错"在 `blockLen=4` 下不成立；改成 12 B 后它变成 V-1024 重写。**

## 5. 对 `v1520`/`v1521` 的处理（下一步，不用上平台）

`qyplane` 与 `gmask`、QT **不耦合**：QT 需要的是 `qy0[q]=y0(q)` 这个 **SoA 布局**，而 `v940` 原来的
逐查询 `SetValue` 循环（L1136–1149）**本来就产出同一布局**，只是每查询多 `DD` 次 GM 标量读（73 cycle）。
⇒ **`v1522` = `v1520` 去掉 `qyplane`（只回退 10 行填充循环），保留 `gmask` + QT 两个机制**，语义恢复合法。
代价：c1/c7 每查询 +219 cycle、c2/c8 +146 cycle（即 `qyplane` 原本要省的那笔钱全部退回）。
`v1521`（host-only B 规则）叠在 `v1522` 上重发即可，host 那行与内核无关。

**预登记（若将来误发 `v1520` 本身，应当看到的确诊签名）**：`nq=1` 的 c2/c8 正确、`nq=4` 的 c1/c7 **WA**；
反证条件 = 四格全 Pass（则说明本页 §2 的原文在 910B2 上不成立，本文件 §2 作废）。
