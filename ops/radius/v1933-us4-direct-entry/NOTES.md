# v1933-us4-direct-entry —— µs 直通入口（v1923 之后砍入口的第二刀）

**sid：未发。**
血统：`ops/radius/v1923-dma-tiling`（sid `6b0ab6e085ad43bbe0181548`，判题 8/8 Pass，均分 **35.60**，
µs 四格 `7.953 / 6.583 / 8.493 / 7.187` 全历史低）。

| 文件 | B | md5 |
|---|---|---|
| `op_kernel/radius.cpp` | 158 349 | `6301B3009BCABC85A404C9089F0D3519` |
| `op_kernel/radius_tiling.h` | 1 562 | `1036A15004028CF2B3069319C56A7618` ← 与父包逐字节同 |
| `op_kernel/tiling_key_radius.h` | 1 146 | `C34C69A6DDB6E9922249C51E8A2A1E88` ← 与父包逐字节同 |
| `op_host/radius.cpp` | 13 440 | `C281F275527B9B83538CD82513BFC720` ← 与父包逐字节同 |

---

## 0. 一句话结论（先看这个，省一发）

**包是干净的，但不值得单独发。** 本包能砍掉的东西有**硬上界**：净 −30~50 条标量 op
（= 0.02~0.05 µs，见 §5）⇒ c1/c7 各 +0.02~0.05 分 ⇒ **均分 +0.005~0.01**，比发炮线 `+0.5` 小两个数量级。
它的正确用法是**当底座**：下一发真正有肉的 µs payload（c2/c8 的逐查询 V→S、或 c1/c7 的新机制）
可以免费搭在这 124 行上，那时入口这次的改动**随包一起被真机编译**，风险与收益一次结清。

> 而且本包的**唯一真实风险恰恰是入口这 124 行**：`build/` 里五道本地门**都不编译入口**
> （hostsim 只抽 `[CORE-BEGIN]..[CORE-END]`，`build/research/2dtile` 的 stub 也不链接 `radius(...)`）
> ⇒ 本包 = 「五门全绿」+「入口零覆盖」。入口里**没有引入任何新 API**（只用父包已在用的
> `DataCopyPad` / `LocalTensor` / `GetBlockNum` / `GetBlockIdx` / `reinterpret_cast<uint64_t>(GM_ADDR)`），
> 这是唯一能降的风险手段，剩下的只能靠真机编译。

---

## 1. 唯一变量（具体到文件与行）

`op_kernel/radius.cpp`，**只有一处 hunk，全在 `L2500` 之后**（`[CORE-BEGIN]..[CORE-END]` = L59–L2240 逐字节未动，已断言）：

1. `L2500–L2536`：`RadiusTilingData tiling_data;` 只当中转站的形态**拆掉** ⇒ 12 条 `tilUb.GetValue` 直接落进
   局部标量 `tvN…tvQblk / tvR2 / tvR`（float 仍走 union 位转）。
2. `L2575–L2631`：新增 `#ifdef RADIUS_HAVE_VEC` + `if constexpr (SMALL_US)` 快路——
   `bx==1 ∧ by==1` 且满足 §2 的闸时，按 `Process()` 快路**逐字同式**（`q0=m*bid/bn`、`q1=m*(bid+1)/bn`）
   组装一个 `RadiusCoreArgs`，**直调 `RadiusSmallDirect` 并 `return`**；命中即跳过
   `KernelRadius` 对象 / `Init` / `SetTiling`（48 B 二次拷贝 + 12 槽 `args_` 换算）/ `Process()` 前导 /
   `RadiusRunSegs → RadiusRunRange` 两层调用。
3. `L2632–L2645`：**落回原路**时才把局部标量装配成 `RadiusTilingData`，然后
   `KernelRadius<DT_X, SMALL_US> op; op.Init(...); op.SetTiling(tiling_data); op.Process();` 一个字不改。

`op_host/`、`radius_tiling.h`、`tiling_key_radius.h` 三文件与父包**逐字节相同**（md5 见上表）；
`[CORE]` 段逐字节相同（`build/v1933_frontiers/check_entry.py` A3 断言）。
`RadiusSmallDirect` 的特化集合**没有增加**：入口的 `FP16` 由 `sizeof(DT_X)==2u` 编译期选定、`DD` 与父包同 2 档
⇒ 实例化集与父包完全一致（`if constexpr` 丢弃支不实例化）。

