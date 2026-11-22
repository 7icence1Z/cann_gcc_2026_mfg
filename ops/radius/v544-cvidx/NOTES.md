# v544-cvidx —— 向量门控臂的两张字节偏移表：1024 次标量 `SetValue` → `CreateVecIndex` + `Muls`

> **状态：未发**（sid = **未发**）。本包**没有任何真机读数**；下面凡时间数字都是别处已发的读数或
> 按已标定系数推的 `[UNVERIFIED]` 预期值，逐条注明了依据与反证条件。
> 本文件**只写本包自己的 sid**（未发），不引用任何别的炮的 sid。

---

## §1 血统与自校验

| 项 | 值 |
|---|---|
| 基线包 | [`v511-f2cast`](../v511-f2cast/)（判题机真跑过、现任纪录那一版） |
| 基线内核 md5 | **`578A5F72D1078AB46483E2DB7076E1DA`**（`op_kernel/radius.cpp`，140 591 B / 2 252 行，无 CRLF） |
| 本包内核 md5 | **`2A691F21F115DBCCB699B8DCCA873DED`**（141 513 B / 2 264 行） |
| HOST md5 | **未变**（只改 `op_kernel/radius.cpp`，其余文件整目录原样复制） |
| 生成脚本 | [`build/_mk_v544.py`](../../../build/_mk_v544.py)（两次 `once()` 断言 `count==1`，可重放） |
| 内核 diff | **2 个 hunk / 40 行**，两处之外一个字节没动（见 §2） |

> ⚠️ **血统 md5 校正（必读）**：交办单把基线 md5 写成 `6F3411CD4322865051C8058DFD018831`。该串在本仓
> 只出现一次 —— [`ops/radius/v541-segub/NOTES.md:11`](../v541-segub/NOTES.md)，而 `build/_mk_v541.py`
> 只打印**它自己生成的那份内核**的 md5（第 130 行，在 `write()` 之后）⇒ `6F34…` 是 **v541 的旧产物值**，
> 不是 v511 的。v511 的真 md5 有两条独立证据：本表第一行（现算）+ [`v511-f2cast/NOTES.md`](../v511-f2cast/NOTES.md)
> + [`v513-armprobe/NOTES.md:7`](../v513-armprobe/NOTES.md) 均记 `578A5F72…`。
> **本包血统以 `578A5F72D1078AB46483E2DB7076E1DA` 为准；`6F34…` 不许再当基线引用。**

## §2 唯一变量（两处，逐字同形）

**唯一变量 = 两张"块内字节偏移表"的构造方式。** 表的内容、类型、UB 位置一个字都没变。

| # | 函数 | 原（v511 行） | 现（本包行） |
|---|---|---|---|
| 1 | `RadiusVecGateScan<DD>`（fp32 臂） | `L565-567`：`for (uint32_t e = 0; e < (uint32_t)VEC_CH; ++e) { idx.SetValue(e, e * (uint32_t)(DD * 4)); }` | `L560-571`：`LocalTensor<int32_t> off32 = idx.ReinterpretCast<int32_t>();` / `CreateVecIndex(off32, int32_t(0), (int32_t)VEC_CH);` / `PipeBarrier<PIPE_V>();` / `Muls(off32, off32, (int32_t)(DD * 4), (int32_t)VEC_CH);` / `PipeBarrier<PIPE_V>();` |
| 2 | `RadiusVecGateScanHalf<DD>`（fp16 臂） | `L751-753`：与上**逐字相同**的那三行 | `L754-765`：与上**逐字相同**的五句 |

**明确不动**：`idx` 仍是 `LocalTensor<uint32_t>`（`oIdx` 偏移、`(uint32_t)VEC_CH` 长度不变）；
`VEC_CH = 1024`；两个臂的尾部 `PipeBarrier<PIPE_ALL>()`；分块循环 `bq += VEC_QB`；`Gather(…, 0u, valid)` 的
`srcBaseAddr=0u` 与形态；写端 `RadiusPut`；全部 `o*` 常量与 UB 布局。

**两处锚点唯一性**：两条 `idx.SetValue(e, …)` 循环文本**完全相同**（历史上就是一对孪生），
所以 `_mk_v544.py` 的锚点各带自己独有的前置注释（fp32 侧是 `[v327] 用**标量 SetValue** 造表…` 那 5 行，
fp16 侧是 `块内字节偏移表：索引 rawF（fp32 平面）…` 那一行），并用 `assert count == 1` 守住。

## §3 为什么是 int32 路线（PATH 2），而不是全 float（PATH 1）—— 有编译记录

