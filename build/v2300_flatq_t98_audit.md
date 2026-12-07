# T98 (`v2291-c5-flatq3`) 0 收益的逐行尸检 —— 以及 c4 必须怎么写

> 作者：`arch-paradigm-shift`。2026-12-03 09:3x，距 T99(`09:48:30`) 不足 15 分钟。
> **结论先说：`v2291` 不是 FLAT-Q，它是"旧结构换了池子"——所以它必然 0 收益；把它移植到 c4 会在 `L4340` 撞上 `!a.ignSame` 静默不进（c4 `ignSame==1`）。**
> 本文所有判断都是**读码所得**（有行号）；没有一条是实测。

---

## 0. 尸检证据链（5 条，全部可回验）

| # | 事实 | 行号 |
|---|---|---|
| 1 | 臂的**入口门**是 `if ((DD == 3) && FP16 && !a.seg && !a.ignSame && a.bn == 40 && a.k == 64 && a.n <= 65536)` | `v2291/op_kernel/radius.cpp` **L4340** |
| 2 | 门后立刻 `if (RadiusFlatQ3(a)) { return true; }` —— 即在 `RadiusGlobalCSR` **顶部**、父路 `if (a.seg \|\| a.bn != 40) return false;` **之前** | L4341 / L4343 |
| 3 | c5 的 `a.ignSame == 0` ⇒ `!a.ignSame` **成立** ⇒ **门对 c5 是开的，臂进去了** | `ops/radius/v2167-c4-ignlane/NOTES.md` L162（lead 转述的 `FACTS §66`） |
| 4 | 所以 T98 的 `197.325` vs `197.481`（−0.156 µs）**不是被门拦掉，而是臂跑完了、代价与父路相等** | T98 读数 |
| 5 | 臂的唯一 gain 机会被它自己吃掉：`RadiusFq3Sc` **每查询** 1 `Duplicate` + 3×(`Adds`+`Mul`+`Add`) + 1 `CompareScalar` + 1 `GatherMask` + 1 `PipeBarrier<PIPE_ALL>` + 1 `Adds`，再把 `cnt` 从 `GatherMask` 的 counter **标量读回**（`int32_t nd = (int32_t)c;`） | L18–L39 |

**⇒ T98 的真实死因 = 「改名不改结构」**：池子确实是新的（27 邻域盒），但**逐查询的 10 条向量 op + 一次 V→S + 每查询 `Cast`+2×`DataCopyPad`+2×`SetFlag/WaitFlag` 一条没少**（L145–L153 `Duplicate(row,-1)` / `Duplicate(row[64],qi)` / `Cast(128)` / 2 次 `DataCopyPad` / 2 次握手 —— 全在查询循环内）。
按价律：`10×73 + 80 + 44 + 73 + 2×84 ≈ 1 000 cycle/查询`，而父路 c5 实测 `197.5 µs ⇒ (197.5−12.4)×1803/128 ≈ 2 600 cycle/查询`。
**臂值 1 000、父路 2 600 ⇒ 应该快 1.5×。但实测 0 ⇒ 说明 `fall`（常驻溢出）逐查询全开**：
`constexpr int32_t PB = 512, CH = 2048, RES = 6000;`（L45），而 c5 的设计常驻量是 **5 910 + halo = 6 500+**（`v2291 NOTES` §2 自己写的 5 910、上限 6 249）⇒ **`nRes > RES` 恒真 ⇒ 每查询从 GM 流式扫点**，成本回到父路水平。
**这一条是 v2291 自己的 NOTES §5 埋的雷**（"溢出只掉速不掉语义"——它确实只掉速，掉到 0 收益）。

---

## 1. 为什么**不能**把 v2291 移植成 c4

三个硬阻塞，每一个都会让 c4 那一发变成 0：

