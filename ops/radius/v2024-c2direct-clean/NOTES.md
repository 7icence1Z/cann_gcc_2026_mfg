# v2024-c2direct-clean —— 把 c6 的 `RadiusUbDirect` 回退到 256 µs 版（**并给出这条归因的可判定实验**）

> 血统：`v2014-c3q40-il8`（c6 `256.105` 历史纪录）→ `v2015-d3-gmask` → `v2016-c6-fasttail` → `v2018-fix-d3mask`
> → `v2019-c2logn-us4clean` → **`v2022-c2direct`（直接父包）** → 本包。
> 本包 sid：**未发**（本 agent 无判题额度，一炮未开）。

| 文件 | 大小 | md5 | 相对父包 `v2022-c2direct` |
|---|---|---|---|
| `op_kernel/radius.cpp` | **324 830 B** | `a23209908b07727120177ba5e0e39e3f` | UbDirect 整段回退（529 vs 510 行）+ 注释 |
| `op_kernel/radius_tiling.h` | 1 562 B | `1036a15004028cf2b3069319c56a7618` | **逐字节同**（= `v2014`） |
| `op_kernel/tiling_key_radius.h` | 1 146 B | `c34c69a6ddb6e9922249c51e8a2a1e88` | **逐字节同** |
| `op_host/radius.cpp` | 13 440 B | `c281f275527b9b83538cd82513bfc720` | **逐字节同**（`workspace[0] = 0`，host L168） |

4 文件合计 **340 978 B < 390 KB**；全部 **LF-only（`\r\n = 0`）**；`(float)(<无符号>)` 强转 **0 处**（`build/_v2024_floatscan.py`）。

---

## 0. 一句话

把 `v2016` 那次**只改一个函数**的改写整段撤销：`RadiusUbDirect` 恢复成 `v2010/v2014` 的 529 行原文
（`S = 512 → 2048` 阶梯 + 一次 512 档 `GatherMask`），**其余三件真修复一件不丢**
（`v2018` 的 `DD==3` 32 B 对齐、`v2019` 的 c2 `O(log n)` 建表 + `SmallDirect` 清理、`v2022` 的 c2 `bx>1` 零 V→S 快路）。

## 1. 唯一变量：一个函数，逐字节可证

### 1.1 翻转点定位（`build/_v2024_ubmd5.py`，输出 `build/v2024_audit/UbDirect_*.txt`）

把每个包里的 `RadiusUbDirect` 整段抽出来算 md5：

| 包 | UbDirect md5 | 行数 |
|---|---|---|
| `v2010-all8-unblock` / `v2014-c3q40-il8` / `v2015-d3-gmask` | `8627b14d…` | 529 |
| `v2016-c6-fasttail` / `v2018` / `v2019` / `v2020` / `v2022` / `v2023` | `e7636a60…` | 510 |
| **本包 `v2024-c2direct-clean`** | **`8627b14d…`** | **529** |

⇒ 这个函数在整条血统上**只翻过一次**（`v2015 → v2016`），之后 5 个包逐字节继承；
本包是**唯一**把它翻回去的包。其余 53 个 block 的逐块 md5 见 `build/v2024_audit/blockdiff.txt`：
`v2014` vs 本包只有 **8/54** 个 block 不同，`fn:RadiusUbDirect` 那一块**逐字节相同**。

### 1.2 为什么只能整段回退（不是"挑几行改回来"）

`v2016` 改的是**窗口推进方式**，不是局部常数：
父包用 `S = 512 → 2048` 的阶梯（每档一条 `GatherMask` 压实、档间按 `nvu/pfu` 收口），
`v2016` 改成"继承 512 档掩码 + 全 `alN` 一趟收口"（多写一块 32 KB `tmpBig`）。
两种形态的中间量（`tmp8`/`tmpBig`/`m8`/`cnt` 的作用域与语义）互相纠缠，逐行拼回去必然出现
"编译得过但语义半新半旧"的第三种形态 —— 那是本仓最贵的错（`v980` 五门全绿却编译不过、`v1031` 净删 677 B 仍 −4.5 分）。
⇒ 整段替换（`radius.cpp` L3708 起的函数体），**函数签名与调用点一个字未动**。

### 1.3 与父包的完整差分

