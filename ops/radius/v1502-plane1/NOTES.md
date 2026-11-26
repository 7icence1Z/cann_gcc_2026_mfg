# v1502-plane1 —— `NRC_GM_PLANE 0 -> 1`（唯一变量，一字节）

## 血统
基线 `ops/radius/v940-c2vec`（kernel 134 063 B，md5 `3FDCDA816CE866E4E122719D2524F237`）。
本包 = 基线整目录复制 + `op_kernel/radius.cpp` 一行常量改值，**其余四个文件逐字节不变**。

## 唯一变量（具体到文件与行）
`op_kernel/radius.cpp` L878：`#define NRC_GM_PLANE 0` -> `1`。

## 这个开关是什么（照源码注释逐字）
- L881：「0 = 交织整块 `DataCopy` + `DD` 次 `Gather` 拆平面（= v332/第 140、144 炮**已上机证过**的搬运方式）=> 默认」
- L882：「1 = 平面里直接算（strided `DataCopyPad`，`blockLen = 4 B`，**未经真机验证**；快一点，只在 0 路读数可归因后才可切）」

即 `=1` 把 L1178-1230 的 `#else` 段换成 L1167-1177：

```cpp
DataCopyExtParams cpp;
cpp.blockCount = (uint16_t)nvu; cpp.blockLen = 4u;
cpp.srcStride = (uint32_t)((DD - 1) * 4); cpp.dstStride = 0u; cpp.rsv = 0u;
DataCopyPadExtParams<float> ppp;
ppp.isPad = false; ppp.leftPadding = 0u; ppp.rightPadding = 0u; ppp.paddingValue = 0.0f;
DataCopyPad(c0, gx[(uint32_t)(nbase * DD) + 0u], cpp, ppp);
DataCopyPad(c1, gx[(uint32_t)(nbase * DD) + 1u], cpp, ppp);
if (DD == 3) DataCopyPad(c2, gx[(uint32_t)(nbase * DD) + 2u], cpp, ppp);
```

**这本身就是 AoS->SoA 解交错，做在 DMA 里，没有 `Gather`。**

## 顺带被改掉的三个量（不是额外变量，是同一开关的自然后果）
- L969 `oIXB`：`NB*4` -> **0**（字节偏移表没有读者了，`Gather` 已删）
- L970 `oRAW`：`NB*DD*4` -> **0**（不再需要交织整块）
- L973 `oRAWH`：`(FP16 && !NRC_GM_PLANE) ? NB*DD*2 : 0` -> **0**
⇒ `NB=2048`、`DD=3` 时 **UB 腾出 32 768 B**（`NB→4096` 一直被 UB 顶住的那个缺口）。
- L899 `UNIT = 1`（不再是 `DD*4`）

## 为什么不是已封方向
- `AGENTS §0.5-5` 的「`DataCopyPad` 长度够但**基址**非 32 B 对齐」是**已闭线**，而本包基址是 `+0/+1/+2` 个元素 = 0/4/8 B。**这是本包唯一真正的未知量，必须在平台回答。**
- 但注意：**`v1520-us4qg`（157 KB，已建未发，预登记 +4.6）的 `qyplane` 用的是一模一样的调用形态**（L1251-1282）。⇒ 本包同时是这个形态的**最小、最便宜、带 fail-safe 的判据**：`v1520` 该发不该发，本包的读数直接回答。

## 安全性：自带 fail-safe（这是本包敢在未知量未决时存在的唯一理由）
`#if NRC_GM_PLANE` 之后编译进 **探针 2**（L1029-1053）：每次进 `RadiusGridScan` 先搬前 8 个点、
与 GM 真值逐元素比，**不一致就 `return false`** ⇒ 调用方退回标量链 ⇒ 结果仍然正确（只是慢）。
⇒ 若 `blockLen=4` 的语义不是预期，**不会 WA，只会不变快**。

## 预期增益 `[UNVERIFIED]`
`Gather = 1.19 cycle/元素`（`FACTS` §17.1 / §49.1，且 `usfour` 用 `3×Gather(448)=1600 cycle` 独立佐证）。
被删掉的量（每核）：
- c5：`RadiusCellGroup` 30 slab + `RadiusCellRows` 3 slab，`DD=3`、`bulk=2048` ⇒ `33 × 3 × 2048 × 1.19 = 241 000 cycle` = 机身 `3771×322` 的 **19.9%**
- c4：`20 + 26 = 46 slab`，`DD=2`、`bulk=2048` ⇒ `46 × 2 × 2048 × 1.19 = 224 000 cycle` = **21.2%**
- c1/c7：`3 × Gather(448) = 1600 cycle = 0.888 µs` = prep 的 68%、总耗时的 **10.0%**
- c2/c8：同 c1（`n=448`），但每核只 1 条查询 ⇒ 占机身比例更高
（c5 那一项与 `FACTS` §62 独立算出的「解交错占 c5 机身 50.2%」不同——那 50.2% 含了 `RadiusCellLoad` 的 DMA+屏障；本包只删其中 `Gather` 那一部分，故取 19.9% 更保守。）

**预登记判据（两端各算一遍分再相减，不用斜率）**：若 c5 ≤ 240 µs、c4 ≤ 500 µs 且 c1 ≤ 8.4 µs ⇒ 兑现。

## ⚠️ 已知疑点（发之前必须看本地门禁的答案）
`#if NRC_GM_PLANE` 段用的是 `DataCopyPadExtParams<float>` + `float` 张量 `c0/c1/c2`，
**对 `FP16` 实例（c3/c5/c7/c8）它将把 half 数据按 float 读** ⇒ 四个 fp16 格可能是错的。
本地 `_suite_vec` 29 用例覆盖 fp32/fp16 ⇒ 结论以门禁输出为准。

## 未发
未提交平台。零探针、零真机。
