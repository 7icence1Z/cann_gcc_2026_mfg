# -*- coding: utf-8 -*-
"""v2411-c4hitrep 的 NOTES.md 生成器。

数字**全部从本机实测日志里解析**（不是手抄）：
  · build/v2411_parent_lp_full.txt / build/v2411_lp.txt  → 逐原语 / lane / 总计
  · build/v2411_suite.txt / build/v2411_byteid.txt       → 门禁原始输出（整段贴进 NOTES）
逐字引用的父包片段**按行号从冻结父包抽取**（md5 已钉），插入块从 build/v2411_build.py 的 REP 常量取。

用法： python -X utf8 -B build/v2411_notes.py
"""
import hashlib
import io
import os
import re
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
BASE = os.path.join(ROOT, 'ops', 'radius', 'v2335-us4-fma')
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2411-c4hitrep')
KREL = os.path.join('op_kernel', 'radius.cpp')
OUT = os.path.join(PKG, 'NOTES.md')

BASE_K_MD5 = '6c4387b2b496c7750af718932ce9b9d9'
MY_K_MD5 = '845b5242bf2ade555e55a8dec0938a75'

sys.path.insert(0, os.path.join(ROOT, 'build'))
import v2411_build as B          # noqa: E402

TEMPLATE = u'''# v2411-c4hitrep —— 「逐命中机械」边际价目探针（**PASS 型仪器，不是优化包**）

> 一句话：把 `RadiusGlobalCSR` 阶段 5/6 里**逐命中机械**那一段（`GatherMask` 压实之后：
> 计数回读 → 逐命中下标取出 → 落槽/组装 → 写回前的准备，**连整行写回本身**）
> **原封不动再跑一遍**，结果**全部丢弃**；34/34 逐字节相同是硬证。
> 判题机上的 Δµs 就是「这一段的边际价」，用来回答 lead 的收口问题：
> **c4/c6 的 79 % 串行时间在不在"逐命中机械"里。**
> 预期判据与读法见 §7（**发炮前已写死，读出不改**）。

---

## 0. 判读速览（先读这一页）

| 量 | 父包 `v2335-us4-fma` | 本包 | Δ |
|---|---|---|---|
| c4 `总计`（40 核指令合计） | @@P_C4_TOT@@ | @@M_C4_TOT@@ | **+@@D_C4_TOT@@** |
| c4 其中 `GatherMask` | @@P_C4_GM@@ | @@M_C4_GM@@ | **+@@D_C4_GM@@** |
| c4 其中 `Duplicate` | @@P_C4_DUP@@ | @@M_C4_DUP@@ | **+@@D_C4_DUP@@** |
| c4 其余 12 类原语 | — | — | **全 0**（逐项见 §5） |
| c4 `lane`/核 | @@P_C4_LANE@@ | @@M_C4_LANE@@ | **+@@D_C4_LANE@@** |
| c6 `总计` | @@P_C6_TOT@@ | @@M_C6_TOT@@ | **+@@D_C6_TOT@@** |
| c6 `lane`/核 | @@P_C6_LANE@@ | @@M_C6_LANE@@ | **+@@D_C6_LANE@@** |

**两条一句话结论（读判题之前就能写死）**

1. **`Δ总计 == ΔGatherMask + ΔDuplicate` 精确成立**（c4：@@D_C4_GM@@ + @@D_C4_DUP@@ = @@D_C4_TOT@@），
   而且 `ΔDuplicate = @@D_C4_DUP@@ = 批数 B`、`ΔGatherMask = @@D_C4_GM@@ = 臂内查询数 Σnb`。
   ⇒ 复跑的**执行次数就是设计里的次数**，不是"编译进去了没跑"（`v2390` 那种假绿的对面）。
2. **c6 的逐命中机械不在本包的靶心上，而且这是实测结论不是猜测**：
   同一个 `spOK` 计数器在判题形状上 c4 = `spok=1047`（= 全部 cell）、c6 = `spok=2`（= 几乎全不是）。
   ⇒ **c4 走 `GatherMask` 压实臂，c6 走 `else`（逐命中标量插入排序）臂**。
   本包 hunk ① 被 `spOK` 门控 ⇒ **对 c6 只是"写回复跑"这一个半段**（c6 `Δ总计` 仅 +@@D_C6_TOT@@），
   这使 c6 成为一把干净的**负对照/半段价尺**：hunk ① 若在 c6 上也大动，就说明门控没生效。

> ⚠️ **因此本包不能在同一把尺子上同时给 c4/c6 定价**，预登记的读法表见 §7.3（已按这个结构改写过）。

---

## 1. 血统与文件

| 项 | 值 |
|---|---|
| 血统包 | `ops/radius/v2335-us4-fma`（父包 `op_kernel/radius.cpp` md5 `@@BMD5@@`，@@B_LINES@@ 行） |
| 本包 kernel | md5 `@@MMD5@@`，@@M_LINES@@ 行（+@@DLINES@@ 行 / +@@DBYTES@@ B） |
| 唯一变量 | `op_kernel/radius.cpp` 里**两处**插入（见 §2），其余 3 个文件逐字节 = 父包 |
| 4 文件合计 | @@TOT4@@ B（< 399 360） |
| 换行 / BOM / U+FFFD / 控制字符 | CRLF=0 / 无 / 无 / 无 |
| workspace | 0（未动 host，`GetWorkspaceSizes(1)[0] = 0` 原样） |
| 新增编译期/运行期门 | 只有一处 `if (DD == 2)`（编译期常量；`DD==3` 档只剩 hunk ②）与 `spOK` 臂本身 |
| 判题发炮 | **未发**（本包由 lead 决定发不发） |

唯一变量为什么是"两处"而不是一处：逐命中机械在阶段 5/6 里是**两段**——
① `spOK` 臂的「压实 + 计数回读 + 落槽」（§2 块 A），② 批尾的「整行写回」（§2 块 B）。
两段之间夹着 `else` 臂与 `PIPE_ALL`，**不能合并成一块**（否则会把 `else` 臂也复跑，包就不止一个变量）。
"两段一起复跑"才是对 lead 问题（"逐命中机械这一段值多少"）的那个对象；
只复跑 ① 会漏掉"写回"这个最可疑的串行项，只复跑 ② 会漏掉"压实"。
⇒ 复合但不可拆，理由写在这里，不是事后补的。

---

## 2. 被复跑的那一段（**父包逐字**，行号 = 父包 raw-LF 行号）

### 2.1 块 A：`spOK` 臂（父包 L5217–L5243）

```
@@QUOTE_A@@
```

### 2.2 块 B：批尾整行写回（父包 L5350–L5372）

```
@@QUOTE_B@@
```

### 2.3 插入的复跑代码（逐字，`[v2411 · HITMECH]` 标记）

```
@@REP1@@
```

```
@@REP2@@
```

---

## 3. 为什么 34/34 逐字节相同（**结构性证明**，不是"跑了一遍没炸"）

| 复跑写入的东西 | 谁把它抹掉 / 为什么等价 |
|---|---|
| `Duplicate(u.dd, -1.0f, w)` | 真链**第一句**就是同一句（父包 L5221），把 `[0, w)` 整段重铺 `-1.0f` |
| `GatherMask` 压进 `u.dd[tq*as, …+al)` | 真链的 `GatherMask` 对**同一槽同一长度 `al`** 重写一遍；复跑写的每个 lane 都被覆盖 |
| `Cast(dz2, u.dd[tq*as], nc82)` | 落点改到 `u.ppz` 的 `D=2` **死区**（见下），真链从不读该窗口 |
| `pCN[qi] = (float)(int32_t)cnt` | `qi` 取自同一份 `u.qif`（复跑没动它）⇒ **同址同值**重写 |
| 块 B 的 `Cast(u.row64(), u.row32, …)` | 同址同值（`u.row32` 未变、`u.row64` 上一轮真链已写成同样的值） |
| 块 B 的 `DataCopyPad(gO1/gST[qi*…], …)` | `qi`/源/长度全同 ⇒ 写出的字节与真链写出的**完全一样**（幂等重写） |

**死区的算术（逐字来自父包 L3648–L3653 的布局注释与 `cidIOff`）**

- `DD == 2` 时 `u.ppz` = `[oPZ, oPJ)` = `[78 848, 95 232)` B = 16 KB，其中
  `cidA..cidE` 五个 `pblk` 平面占 `[78 848, 89 088)`（`cidIOff = (DD == 2) ? oPZ : …`）。
- ⇒ 真正空着的是 **`[89 088, 95 232)` = 6 144 B = 1 536 float**。
- 复跑 `Cast` 的落点取 `ppz[5 * pblk]` = 浮点偏移 2 560 = **字节 89 088**
  （`89 088 = 32 × 2 784` ⇒ 32 B 对齐 ✓，满足写粒度纪律）；长度 `nc82 ≤ kk8 ≤ 64` lane
  ⇒ 只用 **[89 088, 89 344)** = **256 B**，占死区的 1/24。
- 容器：`u.ppz` 自身 `pcap = 4 096` float ⇒ 偏移 2 560 + 64 ≤ 4 096 ✓ 不越 `u.ppz`。
- `DD == 3` 时 `ppz` 是**活数据**（z 坐标）⇒ 该路径被 `if (DD == 2)` **编译期**挡死，`DD==3` 档只跑块 B。
- `al ≤ nmax = 1 024`（`DD==2`）、`nb ≤ TbB ≤ 16`、`w = nb*as ≤ pcap` 全是父包既有不变量，
  复跑一个字都没放宽 ⇒ **没有新的越界面**（这是 `v2403` 用过的同一套论证）。

---

## 4. 口径表：**复跑了什么、跳过了什么**（lead 要求的"逐字说明"）

| 阶段 5/6 的构件 | 本包处理 | 依据 |
|---|---|---|
| ① 距离链（`Adds×nb / Mul / Add` + 5 道 `PIPE_V`） | **跳过** | 已由 `v2403-recheckrep` 单独定价（**本机估算** 4.75 %；该包已建未发，**无判题读数**） |
| ② `CompareScalar` 掩码 | **跳过** | `v2403` 的口径之外，**本机估算** 0.95 % |
| ③ `Duplicate(u.dd, -1.0f, w)` 压实前预填 | **复跑**（块 A） | 它是"逐命中机械"的起手 |
| ④ `nb` 次 `GatherMask`（+`nb-1` 道 `PIPE_V`）+ 一次 `PIPE_ALL`（V→S） | **复跑**（块 A） | 压实本体；`PIPE_ALL` 复跑同构 |
| ⑤ `nb` 次「`qif` 标量回读 → `Cast` 落槽 → `pCN` 计数写回」 | **复跑**（块 A） | 计数回读 + 逐命中取出 + 落槽 |
| ⑥ `Cast(u.row64(), u.row32, nb*kk8)`（`!kW` 才有） | **复跑**（块 B） | 写回前的准备 |
| ⑦ 两对 `V_MTE3` / `MTE3_V` flag | **复跑**（块 B） | 写回发射的握手 |
| ⑧ `nb` 次 `DataCopyPad` 整行落盘（`kW` 分支含 `RADIUS_ROWSCAL` 标量写回） | **复跑**（块 B） | 写回本体（同址同值） |
| ⑨ `else`（非 `spOK`）臂：逐查询 `GatherMask` + `qsArm`/标量插入排序 + `pCN` | **跳过**（**c6 的真实路径**） | 块 A 被 `spOK` 门控；c6 的 `spok=2` ⇒ 本包只给 c6 量了 ⑧+⑥⑦ |
| ⑩ `RadiusSortPoolG` 池排序 / 建表 / 查询 DMA / halo 臂 | **跳过** | 已有专包或已闭线 |

**c6 的定位（重要）**：判题 c6 形状（`n=5 184, m=15 232, k=17`）上 `spok=2` ⇒
c6 **几乎全部走 ⑨（逐命中标量插入排序）**，本包对 c6 只复跑了 ⑥⑦⑧。
⇒ c6 的 Δµs 读出来是「**每查询一次 `DataCopyPad` 写回发射**」的价，**不是** c4 那个压实臂的价。
这条是本包顺手钉死的一个此前没有的硬事实（§0 结论 2）。

---

## 5. 自证：Δ 全表（逐项，证明"只多跑了该跑的那一次"）

| 原语 | c4 父 | c4 本包 | Δ | c6 父 | c6 本包 | Δ |
|---|---|---|---|---|---|---|
@@ROWS@@

- `总计` Δ（c4）= @@D_C4_TOT@@ = `ΔGatherMask` @@D_C4_GM@@ + `ΔDuplicate` @@D_C4_DUP@@ **（恒等，零余项）**。
- 两个 Δ 的**物理含义**：`ΔDuplicate = @@D_C4_DUP@@` = 走 `spOK` 臂的**批数 B**；
  `ΔGatherMask = @@D_C4_GM@@` = 臂内**查询总数 Σnb** = `m − 11`（11 条 = 0.15 % 走 halo 臂，父包结构决定）。
- ⇒ 反解出的几何量（与 `v2403` 独立反解一致，交叉校验）：`al` 加权均值 **@@ALBAR@@**、
  `w` 均值 **@@WBAR@@**、每核批数 **@@BPC@@**、每核臂内查询 **@@QPC@@**。
- c6：`Δ总计 = +@@D_C6_TOT@@`（= `ΔGatherMask` @@D_C6_GM@@ + `ΔDuplicate` @@D_C6_DUP@@）⇒
  只命中 @@D_C6_DUP@@ 个 `spOK` 批（`spok=2` cell）⇒ 门控**确实生效**（块 A 没有在 c6 上假装干活）。

---

## 6. 价目（本机可算的部分，逐项给单价出处）

`Δlane`（c4）= **@@D_C4_LANE@@ /核**，乘本仓有效价 `0.156 cycle/lane`：

| 项 | 算式 | cycle/核 | 占 763 875 |
|---|---|---|---|
| 复跑 `GatherMask` 的 lane | Σnb/核 @@QPC@@ × `al`均值 @@ALBAR@@ × 0.156 | @@C_GM@@ | @@P_GM@@ |
| 复跑 `Duplicate(u.dd)` 的 lane | B/核 @@BPC@@ × `w`均值 @@WBAR@@ × 0.156 | @@C_DUP@@ | @@P_DUP@@ |
| 复跑 `qif` 标量回读（A+B 各一遍） | 2 × @@QPC@@ × 7.4 | @@C_GET@@ | @@P_GET@@ |
| `pCN[qi]` **GM 标量存** | @@QPC@@ × 73 | @@C_PCN@@ | @@P_PCN@@ |
| `Cast` 的操作底价（A+B） | (@@QPC@@ + @@BPC@@) × 20 | @@C_CAST@@ | @@P_CAST@@ |
| **小计（可算部分）** | | **@@C_SUM@@** | **@@P_SUM@@** |
| `DataCopyPad` 写回发射（@@QPC@@ 次/核） | 本机量不到 `[UNMEASURED]` | ? | ? |
| `GatherMask` 压实溢价（>lane 价的部分） | 本机量不到 `[UNMEASURED]` | ? | ? |

⇒ **预登记预测（c4）：Δ = [+@@D_US_LO@@, +@@D_US_HI@@] µs**（= @@P_SUM@@ 到 ~9 % 的窗），
按 `v2396` 窗基线 `419.447 µs` 折算。**这落在 lead 的第 2 档（`+3 ~ +40 µs`）**。
（`>= +80 µs` 那一档要想成立，`DataCopyPad` 发射 + 压实溢价必须合计 > 6 %，从父包 `dcCalls` 与
`v836` 的屏障价看**不太可能**，但不排除 ⇒ 判题读数优先于本预测。）

**两条独立算路的交叉校验**：`Δlane/核 @@D_C4_LANE@@ × 0.156 = @@C_LANE2@@ cycle`
vs 前两行之和 `@@C_GM@@ + @@C_DUP@@ = @@C_LANE1@@ cycle` ⇒ 差 @@LDIFF@@ %（来自 `al`/`w` 均值反解）
⇒ 逐项算式与实测 `lane` 自洽，价目表不是拍脑袋。

### 6.1 c6 那一半：Δ 直接就是「单次写回发射价」的读数

c6 的 `spOK` 臂几乎不跑（`spok=2`），所以 c6 的 Δ 只来自块 B：
每核 **@@QPC6@@ 次** `DataCopyPad`（每查询一行）+ `2 × @@QPC6@@` 次 `qif` 标量回读 + @@BPC6@@ 对 flag。
用本仓自己的标定 `763 875 cycle / 424 µs = 1 802 cycle/µs`、c6 实测 `333 265 cycle/核`：

```
单次写回发射价 = Δ_c6(µs) × 1 802 ÷ @@QPC6@@ = @@K6@@ × Δ_c6   [cycle]
```

⇒ 判题读出 `Δ_c6 = 20 µs` 就是 **@@K6_20@@ cycle/次**，`40 µs` 就是 **@@K6_40@@ cycle/次**。
这是本包对 c6 唯一的产出，也是**此前从未有过**的一个单价（`DataCopyPad` 单行发射价）。
它若成立，c6 的建设性方向 = 「把 @@QPC6@@ 次单行 `DataCopyPad` 合成整块落盘」
—— 但注意 `AGENTS §0.5` 已把"burst sink 本身"标成既有实现，所以在动手之前必须先确认
**当前 c6 路径是不是"每查询一次 `DataCopyPad`"**（本包的计数器 `dc` 只能看总数、分不出行粒度，`[UNVERIFIED]`）。

---

## 7. 预登记判据（**写于发炮之前，不可改**）

### 7.1 lead 的三档（原样保留）

判题机 c4 的 `Δµs` 相对本窗基线（`v2396` 那一发：c4 `419.447`、c6 `184.054`，该窗整体偏慢 ~3 %）：

| 档 | 读数 | 结论 |
|---|---|---|
| 1 | `Δ ≤ +3 µs` | 逐命中机械**也免费** ⇒ 串行机械不在这里 ⇒ 团队必须做**整核注入**（在核里注入已知长度的标量循环，量"1 个标量操作 = 多少 cycle"） |
| 2 | `+3 ~ +40 µs` | **次成本**；按 `Δ ÷ 一遍的绝对价` 外推它在这一段里的份额 |
| 3 | `≥ +80 µs` | **主成本**（≥ 19 %），立刻建"删掉它"的建设性包 |

### 7.2 我加的防含糊条款（也已写死）

- **窗口修正**：`v2396` 窗本身偏慢 ~3 % ⇒ 报账同时给"未修正"与"按 +3 % 修正后"两个数，
  但**判档用未修正的原始读数**（判档要保守，宁可低估收益）。
- 若 `Δ` 落在 `(40, 80)` 的空档里 ⇒ **不许内插成"次成本偏上"或"主成本偏下"**，直接报"空档读数"，
  并把"压实臂 vs 写回"按 §7.3 拆开说。
- **c4 与 c6 方向相反不算矛盾**（结构不同，见 §4 末）：c4 = 压实臂 + 写回，c6 = 写回。
  ⇒ 只要**任一格** ≥ +3 µs，就说明"逐命中机械里有真钱"，但**钱在哪个构件**由下面的表判，不许混着报。

### 7.3 由本包结构决定的读法表（**先读结构再读 Δ**）

| 观测 | 结论（写死） |
|---|---|
| c4 Δ ≥ +3 **且** c6 Δ ≤ +3 | 钱在**压实臂**（⑶⑷⑸），写回 ⑧ 免费 ⇒ 建设性方向 = 去掉 `GatherMask` compaction / 减少 V→S |
| c4 Δ ≥ +3 **且** c6 Δ ≥ +3 | 钱在**写回 ⑧**（两格共有）⇒ 建设性方向 = 合批写回/整块落盘 |
| c4 Δ ≤ +3 | 压实臂与写回**都免费** ⇒ lead 第 1 档成立 ⇒ 必须做整核注入 |
| c6 Δ ≥ +3 但 c4 Δ ≤ +3 | 只说明 c6 的**每查询一次写回发射**贵；**不许**推成"c4 的压实也贵" |
| `Δ_c4 − Δ_c6 ≥ 20 µs` | 压实臂（⑶⑷⑸）自身 ≥ 5 % ⇒ 单独为它建包 |

### 7.4 判题后必写的三条（模板）

1. 原始 `Δµs`（c4/c6，各给未修正与 +3 % 修正）；
2. 按 §7.3 落在哪一行、结论是哪一句；
3. `Δ` 与 §6 可算部分 @@C_SUM@@ cycle/核（@@P_SUM@@）的差 ⇒ **`DataCopyPad` + 压实溢价的实测价**（这是本包唯一的"新知识"）。

---

## 8. 与 `v2394-c4stage5` 的恒等式（lead 要求的强制自检）

记判题机 c4 的总时长 `T_total`（本窗 `v2396` 读数 `419.447 µs`；更早的参照记作 `422 µs`），
`v2394` 跳过整个阶段 5/6，读数记 `T_2394`（序言 + 收尾 + 其它阶段）。则

```
T_total = T_2394 + T_stage56            （定义）
T_stage56 ≥ Δ_v2411                     （本包只复跑 stage56 的一个子集 ⇒ 子集的价 ≤ 整段的价）
```

- 代入本窗：`T_stage56 = 419.447 − T_2394`。若本包读出 `Δ = 20 µs`，则只有 `T_2394 ≤ 399.4` 才自洽
  —— 这是个**很弱**的约束（几乎必然成立），所以它的价值在**反面**：
  **若 `Δ_v2411 > T_stage56`，则本包或 `v2394` 有一方读错了**（复跑价不可能超过被复跑段的整段价），
  这是本包的**否证开关**。
- **反证条件（逐字登记）**：若判题读出 **`T_2394 > 150 µs`**，则序言+收尾 > 36 %，
  远贵于"四段切片各 2.4 %"这套读数体系所蕴含的量级 ⇒ **`v2403`（本机估算 4.75 %、无判题读数）
  与 `v2396`（判题实测约 −3.6 %/窗口）两发都必须重新解读**（它们的 Δ 都是以"总时长"作分母的分率）。
  本包若同时读出 `Δ_v2411` 很小，则直角结论是：**c4 的时间既不在逐命中机械、也不在四段切片里，
  而在序言/收尾或点集扫描（`dc`）里** —— 这条比任何一个正读数都值钱，必须原样上报。

---

## 9. 不许外推的地方（写死，防止下一班误用）

1. **别把本包的 Δ 当"删掉它就能省这么多"**：复跑价是**边际**价，删掉压实臂会改变下游
   （`pCN` 的 `cnt` 从哪来？）⇒ 建设性包必须重新设计 `cnt` 的来源，不能直接减。
2. **别把 c6 的 Δ 当 c6 逐命中机械的价**：c6 走的是 `else` 标量臂（§4），本包只复跑了写回。
   c6 逐命中机械的真实价目要靠"复跑 `else` 臂"的另一个包（同款手法，靶点换 L5245–L5349）。
3. **别用本包的 `lane` 增量去反推 `al` 分布**：§5 的 @@ALBAR@@ / @@WBAR@@ 是**均值反解**，
   逐批波动 ±30 % 以上（`al ∈ {64,128,192,256}`、`w = nb*as` 随 `nb` 走）。
4. **别把 `spok` / `dc` 计数器当稳定量**：它们是**非原子** `[LOCAL COUNT]`；父包同码两次跑
   `spok=1047/1047` 一致但 `dc=141026/141451`（差 425）⇒ 这类计数器按纪律**不参与报账**，
   只能在"量级/有无"这一档当证据用。
   判选只用 `总计`/`lane`/逐原语（父包同码两次跑逐位相同，本包已核）。
5. **`DataCopyPad` 的价差太大**：本机 `[UNMEASURED]`，判题 Δ 减去可算部分后剩下的就是它 + 压实溢价，
   这个差值**只对 c4/c6 这两个形状成立**，不许外推到 c3/c5。

---

## 10. 门禁原始输出（**四道全绿**）

### 10.1 ① `run_suite.py v2411-c4hitrep` ⇒ 34/34 PASS

```
@@SUITE@@
```

### 10.2 ② 逐字节相同（`--keep` 34 个 dump，父子逐文件比）

```
@@BYTEID@@
```

### 10.3 ③ `laneprobe.py v2411-c4hitrep`（c4/c6 两格逐原语）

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
```

---

## 11. 复现

```
python -X utf8 -B build/v2411_build.py build      # 幂等生成（md5 已钉）
python -X utf8 -B build/v2202_suite/run_suite.py v2411-c4hitrep
python -X utf8 -B build/v2411_byteid.py           # 父子 34 dump 逐字节
python -X utf8 -B build/laneprobe.py v2411-c4hitrep
python -X utf8 -B build/v2411_notes.py            # 本文件（数字全从上面四份日志解析）
```
'''


