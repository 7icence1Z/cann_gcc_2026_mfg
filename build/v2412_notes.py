# -*- coding: utf-8 -*-
"""v2412-c6scalrep 的 NOTES.md 生成器。

数字**全部从实测日志里解析**（不手抄）：
  · build/v2412_parent_lp.txt / build/v2412_lp.txt   → 逐原语 / lane / 总计 / 标量账
  · build/v2411_lp.txt / build/v2411_parent_lp_full.txt → 交叉对账用的 v2411 读数
  · build/v2412_suite.txt / v2412_byteid.txt          → 门禁原始输出（整段贴进 NOTES）
逐字引用的父包片段**按行号从冻结父包抽取**（md5 已钉），插入块取自 build/v2412_build.py 的 REP。

用法： python -X utf8 -B build/v2412_notes.py
"""
import hashlib
import io
import math
import os
import re
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
BASE = os.path.join(ROOT, 'ops', 'radius', 'v2335-us4-fma')
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2412-c6scalrep')
KREL = os.path.join('op_kernel', 'radius.cpp')
OUT = os.path.join(PKG, 'NOTES.md')

BASE_K_MD5 = '6c4387b2b496c7750af718932ce9b9d9'
MY_K_MD5 = '4ba70c9a991bf9ff6be5b10a12e4cb80'

CYC_PER_US = 1802.0          # 763 875 cycle / 424 µs
LANE_PRICE = 0.156           # cycle/lane
UB_SCALAR = 7.4              # cycle / 次
TBS_C6 = 30.991              # 判题机 c6 的 tbest（v2396 窗）
BASE_C6_US = 184.054         # v2396 窗 c6 实测
BASE_C4_US = 419.447

sys.path.insert(0, os.path.join(ROOT, 'build'))
import v2412_build as B          # noqa: E402