1. **门**：`L4340` 的 `!a.ignSame` ⇒ c4（`ignSame==1`）**永远不进臂**。这是**静默**的：8/8 Pass、读数与父路逐位相同。（lead 的提醒完全正确。）
2. **形状脚手架**：臂全身按 `DD==3 && FP16` 写死 —— `RadiusCsrUB<3>`（L46）、`LocalTensor<half>` 常驻（L47）、`RadiusCsrLoadPts<3,true>`（L65）、`Gather` 三平面、`RadiusFq3In/Sc` 的 `p[3]/qv[3]`。c4 是 `DD==2 && fp32`：`RadiusCsrUB<2>` 没有 `ppz`，`LoadPts<2,false>` 走 float、`Gather` 平面数变 2、`CompareScalar` 的距离链变 3 条 op。**这不是改参数，是重写主体。**
3. **`RES` 病**：照抄 6 000 就会在 c4 上重演同一个"常驻溢出 ⇒ 全量流式"，收益归零。

---

## 2. c4 的正确写法（唯一剩下的结构，逐条对应价律）

`c4: DD==2, !FP16, !seg, k==64, n∈[16384,32768), bn==40, ignSame==1, m≥4096`

### 2.1 六条改动（缺一条就不许发）

| # | 改什么 | 杀掉什么 | 依据 |
|---|---|---|---|
| **G0** | **门去掉 `!a.ignSame`，改成显式支持**；且**不新增 `a.ignSame` 分支**（ignSame 走同一段向量码，用掩码注入），这样两种 ignSame 只差一次 `Select` | c4 静默不进 | §3 |
| **M3'** | **`[nb][al]` 双维布局**：同一格的 `nb` 条查询共享同一个池 ⇒ 距离链在 `nb·al` 条 lane 上**一次做完**（`nb = 4096/al`，`al = 3×3 格 ≈ 115` ⇒ **nb = 35**） | 每查询 10 条 op ⇒ **每查询 ≤ 2.6 条** | 价律 `po(al)=max(73,0.036al)` |
| **M4'** | **批级行装配**：`Duplicate(stg,-1,nb·pitch)` 一次；每查询只 `GatherMask(stg+tq·pitch, rj, msk, true, al, c)`（**`c` 不读回**）；一次 `Cast(int32→int64, nb·pitch)`；一次成对 `SetFlag/WaitFlag<V_MTE3>`；**2 次** `DataCopy`（`srcStride = pitch−k`） | 每查询 `Duplicate×2 + Cast + 2×DataCopyPad + 2×握手 + V→S` ≈ **400+ cycle/查询** | `ZEROVEC_ADJUDICATION.md` §3.4 |
| **R0** | `RES` 必须按 `n·(格面积+halo)/40` 现算并留 20 %，**并在 `nRes > RES` 时整臂 `return false`（回父路），不许逐查询流式** | c4 重演 T98 | §1 第 3 条 |
| **K0** | `pitch` 取 **`64 + al` 向上取 4 的倍数**（`al=115 ⇒ pitch=184`）：`GatherMask` 最多写 `al` 个、起点 `tq·pitch` ⇒ 永不越入下一行；`pitch·8 % 32 == 0` ⇒ 合法 stride | 越界 / ACL 507035 | 同 §3.4（越界证明） |
| **B0** | **零 `GetValue`/零 `SetValue`/零 `SyncAll`**；`qib`（每行重复的 `qi`）用一次 `Gather` 建，不许标量灌 | 92.9 % 的标量账 | `v2290_t97_arch_survey.md` |

### 2.2 `ignSame` 的纯向量实现（4 条 op / 批，**不许**标量循环）

在 `[nb][al]` 的 `dist` 算出后、`CompareScalar` 之前：

```
Sub   (t, rjRep, qRep, nb*al)     // rjRep: 池内 j 复制 nb 行(每格建一次); qRep: 每行 qi 复制 al 份
Abs   (t, t, nb*al)
CompareScalar(eqm, t, 0.0f, CMPMODE::LE, nb*al)   // j == qi
Select(dst, eqm, dInf, dist)      // dInf = Duplicate 出的 r2+1.0f 常量平面
```
`dInf` 用 `Adds(dInf, dist, 0.0f)` 之后 `Adds(dInf, dInf, r2p1)`, 或直接 `Duplicate(dInf, r2p1, nb*al)` 一次/批。
成本：`4 × 220 / 35 ≈ 25 cycle/查询`；**只在 `a.ignSame` 为真时执行**（编译期不行、运行期一次分支在批外，不违反"臂内无逐查询标量"）。
> 语义等价性：题面 `ignore_same_index` 只跳过 `j == i`；把它的 `d²` 抬到 `r²+1` 使其**永不过闸**，命中序与"剔除"逐位相同（不改变其它点的相对序）。