`_prefire_check.py --parent v2022-c2direct`：**新增/改动 105 行**，全部落在
① `radius.cpp` L41-54 的包头注释（本包自述）、② `RadiusUbDirect` 函数体内部。
**没有**新增/删除任何 tensor 声明、`SetFlag/WaitFlag` 编号、`PipeBarrier` 种类、tiling key、host 行。

---

## 2. 明确保留不动的三件事（都被逐行核过"不在 UbDirect 里"）

| 来源 | 内容 | 位置（本包行号） | 为什么与本包不冲突 |
|---|---|---|---|
| **v2018** | `DD == 3` 解交错用户掩码的 **32 B 对齐修**（+14/−4） | `RadiusBuildDeintMask`，3 个调用点在 L1198 / L1713 / L2776，全在 `RadiusGridScan` / `RadiusC3Tile4` / `RadiusQueryCells` | 三处调用点**都不是** `RadiusUbDirect`；D=3 的 c5/c3 走 cells / grid 臂 |
| **v2019** | c2 `RadiusGridScan` 建表 `O(n)` 标量 → `O(log n)` 向量倍增；`RadiusSmallDirect` 删死代码 `Duplicate(o0i,-1,…)`、`DD==2` 跳过无人读的 `ixs` | `RadiusGridScan`（+16/−7）、`RadiusSmallDirect`（+3/−3） | 两者都不在 UbDirect 的调用链上（UbDirect 成功即 `return`） |
| **v2022** | c2 `bx > 1` 的 `multiB` 单趟旋转解交错臂（`SmallDirect` +158/−10） | `RadiusSmallDirect`（L2870 起）+ `radius()` 入口 L4759-4841 | 全部在 `if constexpr (SMALL_US)` 内，c6（`SMALL_US == false`）编译期裁掉 |

**c6 不受 `SMALL_US` 影响**：`RadiusRunRange` 里所有 `SMALL_US` 分支都在 `if constexpr (SMALL_US)` 里，
c6 的 `n ∈ [4097, 8192]` ⇒ `SMALL_US == false`（门是 `n <= 2048` 量级）⇒ 6 个改动 hunk 全部不参与编译。

---

## 3. 门禁读数（全部在**交付字节**上重跑，md5 `a2320990…`）

| 门 | 读数 |
|---|---|
| `_prefire_check.py … --parent=v2022-c2direct` | **PASS（可发）**，`0 err / 0 warn`，差分 105 行 |
| `_suite_vec.py` | **PASS 29/29**（0 个不一致） |
| `_suite_cells.py` | **PASS 8/8** |
| `_suite_seg.py` | **PASS 13/13** |
| `build/v1032_pc.py … 40`（判题拓扑 `bn=40`） | **PASS 8/8** |
| `build/v2024_c2direct_clean/test_c2_bx.py`（本包专用，瞄准 `bx>1`） | **PASS 14/14** |
| CRLF / 控制字符 | **0 / 0** |
| `check_scope.py --check` | **FAIL，但与本包无关**（见 §7.3） |

`test_c2_bx.py` 逐项（完整输出 `build/v2024_audit/c2bx_final.txt`）：

- 与**父包** `v2022` 的输出**逐字节相同**（`diffP = 0`，B 侧 14/14），与**标量参考实现**相同（`diffB = 0`）；
- `miss = 0`（没有漏写槽）、`PB = 0`（没有越界污染）、`can = 0`（两侧 canary 干净）；
- `diffM > 0` ⇒ **机制真的跑了**（`multiB` 旋转支真执行，不是"门全绿但触发 0 次"）：
  `c2-bx4by4-k20` 起 2995 次、`c2-empty-batch-bx2by4` 2390 次、`c2-bx2by6-k12-clamp` 1800 次 …… 10 条触发、4 条 `nofire`；
- `bn = 20` 格拓扑下**每核 `ok=1 / seg=1`** 全 20 核（`per-core` 列表逐核列出），`SUMok = Y` ⇒ `Σnq == m` 成立；
- 4 条 `nofire` 是**设计如此**（fp16 / D=3 / `n=4097` / `bx=1`）⇒ 它们必须回退到旧路，且旧路输出也逐字节相同。

---

## 4. 归因审计（Task 1）：`v2016` 到底是不是 c6 的病根

### 4.1 已有的六层证据（全部可在本仓复算）

1. **单变量性**：`v2014 → v2020` 之间，`RadiusUbDirect` 只在 `v2015 → v2016` 翻过一次（§1.1），
   且 `v2016` 的 diff **只碰这一个函数**（157 行改动，529 → 510 行，`build/_v2024_ubdiff.py`）。