交办单要求先试 PATH 1（`CreateVecIndex → Cast(float) → Muls(float) → Cast(回 int32)`），试了，**编不过**：

```
error: no matching function for call to 'Cast(AscendC::LocalTensor<int>&,
       AscendC::LocalTensor<float>&, AscendC::RoundMode, int32_t)'
note: candidate 1: Cast(LocalTensor<float>, const LocalTensor<half>&, RoundMode, int32_t)
note: candidate 2: Cast(LocalTensor<half>, const LocalTensor<float>&, RoundMode, int32_t)
```

即：**本仓（shim 与真目标一样）只有 half↔float 的 `Cast` 重载，float↔int32 的 `Cast` 零先例**；
而真机上前例是**反向的**——第 159 炮把 `int↔float Cast` 放进造表位置读到 **Runtime Error**。
⇒ 按交办单的降级规则落到 PATH 2。**PATH 2 与 PATH 3 是同一段代码**：它逐字等于 `v326-vecgate`
（`RadiusVecGateScan` 同位置、同 `LocalTensor<uint32_t>` 表、同 `ReinterpretCast<int32_t>`+int32 `Muls`）
在**真机上 8/8 Pass 过的那一版**，所以不存在"shim 能过、真机没先例"的空档。

## §4 为什么不是已封方向 / 为什么现在才做

- **造表这条线有 4 次 RE**（第 157/159/160 炮 + `v374-vecidx` / `v430-intab` / `v466-tabvec`），但它们
  **全部发生在 `RadiusGridScan` 的造表位置**（`oIX` 只按 64 B 对齐、原语落在 UB 尾部槽）⇒ 现行口径是
  「**API 可用、位置有罪**」（AGENTS §158-1）。
- 本包改的位置是 `RadiusVecGateScan(Half)`，**同一位置有真机先例**：[`v326-vecgate`](../v326-vecgate/)
  （8/8 Pass，含 D=3 格）。它之后 [`v327-vecgate3`](../v327-vecgate3/) 把表**自愿回退**成标量做去风险
  （其 NOTES §8），此后再没人碰过这两张表 —— 这就是"为什么现在才做"。
- 另有一条独立支撑：`GatherMask` 现在在门控臂里是**活的**（v358 之后），且
  [`v344-seggm-grid`](../v344-seggm-grid/) 证明 `CreateVecIndex` 与 `GatherMask` 共存也 Pass 过。

## §5 语义等价性：为什么"逐字节相同"是真证明

1. `CreateVecIndex(dst, int32_t(0), 1024)` ⇒ `off32[e] = 0 + e = e`（int32，精确）。
2. `Muls(off32, off32, (int32_t)(DD*4), 1024)` ⇒ `off32[e] = e * (DD*4)`；`DD ∈ {2,3}` ⇒ 步长 8 / 12，
   最大 `1023 × 12 = 12 276 < 2^31` ⇒ **int32 内精确，无溢出、无舍入**。
3. 原式 `e * (uint32_t)(DD*4)` 在 uint32 里同样精确 ⇒ **两式在 `[0,1024)` 上逐元素恒等**。
4. `Gather(c0, raw, idx, 0u, valid)` 的 `srcOffset`/`srcBaseAddr` 是**字节域**，shim 按真机语义实现
   ⇒ A 列（不定义 `RADIUS_HAVE_VEC`，逐查询标量链）与 B 列（向量臂，含本包新表）**逐字节相同**
   就等于这张表**逐元素相同**，而不是"看起来一样"。

**门禁读数（本机，已跑）**：`python -X utf8 -B build\_suite_vec.py v544-cvidx` ⇒
**`RESULT: PASS (0 个用例不一致 / 共 29)`**，覆盖 `n = 256…16385 × D=2/3 × fp32/fp16 × k=4…128 ×
r=0/稀疏/稠密/顶满 × ign 开关`。

**诚实边界**：`_suite_vec` 只证**语义**，不证**工具链合法性**（v510 先例：shim 29/29 PASS，真机
`unsigned → float` 编译报错）。PATH 2 的合法性仍只有真机编译器能证 —— 这也是 §7 把"真机 `rc=0` +
`OUTBIN` 逐字节"放在第一条的原因。

## §6 ⚠️ 可达性：这两张表很可能**一格判题格都吃不到**（本包最重要的一条）

[`v513-armprobe`](../v513-armprobe/)（第 234 炮，8/8 Pass）是现成的可达性尺：它只关掉 **fp32 侧**的两条前置臂
（`RadiusBucketScan` 恒不进、`RadiusGridScan` 门限抬到 `0x7FFFFFFF`），于是 fp32 形状只能落到门控臂。读数：