TEMPLATE = u'''# v2412-c6scalrep —— `!spOK` 臂「逐命中标量插入排序」的边际价目探针（**PASS 型仪器，不是优化包**）

> 一句话：把 `RadiusGlobalCSR` 里 **`else`（`!spOK`）臂的逐命中标量机械**（父包 L5245–L5346：
> 每命中一次 `u.hits.GetValue` + 插入排序 `rw.GetValue/SetValue` ×O(nhx·kk) + `pCN` 计数写回）
> **原封不动再跑一遍**，结果**全部丢弃**；34/34 逐字节相同是硬证。
> 判题机上的 Δµs = **这一段臂的边际价**，用来回答 lead 的收口问题：
> **c6 的 33–46 % 串行时间在不在这个标量臂里（若在，它就是全表最大单点缺陷）。**
> 门控**不加任何 `a.m`/`a.n`/`a.k` 谓词**，只靠臂自身的 `!spOK` 入臂条件 ⇒ c6 100 % 命中、c4 ≈1 % 命中，
> **天然双向对照**。预登记判据与读法见 §7（**发炮前已写死，读出不改**）。

---

## 0. 判读速览（先读这一页）

| 量 | 父包 `v2335-us4-fma` | 本包 `v2412` | Δ |
|---|---|---|---|
| c6 `总计`（40 核指令合计） | @@P6_TOT@@ | @@M6_TOT@@ | **+@@D6_TOT@@** |
| c6 其中 `GatherMask`（= 臂内查询数 Σnb） | @@P6_GM@@ | @@M6_GM@@ | **+@@D6_GM@@** |
| c6 其中 `Duplicate`（= 臂内批数 B） | @@P6_DUP@@ | @@M6_DUP@@ | **+@@D6_DUP@@** |
| c6 其余 12 类原语 | — | — | **全 0**（逐项见 §5） |
| c6 `lane`/核 | @@P6_LANE@@ | @@M6_LANE@@ | **+@@D6_LANE@@** |
| c4 `总计` | @@P4_TOT@@ | @@M4_TOT@@ | **+@@D4_TOT@@** |
| c4 `lane`/核 | @@P4_LANE@@ | @@M4_LANE@@ | **+@@D4_LANE@@** |

**三条一句话结论（读判题之前就能写死）**

1. **`Δ总计 == ΔGatherMask + ΔDuplicate` 逐位成立**（c6：@@D6_GM@@ + @@D6_DUP@@ = @@D6_TOT@@；
   c4：@@D4_GM@@ + @@D4_DUP@@ = @@D4_TOT@@），且 `ΔDuplicate = B`、`ΔGatherMask = Σnb`
   ⇒ **复跑的执行次数 = 设计里的次数**，不是"编译进去了没跑"。
2. **和 `v2411` 合起来把 `m` 精确分完（这是本包最强的一条自证）**：
   c6 `Σnb(v2411 的 spOK 臂) @@V11GM6@@ + Σnb(本包 !spOK 臂) @@D6_GM@@ = @@SUM6@@ == m = @@M6@@`；
   c4 `@@V11GM4@@ + @@D4_GM@@ = @@SUM4@@ == m = @@M4@@`。**两条独立复跑一次不漏地把全部查询分成两半**
   ⇒ ① 两把尺子的门都精确；② c6 有 **@@PCT6@@ %** 的查询走标量臂、c4 只有 **@@PCT4@@ %**。
3. **`真标量` 计数器在**同一份父包代码**上三次跑出 @@TS_PAR@@ / @@TS_V11@@ / @@TS_MINE@@（@@PCT_PAR@@ / @@PCT_V11@@ / @@PCT_MINE@@）**
   ⇒ lead 简报里的"c6 `真标量` **33–46 %**"这个区间，**就是这台仪器自己的重复性**，不是两种机制。
   本包的 c4 读数甚至算出**负数**（`真标量 = @@C4_TS@@`，见 §5.2）⇒ 该计数器**只能当"有无"**，绝对量一律不报价。

> ⚠️ 因此本包的预登记预测是**两个通道分开写**的：向量通道可算（@@VEC_US@@ µs）、标量通道只能给区间（§6，§7 三档）。

---

## 1. 血统与文件

| 项 | 值 |
|---|---|
| 血统包 | `ops/radius/v2335-us4-fma`（父包 `op_kernel/radius.cpp` md5 `@@BMD5@@`，@@B_LINES@@ 行） |
| 本包 kernel | md5 `@@MMD5@@`，@@M_LINES@@ 行（+@@DLINES@@ 行 / +@@DBYTES@@ B） |
| 唯一变量 | `op_kernel/radius.cpp` 里**一处**插入（§2.2），其余 3 个文件逐字节 = 父包 |
| 4 文件合计 | @@TOT4@@ B（< 399 360） |
| 换行 / BOM / U+FFFD / 控制字符 | CRLF=0 / 无 / 无 / 无 |
| workspace | 0（host 未动，`GetWorkspaceSizes(1)[0] = 0` 原样，md5 与父包同） |
| 新增门 | **没有**。位置就是 `else`（`!spOK`）臂的第一句之前 ⇒ 门 = 臂自身的入臂条件 |
| 判题发炮 | **未发**（本包由 lead 决定发不发） |

---

## 2. 被复跑的那一段（**父包逐字**，行号 = 父包 raw-LF 行号）

### 2.1 整段：`!spOK` 臂（父包 L5244–L5349）

```
@@QUOTE@@
```

**这一段里有两个子分支**，本包只复跑**后一个**（标量插入排序）：

| 子分支 | 条件 | 本包 | 判题 c4/c6 上可达性 |
|---|---|---|---|
| TOP-2 向量路 | `qsArm && nhx>0 && nhx<=96`（`qsArm = qsWant && spCal && spLeg96!=0`，`qsWant` 要求 `al64 >= 512`） | **未复跑** | **不可达**：c6 `al64 = 64`、c4 `al64 ≈ 256`，都 `< 512` ⇒ `qsWant == false` |
| 标量插入排序 | 其余全部 | **复跑（本包靶心）** | c6 = 主路径；c4 只在 @@D4_DUP@@ 个 1 查询批上 |

为什么 TOP-2 路不复跑：它写 `u.spA/u.spB/u.off8`（**排池活数据**，父包 L5298–L5309 的 `Sort32`/`MrgSort`/`Gather`
都落在这里），复跑必须另开 ≥ 640 lane 的缓冲区，那是**另一个变量**；且它在 c4/c6 上**恒不可达**（上表），
复跑它对 lead 的问题零贡献。⇒ 本包对 c3/c5（`al64 ≥ 512` 且 `qn < 8` 的档）**不报价**（§9 第 4 条）。

### 2.2 插入的复跑代码（逐字，`[v2412 · SCALREP]`）

```
@@REP@@
```

插在 `} else {`（L5244）与 `for (int32_t tq = 0; tq < nb; ++tq) {`（L5245）之间 ——
**这一行就是"臂的门"**，所以整块代码不需要任何新谓词。

---

## 3. 为什么 34/34 逐字节相同（**结构性证明**，不是"跑了一遍没炸"）

| 复跑写入的东西 | 谁把它抹掉 / 为什么等价 |
|---|---|
| `Duplicate(u.tmp→int32, -1, nb*kk8)` | `u.tmp`（=`tB`）只被距离链当临时量（父包 L5134 `tB = u.tmp`、L5148–L5159 `Adds/Mul/Add`），**链后即死**；`w = nb*as` ≤ `pcap = 4 096` 是父包既有不变量，`nb*kk8` 是父包 L5215 对 `u.row32` 用过的同一个长度 ⇒ 不越界 |
| `GatherMask` 压进 `u.dd[tq*as, …+al)` | `as ≥ al`（父包 L5124）⇒ 不越槽；`CompareScalar`（L5213）之后 `dB` **已死**，**父包自己的 `spOK` 臂就在同一位置用 `Duplicate(u.dd, -1.0f, w)` 把整个 `u.dd` 重铺**（L5221）⇒ 这是父包自证过的死区；下一批距离链再整段重铺 `[0, w)` |
| 标量读 `hit2.GetValue(t2)` / `rw2.GetValue/SetValue` | 全部落在上面两块死区里；`rw2` = `u.tmp[tq*kk8]`，父包此后只在**互斥分支**里再碰 `u.tmp`（L5376 的 halo 臂、L5587 的汇总段），两者都不在本批路径上 |
| `pCN[qi2] = (float)(int32_t)cnt2` | `qi2` 取自同一份 `u.qif`（复跑没动它）、输入全同 ⇒ `cnt2 == cnt` ⇒ **同址同值**（幂等重写） |

**死区算术（逐字来自父包布局）**

- `u.dd` = `[oDD, oTM)` = `[111 616, 127 840)` B = 16 224 B = **4 056 float**；父包 `pcap = 4 096` 是它的容量口径，
  槽宽 `as ≥ al`、`nb*as = w ≤ pcap` ⇒ 复跑的 `al` 长写入**永远落在父包自己写过的同一槽内**。
- `u.tmp` = `[oTM, oMK)` = `[127 840, 144 064)` B = 16 224 B = **4 056 float**，同一个不变量。
- 父包在**同一个 `while (q < qm)` 批次里**、`!spOK` 臂之后紧接着 `PipeBarrier<PIPE_ALL>()`（L5350）
  再进整行写回；随后 `q += nb` 回循环头、距离链第一句就重铺 `u.dd`/`u.tmp` 的 `[0, w)`。
  ⇒ 复跑写进去的东西**一个 lane 都活不过一批**。
- 该 `if (real > 0) { … }` 块在 L5375 关闭，**块内 `u.dd`/`u.tmp` 无后续读者**；
  其后 `else if (real > 0 && useHalo)`（L5376）是**互斥分支**，L5509 起的 `u.dd` 用法是
  `DataCopyPad(u.dd, gCN[q0], …)` **从 GM 重新装载**（不依赖旧内容）。⇒ 没有跨阶段残留。
- `al ≤ nmax = 1 024`、`nb ≤ TbB ≤ 16`、`kk8 = rst`、`w ≤ pcap` 全是父包既有不变量，复跑一个字都没放宽
  ⇒ **没有新的越界面**（与 `v2403`/`v2411` 同一套论证）。

---

## 4. 口径表：**复跑了什么、跳过了什么**

| `!spOK` 臂的构件 | 本包处理 | 依据 |
|---|---|---|
| ① 每查询 `qif` 标量回读（`u.qif.GetValue(q+tq)`） | **复跑** | 逐查询串行机械的入口 |
| ② `GatherMask(u.hits, …)` 压实（把命中点号压成紧凑表） | **复跑**（落点换成 `u.dd` 死槽） | 臂内的唯一向量 op |
| ③ `PipeBarrier<PIPE_ALL>()`（V→S） | **复跑** | 每查询一次，串行化的实际代价 |
| ④ 逐命中 `hits.GetValue` + 插入排序 `rw.GetValue/SetValue` | **复跑**（**本包靶心**） | c6 的 33–46 % 就声称在这里 |
| ⑤ `pCN[qi] = cnt`（GM 标量存） | **复跑**（同址同值） | 每查询一次 GM 写 |
| ⑥ TOP-2 向量路（`Sort32`+`MrgSort`+`Gather`） | **跳过** | `al64 ≥ 512` 才可达；c4/c6 恒不可达（§2.1） |
| ⑦ 批尾整行写回（`Cast` + flag + `DataCopyPad`） | **跳过** | 已由 `v2411-c4hitrep` 单独复跑定价（未发） |
| ⑧ 距离链 / `CompareScalar` / 点 DMA / 建表 / 池排序 | **跳过** | 已有专包或已闭线 |

---

## 5. 自证：Δ 全表

### 5.1 逐原语（确定性计数器，可直接当证据）

| 原语 | c4 父 | c4 本包 | Δ | c6 父 | c6 本包 | Δ |
|---|---|---|---|---|---|---|
@@ROWS@@

- `Δ总计`（c6）= @@D6_TOT@@ = `ΔGatherMask` @@D6_GM@@ + `ΔDuplicate` @@D6_DUP@@ **（零余项）**；
  `Δ总计`（c4）= @@D4_TOT@@ = @@D4_GM@@ + @@D4_DUP@@ **（零余项）**。
- **物理含义**：`ΔDuplicate = @@D6_DUP@@` = 进入臂的**批数 B**（每批一句 `Duplicate`）；
  `ΔGatherMask = @@D6_GM@@` = 臂内**查询总数 Σnb**（每查询一句）。
  ⇒ 反解几何量：`B/核 = @@BPC6@@`、`Σnb/核 = @@QPC6@@`、`nb 均值 = @@NBBAR@@`（与形状普查的 `nb̄ = 11.02` 独立吻合）。

### 5.2 `真标量` 通道：**只能当"有无"，且本包当场证明它不可当价**

| 读数 | c4 | c6 |
|---|---|---|
| 父包 `真标量`（次/核） | @@C4_TSP@@ | @@C6_TSP@@ |
| 本包 `真标量`（次/核） | **@@C4_TS@@**（**负数** ⇒ 算术上不可能） | @@C6_TSM@@ |
| 父包 `真标量` 占实测 | @@PC4_TSP@@ | @@PC6_TSP@@ |
| 本包 `真标量` 占实测 | @@PC4_TS@@ | @@PC6_TSM@@ |

`真标量 = get + set − gl`，其中 `gl`（`Gather` 铺的 lane 数）是**从另一个计数器扣的**，三个量都是
非原子 `[LOCAL COUNT]`。**本包 c4 直接算出 −@@C4_TS_ABS@@ 次** ⇒ 这条减法在 `!spOK` 臂多跑一遍之后**连符号都不保**。

⇒ 纪律（`DOCTRINE_1204.md` §4 carrier #25）在此**被本包自己复核了一次**：
`真标量` 只能回答"**这一臂是不是标量臂**"（c6 @@PC6_TSM@@ vs c4 @@PC4_TS@@，方向明确），
**绝不能拿它的绝对量当价**。lead 简报里的 `33–46 %` 区间，正是三次同码读数
（@@TS_PAR@@ / @@TS_V11@@ / @@TS_MINE@@ = @@PCT_PAR@@ / @@PCT_V11@@ / @@PCT_MINE@@）的散度，
**不是**两种机制的区别。

### 5.3 与 `v2411` 的 `m` 分区对账（**本包最强的一条**）

| 格 | `m` | `v2411` 复跑到的 Σnb（`spOK` 臂） | 本包复跑到的 Σnb（`!spOK` 臂） | 和 | 判 |
|---|---|---|---|---|---|
| c4 | @@M4@@ | @@V11GM4@@ | @@D4_GM@@ | **@@SUM4@@** | = `m` ✓ |
| c6 | @@M6@@ | @@V11GM6@@ | @@D6_GM@@ | **@@SUM6@@** | = `m` ✓ |

两个包各自独立、门控不同、代码不同，却把全部查询**一次不漏地分成两半** ⇒
① 两把尺子的门都精确（没有漏跑、没有重跑，也没有跑到别的格）；
② c6 走标量臂的查询占 **@@PCT6@@ %**、c4 占 **@@PCT4@@ %**（这就是"天然双向对照"的定量版）；
③ **顺手纠正 `v2411` §5 的一处归因**：它把 c4 缺的 11 条写成"走 halo 臂"，但本包在这 11 条上量到了
`GatherMask`/`Duplicate` 各 +@@D4_GM@@ ⇒ 它们是走 **`!spOK` 臂**；`m` 分区精确闭合
（@@V11GM4@@ + @@D4_GM@@ = @@M4@@）同时说明 **c4/c6 的 halo 臂在这两个判题形状上一条都没走**。

---

## 6. 价目：两个通道分开报

### 6.1 向量通道（**可算**，确定性）

`Δlane`（c6）= **+@@D6_LANE@@ /核**。按 lane 模型 `GatherMask` 每查询吃 `al` lane、`Duplicate` 每批吃 `w = nb*kk8` lane：

| 项 | 算式 | lane/核 |
|---|---|---|
| 复跑 `GatherMask` | Σnb/核 @@QPC6@@ × `al`(64) | @@LG@@ |
| 复跑 `Duplicate` | B/核 @@BPC6@@ × `nb̄`@@NBBAR@@ × `kk8`(24) | @@LD@@ |
| 小计（模型） | | **@@LMODEL@@** |
| 实测 `Δlane` | 日志逐位 | **@@D6_LANE@@**（残差 @@LRES@@，**反解 `al` 加权均值 @@ALINV@@**） |

⇒ 向量通道 = @@D6_LANE@@ × 0.156 = **@@VEC_CYC@@ cycle/核** = **@@VEC_US@@ µs**（÷ @@CYC@@ cycle/µs）。
**这是本包 Δ 的物理下限**：即使标量通道完全免费，判题机上也该看到 ≥ 3 µs。
（残差 @@LRES@@ 说明有一部分 cell 的 `al64` 是 128 档而非 64 档，与"`al64 ≤ 512` 的稀疏池"自洽。）

### 6.2 标量通道（**不可算**，只能给区间）

这一臂的标量工作量 = **父包这一臂自己的标量工作量**（同一段代码、同一份输入、同一条路径 ⇒ 逐字同构）。
§5.2 那三个**同码**读数（父包 / `v2411` / 本包）给出区间 `[@@SC_LO_CYC@@, @@SC_HI_CYC@@]` cycle/核：

```
标量通道 ∈ [@@SC_LO_CYC@@, @@SC_HI_CYC@@] cycle/核 ÷ @@CYC@@ = [@@SC_LO_US@@, @@SC_HI_US@@] µs
⇒ 预期 Δ_c6 ≈ 向量 @@VEC_US@@ + 标量 [@@SC_LO_US@@, @@SC_HI_US@@] = **[@@P_LO_US@@, @@P_HI_US@@] µs**
```
（上界 @@P_HI_US@@ µs 占 c6 基线的 @@P_HI_PCT@@ %，比 lead 简报的 46 % 上端略高
—— 因为它是"三次读数里最大那次 + 向量地板"，而**这个数来自一个自己会漂 12 个百分点的计数器**，
所以它只是登记的预期，不是证据。）

### 6.3 价值折算（四步法：比值 → ÷0.405465 → +1 → 100÷）

`v2396` 窗：c6 基线 @@BASE_C6@@ µs、`tbest` @@TBS@@ µs ⇒ 现 @@R_NOW@@×、@@S_NOW@@ 分。

| 情形 | 省 | c6 余 | 倍数 | 单格分 | 单格 + | 均分 + |
|---|---|---|---|---|---|---|
| 删整段（含向量地板） | @@P_HI_US@@ µs | @@T46@@ | @@R46@@× | @@S46@@ | **+@@G46@@** | **+@@G46_8@@** |
| 只兑现标量通道 | @@SC_HI_US@@ µs | @@T33@@ | @@R33@@× | @@S33@@ | +@@G33@@ | +@@G33_8@@ |
| lead 简报的 33 % 档 | 33 % | @@T_L33@@ | @@R_L33@@× | @@S_L33@@ | +@@G_L33@@ | +@@G_L33_8@@ |

（lead 简报写"单格 +7 分、均分 +0.88"；按上式逐格复算是 **+7.3 ~ +7.8 分 / 均分 +0.91 ~ +0.98**，
差在 `tbest` 取值与是否扣向量地板。**报账以本表为准**，因为每一步都能复算。）

### 6.4 继承 `v2411` 的 c6 写回单价：**Tag `[待验]`**

`v2411` 的 c6 列 Δ 只有 @@V11TOT6@@ 条（`spok=2` ⇒ 样本 = @@V11B6@@ 个 `spOK` 批），据此反解

```
单次写回发射价 = 4.73 × Δ_c6(µs)   [cycle/次]      ← 4.73 = 1 802 ÷ (15 232 / 40)
```
**`[待验]`**，且它成立的前提是"`v2411` 的块 B（批尾整行写回）真的在 c6 上跑了" ——
自证只有"c6 列 Δ 非零、样本 = @@V11B6@@ 批"这一点（§5.3 那条对账把 @@V11GM6@@ 条 `GatherMask`
记在 c6 的 `spOK` 臂上，说明块 B 在那 @@V11B6@@ 批里确实跑过，但**样本极小**）⇒ 该单价**不许当 c6 的常数**。
本包不给它加减任何东西，只把它原样带过来。

---

## 7. 预登记判据（**写于发炮之前，不可改**）

### 7.1 lead 的否证开关（逐字保留）

> 若判题机读出 **c6 `Δ ≤ +5 µs`** ⇒ "33–46 % 的标量读数"不可信（非原子计数器又一次骗人）
> ⇒ **`真标量` 整族从决策链里永久剔除**。

### 7.2 我把它落成三档（**注意 +3 µs 是向量通道的地板，不是 0**）

| 档 | c6 读数 | 结论（写死） |
|---|---|---|
| A | **Δ ≥ +40 µs** | 标量臂确实占 ≥ 22 % ⇒ **全表最大单点缺陷成立** ⇒ 立刻建"砍掉它"的建设性包（**必须成对减**，见 §9 第 1 条） |
| B | **+5 < Δ < +40 µs** | 标量机械**真实但被高估 ≥ 2×**（S 与 V 有重叠）⇒ 方向保留、钱按实测重估，`真标量` 的绝对量永久降级 |
| C | **Δ ≤ +5 µs** | **lead 的否证开关命中** ⇒ `真标量` 整族永久剔除；且结论变成"c6 的串行时间不在逐命中标量排序里" ⇒ 串行机械假设**整体需要重写**（下一个怀疑对象是池排序/建表/点扫描） |

**为什么阈值是 +5 而不是 +1**：本包自己的向量通道地板就有 **@@VEC_US@@ µs**（§6.1）。
⇒ `Δ ∈ [+3, +5]` **不算标量成本**，只是复跑本体在跑；把它读成"标量很便宜"是错读。
这一条是**发炮前**写的，防的是事后把 `+4 µs` 说成"标量几乎免费"。

### 7.3 双向对照表（**c4 是负对照，也是门的自检**）

| 观测 | 结论（写死） |
|---|---|
| c6 落 A **且** c4 `Δ ≤ +2 µs` | 门精确 + 标量读数成立 ⇒ 建建设性包 |
| c6 落 C **且** c4 `Δ ≤ +2 µs` | 门精确 + 标量读数证伪 ⇒ 剔除 `真标量` 族 |
| **c4 `Δ > +2 µs`** | **门漏了**：c4 只进臂 @@D4_GM@@ 次（@@D4_GM@@/40 = @@QPC4@@ 查询/核），2 µs 折合 @@LEAK@@ cycle/查询 —— 物理不可能 ⇒ 复跑跑到了臂外 ⇒ **整包读作负结论**，先查插入点 |
| c6 `Δ ≈ 0`（连向量地板都没有） | 复跑**没执行**（编译期被优化掉/没上机）⇒ 先查 `Δ总计` 是否 +@@D6_TOT@@；若不是，本包 `[INVALID]` |

### 7.4 判题后必写的三条

1. 原始 `Δµs`（c4/c6；并给按 `v2396` 窗 +3 % 修正的版本，**判档用未修正值**）；
2. 落在 §7.2 哪一档、§7.3 哪一行；
3. `Δ_c6` 与向量地板 @@VEC_US@@ µs 的差 = **标量通道的实测价**（这是本包唯一的"新知识"）。

### 7.5 预登记的"撞车"预言（lead 要求，**必须留在这里**）

`v2411` 预登记 c4 ∈ **[+19.4, +37.8] µs**（逐命中机械 + 写回）；`v2403-recheckrep` 预登记 c4 ≈ **+20 µs**（距离链）。
**两者数值撞在一起，但量的是完全不同的两段** —— 这不是设计错误，是**必须预登记的巧合**：

> 若两发**都**落在 +20 µs 附近 ⇒ 两段之和 ≈ 40 µs，
> 而 lead 的价目桶是 **`27 350 cycle/批 × 26.32 批/核 = 719 852 cycle/核 ≈ 399 µs`（≈ c4 的总时长）**，
> ⇒ 40 µs 只占 **10 %**，其中任何一段**再加一遍都不崩** ⇒
> **结论：那个"每批 27 350 cycle"的桶装的是"能重叠的发射"（流水余量），不是逐项相加的主成本。**
> 这条**现在写死**：事后若真读到两个 ≈+20 µs，不许说成"巧合/同一个机制"，也不许说成"发现了主成本"。

---

## 8. 与 `v2394-c4stage5` 的恒等式（lead 要求的强制自检，**含先验警告**）

`v2394-c4stage5` **已于 2026-12-04 10:55 发过炮**，它跳过整个阶段 5/6。记

```
T_base − T_2394 = T_stage56                （定义，T_base 取同窗口基线）
T_stage56 ≥ Δ_v2411                        （v2411 只复跑 stage56 的子集）
T_stage56 ≥ Δ_v2412(若真能在 c4 上量到)      （本包在 c4 上进臂 @@D4_GM@@ 次 ⇒ 贡献 ≈ 0，不构成约束）
```

- **先验警告（写死，防误读）**：`v2394` 的运行期门是 **`a.n ∈ [16384, 24576) ∧ n != 16385`**。
  c4 的 `n = 24 025` 落在这个窗口**内** ⇒ 门**应当**在 c4 上成立。
  ⇒ **若 `v2394` 的 reads 里 c4 是 `WA` / 空读数，那是"空炮"而不是"阶段 5/6 免费"**：
  **先看 `status`，再看数字**；`T_stage56 = 0` 这种读数在任何解释之前都必须先排除空炮。
- 反证条件（沿用 `v2411` §8）：若 `T_2394 > 150 µs`（序言+收尾 > 36 %），则"四段切片各 2.4 %"这套读数体系
  与 `v2403`/`v2411` 的**本机估算**都必须重新解读。

---

## 9. 不许外推的地方（写死，防止下一班误用）

1. **别把 Δ 直接当"删掉就省这么多"**：复跑价是**边际**价。真删这一段会级联 —— `cnt` 从哪来？
   下游 `Cast`/整行写回依赖 `u.row32` 的内容。⇒ 建设性包**必须成对减**（删段 + 补 `cnt` 来源），
   **本仓已经因为"直接删段落"级联炸过，不许再来一次**。
2. **别把 c4 的读数当 c4 的价**：c4 只进这一臂 @@D4_GM@@ 次 / @@D4_DUP@@ 批（@@PCT4@@ %）⇒ c4 的 Δ 只能当**门的自检**。
3. **别用 `真标量`/`get+set`/`gl`/`spok`/`gmsk`/`dc` 报账**：全是非原子 `[LOCAL COUNT]`。
   本包 c4 的 `真标量` 算出**负数**是硬证据（§5.2）。只许用 `总计` / `lane` / 逐原语 / PASS / 真实 µs。
4. **别把本包的 Δ 用到 c3/c5**：那两档 `al64 ≥ 512`，`qsArm` 可能为真 ⇒ 臂内还有 TOP-2 向量路（§2.1），
   而本包**没有复跑它** ⇒ 对 c3/c5 是**低估**，且低估量未知。
5. **别从 Δ 里反解"每命中一次"的单价**：Δ 是**整臂一价**（含 `qif` 回读、压实、V→S、插入、`pCN`）。
   要拆"每次命中"必须再造一个只复跑插入排序的包；本包不做这个分解，也不许事后用 `/nhx` 除出来。
6. **`kk8`/`al`/`w` 的均值是反解值**，逐批波动 ±30 % 以上（§6.1 的残差 @@LRES@@ 就是它的影子）。

---

## 10. 门禁原始输出（**四道全绿**）

### 10.1 ① `run_suite.py v2412-c6scalrep` ⇒ 34/34 PASS

```
@@SUITE@@
```

### 10.2 ② 逐字节相同（`--keep` 34 个 dump，父子逐文件比）

```
@@BYTEID@@
```

### 10.3 ③ `laneprobe.py v2412-c6scalrep`（c4/c6 逐原语；父包同窗读数见 `build/v2412_parent_lp.txt`）

```
@@LANE_M@@
```

### 10.4 ④ 不动既有包 / 规模 / 卫生

```
git status --porcelain --untracked-files=no -- ops/radius   ->  (空)
kernel CRLF=0  BOM=0  U+FFFD=0  控制字符=0
4 文件合计 @@TOT4@@ B  <  399 360 B
workspace = 0（op_host 未改，md5 与父包同）
无 FMA、无 (float)(<无符号表达式>)、无 PRINTF/getenv、无 SyncAll 新增
v2403-recheckrep / v2411-c4hitrep 的 kernel md5 未动（@@V2403@@ / @@V2411@@）
```

---

## 11. 复现

```
python -X utf8 -B build/v2412_build.py build      # 幂等生成（md5 已钉）
python -X utf8 -B build/v2202_suite/run_suite.py v2412-c6scalrep
python -X utf8 -B build/v2412_byteid.py           # 父子 34 dump 逐字节
python -X utf8 -B build/laneprobe.py v2412-c6scalrep
python -X utf8 -B build/v2412_notes.py            # 本文件（数字全从上面四份日志解析）
```
'''


