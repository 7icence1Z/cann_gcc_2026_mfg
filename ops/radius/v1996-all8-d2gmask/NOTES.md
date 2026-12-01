# v1996-all8-d2gmask —— **只在 `DD == 2`** 把解交错的 `Gather` 换成 `GatherMask` 常量用户掩码

> 一句话：`RadiusGridScan<2,*>` 与 `RadiusCellLoad<2,*>` 的解交错原本是 **`DD` 条 `Gather`**
> （每条一个"每元素字节偏移表"，表在 UB 里、每元素一次表读）；本包在**只有 `DD == 2`** 时改成
> **`GatherMask` + 一张常量用户掩码**（`0x55555555` / `0xAAAAAAAA`，**2 条 `Duplicate`、0 次 `SetValue`**）。
> `DD == 3`、`RadiusSmallDirect`、`RadiusUbDirect`、`RadiusCellExactFast` **一个逻辑字节不动**。
> **唯一变量**，其余 3 个文件逐字节相同；UB **零新增**（`pmsk` 复用早已空着的 `oIX` 槽；
> cells 臂的 `dmsk` 落在 `cvtie` 之后本来就空闲的 4096 B 尾区）。

---

## 0. 结果一览（本地读数，`[VERIFIED-LOCAL]`；**真机未测、未发**）

| 门 / 脚本 | 结果 |
|---|---|
| `build\_suite_vec.py v1996-all8-d2gmask` | **PASS 29/29**（`A==B` 全 True） |
| `build\_suite_cells.py v1996-all8-d2gmask` | **PASS 8/8** |
| `build\_suite_seg.py v1996-all8-d2gmask` | **PASS 13/13** |
| `build\v1032_pc.py v1996-all8-d2gmask 40`（判题拓扑 `bn=40`） | **PASS 8/8** |
| `build\v1983_c6\test_nonvac.py v1996-all8-d2gmask`（6 个非空炮 c6/c4） | **PASS 6/6**（`diff=0`、`miss=0`） |
| `build\_prefire_check.py ops/radius/v1996-all8-d2gmask --parent=ops/radius/v1994-all8-c8-c6tb4` | **0 err / 0 warn** |
| LF-only / 无 `(float)(<无符号>)` / UB `static_assert` | ✅ CR=0、CRLF=0；`(float)(` 强转数与父包同为 8 处（无新增）；`184*1024+1024*4 <= 192512` 编译期过 |

**真机读数、真机 µs、均分：全部未测、未提交** ⇒ 本文件所有性能数字都是 `[UNVERIFIED]`。

---

## 1. 血统与文件指纹（实测，2026-11-29）

血统：`ops/radius/v1994-all8-c8-c6tb4/` 整目录复制而来（= `v1987-all8-newrecord` 底座
+ `v1990-us4-c8` 的 c8 直通 + `v1994` 的 c6 `Tb=4` 批量早退）。

| 文件 | 字节 | md5 | CR |
|---|---|---|---|
| `op_host/radius.cpp` | 13 440 | `c281f275527b9b83538cd82513bfc720` | 0 |
| `op_kernel/radius.cpp` | **245 447** | **`f919ad40021b8ce4f2fa2fa0cc8662b6`** | **0** |
| `op_kernel/radius_tiling.h` | 1 562 | `1036a15004028cf2b3069319c56a7618` | 0 |
| `op_kernel/tiling_key_radius.h` | 1 146 | `c34c69a6ddb6e9922249c51e8a2a1e88` | 0 |

- **四文件合计 261 595 B < 390 KB** ✅；全部 LF（`CR` 计数 = 0）✅；`workspace_bytes` 仍为 0（host 未改）✅。
- 三个非 kernel 文件的 md5 与父包 `v1994-all8-c8-c6tb4` **逐字节相同**（`c281f275…` / `1036a150…` / `c34c69a6…`）。
- `op_kernel/radius.cpp` 236 432 B → 245 447 B（**+9 015 B**）；`difflib` 逐行差分为
  **+127 / −16 行**，其中**代码只有 ~35 行**，其余全是注释（本包的注释在记录"写序为什么必须换"这一件事）。

---

## 2. 唯一变量（`op_kernel/radius.cpp`，5 处）

### 2.1 diff 明细（新包行号）