2. **逐块对拍**（`build/v2024_audit/blockdiff.txt`）：`v2014` vs 本包只有 8/54 block 不同；
   `RadiusRunRange`（派发）、`radius()` 之外的入口、3 个头文件/`host` **逐字节相同**。
3. **派发链**（本包 L4240-4305，与实际代码逐行核对）：`SMALL_US` → cells（`bx==1∧by==1∧armWorth`）→
   `RadiusUbDirect` → `RunSegVec` → `C3Tile4` → `GridScan` → `VecGateScan`。
4. **c6 永不进 cells 臂**：`armWorth = n·(0.156 − 6/128) − 1400 − n·128/m > 0` ⇔ `n ≳ 12 830`；
   c6 的 `n < 8192` ⇒ 对任何 `m` 都是负 ⇒ 第 2 条派发分支不可能接 c6。
5. **c6 不进 `SMALL_US`**：那 6 个 hunk 全在 `if constexpr (SMALL_US)` 内（§2）。
6. **`v2019` 的 GridScan 改动是"减工作"**：`ntab/2` 次标量 `SetValue`（c6 档 `NB=512` ⇒ 256 次 × ≈7.4 cyc）
   换成 8 次种子 + 几次倍长 `Adds` ⇒ **符号为负（更快）**，不可能贡献 +30.9 µs。

### 4.2 🔴 必须写明的承重前提：c6 要真的走 `RadiusUbDirect`

`RadiusUbDirect` 的入口闸（本包 **L3735-3736**，`v2014` 同一行、注释同一句）写着：

```cpp
//   本臂只接 c6 的 `k % 8 != 0` 档（`k % 8 == 0` 一定走 `Process()` 快路、窗口连续）。
if ((kk & 7) == 0) { return false; }
```

⇒ **`k(c6) % 8 == 0` 时 c6 根本进不到被 `v2016` 改写的那段 fasttail。**
而判题 c6 的 `k` **从未实测**：`AGENTS.md` §0.3 原文「**c4/c5/c6 的 `m`、`k` 仍未测，别当已知量**」；
`v1540-c6frame/NOTES.md` L31 里的 `k = 16` 是**该包自己的推理链**，不是判题机读数。

### 4.3 我这一轮做的判定实验（本地，`build/_v2024_armprobe.py`，`bn=40`）

在 8 个臂的函数体首行插计数器，并把 `RadiusUbDirect` 体内 17 条 `return` 逐条编号；
驱动补上 `a.bn/a.bid`（**`_suite_vec.py`/`v1032_pc.py` 的 drv 都不注入 ⇒ 那两道门对本臂零覆盖，本臂在它们里面是 fail-closed**），
并把 `o0` 对齐到 64 B（否则本臂恒被 C1 对齐闸挡回 —— 第一轮探针就是这样得到 `UD_BODY=0` 的假阴性）。

| 用例（`n=6000`，`m=52028`，D=2，fp32，单批，`bn=40`） | `k` | UbDirect 被调用 | **进入 fasttail 体** | 最终接单的臂 |
|---|---|---|---|---|
| `c6-doc-m52028-k16` | 16 | 40 核 | **0**（`R11` = `k%8` 闸，40/40 拒绝） | **`RadiusC3Tile4`**（40 核；`GRID=0`） |
| `c6-k20-m52028` | 20 | 40 核 | **40**（`R16 return true`） | **`RadiusUbDirect`**（`C3T4=0`） |
| `c6-k16-m52032` | 16 | 40 核 | **0** | `RadiusC3Tile4` |

⇒ 结论是**二分**的：`v2016` 的 fasttail 在 c6 的执行路径上 **⇔ `k(c6) % 8 != 0`**。

### 4.4 那为什么仍然判定是 `v2016`（而不是 `v2015`/`v2019`/`v2020`）

判题台账里 c6 的完整历史（`build/shotlog.tsv`，同一平台逐格 µs）：

| 包 | 时间 | c3 | **c6** | 备注 |
|---|---|---|---|---|
| `v2010-all8-unblock` | 15:14 | 70.951 | **257.032** | 37.81 分；c6 all-time best |
| `v2014-c3q40-il8` | 15:44 | **75.334**(+4.4) | **256.105** | `WSLOT4 = 2560 / qchunk 40`，c6 all-time best |
| `v2013-global-csr` | 16:44 | 67.468 | **259.455** | **侧枝**（`v2012` + CSR 臂 `SyncAll` 7 屏障），不是 `v2014` 的祖先 |
| `v2020-csr-fast` | 17:54 | 69.861 | **287.036** | +30.9 µs |