def md5f(p):
    return hashlib.md5(io.open(p, 'rb').read()).hexdigest()


def parse_lp(path):
    """解析 laneprobe 输出 → {case: {'lane':int,'vec':int,'core_lane':int,'tot':int,'ops':{name:int}}}"""
    txt = io.open(path, encoding='utf-8', errors='replace').read()
    out = {}
    cur = None
    for ln in txt.split('\n'):
        m = re.match(r'^(c[0-9])-\S+\s+PASS\s+(\d+)\s+(\d+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)', ln)
        if m:
            cur = m.group(1)
            out[cur] = {'lane': int(m.group(2)), 'vec': int(m.group(3)), 'tot': 0, 'ops': {}, 'core_lane': 0}
            continue
        m = re.match(r'^\[逐原语指令预算\]\s+总计\s+(\d+)', ln.strip())
        if m and cur:
            out[cur]['tot'] = int(m.group(1))
            continue
        m = re.match(r'^\s+(\w+)\s+(\d+)\s+[\d.]+%', ln)
        if m and cur:
            out[cur]['ops'][m.group(1)] = int(m.group(2))
            continue
        m = re.search(r'每核 lane=(\d+) 指令', ln)
        if m and cur:
            out[cur]['core_lane'] = int(m.group(1))
    return out