### 2.3 UB 字节账（c4，上限 188 928 B，**必须写 `static_assert`**）

| 缓冲 | 算式 | B |
|---|---|---|
| 常驻点 `x,y,jf` | 896 × 3 × 4 | 10 752 |
| 池复制 `pxr,pyr`（每格一次，`al` 长） | 2 × 128 × 4 | 1 024 |
| `qRep` / `rjRep`（按批建，`nb·al`） | 2 × 35×115 × 4 | 32 200 |
| `dist` / `t` / `dInf`（`nb·al`） | 3 × 35×115 × 4 | 48 300 |
| `stg`(int32, `nb·pitch`) | 35 × 184 × 4 | 25 760 |
| `j64`(int64, `nb·pitch`) | 35 × 184 × 8 | 51 520 |
| 查询坐标 + 格表 + 掩码 + 杂 | | ~8 000 |
| **合计** | | **≈177.6 KB** |
| 余量 | 188 928 − 177 600 | **≈11 KB ⚠️ 贴顶** |

⇒ `nb` 是唯一减压阀：**`nb = min(35, (188 928 − 70 000) / (al·20))`**；`nb` 掉到 24 时 `qRep/rjRep/dist/t/dInf/stg/j64` 同比降 31 % ⇒ ≈145 KB。**这两个数写进 `static_assert` + 运行期钳位，不许"应该够"。**

---

## 3. 给 lead 的三条决策建议

1. **T99 不发 v2291 的 c4 移植版。** 三个硬阻塞（§1）里任何一个都会让读数与父路逐位相同，而这次连"为什么 0"都要再花一发去猜。**T98 已经用一发买到这条教训，别买第二次。**
2. **若 09:48 必须用掉一发，唯一有正期望的现成包是 `build/research/2dtile/_tmpcap/v2290-c6xst-cap4k-c2k/`**（`v2289-c6-xstrip`）：4 文件 386 296 B、`workspace[0]=0`、零 `SyncAll`、门禁 `v2289_gate.py` 29/29 + `v2289_armprobe.py` 53/53、三级退化**永不胜于 T93 的 191.7 µs**、预登记判据（≥1.37× 算成功；`t∈[180,200]` 判反证 A）。**它是本仓此刻唯一"已建+已过门+有预登记"的候选。**
   ⚠️ 但它打 c6，而 c6 的 `m` 未测 —— 若命中率不足，它按预登记会落进"不变"格。
3. **c4 臂的真实工期**：按 §2 的六条，**约 250–300 行新码 + 一次 UB 布局联调 + 一轮 `bn=40` 矩阵**，我给 **1.5–2 h**（含 34/34 与 `v2300_gate40.py`）。15 分钟产出的是"能编过的错东西"，风险不对称。

---

## 4. 我不声称的

* 本文没有一行实测；`cycle/查询` 全是价律推算。
* "T98 进了臂"的依据是 `FACTS §66`（c5 `ignSame==0`）+ `L4340` 门的可满足性 + `RadiusGlobalCSR` 在入口 L5876 被 `if constexpr (!SMALL_US && USE_CSR)` 先试 —— **`USE_CSR` 的实参我只能从 `v2114`（c6 臂在判题机有读数）反推为真，没有直接读到实例化那一行**（L5995 的 `radius(...)` 是模板，调用点在别处）。
* 反证条件：若 T98 的 `csr`/臂计数器在判题机读数为 0，则"进了臂"这一条作废，死因改为"门/路径不进"，此时 §1 第 1 条权重上升、§0 第 5 条作废。