关键不是"谁是唯一大改"，而是**c6 对 `RadiusC3Tile4` 的 `qchunk` 不敏感**：
`v2010`（`2048/32`）→ `v2014`（`2560/40`）只让 c6 动 **−0.9 µs**，而**同一个旋钮**让 c3 动了 **+4.4 µs**
（`v2015` NOTES §B 记的正是 lead 当时实测回退它：c3 `70.9 → 67.5`）。
⇒ **c6 不执行 `RadiusC3Tile4`**（否则 `qchunk` 40→32 会像 c3 那样明显抖动）。
⇒ c6 只可能在 `RadiusUbDirect` 或 `RadiusGridScan`；`v2019` 的 GridScan 改动是减标量（§4.1 第 6 条），
`v2020` 那条 CSR 前言在 c6 上也不可能是 30 µs 级：**`v2013`（侧枝，`v2012` + 同族 CSR 臂）的 c6 = 259.455，
比无 CSR 的 `v2010` 只高 2.4 µs**，而且 `v2022` 已把 CSR 整段删掉。
⇒ 排除法只剩 `v2016`，而它要求 **`k(c6) % 8 != 0`** ⇒ **`v1540` 的 `k = 16` 那个推理是错的**（或指的是别的量）。

**这条推理链的可反驳点（写在这里，方便下一轮打掉）**：
若真机 c6 对 `k` 的取值满足 `k % 8 == 0`，则 c6 应由 `RadiusC3Tile4` 接单，
那么 `v2010 vs v2014` 的 c6 抖动就应该和 c3 一样大 —— 台账没有这件事。除非 `C3Tile4` 的接单条件在真机上
与本地不同（例如 `a.seg` 的置位方式），否则 4.4 这条排除法成立。

### 4.5 由此得出的**可判定实验**（本包就是这一炮）

本包不引入任何新机制，只做一件事：把 `RadiusUbDirect` 换回 256 µs 版。于是判题 c6 的一次读数**同时**回答两个问题：

| 本包 c6 读数 | 结论 |
|---|---|
| **≈ 256 µs**（±5） | ① `v2016` fasttail 确认为病根（Task 1 归因成立）；② `k(c6) % 8 != 0`（`v1540` 的 `k=16` 作废）；③ 本包 c6 **+30.9 µs → 历史纪录**，按 `tbest = 38.86` 折单格 `7.39× → 6.59×` |
| **≈ 287 µs**（±5，与 `v2022` 无差别） | ① 归因**否证**（fasttail 对 c6 是死代码）；② `k(c6) % 8 == 0`，c6 在 `RadiusC3Tile4`/`RadiusGridScan` 上；③ 本包在 c6 上**零收益**（但 c2/c8 的收益仍在），下一步改为在 `C3Tile4` 上做 c6 专项 bisect |

⚠️ 判据必须用**逐格 µs**，不许用均分（`tbest` 是跑步机，见 AGENTS §2）；
⚠️ 不许拿 `v2020` 那发 2 小时前的 `tbest` 折算分数。

---

## 5. 独立硬件安全审计（Task 2）：本包新代码 = 0 行，但要审的那 174 行在父包里

本包新增的**可执行**代码是 **0 行**（唯一的代码动作是把父包的 510 行换成 `v2014` 的 529 行，
而 `v2014` 这段在真机上跑过 8/8 Pass、c6 256.105）。因此审计的对象是**父包 `v2022` 那 174 行新代码**，
结论按"它能不能被本包带出去"逐条给：