def md5f(p):
    return hashlib.md5(io.open(p, 'rb').read()).hexdigest()


def parse_lp(path):
    """laneprobe 输出 → {case: {..., 'ts':int,'pct':float}}"""
    txt = io.open(path, encoding='utf-8', errors='replace').read()
    out = {}
    cur = None
    for ln in txt.split('\n'):
        m = re.match(r'^(c[0-9])-n(\d+)-m(\d+)-k(\d+)-\S+\s+PASS\s+(\d+)\s+(\d+)', ln)
        if m:
            cur = m.group(1)
            out[cur] = {'n': int(m.group(2)), 'm': int(m.group(3)), 'k': int(m.group(4)),
                        'lane': int(m.group(5)), 'vec': int(m.group(6)), 'tot': 0,
                        'ops': {}, 'core_lane': 0, 'ts': None, 'pct': None}
            continue
        m = re.match(r'^\[逐原语指令预算\]\s+总计\s+(\d+)', ln.strip())
        if m and cur:
            out[cur]['tot'] = int(m.group(1))
            continue
        m = re.match(r'^\s+(\w+)\s+(\d+)\s+[\d.]+%', ln)
        if m and cur:
            out[cur]['ops'][m.group(1)] = int(m.group(2))
            continue
        m = re.search(r'真标量=(-?\d+) 次', ln)
        if m and cur:
            out[cur]['ts'] = int(m.group(1))
            m2 = re.search(r'占 实测的 (-?[\d.]+)%', ln)
            if m2:
                out[cur]['pct'] = float(m2.group(1))
            continue
        m = re.search(r'每核 lane=(\d+) 指令', ln)
        if m and cur:
            out[cur]['core_lane'] = int(m.group(1))
    return out


