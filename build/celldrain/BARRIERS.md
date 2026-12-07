# v2592-celldrain · 屏障剖面（c4 热路径，`RadiusGlobalCSR` 的格循环体）

方法：逐站点读**父包 v2571-yub** `op_kernel/radius.cpp`（366 099 B，md5 `c362617b95b74b3378008a3432fb4f86`）
c4 实走分支（`!useHalo && !f16s`，`dblOn` 恒真，每格 1 个 `qp` 批次），按三元组记账：
**屏障行 → 它保护的是哪块 UB → 那块 UB 的第一读者是谁**。行号两套：父包 → 本包。

| # | 站点（父 → 本包） | 保护的数据 | 写者 | 第一读者 | 真依赖 | 判定 |
|---|---|---|---|---|---|---|
| A | `L5301` → `L5311-5325` **格首** | `u.ppx/ppy/ppz/ppj[0, halfP)`（装填槽） | MTE2：上一格预取（**1 017** 次）/ 本格自装填（**41** 次） | V：4×`Adds` 搬运（`L5305`，`pfHit` 时）/ `RadiusSortPoolG`（`L5312`） | **MTE2→V（RAW）** | **可窄化**（只需该槽的 MTE2 事件）⇒ 已改 |
| B | `L5322` → `L5346` | `u.qcb[0]/qcb[qblk]/qif` | MTE2：4×`DataCopyPad`（查询坐标/全局号） | S：`u.qcb.GetValue`（`L5430` 距离链）、`u.qif.GetValue`（`L5455`/`L5511`）；V：`CompareScalar`…**无** | **MTE2→S（RAW）** | 留全排空（本地 shim 无 `HardEvent::MTE2_S`） |
| C | `L5376` → `L5400` 预取投毒 | `u.ppx/ppy/ppz/ppj[halfP, pcap)`（预取槽） | V：4×`Duplicate(POISON/-1)` | MTE2：预取 9×`DataCopyPad` 覆写同一段 | **V→MTE2（WAR）** | 留（紧接着只有 4 条 V op，窄化收益 = 0） |
| D | `L5509` → `L5539` 批内 | `u.dd[0, w)`、`u.hits` | V：`Mul/Add` 距离链 + `GatherMask` | S：`nhv[tq]` `GetValue`（`L5513`）；V：`Cast(u.row32, u.dd…)`（`L5517`） | **V→S（RAW）** | 留全排空 |
| E | `L5540` → `L5570`（仅 `!spOK` 的 11 格） | `u.row32` | S：`rw.SetValue` 标量插入 | V：`Cast(row64, row32)` | S→V | 留（已由 #F 的 S arm 覆盖，未单改） |
| F | `L5628` → `L5658-5674` **批尾** | `u.row32` | V：`Cast`（`spOK`，**1 053** 批）/ S：`SetValue`（`!spOK`，**11** 批） | V：`Cast(u.row64(), u.row32, …)`（`L5630`） | **V→V（1 053）/ S→V（11）** | **可窄化**（生产者精确）⇒ 已改 |
| G | `L5652` → `L5698` **格末**（`for qp` 尾） | `u.qcb`/`u.qif`（真依赖）**＋ 本格刚发的下一格预取 MTE2（顺带）** | S 读 → 下一批 MTE2 覆写 | — | **S→MTE2（WAR）** | **必须留**（本地 shim 无 `S_MTE2`） |

## 结论一：能窄化的只有 A 和 F，而 A/F 等的数据其实早已落地

预取（`L5417` 发）与它的消费者（下一格格首 A）之间，**本格自己的 `for qp` 尾还有一道 `PipeBarrier<PIPE_ALL>`（G，`L5698`）**。
`PIPE_ALL` = 全管排空 ⇒ 预取的 9 条 `DataCopyPad` **在它发出那一格之内就被排空**，根本活不到下一格。
⇒ A 的 `WaitFlag` 在结构上等的是"上一格中段就已落地"的数据；F 的窄门同理（它等的 V 写就在上一行）。
**两处窄门化只删掉了两条屏障指令本身，不删任何暴露时延。**

## 结论二：杀死本炮的那道闸是 G（`L5698`）

要把预取的飞行窗拉到跨格，必须把 G 也换成 `S→MTE2` 的窄门。这条路在本仓**本地不可编译**：
`build/research/2dtile/shim2dt.h` 的 `HardEvent` 枚举只有
`MTE2_V/V_MTE2/MTE3_V/V_MTE3/V_S/S_V/MTE2_MTE3/S_MTE3/MTE3_S`，**没有 `S_MTE2`**（`build/v2202_suite/shim_sort.h` 只是把
`MTE2_S` 宏替换成 `MTE2_MTE3`，`S_MTE2` 连宏都没有）。⇒ 本炮按"只改确认无误的站点"收在 A+F，G 逐字保留。

## 结论三：价格上界（不依赖任何"暴露时延"猜测）

- 一道 `PipeBarrier<PIPE_ALL>` ≈ **1.04 cycle**（`v836` 判题实测口径；更保守的 0.71 cycle 是同一发解出的下界）。
- c4 每核 26.45 格 × 3 道格内 `PIPE_ALL`（B/D/G）+ 全部向量/事件屏障：整核 `bar` 总量 **1 483 道**（`c4sel_count` c4 行）。
  ⇒ **把内核里每一道屏障全删光**也只值 `1 483 × 1.04 = 1 542 cycle = 1.13 µs/核`。
- 本炮实测 `Δbar = −1 069`（全核合计）= **−26.7 道/核 = −27.8 cycle = −0.020 µs**。

## 结论四：把 12.2 µs/格 解释成 DMA 暴露，需要一个不可能的带宽

每格参与 DMA 的字节：装填槽 ≤ 320 lane × 4 面 × 4 B = **5 120 B**、查询块 4 条 ≤ 512 B×4、输出 `kk8×8 = 512 B` ⇒ **≤ 7 KB/格**。
若 12.2 µs/格 是等这些 DMA，等价吞吐 = `7 KB / 12.2 µs ≈ 0.57 GB/s`（1.365 GHz 下 0.42 B/cycle）。
本仓 Compact 循环实测有效价是 **0.156 cycle/lane** ⇒ 单核 DMA 面至少是它的同级量级，差 **100 倍以上**。
⇒ **323 µs 的残差不是暴露的 DMA/同步时延**，本族（排空拆除）在价格上封顶 1.13 µs/核。