---

## 2. 快路判据（每一条都是"为什么不判就会错"）

| 判据 | 依据 |
|---|---|
| `bx==1 ∧ by==1` | 题面 **L267/L268** 钉死 `ptr_x[Bx]=N`、单批传 `[0,N]` ⇒ 每查询扫描窗恒 `[0,n)` 升序（v368 论证）⇒ 与 `RadiusSmallDirect` 的单升序全扫等价 |
| `n ∈ [64,2048]` | `RadiusSmallDirect` L1895 自己的点数闸 |
| `k ∈ [1,64] ∧ (k&7)==0` | 点表步长 / UB 预算 / 每核槽段 64 B 整数倍 |
| `d ∈ {2,3}` | 只有这两份模板实参 |
| `r > 0` ∧ `r2 <= 3.402823466e38f` | `r<=0` 的「整段 (-1,-1)」契约**留给原路**，不在快路里复制第二份实现；`r2` 溢出成 inf 时 `RadiusSmallDirect` 自己会拒 |
| `(out & 63) == 0` | 就是 `Process()` 快路的 `off==0`（见 §3.1） |
| `(x & 31) == 0` | 点 DMA 的 GM 源 32 B 对齐（平台 32 B 写/读粒度） |
| `spin == 0` | 不跳过计时尺（判题 host 从不写 `tiling->spin` ⇒ 恒 0；只有探针包才非零） |
| `nq ∈ [1,16] ∧ nq·k <= 1024` | `tot=nq*k` 与 `o0i`(1024) / `o1i`(3072) / `o0l`(1024) / `o1l`(1024) 的容量闸（16×64 = 1024） |
| `nq <= 0` ⇒ `return` | 与 `Process()` 快路 `q0>=q1` 的 `return` **同义**（本核无槽可写；快路下没有接缝欠账） |

`nq/fm/fk` 都在 `int64` 里算（`m*bid` 不许回绕）；`GetBlockNum/GetBlockIdx` 的合法性判据与 `Process()` 同。

---

## 3. 与派工要求的两处**偏离**（都认，且都是有意的）

### 3.1 用了 `out & 63`，不是 `& 31`

派工写的是 `((uint64_t)out & 31) == 0`。**不能按 `&31` 放行**：
`Process()` 的 64 B 缓存行归属划分在 `off = (uint64_t)o0 & 63 != 0` 时走**慢路**，把每条行吸附到绝对行首，
并把「row0 尾段 + row1 头段」合成一条**只归最后一个核**的接缝行——因为基址偏 32 B 时，
`8·S` 的槽段边界与 64 B 行边界错开 4 槽，**同一条 64 B 行会被两个核各写一半**。
本地算了账（`check_entry.py` §C，`m=75, bn=20, k∈{8,32,64}`）：

* `off = 0` ⇒ 被两核共写的 64 B 行 = **0 条**；
* `off = 32` ⇒ 被两核共写的 64 B 行 = **39 条**（每个 k 都是 39）。

⇒ 在 `&31` 上放行 = 把那条不变式拆掉，真机表现是脏写/精度错（本地 shim 完全没有这个模型）。
所以判据收紧到 `&63`：**宁可少进，不可错写**。判题机 `out` 的基址是平台分配的，不保证 64 B；
若它偏 32 B，本包快路**整格不进**（= 与父包逐字节同，收益归零，不会错）。

### 3.2 没把 c8 拉进快路

派工要求「核查 c8（`bx==1 ∧ by>1`）能不能安全共用 `RadiusSmallDirect`」——
**结论：能，而且它今天已经在里面了，因此"硬改"是无对象改动**。完整证据链见 §6。
入口这一层仍只放 `bx==1 ∧ by==1`，因为 `Process()` 在 `by>1` 时 `seg=true`，慢路接缝逻辑的**入口条件不同**
（`bhead` 两遍扫描、`px` 端点参与），入口复制一份等于把接缝逻辑抄第二遍 —— 违反唯一变量原则。

---

## 4. 门禁（本机可跑的全跑了）

