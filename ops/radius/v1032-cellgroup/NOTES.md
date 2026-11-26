# v1032-cellgroup —— P-C：每核只归组一次（一次 y 解码，服务本核全部格）

> 状态：**已建、六门全绿、未发（预登记判据 ⇒ 预期不发）**。本包只发过一次判题机，无。
> 本文所有时间/收益数字都是 `[UNVERIFIED]`（本机无 NPU、无 CANN，不能编译也不能测）。

---

## 1. 血统与唯一变量

| 项 | 值 |
|---|---|
| 血统包 | `ops/radius/v940-c2vec` |
| 父包内核 | `op_kernel/radius.cpp` **134 063 B**，md5 `3FDCDA816CE866E4E122719D2524F237` |
| 父包宿主 | `op_host/radius.cpp` **12 394 B** |
| 本包内核 | `op_kernel/radius.cpp` **138 058 B**，md5 **`89CF2D62C7D4CE7703149C36DF877A7D`** |
| 本包宿主 | `op_host/radius.cpp` 12 394 B（**与父包逐字节相同**） |

**唯一变量（P-C）**：cells 臂里"查询 → 格"的枚举**每核只做一次**。

- 旧路：`RadiusQueryCells` 末尾 `for (cell…) { for (epoch…) { RadiusCellRows(整段 y 解码 + 逐格掩码) ; RadiusCellGroup } }`
  ⇒ 本核拥有 `nOwn` 个格，就对 y 做 `nOwn` 遍 GM 解码 + 掩码合并。
- 新路：`RadiusCellRowsMany` 一次 y 解码（`RadiusCellLoad`）服务本核全部 `nOwn` 格，
  每格仍用**逐条未改**的 `2·DD` 次 `CompareScalar` + 定长字长合并 + `GatherMask`，把行号压进
  `u.rows` 的**该格专属段**（段首 `c*cap`，`cap = 8192/nOwn`），随后逐格 `RadiusCellGroup`。
- 位置：`op_kernel/radius.cpp` 新增 `RadiusCellRowsMany`（L1530-1565）与入口块（L1794-1819）；
  旧循环原封不动留在 L1820-1833 作 **fail-closed 回退**。

`nOwn` 的真值：`q0=m·bid/bn, q1=m·(bid+1)/bn` ⇒ 格所有权 `bid·nc/bn ≤ cell < (bid+1)·nc/bn`
⇒ `nOwn = nc/blockDim`。判题机 `blockDim = min(AIV核数, m) = 40`（host L112-114），
`nc = (a.n>32768) ? 40 : 80` ⇒ **c4 `nOwn=2`、c5 `nOwn=1`、c6 根本进不了臂**。

## 2. 为什么不是已封方向

§0.5/§7 已闭的方向是：造表向量化、blockDim 扫描、屏障/flush 合并、写端攒批、FMA、fp16 打包、
块级 AABB 预筛、一维 F2 桶、标量 qgrid。本包**不动任何一条**：

- 不新增任何 API 调用：`CompareScalar` / `GatherMask` / `Gather` / `Cast` / `DataCopy` 全是父包已在跑的调用，
  参数形态逐字照抄 `RadiusCellRows`（把它的函数体搬进外层 `for (c)` 循环里）。
- 不改写端、不改候选顺序、不改 `first-K` 截断语义、不改 UB 布局（`RadiusCellUB` 的偏移与
  `static_assert` 一字未动，`u.rows` 仍是 8192 槽）。
- 唯一新增的是**循环嵌套顺序**与一个 `int cbase[81]` 局部数组。

## 3. 依据：`build/revive-algo/REPORT.md` §2.8（L331-381）与实际之差

**§2.8 的三处不成立**（详见 `build/revive-algo/REPORT.md` L331-381 原文）：