| 检查项 | 结论 | 依据 |
|---|---|---|
| **`(float)(<无符号表达式>)` 强转** | **0 处** | `build/_v2024_floatscan.py` 全包扫：`(float)(int32_t)` 中转的点共 6 处（L3383/3387/3393 等），无裸无符号 |
| **32 B 写粒度 / 对齐** | 通过 | `Adds(ixT[L8], …)`、`Adds(ixF[L8], …)` 的 `L8 = floor8(n-rb)`、`al-L8` 都是 8 的倍数；`Duplicate(c0[pfu],…)` 的 `pfu = ceil8(n)`；标量补正只落在 `[L8, n-rb)` 的 ≤7 个 lane 与 `[n, pfu)` 的 ≤7 个 lane（L3404-3412） |
| **UB 越界** | 通过 | `uEnd = 164 480 B ≤ 188·1024`，两处 `static_assert` 都在；`multiB` 只在 `n ≤ 2048 ∧ kk ≤ 64` 时开；`ixT/ixF` 长度 `n`、`raw` 上界 `nvu ≤ ceil8(2048)` |
| **`oIXT` 借用 `rawH` 尾部** | 通过 | 借用区 `[oRAWH+1536, …)`，要求 `nq*DD*4 ≤ 1536`（L2906 的进臂闸已写死该不等式） |
| **`rawY` 在 `oRAWH` 的容量** | 通过 | `multiB` 下 `rawY` 落在 `oRAWH` 前 1536 B 内，`nq*DD*4 ≤ 1536` 同上 |
| **`PIPE_V` / `MTE2_V` / `V_MTE3` 屏障** | 通过（含一处**同管不插**的说明） | 见 §5.1 |
| **段二分查找**（标量） | 通过 | `a.py` 的二分与 `RadiusRunSegVec` 的窗口判定逐字同式（`c2-bx4by4-k20` 等 10 条用例真跑） |

### 5.1 唯一一处"看起来缺屏障"的地方，以及为什么它不是缺陷

`multiB` 支 L3397-3398 `Gather(c0,…)` / `Gather(c1,…)`（**PIPE_V** 写 `c0/c1`）
→ L3400-3417 只有两个**条件**收口（`nvu < pfu` 走 `PIPE_ALL` 标量投毒、`pfu < al` 走 `Duplicate + PIPE_V`）
→ L3453 `Adds(d2[t*asw], c0, -yy0[t], al)`（**PIPE_V** 读 `c0`）。
当 `n % 8 == 0` 时两个条件都不成立 ⇒ 两条 **V 指令直接相邻、中间没有 `PipeBarrier<PIPE_V>()`**。

**这不需要屏障**：`PipeBarrier<PIPE_V>` 的用途是隔离**同一块 UB 区在不同 pipe 之间**的读写
（V↔S、V↔MTE2、V↔MTE3），而 `Gather` 与 `Adds` **同在 PIPE_V**，同管道内按程序序发射执行
（本仓 `AGENTS.md` §4 第 2 条那个"相邻 UB 读写"纪律指的是跨 pipe 的情形；`v836` 的 2904 道
`PipeBarrier<PIPE_ALL>`→flags 实测只值 0.08，也说明屏障不是廉价的"多插无害"）。
`!multiB` 的 `DD==2` 支（L3174-3177）在同一位置插了一道，属于**风格更保守**，功能等价。

⚠️ **仍然登记为"真机首次运行时需盯一眼"的点**（不是本包的变量，本包对它一个字节没动）：
若真机在 c2 上出现 `507035` 类向量异常或 c2 结果错，第一嫌疑就是这里 —— 补一道
`PipeBarrier<PIPE_V>()` 即可（+1 行，不违反本题任何纪律）。本包**故意不改**它，
因为"一个变体只改一件事"，而这件事已由 `test_c2_bx.py` 的 14/14 覆盖了语义侧。

### 5.2 `v2022` 是否会被 `v2016` 的 c6 fasttail 拖累

`v2022` 的 UbDirect 与 `v2016` **逐字节相同**（§1.1）⇒ **是，它继承同一个 fasttail**。
但"拖累"只在 `k % 8 != 0` 的形状上成立；c2/c8 走 `RadiusRunSegVec`/`GridScan`，与本臂无关
⇒ `v2022` 在 c2 上的收益（`multiB` 零 V→S）**与这条负优化互不干扰**，两个变量可以分开结算。

---

## 6. 预期收益 / 反证条件（预登记）

`[UNVERIFIED]`（本机无 NPU、无判题额度 —— 本 agent 一炮未开，一切时间见 §4.5 的分支表）