| 门 | 结果 |
|---|---|
| `build\_suite_vec.py v1933-us4-direct-entry` | **PASS，29/29** A==B 逐字节 |
| `build\_suite_cells.py v1933-us4-direct-entry` | **PASS，8/8** |
| `build\_suite_seg.py v1933-us4-direct-entry` | **PASS，13/13** |
| `build\v1032_pc.py v1933-us4-direct-entry 40`（判题拓扑 bn=40） | **PASS，8/8** |
| `build\_prefire_check.py ops\radius\v1933-us4-direct-entry --parent=ops\radius\v1923-dma-tiling` | **PASS（0 err / 0 warn）**，`差分：新增/改动 124 行`；首次因缺 `NOTES.md` 报 `E C1`，补齐后复跑通过 |
| `build\v1933_frontiers\check_entry.py`（新，本包专用） | **PASS**：A 边界/编码/差异落点、B 分区算术、C 对齐算术、D 闸蕴含 共 34 项 |
| 编码 | 四个文件 `\r\n` = **0**（LF-only，逐文件断言） |

**这些门证明的是"别处没动"，不是"入口对"**（入口在 `[CORE]` 之外，hostsim 抽不到）。
本包在入口侧的等价性由**构造**保证：判据 = `Process()` 快路的合取，动作 = `RadiusSmallDirect` 本身，
落回路径 = 原 4 行。`check_entry.py` D 段把 `RadiusSmallDirect` 的 fail-closed 闸重写成 Python，
在 `n×(64..2048) × k×(8,16,32,64) × DD×(2,3) × nq×(1..16) × 三种 out 基址` 全网格上验证
**「入口闸 ⇒ RadiusSmallDirect 必过」** ⇒ 快路里那个 `if (hit)` 不会变成"多付一次闸再落回"的净亏。

---

## 5. 期望收益**上界**（算术，不是读数；`[UNVERIFIED]`）

快路砍掉/新增的标量账（逐条数父包代码，L2247–L2367）：

| 砍掉 | 条数 |
|---|---|
| `td_ = td`（48 B，12 次 store） | 12 |
| `SetTiling` 的 12 槽换算（含 `seg` 2 cmp、`gate322` 3 cmp、`probe` 2 cmp + `m*k`、`o1` mul+add） | ~20 |
| `Process()` 前导（`m/k` 判 2 cmp、`bn/bid` 3 cmp、`spin` cmp、`e` mul、`off` and） | ~8 |
| `s0/s1` 12 次清零 store + 6 次赋值 + `args_.q0/q1` | ~18 |
| 两层调用（inline 后 ≈0） | 0 |
| **小计** | **≈58** |
| 新增：快路闸 14 cmp + `RadiusCoreArgs` 16 store | ≈30 |
| **净**： | **≈30 条标量 op ≈ 30~45 cycle** |

c1 = 7.953 µs（≈11 000 cycle @1.4 GHz）⇒ 净省 **0.3~0.4%**，单格 +0.02 分，**均分 +0.005**（c7 同量级，仍 <0.01）。
**乐观上界**（假设编译期把 `SetTiling` 全部实参都摊成了寄存器外的活）：0.1 µs = c1 的 1.3%
⇒ 单格 +0.07 分 ⇒ **均分 +0.02**。⇒ 无论怎么算，**离 `+0.5` 的发炮线差 25~100 倍**。

**顺带纠正一个派工里的成本假设**：`Process()` 的「64 B 接缝相位计算」在判题 8 格上**本来就是死的**
（`off==0 ∧ k%8==0` 走快路，慢路一行不执行；v202 起 8/8 一直如此）。
本包闸又要求 `off==0` ⇒ 这一项**价值恰为 0**，不是"砍掉一坨"。

**预登记判据（若将来随包发出，用它判生死）**：
* 兑现 = c1 `≤ 7.86 µs`（−0.09 以上）且 c7 同向；c1 `7.90~7.95` ⇒ 记为噪声，本线**结案不再派活**。
* 反证 = c1 `> 7.96` 或 c2/c8 任何一格漂 >2%（入口在 `bx>1` 上不该被执行，若漂 ⇒ 说明我对 `tiling` 的解码口径错了，立即撤回）。

---

## 6. c8 契约核对：`bx==1 ∧ by>1` 能不能共用 `RadiusSmallDirect`？

**结论：能，且今天就已在共用；不需要也不允许"硬改"。** 四条独立证据：

1. **闸本身就写了这条豁免**：`RadiusSmallDirect` L1895
   `if (!((!a.seg) || (a.bx == 1)) || ...) return false;`
   —— `a.seg = (bx>1)||(by>1)`，`bx==1 ∧ by>1` 时 `seg=true`，但 `a.bx==1` 这条**显式放行**。