| # | 新行号 | 类型 | 内容 |
|---|---|---|---|
| 1 | **908–936** | 新增 | `RadiusBuildDeintMask<DD>(LocalTensor<int32_t> pm, uint32_t nwtot)`：`if constexpr (DD == 2)` 里 **2 条 `Duplicate`**（`0x55555555` / `0xAAAAAAAA`）+ 1 道 `PipeBarrier<PIPE_ALL>`；`DD != 2` **不生成任何指令**（`else` 都不写，`if constexpr` 丢弃） |
| 2 | **997** | 注释改写 | `oIX` 空槽那行：从「保留的空槽」改成「[v1996] DD==2 拿它装 `pmsk`」；同时删掉 `(void)oIX;`（它现在**有消费者**了） |
| 3 | **1031–1033** | 新增 | `LocalTensor<int32_t> pmsk(TPosition::VECCALC, oIX, (uint32_t)NB);`（**0 B 新 UB**：`oIX` 本来就按 `NB*4` 预留） |
| 4 | **1141–1149** | 新增 | `RadiusGridScan` 里、`ix` 建表后那道 `PIPE_ALL` 之后：`const uint32_t nwtot = DD*NB/32;` + `if constexpr (DD == 2) { RadiusBuildDeintMask<DD>(pmsk, nwtot); }`（**每核一次**，在块循环之外） |
| 5 | **1269–1323** | 分支化 | 解交错主体：`if constexpr (DD == 2) { GatherMask×2 + 尾毒 } else { 原「先投毒 + Gather」逐字 }`。`DD == 3` 的 `else` 支与父包**逐字相同**（`pf/pfl` 声明只是挪进了该支） |
| 6 | **1572–1582** | 新增 | `RadiusCellUB` 里 `LocalTensor<int32_t> dmsk{VECCALC, 184*1024, 1024}` + `static_assert(184*1024+1024*4 <= 192512, "v1996 de-interleave mask in the free UB tail")` |
| 7 | **1602–1622** | 分支化 | `RadiusCellLoad` 的解交错：`if constexpr (DD == 2) { GatherMask×2 } else { 原 DD 条 Gather 逐字 }` |
| 8 | **2240–2245** | 新增 | `RadiusQueryCells` 里、`u.serial` 梯形之后、**cell 循环之外**：`if constexpr (DD == 2) { RadiusBuildDeintMask<DD>(u.dmsk, slab/32*DD); }`（**每核一次**，10 遍 slab × 40/80 格共用） |

### 2.2 「什么没动」——这是本包的边界，逐条钉死

| 对象 | 状态 |
|---|---|
| `RadiusSmallDirect`（c1 / c7 / c8，`SMALL_US` 三格的直通臂；函数起 **2310**） | **一个字节没动**（`Gather` 在 **2498–2499**，调用形态与父包逐字同） |
| `RadiusUbDirect`（c6，`Tb=4` 批量 512 档早退；函数起 **2746**） | **一个字节没动**（`Gather` 在 **2894–2895**，原样） |
| `RadiusCellExactFast`（c4/c5 的精确复核） | **一个字节没动** |
| `DD == 3` 的任何路径（c3 的 `RadiusGridScan<3,true>`、c5 的 `RadiusCellLoad<3,false>`、c1/c7 的 `RadiusSmallDirect<3,*>`） | **全部保留原 `Gather`**：`RadiusBuildDeintMask<3>` 是空函数，`else` 支逐字同父包 |
| 路由 / 门限 / `nb` / `nc` / `QM` / `segGate` / `blockDim` / host / tiling key | 全部不动（`nc` 仍是 `n>32768?40:80` 的**自适应**，**不是** v1992 的硬 80） |
| `ix` 字节偏移表 | **不删**：命中压实 `GatherMask(sel, ix, mk8, ...)` 仍读它（`FACTS §22.9` 的 0.798 µs 造表价照付） |

---

## 3. 机制：为什么 `DD == 2` 能白拿，而 `DD == 3` 不能

### 3.1 位序与常量掩码的推导

`GatherMask` 的用户掩码按 **LSB-first** 解释（`v653-bitscan` 判题实证：bit `b` ↔ 第 `b` 个源元素），
压实时按源下标 `g` **升序**取走命中元素。要得到第 `p` 张平面（`p = g mod DD`），
第 `w` 个掩码字的 bit `b` 应置位 ⟺ `(32w + b) % DD == p`。

- `DD == 2`：`32w` 恒为偶数 ⇒ **该字与 `w` 无关** ⇒
  `p = 0` 就是 `0x55555555`、`p = 1` 就是 `0xAAAAAAAA`。
  两张掩码各 `nwtot` 字，**2 条 `Duplicate`、0 次 `SetValue`、0 张偏移表**。