1. **`cellIdx_d += PopCount(tmp)`**——`PopCount` 在这里指的是 `GatherMask` 的**计数出参**（全掩码的置位总数），
   它是**标量总量**，不是"每个 lane 的 bin 下标"。按它写会得到"所有查询落到同一个格"，不成立。
2. **② "标量落位"**：伪码是 per-lane 标量 scatter（把每个查询的编号写到它所属格的位置上），
   按 2048-lane 段 ⇒ 每查询一次标量路径，`m ≈ 6000` ⇒ 约 90 k cycle ≈ 50 µs，**把想要的节省全吃掉**。
3. **"nc=80× 放大"**：80 是**全局**工作量（80 个格的总和），而墙钟只随**每核**的 `nOwn` 走
   ⇒ 真实放大是 `nOwn−1`（c4 = 1 遍、c5 = 0 遍）。报告据此推出的 c4 −30~−113 µs（1.05~1.24×）
   **高估 40 倍量级**，这是它自己的反证阈值（"c4 < −20 µs ⇒ P-C 该关门"）会被自己踩中的原因。

**实际采用的形式（Design H）**：不改"逐格掩码"这条已被真机验证的语义，只把**y 解码提到格循环之外**。
格间互斥（掩码是半开区间划分，见 §4 语义论证）⇒ 每个查询恰好落一个格 ⇒ 输出写槽不交 ⇒ 格间顺序无关
⇒ 与旧路**逐槽相同**，不需要新 API、不需要新语义。

## 4. 三条判题机红线（本地门禁查不到，只能静态论证）

### 4.1 AICore 禁 `unsigned ↔ 浮点` 强转

- 本包 `(float)(` 出现 **0 次**（`build/v1032_hyg.py` 逐文件计数）。
- 新增代码里的浮点只有 `cuts[d][bin[d]]`（`float` 数组成员）与 `1.0e30f` 类常量，无任何强转。
- 新增的整数运算只有 `cell%width[0]`、`c*cap`、`cbase[c] += count`，全部 `int`/`int64_t` 有符号。

### 4.2 写侧 32 B 规则（UB→GM 行跨步）

- 本包**不新增、不修改任何 UB→GM 的 `DataCopy` / `DataCopyPad`**：`RadiusCellExact` 的
  `DataCopyPad(g0, u.o0row, {1,(uint32_t)(kk*8),0,0,0})` 与父包逐字相同（L1596-1643 未动）。
- 因此规则是**真空满足**：入口 L1733-1735 已经要求 `(reinterpret_cast<uint64_t>(a.o0)&63u)==0`
  ⇒ `(a.o0 & 31) == 0` 恒成立。
- 新增的写只发生在 **UB 内**（`u.rows.SetValue`），不涉及 GM 跨步。

### 4.3 提交面

4 个源码文件、CRLF=0、裸 CR=0、控制符=0、UTF-8 解码 OK、源码总字节 **152 336**（上限 400 896 = 391.5 KB）。
`workspace_bytes` 未动（仍是 0，host 与父包逐字节相同）。

## 5. 语义论证：两侧掩码与旧路逐位相同

格 `cell` 的 `bin = (cell%w0, (cell/w0)%w1, cell/(w0*w1))`，掩码语义（父包 L1494-1524，本包逐字搬运）：

```
bits = ~0
每个 d: 若 bin[d] != 0        ⇒ bits &= ~(plane(d) < cuts[d][bin[d]])      （下边界）
        若 bin[d]+1 < width[d] ⇒ bits &=  (plane(d) < cuts[d][bin[d]+1])   （上边界）
```

即格 = `∏_d [c_{b_d}, c_{b_d+1})`（顶格 `[c_{W-1}, ∞)`）。相邻格在边界处**互补**（一个含 `LT` 一个取其反）
⇒ **恰好一个格命中，NaN 落进顶格后被精确复核否掉**。因此：