2. **扫描窗与升序**：`bx==1` ⇒ `px=[0,n]`（题面 **L267/L268** 钉死端点）⇒ 任何查询的窗恒 `[0,n)`；
   `b >= bx` 的查询被标量链钳回批 0（`xe=0` 的 else 支）⇒「头段 + 空尾」= 单升序全扫 ⇒ 与 direct 的
   `0..n-1` 升序逐槽同序（v368 论证，L2096–L2100 的注释就是这条）。
3. **`ignore_same_index`**：题面 **L279** 与 `STATEMENT_MAP` 行 5b 钉死为**全局 `j == i`**（不是批内偏移）；
   `RadiusSmallDirect` L2012 是 `if (a.ignSame && qi>=0 && qi<n) d2.SetValue(qi, GRID_FAR)`
   —— `qi` 是**全局查询号**，`bx==1` 时全局号 = 槽号 ⇒ 与 `RadiusScanQuery` 的 `j==i` 逐位同义。
4. **`bhead`（两遍扫描）不改变结果**：`bx==1` 时 `bhead` 的两遍都是 `[0,n)`（第二遍是 `[0, px[b]) = ∅`）
   ⇒ 第一遍就收满 K 或扫完 ⇒ 与单遍升序等价。

⇒ **c8 当前的判题读数与父包同路只可能是"数值闸没过"**（`n∉[64,2048]` / `k∉(0,64]` / `k%8≠0` / `nq∉(0,16]` /
`nq·k>1024` / `r2` 溢出），**不是契约不允许**。c8 的形状（`n`、`k`、`m`）在本仓**没测过**
（`FACTS.md` §0.3 ④：`m(c2/c8)` 未知）⇒ 任何"c8 能不能吃到"的结论一律 `[UNVERIFIED]`。
**要动 c8 的正确做法**：不改 direct 的契约面，而是查 c8 的 `nq·k` 是否 >1024（`blockDim=20`、`m(c8)` 未知）——
若 `m(c8)` 大，`nq` 大，则 `o0i/o1i` 的 1024/3072 容量才是真闸；那是**容量扩容**（UB 预算）问题，不是语义问题。

---

## 7. 盲点 & 反证条件（写给自己，也写给下一发）

1. **入口零本地覆盖**（见 §0）。五门全绿 + `bn=40` 全绿都只证明别处没动。
2. **`if constexpr` 在 `__global__ __aicore__` 函数体里**：父包只在 `__aicore__ inline` 函数里用过（L2071/L2090），
   入口是第一次。语法上合法（函数模板 + 常量表达式），但**真机编译器只有编过才知道**。
3. **`(out & 63) == 0` 若在判题机上恒假** ⇒ 本包 = 父包逐字节同（收益 0，不错）。
4. **UB 别名**：入口 `tilUb` 在 UB 偏移 0 的 64 B；快路的 `RadiusSmallDirect` 首写不在 `0..63`
   （`ixs` 在 `0x4100`、`o0i` 更远；偏移 0 的 `mk8` 要到查询循环里才写，且此前有 `PipeBarrier<PIPE_ALL>`）
   ⇒ 12 条标量读与后续向量写不重叠。**这是推理，不是读数**。
5. **反证条件**：真机若出现 c1 精度 WA 而 `out & 63 == 0` 成立 ⇒ 上面的 UB 别名推理错了，立即撤回本包。
6. 本包不碰：`workspace`（仍 0）、4 文件清单、源码 390 KB 红线（158 KB）、`PRINTF/getenv` 禁令。

---

## 8. 复现

```powershell
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
python -X utf8 -B build\v1933_frontiers\make_v1933.py        # 由父包生成（含 CORE 段逐字节断言 + LF 断言）
python -X utf8 -B build\v1933_frontiers\check_entry.py       # 本包专用 34 项自检
python -X utf8 -B build\_suite_vec.py v1933-us4-direct-entry
python -X utf8 -B build\_suite_cells.py v1933-us4-direct-entry
python -X utf8 -B build\_suite_seg.py v1933-us4-direct-entry
python -X utf8 -B build\v1032_pc.py v1933-us4-direct-entry 40
python -X utf8 -B build\_prefire_check.py ops\radius\v1933-us4-direct-entry --parent=ops\radius\v1923-dma-tiling
```