| 格 | 正常（v511） | 只剩门控臂（v513） | 比 |
|---|---|---|---|
| c1 | 18.547 | 50.514 | 2.72× |
| c3 | 71.146 | 2 592.085 | **36.4×** |
| c4 | 1 332.853 | 72 432.164 | **54.3×** |
| c5 | 928.517 | 55 831.155 | **60.1×** |
| c6 | 421.570 | 3 792.872 | 9.0× |
| c2 / c7 / c8 | 15.800 / 13.323 / 12.603 | 16.310 / 19.203 / 20.810 | 1.03× / 1.44× / 1.65× |

⇒ **c1/c3/c4/c5/c6 平时吃的是 `RadiusGridScan`（fp32 侧密集臂），根本不进这两个门控臂。**
`RadiusGridScan` 唯一的静态门是 `ubEnd > 188 KB 才 return false`，而本算子 UB 峰值 ≈180 KB
（`oRAW=24 576` 那套布局 + `wEnd` 65 536）⇒ 这些形状上它**永远成功**。

**由此两条必须写进账的结论：**

1. **本包的预期判题增益 ≈ 0**，不是交办单里的 `+3.6 均分`。那个数字来自把「2 × NB = 4096 次标量
   `SetValue` ≈ 20 µs/核」这笔账记在 `L565` / `L751` 上；**该账实际属于 `RadiusGridScan` 的造表
   `L1119-1128`**（`ntab`、`ix64.SetValue(e>>1, …)` 成对写，注释在 `L1107` / `L1138`），而那里
   [`v520-tab2x`](../v520-tab2x/) 已经改成 64 位成对写了。`L565` / `L751` 各是 **1024 次**（不是 4096），
   且两个臂**互斥**，只在一个臂里付。
2. **本包的价值不在时间，而在"位置分离"**：造表这条线 4 次 RE 都在 `RadiusGridScan` 位置，
   而**门控臂位置有 8/8 先例**。本包是这条判断的干净对照物 —— 若真机编译+`OUTBIN` 过，
   就把「位置有罪、API 无罪」钉成一条**可复用**的结论；若它也 RE，则连门控臂位置一起进黑名单。
3. **附带发现（与 §6 表同源，值得单独核）**：`s=[73,1,23,19,31,17,77,5]` 反解出的形状普查表把
   c3 / c5 标成 `fp16=1`，但 **fp32-only 的关臂补丁让 c3 慢 36×、c5 慢 60×** ⇒ 这两格的 dtype 位
   **至少有一处是错的**（普查表不可再当已知量）。

## §7 预登记判据（真机恢复后，先读 §6 再决定要不要花额度）

| # | 判据 | 通过 | 反证 ⇒ 结论 |
|---|---|---|---|
| 1 | 真机编译 | `rc=0`，`OUTBIN` 与 `v511` 同 shape/`diag=0` **逐字节相同** | 编译报错 ⇒ 抄报错原文，PATH 2 与 v326 的差异只能是版本语境 |
| 2 | 语义门禁 | 29/29（**已 PASS**） | — |
| 3 | 门控臂形状上的造表净差 | `≈ −4 ~ −5 µs/核`（1024 次 `SetValue` × 4.9 ns，`[UNVERIFIED]`，依据 `ENTRY_DECOMP` 的 4~10 ns/次） | 净差 ≈ 0 或为正 ⇒ 真机上标量 `SetValue` 比模型便宜得多 ⇒ 本条关闭，不再碰表格 |
| 4 | 自然路由 `d0` A/B | `≈ 0`（±0.3 µs 配对分辨率内） | 出现系统性 > 0.3 µs 差异 ⇒ **说明确实有格子落在门控臂上**，那才是收益来源，要按格登记 |
| 5 | 判题 | 只有第 4 条出现系统性增益才发 | 否则 **不发**（0 增益 = 白烧额度） |

## §8 复现

```
python -X utf8 -B build\_mk_v544.py                    # 重新生成本包（PATH=2，打印 KERNEL_MD5=）
python -X utf8 -B build\_suite_vec.py v544-cvidx       # 29/29（本机已 PASS）
```

PATH 1 的编译失败可原地复现：把 `build/_mk_v544.py` 的 `PATH` 改成 `1` 再跑上面两条，
B 列会停在 `Cast(LocalTensor<int>&, LocalTensor<float>&, …)` 无匹配（`_mk_v544.py` 里保留了 `BODY1` 全文）。

## §9 读数

**未发。sid = 未发。** 真机测量步骤与两组对照的完整命令序列见
[`build/devlab/wr/wr544_ready.md`](../../../build/devlab/wr/wr544_ready.md)（机器不在，未执行）。