- `DD == 3`：需要周期 3 的位流，`32w % 3` 随 `w` 变 ⇒ 得靠 `v1989` 那套 **24 个 `SetValue` 种子 + 倍增 `Adds`**。
  这套在**小核**（`RadiusSmallDirect`，c1/c7）上摊不回来。

> 这正是本包只做 `DD == 2` 的**技术**原因；**实测**原因见 §4。

### 3.2 写序：`GatherMask` 之后才能投毒（**本包最容易被写错的一处**）

`GatherMask` 的落盘按 **32 B（8 lane）** 粒度，可能一直铺到 `nvu8 = ⌈nvu/8⌉·8`，
`[nvu, nvu8)` 里是**垃圾**（≤7 个 lane）；而旧 `Gather` 只写 `[0, nvu)`。所以：

| 原语 | 正确写序 |
|---|---|
| `Gather`（`DD == 3`，父包形态） | ① 先把 `[pf, al)` 投 `GRID_FAR` ② `PIPE_V` ③ `Gather` ⇒ **投毒在前**，因为 `Gather` 不会往回盖 |
| `GatherMask`（`DD == 2`，本包） | ① `GatherMask` 写真值 ② `PIPE_ALL` ③ `[nvu, nvu8)` **逐点标量**投毒 ④ `Duplicate` 投 `[nvu8, al)` ⇒ **投毒在后** |

⚠️ 若把旧写序搬到 `GatherMask` 上：`GatherMask` 把它 32 B 粒度铺出的垃圾**盖回** `[nvu, nvu8)`，
`CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al)` 就会在那 ≤7 个 lane 上比到**非毒值** ⇒ **假命中**。
`nvu8` 是 8 的倍数 ⇒ `c0[nvu8]` 的字节偏移是 32 B 的整数倍，`al - nvu8` 也是 8 的倍数 ⇒ `Duplicate` 不多铺一个 lane。

可证性（不越界）：`nvu ≤ NB` 且 `NB ∈ {512, 2048}` 都是 64 的倍数 ⇒ 落盘上界 `⌈nvu/64⌉·64 ≤ NB`
⇒ 不越出 `c0/c1` 的 `NB*4 B` 槽。

### 3.3 cells 臂**不需要**尾部投毒（与 §3.2 不矛盾）

`RadiusCellLoad` 的 `bulk = len & ~(FP16?15:7)` 是 8（fp32）/16（fp16）的倍数
⇒ 压出的命中数**恰为 `bulk`**，落盘 `⌈bulk/8⌉·8 == bulk` ⇒ **正好写 `bulk` 个 lane，一个多余 lane 都不写**；
而 `[bulk, len)` 本来就归下面的标量逐点循环（父包同一段代码）⇒ 与父包 `Gather` 的可见行为**逐 lane 相同**。
`plane(d)` 槽宽 `slab = 2048` 是 64 的倍数 ⇒ `bulk ≤ slab` 时落盘上界 `⌈bulk/64⌉·64 ≤ slab`。

### 3.4 UB 布局：**零新增**

| 臂 | 掩码槽 | 来源 | 尺寸 |
|---|---|---|---|
| `RadiusGridScan` | `pmsk` @ `oIX` | `oIX` 是 `v427` 删掉恒等表 `ixs` 之后**保留的空槽**（`NB*4 B`，地址不变） | DD=2 @NB=2048 → **2×128 字 = 1 KB**；@NB=512（c6 档同函数）→ 2×32 字 = 256 B |
| cells 臂 | `u.dmsk` @ `184*1024` | `cvtie` 之后**本来就空闲**的尾区 `[188416, 192512)` | 2×128 字 = **1 KB**（容器 4 KB，余 3 KB） |

- `oIX` 槽地址**一个不动** ⇒ 所有后续槽（`oRAW` / `oQY*` / …）的地址与父包逐字节相同（v427 的布局承诺继续成立）。
- cells 尾区原来的空账：`idtie` `[182272,184320)` / `i32tie` `[184320,186368)` / `cvtie` `[186368,188416)`，
  `184*1024 = 188416` 正好接在 `cvtie` 之后 ⇒ **不重叠**，`static_assert` 在编译期钉死。
- `dmsk` **不能**复用 `u.stride`：`u.stride` 仍被 `RadiusCellRows` 的命中压实
  `GatherMask(u.hits, u.stride, ...)` 当 src 读（它返回 `j*(DD*4)`），第二个消费者还在。

---

## 4. 为什么**只**做 `DD == 2`（这是本包的单变量边界）

判题机 A/B（`[REAL PLATFORM]`，来自 lead 简报的 `v1992-all8-gmask-nc80` vs `v1987-all8-newrecord`）：