- 每查询写入**唯一**的输出行（`a.o0[i*k+…]`），格间不交 ⇒ 格的处理顺序不影响结果；
- 每格的行号顺序 = 该格内查询的**升序**（同一 slab 内按 lane 升序、跨 slab 按 slab 升序）
  ⇒ 与旧路（同一格、同一 slab 序、同一 `GatherMask` 升序）**逐槽相同**；
- 每格的行被切成 512 的块交给 `RadiusCellGroup`，**块内下标 `first+q` 指向的查询集合与旧路相同**
  （旧路 `size` 也是这个格的全部行、也按 512 切）⇒ `Group` 收到的 `(epoch, first, nq)` 序列
  与旧路**在同一格内逐项相同**。

唯一的布局差别是行的**存放偏移**（旧路每格从 0 开始、新路从 `c*cap` 开始）。`Group` 只按
`u.rows.GetValue(first+q)` 取数，偏移本身不参与语义。

## 6. 六门结果（逐条实跑，本机 2026-11-25）

| # | 命令 | 结果 |
|---|---|---|
| 1 | `python -B build\_suite_vec.py v1032-cellgroup` | **PASS 0/29 不一致** |
| 2 | `python -B build\_suite_cells.py v1032-cellgroup` | **PASS 0/8 不一致** |
| 3 | `python -B build\_suite_seg.py v1032-cellgroup` | **PASS 0/13 不一致** |
| 4 | `python -B build\_golden_cmp.py v1032-cellgroup v940-c2vec` | **PASS 0/8 不一致**（8 个用例逐字节相同 480 762 ~ 5 164 999 B） |
| 5 | `python -B build\_prefire_check.py ops\radius\v1032-cellgroup --parent ops\radius\v940-c2vec` | **PASS**（0 err / 0 warn） |
| 6 | `python -B build\hostwin\host_syntax_check.py v1032-cellgroup v940-c2vec` | **HOST SYNTAX PASS**，exit 0（host 与父包逐字节相同） |

