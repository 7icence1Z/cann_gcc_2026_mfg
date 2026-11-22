# v546-segvec-idx —— seg 向量路（judge c2）的字节偏移表：512 次标量 `SetValue` → `CreateVecIndex` + `Muls`

> **状态：未发**（sid = **未发**）。本包**没有任何真机读数**；三道门禁是本机 shim 结果。
> 本文件只写本包自己的 sid（未发），**不出现任何 24 位十六进制**。

---

## §1 血统与自校验

| 项 | 值 |
|---|---|
| 基线包 | [`v545-segvec2`](../v545-segvec2/)（seg 路向量化重发包；三闸全绿，**未发**——平台不可达） |
| 基线内核 md5 | **`D3572838E065E3C99C24FD2BDCF05798`**（155 962 B / 2 462 行） |
| 本包内核 md5 | **`6552065B77DE42EDF67C7FD522CC2BA7`**（156277 B / 2462 行） |
| 生成脚本 | [`build/_mk_v546.py`](../../../build/_mk_v546.py)（两处锚点各 `assert count == 1`，可重放） |
| 内核 diff | **2 个 hunk / 12 增 12 删**，同属"造表段"（视图声明 + 造表循环）；非注释代码行只增 5 删 10 |

## §2 唯一变量：造表方式（两处，同属一段）

这段在 `RadiusScanQuery` 的 **seg 三区向量支**里（`v313 && vecOK` 那一支），**每条查询执行一次**，
建的是 `Gather` / `GatherMask` 共用的块内字节偏移表 `ix[t] = t*DD*4`。

| # | 原（v545 行） | 现（本包行） |
|---|---|---|
| 1 | `L387`：`LocalTensor<int64_t> vix64(VECCALC, SEGV_OIX, SEGV_NB/2);`（int64 视图，两项一次写的载体） | **整行删除**（新表不再需要这个视图） |
| 2 | `L393-408`：注释 4 行 + `ntab = min(n, SEGV_NB)` + `for (e += 2)` 循环 512 次 `vix64.SetValue(e>>1, (l1<<32) \| l0)` + 奇数尾项单写 + `PipeBarrier<PIPE_ALL>` | `L392-408`：`LocalTensor<int32_t> off32 = vix.ReinterpretCast<int32_t>();` / `CreateVecIndex(off32, int32_t(0), (int32_t)SEGV_NB);` / `PipeBarrier<PIPE_V>();` / `Muls(off32, off32, (int32_t)(DD * 4), (int32_t)SEGV_NB);` / `PipeBarrier<PIPE_V>();` / `PipeBarrier<PIPE_ALL>();` |

**明确不动**（逐条）：`Gather(c0,raw,vix,0u,nvu)` / `Gather(c1,…,4u,…)` / `Gather(c2,…,8u,…)` /
`GatherMask(sl, vix.ReinterpretCast<int32_t>(), vmk, …)` 的形态与参数；`DataCopyPad` 与三区（本批 / 头 / 尾）；
`RadiusPut` 写端；`vecOK` 门（`(!FP16) && (k>0) && (r2>=0) && (SEGV_NB==1024)`）；
`vix` 仍是 `LocalTensor<uint32_t>`、偏移仍 `SEGV_OIX`、长度仍 `SEGV_NB`；UB 布局一个字节没动；
两个向量门控臂里的标量造表（`L765` / `L951`）与 GridScan/F2 造表（`L1324` / `L1795`）**都在本包之外**。

## §3 为什么是这个形态（bisheng 合法性不用猜）

`ReinterpretCast<int32_t>` + `CreateVecIndex(…, int32_t(0), count)` + int32 `Muls(…, (int32_t)(DD*4), count)`
**逐字等于** [`v326-vecgate`](../v326-vecgate/) 在真机上跑过的代码（8/8 Pass，含 D=3 格）：
同一族"`Gather` 用的字节偏移表"、同样把 `LocalTensor<uint32_t>` 换成 int32 视图、同样两条 `PipeBarrier<PIPE_V>`。
⇒ **API 名、模板重载、`LocalTensor<int32_t>` 作为 `Muls` 目标，这三件都有真机先例。**

反面对照（不是猜，是编译记录）：全 float 路线（`Cast(float)` → `Muls` → `Cast(int32_t)`）**编不过** ——
`Cast(LocalTensor<int>&, LocalTensor<float>&, RoundMode, int32_t)` 无匹配重载（仓里只有 half↔float 两个），
见 [`v544-cvidx`](../v544-cvidx/NOTES.md) §3 的编译器原文。

## §4 为什么现在才做（这笔账是本发的主要占比）

- v545 向量支每条查询要写 **512 次标量 `SetValue`**（`ntab/2`，`ntab = min(n, 1024)`）。
  按真机斜率 **4~10 ns/项**（`ENTRY_DECOMP` §2 / v429 造表斜率 / c5-research 探针三处同量级）
  ⇒ **2~5 µs / 查询**。
- 而整条 seg 向量路在 judge c2 上的预期只有 **6~10 µs**（v545 NOTES 的预期区间）
  ⇒ **造表占一半甚至更多**，是这条路上最大的一笔固定成本。
- 历史上 v545 之所以选标量，是因为"造表这条线在 `RadiusGridScan` 位置 4 次 RE"（第 157/159/160 炮等）。
  但那条封锁线的作用域是**那个位置**（`oIX` 只 64 B 对齐、落在 UB 尾部槽），
  **不是这个 API**：`v326-vecgate` / `v344-seggm-grid` 在**向量臂里同一种造法真机 Pass 过**。
  ⇒ 现行口径是「API 可用、位置有罪」，本发就是把这个已验证形态搬到 seg 向量路。