| 格 | 预期 | 依据 | 反证条件 |
|---|---|---|---|
| **c6** | **`k%8 != 0` 时 287.036 → ≈256（+30.9 µs，−10.8%）**；`k%8 == 0` 时**不动** | §4.5 | c6 落在 `(265, 280)` 区间 ⇒ 假设半成立，需重看 |
| c2 | **不动**（与 `v2022` 逐字节同输出；`multiB` 未被触碰） | `test_c2_bx` 14/14 `diffP = 0` | c2 变化 > ±0.4 µs ⇒ 说明 UbDirect 也被 c2 走到，需重看派发 |
| c3/c4/c5 | **不动**（cells/CSR 路径与 UbDirect 无关；`v2022` 已删 CSR） | §2 | 任何一格 > ±2% ⇒ 说明 UB 布局/发射序被这 529 行影响，需查 `ubEnd` |
| c1/c7/c8 | 不动（`SMALL_US`/cells 分支） | §2 | 同上 |

**为什么值得发**：即使 c6 分支落到"不动"，本包也是**唯一**能一次性判定
「`v2016` 是不是 c6 病根」+「c6 的 `k%8` 是哪一边」的实验，而这两件事锁着 c6 这一整格的后续所有动作
（c6 是 `t/tbest` 最烂的 ms 格之一：`256/38.9 ≈ 6.6×`，`287/38.9 ≈ 7.4×`）。

---

## 7. 风险 / 未覆盖 / 本包不解决的东西

### 7.1 本地门禁对本臂的覆盖（已定位，已补）

`build/research/2dtile/drv.cpp` **只设 `a.q0/a.q1`，不设 `a.bn/a.bid`** ⇒ `RadiusUbDirect` 在
`_suite_vec.py` / `_suite_cells.py` / `_suite_seg.py` / `v1032_pc.py` 里**恒定 fail-closed**
（`bn_u == 0` ⇒ L3757 的闸直接 `return false`）。**这四道门对本臂零覆盖**。
覆盖它的只有 `build/v2024_c2direct_clean/test_c2_bx.py`（注入 `a.bn/a.bid`）与
`build/_v2024_armprobe.py`（同上 + 64 B 对齐）。这两点已写进两个脚本的头部注释。

### 7.2 `v1032_pc.py` 的 `cells-c4like-dense64` 用例名实不符（已知，非本包引入）

它 `half=4` 把 2 万点塞进 0.005 格点 ⇒ `h ≫ k` 超稠密档，与判题 c4/c5 的 `h=37 / k=64` 相反。
**拿它当"判题密度"会得反向结论**；脚本在冻结区不改，只在此留警告（`AGENTS.md` §4 (d-2)）。

### 7.3 `check_scope.py --check` = FAIL，但与本包无关

它报 `分支变了：overnight/radius-overnight-1121 -> main`、越界改动 4325、基线停在 `2026-11-23T21:49`
而 HEAD 是 `6355060eb4` ⇒ **环境态**，不是本包违规（本包全部文件都是 `??` 新增，未改任何既有包）。

### 7.4 本包**不**解决什么（明确列出，别指望）

1. **不解决 c6 的算法族问题**：`v2014` 的 256 µs 仍是 `6.6×`（`tbest = 38.86`），
   本包只是把一次负优化撤掉，**没有把 c6 推进到 5× 以内**。
2. **不动 c2/c8 的 `m` 未知问题**（`AGENTS.md` §0.3 ④：`m(c2/c8)` 全仓没测出来）。
3. **不动 CSR / cells / `multiB` 的任何行为**（§2）。
4. **不做 `k(c6)` 的直接测量**：那需要一次专门插桩的判题炮（本包 c6 读数只是**间接**判定，§4.5）。

---

## 8. 复现命令

```powershell
$env:PYTHONIOENCODING='utf-8'
python -B build/_prefire_check.py ops/radius/v2024-c2direct-clean --parent=ops/radius/v2022-c2direct
python -B build/_suite_vec.py    v2024-c2direct-clean     # 29
python -B build/_suite_cells.py  v2024-c2direct-clean     # 8
python -B build/_suite_seg.py    v2024-c2direct-clean     # 13
python -B build/v1032_pc.py      v2024-c2direct-clean 40  # 8（判题拓扑 bn=40）
python -B build/v2024_c2direct_clean/test_c2_bx.py        # 14（本包专用，注入 bn/bid）
python -B build/_v2024_armprobe.py v2024-c2direct-clean 40   # 臂进入 + 17 道闸逐条计数
python -B build/_v2024_ubmd5.py ; python -B build/_v2024_blockdiff.py   # 输出在 build/v2024_audit/
```

审计产物：`build/v2024_audit/{UbDirect_*.txt, blockdiff.txt, chaindiff.txt, armprobe*.txt, c2bx_final.txt, regate.txt}`。