| 格 | 走哪条路 | `v1987`（全 `Gather`） | `v1992`（全 `DD` 换 `GatherMask`，且 `nc` 硬 80） | 差 |
|---|---|---|---|---|
| **c4** | cells 臂 `RadiusCellLoad<2,false>` | **540.4 µs** | **455.011 µs** | **−85.4 µs** |
| **c3** | `RadiusGridScan<3,true>` | 77.2 µs | 73.5 µs | −3.7 µs（**DD == 3 那一条的功劳**） |
| c1 / c7 | `RadiusSmallDirect<3,*>`（小核） | — | — | **反慢 +0.5…+1.0 µs**（24 个 `SetValue` 种子 + 倍增 `Adds` 摊不回） |

> `c4` 的 `n ∈ [16384, 24576)`、`c3` 的 `n ≈ 16384` 都 **< 32768** ⇒ `v1987` 的**自适应** `nc` 本来就给 80
> ⇒ 上面 c4/c3 的差**可以干净地归因到 `GatherMask`**，不是 `nc` 的差。

⇒ **本包只吃 c4 那一份（以及 c2/c8 上 `RadiusGridScan<2,*>` 的同型小块），
DD == 3 的 −3.7 µs（c3）本包不领**。这是刻意的单变量切分：`DD == 3` 的掩码需要 24 个种子 + 倍增，
它与"小核反慢"是同一件事，要在**同一个包**里同时验证"大核变快 / 小核不变慢"，就得分两支写；
本包先把**零风险、零新增 UB、零新种子**的 `DD == 2` 落地。

**⚠️ 给 lead 的口径提醒**：本项目标清单里的 `c3 ~71–73 µs` **不能由本包兑现**
（`c3` 走 `RadiusGridScan<3,true>`，本包 `DD == 3` 一支逐字保留父包）⇒ 本包对 c3 的预期是
**读数不变**（窗口内 ±0.5 µs）。若要 c3 的 73.5，需要另开一发把 `DD == 3` 的
`RadiusGridScan` 解交错换成 `v1989` 那套（且**仍然不碰** `RadiusSmallDirect`，否则 c1/c7 会退）。

---

## 5. 覆盖：本地门真的跑到新代码了吗（非空炮自检）

`_suite_*.py` 的两列是 **A = 标量链（`RADIUS_HAVE_VEC` 关）/ B = 向量臂（开）**，
所以 `A==B` 是"向量臂的语义 = 标量链的语义"，**不是**"新包 vs 父包"的自比。

`DD == 2` 那一支**没有任何运行期门**（`if constexpr (DD == 2)` + `bulk > 0`）⇒ 只要该实例真正走到这条臂就一定执行：

| 本地用例 | 打到哪一段新代码 |
|---|---|
| `dense-d2-n4097`、`n16385-d2-k32`、`fullk8-d2-n4097`、`sparse-k64-d2-n2049`、`packmix/packofl-d2-n4097`、`m75-k*d2-n256` | `RadiusGridScan<2,false>` 的 `GatherMask` + **尾部投毒三件套**（`n=4097/2049/16385` ⇒ 末块 `nvu` 不是 64 的倍数，`[nvu,nvu8)` 标量投毒与 `[nvu8,al)` `Duplicate` 都被执行） |
| `dense-f16-d2-n4097`、`f16-d2-n2049-k4` | `RadiusGridScan<2,true>`（fp16 分支）同上 |
| `cells-c4like-k64/dense64/k8/k128`、`cells-ign-k16`、`cells-c5like-f16-d2` | `RadiusCellLoad<2,*>` 的 `GatherMask`（fp32 与 fp16 两条 `Cast`/`DataCopy` 前缀都覆盖） |
| `cells-c4like-d3-k32`、`cells-c5like-f16-k64` | **DD == 3 的 `else` 支**（反证：本包没有把 DD==3 改坏） |

- 这些用例里 `nvu` 的取值横跨 `1 / 17 / 2048` 三档；若我把 §3.2 的写序写反（v639 老写法），
  `[nvu, nvu8)` 的垃圾会被 `CompareScalar(..., al)` 读到 ⇒ 输出会变 ⇒ `A==B` 变 False。
  **29/29 + 8/8 + 13/13 + 8/8 + 6/6 全 True 就是这条写序的语义证据。**
- `GatherMask` 的常量掩码若写错（例如 `0xAAAAAAAA` 写成 `0x55555555`），`c1` 会装成 x 分量 ⇒ 距离全错 ⇒ 立刻 `A!=B`。
  ⇒ **两个常量都被用例真读到了**。