## §5 语义等价性

1. `CreateVecIndex(off32, 0, 1024)` ⇒ `off32[t] = t`（int32）。
2. `Muls(…, (int32_t)(DD*4), 1024)` ⇒ `off32[t] = t * (DD*4)`；`t <= 1023`、`DD ∈ {2,3}` ⇒ 最大 `12276 < 2^31`
   ⇒ **int32 精确，无溢出、无舍入**。
3. 原式的两项合并写（低 32 位 = 项 2k、高 32 = 项 2k+1）拆开看，逐项也正是 `e*DD*4` ⇒ **两版逐元素恒等**。
4. 唯一的**范围差**：原来只写 `ntab = min(n,1024)` 项，现在写满 `SEGV_NB = 1024` 项。
   读点（`Gather` 的 `nvu`、`GatherMask` 的 `valid`）恒 ≤ 块内点数 ≤ `ntab`
   ⇒ 多写的项**无消费者**，且其值也是正确的 `t*DD*4` ⇒ **语义超集，不是替换**。
5. 门禁 `_suite_seg`（A = 不定义 `RADIUS_HAVE_VEC` 走标量三区 / B = 定义走向量三区）**逐 token 对拍**
   就是这条的实测证明：见 §7。

## §6 ⚠️ 一条残余风险（真机才看得见）

本表起点 `SEGV_OIX = SEGV_ORAW + SEGV_NB*3*4 + 32 = 41248` ⇒ **32 B 对齐、不是 64 B 对齐**
（`41248 % 64 == 32`）。`v326` 那个已证位置的表起点是 64 B 对齐的。
AscendC 对向量原语的要求是 **32 B 对齐**，`41248` 满足；但这是本包**唯一**一处与已证现场不同的地方。

- **反证条件**：真机上首格 **Runtime Error**（而不是编译错）⇒ 基本就是这里。
- **一行修法**（若真踩到）：把 `SEGV_OIX` 的 `+ 32u` 改成 `+ 64u`（起点变成 `41280`，64 B 对齐），
  UB 只多 32 B（本路总用量 ≈44 KB，预算 192 KB），其余布局不动。**本包没提前改**，因为那属于"动 UB 布局"，
  会污染唯一变量。

## §7 门禁（本机，已跑）

| 门 | 命令 | 结果 |
|---|---|---|
| seg 语义双列对拍 | `python -X utf8 -B build\_suite_seg.py v546-segvec-idx` | **PASS 0/8 不一致**（8 个用例） |
| 全包向量臂对拍 | `python -X utf8 -B build\_suite_vec.py v546-segvec-idx` | **PASS 0/29 不一致**（29 个用例） |
| 包结构/闭包校验 | `python -X utf8 -B build\_segchk_pkg.py ops/radius/v546-segvec-idx` | **ALL PKG OK** |
| **负控制（证明上面的 PASS 有分辨率）** | 把本包那行 `Muls` 的步长临时改成 `(DD*4+4)` 再跑 `_suite_seg` | **FAIL 7/8，1309 个 token 不一致** ⇒ B 列**确实执行了**新造表（否则改坏也不会有任何差别） |

两条诚实边界：

- **`seg-n1024-f16-k16` 那一格是空跑**：fp16 被 `vecOK`（`(!FP16) && …`）挡在向量支外，B 列 `gmsk=0`
  ⇒ 该格 `A==B` **无信息量**。真正有信息的是其余 7 格（`gmsk` 40~2330）。
- 三闸都是**本机 shim**（`shim2dt.h` 的真语义实现），只证**语义**，不证**工具链 legality**。
  `v510` 先例：shim 29/29 PASS，真机 `unsigned→float` 编译报错。⇒ 发炮前仍必须有一次真机 `rc=0`。
- 负控制的修法：跑完 `python -X utf8 -B build\_mk_v546.py` 即按字节复原（md5 回到本包值），
  注入/复原都不碰任何冻结文件。

## §8 预登记判据（真机恢复后，与 v545 同台 A/B）

| # | 判据 | 通过 | 反证 ⇒ 结论 |
|---|---|---|---|
| 1 | 真机编译 | `rc=0`，`OUTBIN` 与 `v545` 同 shape/`diag=0` **逐字节相同** | 编译错 ⇒ 抄报错原文；RC ⇒ 见 §6 |
| 2 | 三闸 | 8/8 + 29/29 + PKG OK（**已全绿**） | — |
| 3 | **c2 上的 `d0` 相对 v545 再省 ≥ 2 µs 才算赢** | `d0(v546) <= d0(v545) - 2.0`（配对中位，≥10 轮 × 30 reps） | 省 < 2 µs ⇒ 说明 512 次标量写远比模型便宜（或 seg 向量路在 c2 上根本没进）⇒ 本条关闭 |
| 4 | 判题 | 均分预期增益 > +0.5 才发 | 否则不发（0 增益 = 白烧额度） |

注：`c2` 是 µs 级格（判题单发噪声 ±2~3 µs）⇒ **第 3 条必须先在 devlab 配对中位读**，
不能靠判题单发裁决（同二进制两发就能差 2.7 µs，见 `INSTRUMENT.md`）。

## §9 复现

```
python -X utf8 -B build\_mk_v546.py
python -X utf8 -B build\_suite_seg.py v546-segvec-idx
python -X utf8 -B build\_suite_vec.py v546-segvec-idx
python -X utf8 -B build\_segchk_pkg.py ops/radius/v546-segvec-idx
```

## §10 读数

**未发。sid = 未发。** 真机与判题平台在本轮都不可达（SSL + Compile Error 冷却窗口）。