第 4、5 条的真名是 `build\_golden_cmp.py` / `build\_prefire_check.py`（任务里写的是不带下划线的名字 + 根目录，
本仓实际位置在 `build\` 下、名字带下划线）；第 6 条原样可用。

## 7. ⚠️ 本地覆盖：**哪些本地用例真的走进了新分支**

**这一节是本包最重要的一节，`_suite_cells` 的 8/8 不能当新分支的证据。**

### 7.1 `bn=1`（`_suite_cells.py` / `_golden_cmp.py` / `_suite_vec.py` 的默认）：新分支**零覆盖**

`ab.run(..., bn=1)` ⇒ `GetBlockNum()==1` ⇒ `nOwn = nc` = **80**（或 40）⇒ `cap = 8192/80 = 102`。
判题形状那一格的真实行数 56~162 ⇒ **第 15 格就撞破容量闸**，`RadiusCellRowsMany` 返回 `false`、
入口 `break`、**整体回退旧路**。实测探针（`build/v1032_dbg.py`，`cells-c4like-k64`，`bn=1`）：

```
NEW nOwn=80 m=6000 n=20000
OVF st=2048 c=15 at=1578 cnt=56 cap=102
OKORNOT ok=0
GRP first=0 nq=110 / 0 63 / 0 71 ...（80 次，Σnq=6000）
```

⇒ `bn=1` 下 8/8 PASS 是"**旧路自比旧路**"，只证明"新增代码不破坏编译与别处语义"。

### 7.2 `bn=40`（判题机拓扑，`build/v1032_pc.py` + `v1032_dbg.py`）：新分支**真的执行**

`nOwn = 80/40 = 2` ⇒ `cap = 4096`，每格 56~162 行 ⇒ **容量占用 ≤ 4%**。实测
（`cells-c4like-k64`，`bn=40`，`raw 非空` ⇒ 正常退出）：

```
OKORNOT ok=1                ← 出现 40 次（40 个核）
OVF 出现 0 次
cap=4096  格数=80  最大格行数=162  满段格数=0  空格数=0
GRP 调用=80   Σnq=6000  (期望 = m = 6000)
CELL c=0 st=0 n=110 seg=4096 / c=1 st=4096 n=63 ...（每核 2 格）
```

- **40/40 核 `ok=1`**、**0 次回退** ⇒ 新分支在判题拓扑下**确实被执行**；
- `Σnq = m` 精确相等 ⇒ 格划分不重不漏（这条不变量比"输出相同"更早发现错误）；
- A/B 逐字节对拍：`python -B build\v1032_pc.py v1032-cellgroup 40` ⇒ **PASS 0/8**。

### 7.3 c5 形状在 `bn=40` 下根本不会进新分支（**按设计**）

`cells-c5like-f16-d2`（`n=61440 ⇒ nc=40`）在 `bn=40` 下 `nOwn=1` ⇒ `nOwn>=2` 为假 ⇒ 探针只打印
`GRP 40 次、Σnq=5100=m`、`OKORNOT` **0 次** ⇒ 走旧路 ⇒ 与父包逐字节相同。

### 7.4 本地门禁证明不了什么（必须记住）

`_suite_vec` / `_suite_cells` / `_suite_seg` / `_golden_cmp` 用的都是 `build/research/2dtile/shim2dt.h`
+ `build/hostwin/stub/**` 的自写 shim：**不实现 AICore 编译器的无符号↔浮点禁令、不实现 32 B 写粒度、
不校验 `tiling_key_*.h` 内容**。真机是否编过、是否崩，本机无法回答。

## 8. c6 的风险

**c6 不进 cells 臂**：`armWorth = n·(0.156−6/128) − 1400 − n·128/m > 0` 在 `n < ~12 829` 时恒为负，
而 c6 是 `n < 8192` ⇒ `RadiusQueryCells` 连调用都不会发生。⇒ **本包对 c6 的正确性风险 = 0**。

**但 c6 是历史上对"加代码税"最敏感的一格**：`v1011-prefix512` 只加 **861 B**，c6 却 **+50.703 µs（+13.1%）**；
`v1004-mix` 加 11 307 B ⇒ c6 +6.234 µs。c6 的 424 µs 全部在 `RadiusGridScan` 里，与 cells 臂无关，
唯一可能的耦合是**内核文本体积 → 指令缓存/编译布局**。

本包内核 **+3 995 B（+2.98%）**，正落在"历史上被收过税"的区间。同夜的 `v1003-mix`（+10 818 B）在 c1/c2
上≈0，说明税不是体积的纯函数；但只要它落一次，c6 单格就可能 −2 分以上，而 P-C 给 c4 的收益按 §9
只有 +0.05~0.11 均分。**这是本包预登记为"不发"的首要理由。**

## 9. byte 账（内核 / 宿主分开）

| 文件 | 父包 v940-c2vec | 本包 v1032-cellgroup | Δ |
|---|---|---|---|
| `op_kernel/radius.cpp` | 134 063 B | **138 058 B** | **+3 995 B (+2.98%)** |
| `op_kernel/radius_tiling.h` | 1 562 B | 1 562 B | 0（逐字节相同） |
| `op_kernel/tiling_key_radius.h` | 322 B | 322 B | 0（逐字节相同） |
| `op_host/radius.cpp` | 12 394 B | 12 394 B | **0（逐字节相同）** |
| 源码合计 | 148 341 B | **152 336 B** | **+3 995 B**（+2.69%） |

> 逐文件 Δ 与合计 Δ 一致（3 995 B），`build/v1032_hyg.py` 的"源码总字节 = 152 336"读数与之相符。

+3 995 B 的构成：新函数 `RadiusCellRowsMany`（36 行，与 `RadiusCellRows` 同体，模板会被实例化为
`<2,false>` / `<2,true>` / `<3,false>` / `<3,true>` 四份 ⇒ 体积 ×4）+ 入口块 19 行 + 中文注释。

本包**未新增/未移动任何 UB 张量**：`RadiusCellUB` 的全部偏移与两条 `static_assert` 与父包逐字相同。

## 10. 预期收益（全部 `[UNVERIFIED]`，标"算的"或"抄报告的"）

| 格 | 判题形状 | `nOwn` | 预期 Δµs | 依据 | 来源 |
|---|---|---|---|---|---|
| c4 | `n∈[16384,24576)`, `m≈6000` | **2** | **−5 ~ −12 µs（−0.9% ~ −2.1%）** | 省掉本核 **1 遍** y 解码；按父包 DECOMP 口径"建候选 26%、其中 load 类约占一半"，每核 26 次 load → 23 次（−11.5%），乘 26%×0.5 = −1.5% | **算的** |
| c5 | `n∈[57344,65536)`, `m≈5100` | **1** | **0（逐字节相同）** | `nOwn==1` ⇒ 旧路本来就只有一遍，入口块不进 | **算的**（结构性） |
| c6 | `n<8192` | — | **0 ~ 正**（税风险） | 不进臂；只有体积税通道 | **算的** + 抄 `v1011`（+861 B ⇒ c6 +50.7 µs） |

报告 §2.8 自己的数字是 c4 **−30 ~ −113 µs（1.05~1.24×）**——**不采信**，理由见 §3 第 3 条。

**预登记判据（发炮前写死）**：
- 期望值：c4 均分 **+0.05 ~ +0.11**（按 §0.2 每 1% ⇒ 0.009 均分）。
- 反证：c4 **> −20 µs** ⇒ P-C 关门（这是报告自己给的阈值，我预期值 −5~−12 已在其下方）。
- 税风险：c6 若 > +5 µs，净收益为负（历史单次最大 c6 税 +50.7 µs）。
- **结论：不发。** 若一定要用一次判题额度验证一个机制，本包应改成"**只删不加**"的形态（见 §11）。

## 11. 未完成 / 存疑（诚实登记）

1. **未发炮、未编译**（本机无 NPU、无 CANN）⇒ 全部时间数字 `[UNVERIFIED]`；`89CF2D62…` 这一版
   **从未经过 AICore 编译器**。可能有真机才报的编译错（历史上 `v980` 就五门全绿却 `Compile Error`）。
   本包降低该风险的依据只有一点：**没有新 API、没有新强转、没有新 UB 布局**。
2. **`bn=1` 下新分支零覆盖**（§7.1）。真正的覆盖证据只有我自建的 `build/v1032_pc.py`（`bn=40`）与
   `build/v1032_dbg.py` 探针；这两者**都不是常设门禁**，判题机之外没有第三方对拍。
3. **`cap` 容量闸是概率性的**：`cap = 8192/nOwn`，判题 c4 只用 4%，但如果判题数据的格分布极度不均
   （例如某格吃掉 `m` 的 70%），c4 会整块回退旧路 ⇒ **不崩、只是白付入口成本**（新路已做的掩码工作作废，
   量级 ≈ 1 个 slab × 部分格）。这不是正确性风险，是"收益归零 + 少量浪费"的风险。
4. **没有做变异测试**（临时把新分支改坏、确认门禁变红）。理由：`bn=1` 下新分支根本不执行（§7.1），
   变异也不会被常设门禁抓到 —— 这正是我的判据；`bn=40` 的覆盖证据已经由 `Σnq=m` 与 `ok=1`×40 给出。
5. **`u.rows` 的 8192 槽上限**是父包就有的事实。`a.m<=8192` 是入口闸，判题 c4 的 `m≈6000` 在其内；
   若 c4 真值是 `m > 8192`（`v438` 只测过 c5），本包**整块走旧路** ⇒ 收益 0、风险 0。
6. **未改任何既有文件**：新增文件只有本包 4+1 个文件与 `build/v1032_{hyg,diff,dbg,pc}.py`、
   `build/_hyg_out.txt`、`build/_dbg_stderr.txt`。