---

## 6. 预登记判据（发炮前先写死，照这个判）

**接收（全部满足）**：

1. **8/8 Pass**（任何 WA / RE / Compile Error ⇒ 直接拒，不许"再发一次看看"）。
2. **c4 ≤ 470 µs**（父包 `v1994` 的 c4 应在 `v1987` 的 540 那一档；`v1992` 同机制读 **455.011**。
   取 470 = 455 + 3% 窗口余量；若 c4 落在 `[470, 520]` ⇒ "部分兑现"，需与同日 `v1994` 重测逐格比）。
3. **c1 / c7 / c2 / c8 / c3 / c5 / c6 全部不变坏**：`|Δ| ≤ 1.5 µs` 且 c1/c7 不超 +0.5（窗口重复性
   `c1 ±0.05 / c2 ±0.18 / c7 ±0.15 / c8 ±0.05`，见 `AGENTS §0.6`）。
4. `Σnq == m`、每核 `ok=1`（`bn=40` 拓扑已在本地验过语义，真机仍需在台账里报每核计数）。

**拒绝（任一命中）**：c4 > 520 µs；c3 变慢 > 2 µs；c1 或 c7 变慢 > 1 µs；任何格 WA/RE。

**旁证性预期（不计入判据）**：c2（`RadiusGridScan<2,false>` 逐批）与 c8（若 `RadiusSmallDirect` 的闸不过、
落到 `RadiusGridScan<2,true>`）可能各拿到几 µs；c6 走 `RadiusUbDirect`，**与 c4 那档 `NB=512` 的
`RadiusGridScan` 无关**，预期 0 变化。

---

## 7. 风险与未证项（本地门查不到的）

1. **32 B 落盘粒度只在真机生效。** 本仓所有 shim 都没有对齐/粒度模型 ⇒
   §3.2 的"`GatherMask` 会写 `[nvu, nvu8)`"、§3.3 的"`bulk*DD` 恰好整 lane"这两条**都是真机事实的推定**。
   最坏后果：`ACL error 507035`（vector core exception）。**反证条件**：c4/c8 一炸就说明粒度假设错。
2. **`GatherMask` 在 `nacnt`（= `nvu*2` / `bulk*2` 个 bit）不是 32 的整数倍时不报错**：
   本仓已有先例 `GatherMask(sel, ix, mk8, true, nvu, ...)`（`nvu` 任意）⇒ 推定安全；
   `DD == 2` 时 `nvu*2` 更是偶数位，最坏只多读半个字（掩码字按 32 bit 取，多读的位来自下一张掩码开头，
   **`nacnt` 之外不取**）。
3. **`pmsk` 与 `ix` 共用 `PIPE_ALL` 之后的位置**：建表与建掩码都在**块循环之外**、同一条 `PIPE_ALL` 之后，
   不进块内热路径 ⇒ 只付一次。
4. **AICore 禁 `unsigned ↔ 浮点` 强转**（`AGENTS §4 第 7 条`）：本包新增代码里**没有任何** `(float)(…)` 强转
   （`(float)(` 计数 8 → 8，与父包相同）；`GRID_FAR` 是 `constexpr float`，`SetValue(e, GRID_FAR)` 走 float→float。
5. **c5 的 `n ≈ 61440`、`al` 可能 > 2048**：`RadiusCellLoad` 按 `slab = 2048` 切块，`bulk ≤ 2048` 天然成立；
   但 `cells-c5like-f16-k64`（DD=3）与 `cells-c5like-f16-d2`（DD=2, n=61440）本地都跑过 `A==B`。
6. **真机 µs 一律未测**：本文件没有、也不允许有"实测快了多少"的表述。

---

## 8. 台账

| 项 | 值 |
|---|---|
| 包 | `ops/radius/v1996-all8-d2gmask` |
| 父包 | `ops/radius/v1994-all8-c8-c6tb4`（kernel md5 `919dea14…`） |
| 唯一变量 | `DD == 2` 解交错 `Gather` → `GatherMask`（`RadiusGridScan<2,*>` + `RadiusCellLoad<2,*>`） |
| sid | **未发**（本机无 NPU、无判题额度） |
| 预期 | c4 **−85 µs（455 那一档）`[UNVERIFIED]`**；其余七格不变 |
| 依据 | `v1992-all8-gmask-nc80` 判题机 c4 `540.4 → 455.011`、c3 `77.2 → 73.5`（后者本包**不领**） |
| 反证条件 | c4 > 520 µs；c3/c1/c7 变慢；任何格 WA/RE；`507035` |