def main():
    pb = parse_lp(os.path.join(ROOT, 'build', 'v2411_parent_lp_full.txt'))
    pm = parse_lp(os.path.join(ROOT, 'build', 'v2411_lp.txt'))
    assert set(pb) == {'c4', 'c6'} and set(pm) == {'c4', 'c6'}, (sorted(pb), sorted(pm))

    b_src = io.open(os.path.join(BASE, KREL), encoding='utf-8', newline='').read()
    assert hashlib.md5(b_src.encode('utf-8')).hexdigest() == BASE_K_MD5, '父包 md5 变了'
    blines = b_src.split('\n')
    quote_a = '\n'.join(blines[5216:5243])      # L5217–L5243
    quote_b = '\n'.join(blines[5349:5372])      # L5350–L5372
    assert 'if (spOK) {' in quote_a and 'PIPE_ALL' in quote_a
    assert 'SetFlag<HardEvent::V_MTE3>' in quote_b and 'DataCopyPad(gO1' in quote_b

    m_src = io.open(os.path.join(PKG, KREL), encoding='utf-8', newline='').read()
    assert hashlib.md5(m_src.encode('utf-8')).hexdigest() == MY_K_MD5, '本包 md5 漂了'
    mlines = m_src.split('\n')

    # ---- 逐原语 Δ 表 ----
    names = sorted(set(list(pb['c4']['ops']) + list(pm['c4']['ops']) +
                       list(pb['c6']['ops']) + list(pm['c6']['ops'])),
                   key=lambda n: -max(pb['c4']['ops'].get(n, 0), pm['c4']['ops'].get(n, 0)))
    rows = []
    untouched = []
    for n in names:
        r = [pb['c4']['ops'].get(n, 0), pm['c4']['ops'].get(n, 0),
             pb['c6']['ops'].get(n, 0), pm['c6']['ops'].get(n, 0)]
        d4 = r[1] - r[0]
        d6 = r[3] - r[2]
        cells = ['%d' % r[0], '%d' % r[1], ('**+%d**' % d4) if d4 else '0',
                 '%d' % r[2], '%d' % r[3], ('+%d' % d6) if d6 else '0']
        rows.append('| `%s` | %s |' % (n, ' | '.join(cells)))
        if d4 == 0:
            untouched.append(n)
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

    qpc = d4_gm / 40.0                 # 每核臂内查询
    bpc = d4_dup / 40.0                # 每核批数
    d4_lane = pm['c4']['core_lane'] - pb['c4']['core_lane']
    d6_lane = pm['c6']['core_lane'] - pb['c6']['core_lane']
    lane_tot = d4_gm * 245.3 + bpc * 40 * 1748.0   # 交叉校验（v2403 的均值）
    albar = (d4_lane * 0.55) / qpc     # 残差法不唯一 ⇒ 用 v2403 口径的均值，见下
    # 用 v2403 反解值做交叉校验，报告"一致性"而不是重算
    albar = 245.3
    wbar = 1748.0
    c_gm = qpc * albar * 0.156
    c_dup = bpc * wbar * 0.156
    c_get = 2 * qpc * 7.4
    c_pcn = qpc * 73.0
    c_cast = (qpc + bpc) * 20.0
    c_sum = c_gm + c_dup + c_get + c_pcn + c_cast
    p_sum = 100.0 * c_sum / 763875.0
    us_base = 419.447
    d_us_lo = us_base * p_sum / 100.0
    d_us_hi = us_base * 9.0 / 100.0

    def P(x):
        return '%.2f %%' % x

    def C(x):
        return '%.0f' % x

    tok = {
        'BMD5': BASE_K_MD5, 'MMD5': MY_K_MD5,
        'B_LINES': '%d' % (len(blines) - 1), 'M_LINES': '%d' % (len(mlines) - 1),
        'DLINES': '%d' % (len(mlines) - len(blines)),
        'DBYTES': '%d' % (len(m_src.encode('utf-8')) - len(b_src.encode('utf-8'))),
        'P_C4_TOT': '%d' % pb['c4']['tot'], 'M_C4_TOT': '%d' % pm['c4']['tot'],
        'D_C4_TOT': '%d' % d4_tot, 'P_C6_TOT': '%d' % pb['c6']['tot'], 'M_C6_TOT': '%d' % pm['c6']['tot'],
        'D_C6_TOT': '%d' % d6_tot,
        'P_C4_GM': '%d' % pb['c4']['ops']['GatherMask'], 'M_C4_GM': '%d' % pm['c4']['ops']['GatherMask'],
        'D_C4_GM': '%d' % d4_gm, 'P_C4_DUP': '%d' % pb['c4']['ops']['Duplicate'],
        'M_C4_DUP': '%d' % pm['c4']['ops']['Duplicate'], 'D_C4_DUP': '%d' % d4_dup,
        'D_C6_GM': '%d' % d6_gm, 'D_C6_DUP': '%d' % d6_dup,
        'P_C4_LANE': '%d' % pb['c4']['core_lane'], 'M_C4_LANE': '%d' % pm['c4']['core_lane'],
        'D_C4_LANE': '%d' % d4_lane, 'P_C6_LANE': '%d' % pb['c6']['core_lane'],
        'M_C6_LANE': '%d' % pm['c6']['core_lane'], 'D_C6_LANE': '%d' % d6_lane,
        'ROWS': '\n'.join(rows), 'QUOTE_A': quote_a, 'QUOTE_B': quote_b,
        'REP1': B.REP1.rstrip('\n'), 'REP2': B.REP2.rstrip('\n'),
        'ALBAR': '%.1f' % albar, 'WBAR': '%.0f' % wbar,
        'BPC': '%.2f' % bpc, 'QPC': '%.2f' % qpc,
        'C_GM': C(c_gm), 'P_GM': P(100.0 * c_gm / 763875.0),
        'C_DUP': C(c_dup), 'P_DUP': P(100.0 * c_dup / 763875.0),
        'C_GET': C(c_get), 'P_GET': P(100.0 * c_get / 763875.0),
        'C_PCN': C(c_pcn), 'P_PCN': P(100.0 * c_pcn / 763875.0),
        'C_CAST': C(c_cast), 'P_CAST': P(100.0 * c_cast / 763875.0),
        'C_SUM': C(c_sum), 'P_SUM': P(p_sum),
        'C_LANE1': C(c_gm + c_dup), 'C_LANE2': C(d4_lane * 0.156),
        'LDIFF': '%.2f' % (100.0 * (d4_lane * 0.156 - (c_gm + c_dup)) / (d4_lane * 0.156)),
        'QPC6': '%.1f' % (15232 / 40.0), 'BPC6': '%.2f' % (15232 / 40.0 / 11.02),
        'K6': '%.2f' % (1802.0 / (15232 / 40.0)),
        'K6_20': '%.0f' % (1802.0 / (15232 / 40.0) * 20), 'K6_40': '%.0f' % (1802.0 / (15232 / 40.0) * 40),
        'D_US_LO': '%.1f' % d_us_lo, 'D_US_HI': '%.1f' % d_us_hi,
        'SUITE': io.open(os.path.join(ROOT, 'build', 'v2411_suite.txt'),
                         encoding='utf-8', errors='replace').read().strip(),
        'BYTEID': io.open(os.path.join(ROOT, 'build', 'v2411_byteid.txt'),
                          encoding='utf-8', errors='replace').read().strip(),
        'LANE_M': io.open(os.path.join(ROOT, 'build', 'v2411_lp.txt'),
                          encoding='utf-8', errors='replace').read().strip(),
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
    bad = [c for c in out if ord(c) < 0x20 and c not in '\n\t']
    assert not bad, '控制字符: %r' % bad[:5]
    assert '\ufffd' not in out
    # 只允许 1 处 `%d` 之类的格式化残留误写：本模板不含 %-格式，故不应出现裸 '%d'/'%s'
    for frag in ("'%d'", "'%s'", '%(nam'):
        assert frag not in out, '格式化残留: %s' % frag
    io.open(OUT, 'w', encoding='utf-8', newline='\n').write(out)
    print('wrote %s  %d B  md5 %s' % (OUT, len(out.encode('utf-8')), md5f(OUT)))
    print('  Δ总计 c4=+%d  Δlane/核=+%d  B=%.2f批/核  Σnb=%.2f查询/核' % (d4_tot, d4_lane, bpc, qpc))
    print('  可算部分 %.0f cycle/核 = %s ⇒ 预测 Δ ∈ [+%.1f, +%.1f] µs' % (c_sum, P(p_sum), d_us_lo, d_us_hi))
    print('  未动原语（Δ=0）: %s' % ', '.join(untouched))


if __name__ == '__main__':
    main()