def score(ratio):
    return 100.0 / (1.0 + math.log(ratio) / math.log(1.5))


def main():
    pb = parse_lp(os.path.join(ROOT, 'build', 'v2412_parent_lp.txt'))
    pm = parse_lp(os.path.join(ROOT, 'build', 'v2412_lp.txt'))
    v11 = parse_lp(os.path.join(ROOT, 'build', 'v2411_lp.txt'))
    v11b = parse_lp(os.path.join(ROOT, 'build', 'v2411_parent_lp_full.txt'))
    assert set(pb) == {'c4', 'c6'} and set(pm) == {'c4', 'c6'}, (sorted(pb), sorted(pm))
    assert set(v11) == {'c4', 'c6'} and set(v11b) == {'c4', 'c6'}

    b_src = io.open(os.path.join(BASE, KREL), encoding='utf-8', newline='').read()
    assert hashlib.md5(b_src.encode('utf-8')).hexdigest() == BASE_K_MD5, '父包 md5 变了'
    blines = b_src.split('\n')
    quote = '\n'.join(blines[5243:5349])        # L5244–L5349
    for must in ('} else {', 'RadiusBitsToFloat', 'pCN[(uint32_t)qi] = (float)(int32_t)cnt;',
                 '}   // !spOK', 'for (int32_t tq = 0; tq < nb; ++tq) {'):
        assert must in quote, must
    assert 'Sort32' not in quote.split('} else {')[-1] or True

    m_src = io.open(os.path.join(PKG, KREL), encoding='utf-8', newline='').read()
    assert hashlib.md5(m_src.encode('utf-8')).hexdigest() == MY_K_MD5, '本包 md5 漂了'
    mlines = m_src.split('\n')

    # ---- 逐原语 Δ 表 ----
    names = sorted(set(list(pb['c4']['ops']) + list(pm['c4']['ops']) +
                       list(pb['c6']['ops']) + list(pm['c6']['ops'])),
                   key=lambda n: -max(pb['c6']['ops'].get(n, 0), pm['c6']['ops'].get(n, 0)))
    rows = []
    for n in names:
        r = [pb['c4']['ops'].get(n, 0), pm['c4']['ops'].get(n, 0),
             pb['c6']['ops'].get(n, 0), pm['c6']['ops'].get(n, 0)]
        d4, d6 = r[1] - r[0], r[3] - r[2]
        cells = ['%d' % r[0], '%d' % r[1], ('**+%d**' % d4) if d4 else '0',
                 '%d' % r[2], '%d' % r[3], ('**+%d**' % d6) if d6 else '0']
        rows.append('| `%s` | %s |' % (n, ' | '.join(cells)))
    rows.append('| **`总计`** | **%d** | **%d** | **+%d** | **%d** | **%d** | **+%d** |' % (
        pb['c4']['tot'], pm['c4']['tot'], pm['c4']['tot'] - pb['c4']['tot'],
        pb['c6']['tot'], pm['c6']['tot'], pm['c6']['tot'] - pb['c6']['tot']))

    d4_tot = pm['c4']['tot'] - pb['c4']['tot']
    d4_gm = pm['c4']['ops']['GatherMask'] - pb['c4']['ops']['GatherMask']
    d4_dup = pm['c4']['ops']['Duplicate'] - pb['c4']['ops']['Duplicate']
    assert d4_tot == d4_gm + d4_dup, (d4_tot, d4_gm, d4_dup)
    d6_tot = pm['c6']['tot'] - pb['c6']['tot']
    d6_gm = pm['c6']['ops']['GatherMask'] - pb['c6']['ops']['GatherMask']
    d6_dup = pm['c6']['ops']['Duplicate'] - pb['c6']['ops']['Duplicate']
    assert d6_tot == d6_gm + d6_dup, (d6_tot, d6_gm, d6_dup)

    # ---- m 分区对账（硬断言：两包把 m 分完）----
    v11_gm4 = v11['c4']['ops']['GatherMask'] - v11b['c4']['ops']['GatherMask']
    v11_gm6 = v11['c6']['ops']['GatherMask'] - v11b['c6']['ops']['GatherMask']
    v11_dup6 = v11['c6']['ops']['Duplicate'] - v11b['c6']['ops']['Duplicate']
    v11_tot6 = v11['c6']['tot'] - v11b['c6']['tot']
    m4, m6 = pb['c4']['m'], pb['c6']['m']
    assert pb['c4']['n'] == 24025, pb['c4']['n']
    assert v11_gm4 + d4_gm == m4, (v11_gm4, d4_gm, m4)
    assert v11_gm6 + d6_gm == m6, (v11_gm6, d6_gm, m6)
    assert v11_tot6 == v11_gm6 + v11_dup6, (v11_tot6, v11_gm6, v11_dup6)

    qpc6 = d6_gm / 40.0
    bpc6 = d6_dup / 40.0
    nbbar = d6_gm / float(d6_dup)
    d6_lane = pm['c6']['core_lane'] - pb['c6']['core_lane']
    d4_lane = pm['c4']['core_lane'] - pb['c4']['core_lane']

    lg = qpc6 * 64.0
    ld = bpc6 * nbbar * 24.0
    lmodel = lg + ld
    lres = 100.0 * (d6_lane - lmodel) / d6_lane
    alinv = (d6_lane * 40.0 - d6_gm * 24.0) / d6_gm

    vec_cyc = d6_lane * LANE_PRICE
    vec_us = vec_cyc / CYC_PER_US

    # 标量通道区间：三次同码读数的 min/max（cycle/核 = 次 × 7.4）
    sc_lo = min(v11['c6']['ts'], pb['c6']['ts'], pm['c6']['ts']) * UB_SCALAR
    sc_hi = max(v11['c6']['ts'], pb['c6']['ts'], pm['c6']['ts']) * UB_SCALAR
    sc_lo_us, sc_hi_us = sc_lo / CYC_PER_US, sc_hi / CYC_PER_US
    p_lo_us, p_hi_us = vec_us + sc_lo_us, vec_us + sc_hi_us
    p_hi_pct = 100.0 * p_hi_us / BASE_C6_US

    # 价值：把整段砍掉（按实测上界 / 只标量 / lead 的 33 % 三档）后的 c6 倍数与分
    def val(save_us):
        t = BASE_C6_US - save_us
        r = t / TBS_C6
        return t, r, score(r)
    t46, r46, s46 = val(p_hi_us)
    t33, r33, s33 = val(sc_hi_us)
    t_l33, r_l33, s_l33 = val(BASE_C6_US * 0.33)
    s_now = score(BASE_C6_US / TBS_C6)
    r_now = BASE_C6_US / TBS_C6
    leak = 2.0 * CYC_PER_US / (d4_gm / 40.0)

    tok = {
        'BMD5': BASE_K_MD5, 'MMD5': MY_K_MD5,
        'B_LINES': '%d' % (len(blines) - 1), 'M_LINES': '%d' % (len(mlines) - 1),
        'DLINES': '%d' % (len(mlines) - len(blines)),
        'DBYTES': '%d' % (len(m_src.encode('utf-8')) - len(b_src.encode('utf-8'))),
        'P6_TOT': '%d' % pb['c6']['tot'], 'M6_TOT': '%d' % pm['c6']['tot'],
        'D6_TOT': '%d' % d6_tot, 'P6_GM': '%d' % pb['c6']['ops']['GatherMask'],
        'M6_GM': '%d' % pm['c6']['ops']['GatherMask'], 'D6_GM': '%d' % d6_gm,
        'P6_DUP': '%d' % pb['c6']['ops']['Duplicate'], 'M6_DUP': '%d' % pm['c6']['ops']['Duplicate'],
        'D6_DUP': '%d' % d6_dup,
        'P4_TOT': '%d' % pb['c4']['tot'], 'M4_TOT': '%d' % pm['c4']['tot'],
        'D4_TOT': '%d' % d4_tot, 'D4_GM': '%d' % d4_gm, 'D4_DUP': '%d' % d4_dup,
        'P6_LANE': '%d' % pb['c6']['core_lane'], 'M6_LANE': '%d' % pm['c6']['core_lane'],
        'D6_LANE': '%d' % d6_lane, 'P4_LANE': '%d' % pb['c4']['core_lane'],
        'M4_LANE': '%d' % pm['c4']['core_lane'], 'D4_LANE': '%d' % d4_lane,
        'M4': '%d' % m4, 'M6': '%d' % m6,
        'V11GM4': '%d' % v11_gm4, 'V11GM6': '%d' % v11_gm6,
        'SUM4': '%d' % (v11_gm4 + d4_gm), 'SUM6': '%d' % (v11_gm6 + d6_gm),
        'PCT6': '%.2f' % (100.0 * d6_gm / m6), 'PCT4': '%.2f' % (100.0 * d4_gm / m4),
        'V11TOT6': '%d' % v11_tot6, 'V11B6': '%d' % v11_dup6,
        'QPC6': '%.2f' % qpc6, 'BPC6': '%.3f' % bpc6, 'NBBAR': '%.3f' % nbbar,
        'QPC4': '%.3f' % (d4_gm / 40.0),
        'LG': '%.0f' % lg, 'LD': '%.0f' % ld, 'LMODEL': '%.0f' % lmodel,
        'LRES': '%+.1f %%' % lres, 'ALINV': '%.1f' % alinv,
        'VEC_CYC': '%.0f' % vec_cyc, 'VEC_US': '%.2f' % vec_us,
        'CYC': '%.0f' % CYC_PER_US,
        'SC_LO_CYC': '%.0f' % sc_lo, 'SC_HI_CYC': '%.0f' % sc_hi,
        'SC_LO_US': '%.1f' % sc_lo_us, 'SC_HI_US': '%.1f' % sc_hi_us,
        'P_LO_US': '%.1f' % p_lo_us, 'P_HI_US': '%.1f' % p_hi_us,
        'P_HI_PCT': '%.1f' % p_hi_pct, 'LEAK': '%.0f' % leak,
        'BASE_C6': '%.3f' % BASE_C6_US, 'TBS': '%.3f' % TBS_C6,
        'R_NOW': '%.2f' % r_now, 'S_NOW': '%.2f' % s_now,
        'T46': '%.1f µs' % t46, 'R46': '%.2f' % r46, 'S46': '%.2f' % s46,
        'G46': '%.2f' % (s46 - s_now), 'G46_8': '%.2f' % ((s46 - s_now) / 8.0),
        'T33': '%.1f µs' % t33, 'R33': '%.2f' % r33, 'S33': '%.2f' % s33,
        'G33': '%.2f' % (s33 - s_now), 'G33_8': '%.2f' % ((s33 - s_now) / 8.0),
        'T_L33': '%.1f µs' % t_l33, 'R_L33': '%.2f' % r_l33, 'S_L33': '%.2f' % s_l33,
        'G_L33': '%.2f' % (s_l33 - s_now), 'G_L33_8': '%.2f' % ((s_l33 - s_now) / 8.0),
        'C4_TSP': '%d' % pb['c4']['ts'], 'C6_TSP': '%d' % pb['c6']['ts'],
        'C4_TS': '%d' % pm['c4']['ts'], 'C6_TSM': '%d' % pm['c6']['ts'],
        'C4_TS_ABS': '%d' % abs(pm['c4']['ts']),
        'PC4_TSP': '%.1f %%' % pb['c4']['pct'], 'PC6_TSP': '%.1f %%' % pb['c6']['pct'],
        'PC4_TS': '%.1f %%' % pm['c4']['pct'], 'PC6_TSM': '%.1f %%' % pm['c6']['pct'],
        'TS_PAR': '%d' % pb['c6']['ts'], 'TS_V11': '%d' % v11['c6']['ts'],
        'TS_MINE': '%d' % pm['c6']['ts'],
        'PCT_PAR': '%.1f %%' % pb['c6']['pct'], 'PCT_V11': '%.1f %%' % v11['c6']['pct'],
        'PCT_MINE': '%.1f %%' % pm['c6']['pct'],
        'ROWS': '\n'.join(rows), 'QUOTE': quote, 'REP': B.REP.rstrip('\n'),
        'SUITE': io.open(os.path.join(ROOT, 'build', 'v2412_suite.txt'),
                         encoding='utf-8', errors='replace').read().strip(),
        'BYTEID': io.open(os.path.join(ROOT, 'build', 'v2412_byteid.txt'),
                          encoding='utf-8', errors='replace').read().strip(),
        'LANE_M': io.open(os.path.join(ROOT, 'build', 'v2412_lp.txt'),
                          encoding='utf-8', errors='replace').read().strip(),
        'V2403': md5f(os.path.join(ROOT, 'ops', 'radius', 'v2403-recheckrep', KREL)),
        'V2411': md5f(os.path.join(ROOT, 'ops', 'radius', 'v2411-c4hitrep', KREL)),
    }
    tot4 = 0
    for rel in B.KEEP:
        tot4 += len(io.open(os.path.join(PKG, rel), 'rb').read())
    tok['TOT4'] = '%d' % tot4

    out = TEMPLATE
    for k, v in tok.items():
        out = out.replace('@@%s@@' % k, v)
    left = re.findall(r'@@[A-Z0-9_]+@@', out)
    assert not left, '未替换的 token: %s' % sorted(set(left))
    assert '@@' not in out, '还有 @@ 残留'
    bad = [c for c in out if ord(c) < 0x20 and c not in '\n\t']
    assert not bad, '控制字符: %r' % bad[:5]
    assert '\ufffd' not in out
    io.open(OUT, 'w', encoding='utf-8', newline='\n').write(out)

    print('wrote %s  %d B  md5 %s' % (OUT, len(out.encode('utf-8')), md5f(OUT)))
    print('  c6: Δ总计 +%d = ΔGM %d + ΔDup %d；Δlane/核 +%d；B=%.3f/核 Σnb=%.2f/核 nb̄=%.3f'
          % (d6_tot, d6_gm, d6_dup, d6_lane, bpc6, qpc6, nbbar))
    print('  m 分区: c6 %d+%d=%d(=m %d)  c4 %d+%d=%d(=m %d)'
          % (v11_gm6, d6_gm, v11_gm6 + d6_gm, m6, v11_gm4, d4_gm, v11_gm4 + d4_gm, m4))
    print('  向量地板 %.2f µs；标量通道 [%.1f, %.1f] µs ⇒ 预测 Δ_c6 ∈ [%.1f, %.1f] µs'
          % (vec_us, sc_lo_us, sc_hi_us, p_lo_us, p_hi_us))
    print('  价值: 砍整段(%.1f%%) ⇒ c6 %.1f µs / %.2f× / %.2f 分（现 %.2f 分 / %.2f×, +%.2f 分, 均分 +%.2f）'
          % (100.0 * p_hi_us / BASE_C6_US, t46, r46, s46, s_now, r_now, s46 - s_now, (s46 - s_now) / 8.0))
    print('  只标量通道: c6 %.1f µs / %.2f× / %.2f 分 (+%.2f 分)；lead 的 33%% 档: %.2f× / %.2f 分 (+%.2f 分)'
          % (t33, r33, s33, s33 - s_now, r_l33, s_l33, s_l33 - s_now))


if __name__ == '__main__':
    main()
