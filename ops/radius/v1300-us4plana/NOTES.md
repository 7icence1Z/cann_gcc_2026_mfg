# `v1231-idrow` —— burst 臂命中槽的「4 槽向量落盘」

> **sid：未发**（本包只过本地七道门禁，**未提交判题平台**）。
> 本文件里的任何时间/收益数字，凡未标 `[REAL]` 的一律是 `[UNVERIFIED]`：
> 本机**没有 NPU、没有 CANN**（`build\_devlab.py ping` 恒 `ERROR: 'data'`）⇒ 不能编译校验、不能实测。
> 本地门禁（`shim2dt.h` 伪 UB）**只证语义等价，不证 API 名、不证 UB 对齐、不证同步、不证性能**。

---

## 0. 血统与产物

| 项 | 值 |
|---|---|
| 父包 | `ops/radius/v940-c2vec`（判题最佳 33.595，榜 #7） |
| 父内核 | `op_kernel/radius.cpp`，**134 063 B / 2 201 行**，md5 `3FDCDA816CE866E4E122719D2524F237`，crc32 `4CE34977` |
| 本包内核 | `op_kernel/radius.cpp`，**145 181 B / 2 326 行**，md5 `D3DAA9C522BA658A676B857375E6CE3E`，crc32 `09BA33E5` |
| 换行/控制字符 | `\r\n` = **0**、裸 `\r` = **0**、其他控制字符 = **0**（LF 干净） |
| 与父包**逐字节相同** | `op_host/radius.cpp`（12 394 B，md5 `0EF3BB2B99F536484B11AAAA63611DA5`）、`op_kernel/radius_tiling.h`（1 562 B，`1036A15004028CF2B3069319C56A7618`）、`op_kernel/tiling_key_radius.h`（322 B，`617ECDA0A215F355F7493123EB2FEFC3`）—— 三者 md5 与父包**逐位相同**，已核 |
| 唯一改动文件 | `op_kernel/radius.cpp`（`prefire` 计：**新增/改动 127 行**） |

## 1. 唯一变量（文件 + 行，全部在 `op_kernel/radius.cpp`）

规格 §0 把本包定义成**一个机制**：「每命中 2 次 UB `SetValue`」→「全局下标向量化 + 4 槽 `Cast` 向量写 +
每（查询,块）至多 6 次标量边界写」。这个机制**无法再拆**：改动 A/B 是它的数据与临时区，C 是它的门，
E 是它的输入，D 是它的主体，F 是它的收口 —— 任何一项单独存在都不构成一个可测的机制（拆开后每一发都是 no-op）。
按 AGENTS「一个变体只改一件事 / 复合改动必须逐条论证为什么不能拆」，这里逐条给出**不可拆的理由**：

| 改动 | 位置（本包行号） | 内容 | 不可拆的原因 |
|---|---|---|---|
| **A** 恒等表 | L982–985（别名）、L1112–1130（造表） | `ixi[e] = e`，放进 `oIX` 那个 `NB*4` **死槽**（v427 删表后保留的空地址，L980 注释自述） | 没有它，`GatherMask` 取出的仍是字节偏移 `e*(DD*4)`，每命中还得多一次除法 ⇒ 改动 D 的 `Adds(gall, sel, nbase)` 就不成立 |
| **B** 两张小临时表 | L986–991 | `oG` = 2 048 B（`gall` / `qi32` 各 256 int32） | 没有它，改动 D 的 `Adds` / `Duplicate` 无处落 |
| **C** 门 `rowOK` | L1275–1281 | `bs && sk.burst && !a.seg && !a.ignSame && !segGate && a.k>0 && a.k<=256 && a.k%4==0 && ntab>=8` | 没有它，改动 D/E 会把**所有** chunk 都换路 ⇒ 无法 fail-closed，`a.seg`/`ignSame`/`segGate`/小 k 形状全被牵连 |
| **E** `GatherMask` 源 | L1328–1336 | `rowOK` 用 `ixi`，否则仍用 `ix` | 与 C 是同一个二选一的两半：只换 src 不换写端 ⇒ 输出错；只换写端不换 src ⇒ 除法仍在、还多一次加法 |
| **D** 4 槽向量落盘 | L1360–1431 | `Adds` → 头 ≤3 标量 → `Cast`(u1) → `Duplicate`(qi32) → `Cast`(u0) → 尾 <4 标量；`!rowOK` 分支**父包循环体逐字不动**（L1372–1431，缩进也保持） | 这就是机制本体 |
| **F** chunk 收口 | L1491–1492 | `if (bs) { PipeBarrier<PIPE_ALL>(); }`（在 `S_MTE3(0)` 握手**之前**） | 没有它，向量写与 `DataCopyPad` 落盘之间没有收口 ⇒ 真机必竞态 |

> **UB 预算核算（规格 §4 改动 B 要求写出数字）**：新增 = **2 048 B**。伪 UB 逐字节账按当前 `NB` 派发
> （`DD==2 && !FP16 && k<64` ⇒ 512，否则 `GrdChunk<DD>::NB` = 2048）实算：
>
> | 配置 | `ubEnd` 父 → 本包 | `wEnd = ubEnd+64 KB` 父 → 本包 | `wOK`（≤188 KB） |
> |---|---|---|---|
> | NB=512, DD=2, fp32 | 26 880 → 28 928 | 92 416 → 94 464 | 1 → 1 |
> | NB=512, DD=3, fp16 | 35 968 → 38 016 | 101 504 → 103 552 | 1 → 1 |
> | NB=2048, DD=2, fp32 | 76 224 → 78 272 | 141 760 → 143 808 | 1 → 1 |
> | NB=2048, DD=3, fp16 | 106 816 → 108 864 | 172 352 → 174 400 | 1 → 1 |
>
> ⇒ **没有任何一个可达配置跨过 `ubEnd > 188 KB` 闸，也没有一个跨过 `wOK` 闸**（`wEnd` 最大 174 400 B）。
> ⚠️ 规格 §4 写的「父包峰值 164 608 B」是 `GrdChunk` 注释里**旧 `NB = 4864/3840`** 时代的读数（那个数已被
> 真机 `ACL error 507035` 打回 2048，见 L892–898）；按当前 `NB=2048` 的真实峰值是 **106 816 B**。
> 结论方向不变（远低于闸），但**规格里那个绝对值是过期注释值**，记一笔以免以后被当成事实引用。

## 2. 为什么这不是已闭方向（规格 §2 五条，逐条复述）

| 旧结论 | 为什么本包不在它里面 |
|---|---|
| `v381/v382/v383/v384` 写端三连全负 | 它们改的是**落盘时机/窗口**，没有一次把「逐命中标量写」换成**向量写** |
| `v649-outprefill` / `v650-coldprefill` 关掉「空槽预填」族 | 它们动的是**尾槽**（`kk-cntq` 个 `-1`）。本包不动尾槽：burst 臂的 `-1` 铺底已由 `v626` 一次 `Duplicate` 做完（父包 L1127–1134）；本包的向量写只覆盖命中槽 `[cntq, cntq+m4)`，其余槽仍是铺底值 |
| `v653-bitscan` 判「每 32 段一次 `GatherMask` + `PIPE_ALL` 不是成本项」 | 它测的是**压实**；本包不动压实，动的是**压实之后的取出与写回** |
| `v1035-celltailvec` c4 WA | 它的死因是**跨查询的 `V_MTE3` 握手**（512 轮异步、flag id 0 复用）。本包**不加任何 `V_MTE3` 握手**：chunk 末尾先用 `PipeBarrier<PIPE_ALL>()` 收口，再走父包原有的 `S_MTE3(0)` |
| `c3x` 判「32 B 落点墙不可越」 | 它假定落点 `cntq*8` 任意。本包**只写 4 的倍数槽**（4×8 B = 32 B = 一个写粒度），边界残余 ≤3 槽走标量 ⇒ 墙被结构性绕开，不靠"基址恰好对齐" |

## 3. 与规格的四处偏差（都记在这里，逐条给理由）

1. **`Cast(LocalTensor<int64_t>, LocalTensor<int32_t>, …)` 需要一条前置声明（规格没写）。**
   规格 §3 第 8 条说「局部 shim 已有 `Cast(int64 ← int32)`（L1411–1414）」，属实；
   但那**定义**在 `shim2dt.h` 里位于 `[CORE-BEGIN]..[CORE-END]` **之后**，而
   `RadiusGridScan` 是模板、`Cast(...)` 是**非依赖调用**（实参类型不依赖模板参数）⇒ 两阶段查找在**定义点**
   就要解析它 ⇒ 直接编不过。本包在 `RadiusGridScan` 之前（L939–945）加了一条**只在本地门禁生效**的前置声明：

   ```cpp
   #if defined(FPGATE_LAND)   // 只有 build/research/2dtile/shim2dt.h 定义它
   namespace AscendC { inline void Cast(LocalTensor<int64_t> dst, const LocalTensor<int32_t> &src, RoundMode, int32_t count); }
   #endif
   ```

   `FPGATE_LAND` **不在真机编译**（`shim2dt.h` 顶部定义、并且被包含在 core 之前）⇒ **真机代码与父包同形**，
   不引入任何新符号、不改变 UB 布局。这是「让本地门禁能编过」的最小补丁。

2. **规格 §6 强制的运行期门 `nhx >= 8` 与 §4 改动 E 的实现位置有冲突，本包按下面的方式解。**
   §6 要求「`rowOK` 里再加一条运行期条件 `nhx >= 8`（不增任何开销，因为它在 `selv` 里已经算得出来）」。
   但 `nh` 是 **`GatherMask` 的输出**（改动 E 用它选 src）——在选 src 的那一刻 `nh` 还不存在，
   逻辑上不可能把 `nhx >= 8` 放进「选 src」的门里。本包的处理是**把运行期门下沉到写端**：

   - `rowOK`（chunk 级）决定 `GatherMask` 的 src（规格 §4 E 原样）；
   - 进入 `rowOK` 分支后，**逐查询**算 `nhx = min(nh, kk - cntq)`，**`nhx >= 8` 才写 m4**；
   - `0 < nhx < 8` 时走一条**不除以 `DD*4`、但照样标量写**的支路（`sel[r]` 已直接是块内下标）；
   - `nhx == 0` 什么也不做（父包在这个情形也只是空转）。

   ⇒ 规格的两条要求**都实现了**，只是 `nhx >= 8` 落在写端而不是选 src 处。副作用：这条门的覆盖面变成
   「`rowOK` 真 ∧ 该查询命中 ≥8」——这正是 `build/v1231_cov.py` 报告的第二列（见 §7.8）。

3. **规格 §4 改动 D 说「`v940` L1340–1345 的 `else` 那半边」，行号指的那半边在 `segGate` 分支里**，
   而 `segGate` 为真时 `rowOK` 恒假 ⇒ 那半边**永远进不了**。本包按语义把新写端放在
   **`!segGate && !a.ignSame`** 那条既有分支（父包 L1350–1363 区域）的 `else` 里，并把父包那段循环体
   **逐字、连缩进一起**留在 `!rowOK` 支路。语义等价（`rowOK` 假的形状走的就是父包原文），
   规格那句行号属于笔误，记一笔。

4. **`(a.k & 3) == 0` 与 `a.k % 4 == 0`**：规格 §4 C 写前者，本包写后者（`a.k > 0` 已由同一行保证）——
   值相同，写法与父包既有常量风格一致，不算改动。

## 4. `rowOK` 六条排除理由（规格 §4 C 的"为什么排除"逐条落地）

1. **`sk.burst`（= `bs`）**：没有 UB 行缓冲就没有向量写的落点。`bs` 本身是父包 L1146–1157 的四条守卫
   （`wOK` / `nslot <= WSLOT=4096` / 本核完整拥有 `[sbase, sbase+nslot)` / `sbase*8`、`nslot*8`、`o0` 基址均 32 B 对齐）。
   `bs` 假 ⇒ 父包逐槽 `RadiusPut2` 原文不动。
2. **`a.seg`（多批）**：`nbase` 与 `ptr_x`/`ptr_y` 的映射不同，`g` 的全局号要换一套算法 ⇒ v1 不碰。
3. **`a.ignSame`**：自剔除目前是逐命中 `if (g == qi) continue`，向量域没做 ⇒ 不碰。
4. **`segGate`（段压实，`(qs1-qs0)*a.k > 4096`）**：那段有自己的 `sel` / `ixseg` 逻辑（父包 L1320–1330），
   与本包的 `sel` 语义不同 ⇒ 必须排除，否则会把两种下标体系混起来。
5. **`a.k > 0` / `a.k <= 256` / `a.k % 4 == 0`**：① 行首对齐 —— `kk % 4 == 0` ⇒ `q*kk` 恒 4 的倍数 ⇒
   `t*8 % 32 == 0`；② `nhx <= kk <= 256` 是两张临时表只开 256 int32 的依据，也是 `Duplicate` 长度上限；
   ③ `k <= 0` 本就不该进向量臂。
6. **`ntab < 8`**：种子不足 8 个时「8 种子 + 倍长 `Adds`」会退化成纯标量循环，造表成本超过收益 ⇒ 直接交回父包路径。

> 补充（**规格没写、但承包了同一个坑**）：`GatherMask` 后 `sel` 是 UB 里的向量结果，写端要**标量读**它。
> 规格 §4 D 只给了 `PipeBarrier<PIPE_V>()`。父包在同一 chunk 的头部用 `SetFlag/WaitFlag<HardEvent::V_S>(0)`
> 做过同类收口，本包在 `Adds` 之后沿用 `PipeBarrier<PIPE_V>()`（**规格逐字照做**，不自创握手）——
> **这是本包最可能在真机上 WA 的一个点**，见 §8。

## 5. 预登记判据（规格 §5 原样，未作任何改动）

| 格 | 预期 | 反证条件 |
|---|---|---|
| **c3** | `69.754 → 46~54 µs`（`−23%~−34%`） | `c3 > 60 µs` ⇒ 机制未兑现 |
| c1 | `8.850 → 8.4~8.8` | `不动或变慢` ⇒ 未兑现 |
| c7 | `8.983 → 8.5~8.9` | 同上 |
| c6 | `385.774 → 370~386` | `> 386` ⇒ 未兑现 |
| c4/c5 | **不动**（cells 臂，不走这段） | 任一变动 >2% ⇒ 路由判错，整包作废 |
| c2/c8 | **不动**（`a.seg` 被门排除） | 任一变动 >2% ⇒ 门判错 |

**单一机制**：`u1` 的 4 槽向量落盘（+ 恒等表这个**已证**的支撑件）。
**若真机 `c3` 落进区间但 `c4/c5` 也动了 ⇒ 先查路由，不许当收益报。**

> 注：上表里的 `c1/c7 = 8.850/8.983`、`c6 = 385.774`、`c3 = 69.754` 是规格给的**父包在某个时刻的判题读数**，
> 不是我这台机器测的（本机测不了）。它们只作为「预登记」的基准，**不构成任何本包的性能证据**。

## 6. 收益算式（规格 §6 原样，`[UNVERIFIED]`）

计账口径是**净量**（边界那几次 `RadiusPut2` 原来也要付）：

- 旧：`22 cycle × nhx`
- 新：`22 × (h + p)` + 固定开销 `≈ 80 cycle`
  （`Adds` 10 + 2×`Cast` 20 + `Duplicate` 10 + 2×`PipeBarrier<PIPE_V>` 10 + 启动残余 30）
- `h = (4 - (cntq & 3)) & 3 ∈ [0,3]`、`p = (nhx - h) mod 4 ∈ [0,3]`，均值各 1.5 ⇒ `h + p ≈ 3`
- **净省 = 22·(nhx − 3) − 80**，盈亏分界 `nhx ≈ 6.6` ⇒ 规格 §6 因此强制 `nhx >= 8` 的运行期门。

| 格 | 每（查询,块）命中 `nhx` | 净省/（查询,块） | 块/查询 | 每查询净省 | `q` | 新 `T` | δ 均分 |
|---|---|---|---|---|---|---|---|
| **c3** | ~30 | **+514** | 2.14 | **+1100** | 3636 → 2536 | 6.633+44.0=**50.6** | **+1.16** |
| c1/c7 | ~20 | +294 | 1 | +294 | 1081 → 787 | — | +0.2~0.3 |
| c6 | ~12 | +118 | ≈1.0 | +118 | 525 → 407 | 6.633+ … | +0.15 |
| c2/c8 | ~14 | +162 | 1 | +162 | — | — | —（被 `a.seg` 门排除） |
| c4/c5 | 不走本段 | 0 | — | 0 | — | — | 0 |

**⇒ 预期均分 `+1.2 ~ +1.7`（`[UNVERIFIED]`），其中 c3 占 70%+。**

⚠️ 为什么固定开销不能再压（规格原文）：`Duplicate`→`Cast` 两步是因为 `u0` 要写常量 `qi`；
想省掉它就得在块循环外预铺 `u0`，但那会覆掉布底的 `-1`。**不许为此自创第三张表。**

⚠️ **体积税**：本包 **+11 118 B（+8.3%）**。此前 `v1004` 那条「+8.4% 字节 ⇒ µs 四格 +5~14% 体积税」**不套用**：
那条税成立的前提是「改动的新臂被闸全挡在外面、四格根本不执行它」；本包改的正是 µs 四格自己执行的
`RadiusGridScan` 命中段 ⇒ 属机制，不属税。**但这是推理，不是读数** ⇒ 仍标 `[UNVERIFIED]`。

## 7. 门禁输出（本机实跑，原样贴尾；命令即规格 §7 那七条）

全部在 `D:\cann_gcc_2026_mfg`、`$env:PYTHONIOENCODING='utf-8'` 下跑；原始日志留在
`build/cb01/rowvec/_gate{1..8}_*.log`。

### 7.1 `python -B build\_suite_vec.py v1231-idrow`

```
  packmix-d2-n4097       A==B: True
  packofl-d2-n4097       A==B: True

RESULT: PASS   (0 个用例不一致 / 共 29)
```

### 7.2 `python -B build\_suite_cells.py v1231-idrow`

```
  cells-c5like-f16-d2    A==B: True
  cells-ign-k16          A==B: True

RESULT: PASS   (0 个用例不一致 / 共 8)
```

### 7.3 `python -B build\_suite_seg.py v1231-idrow`

```
  r0-b2-n4097-k8               A==B: True
  fullk-b2-n1025-k8            A==B: True

RESULT: PASS   (0 个用例不一致 / 共 13)
```

（这道门本身是**同义反复**：A/B 两列都是新包，只是喂不同形状；它证明的是「多批形状不走坏」而不是新旧等价。）

### 7.4 `python -B build\_golden_cmp.py v940-c2vec v1231-idrow`（跨包、真对拍）

```
  编译 OK: v940-c2vec              kernel crc32=4CE34977  134063 B
  编译 OK: v1231-idrow             kernel crc32=09BA33E5  145181 B
  cells-c4like-k64       逐字节相同  2651161 B
  cells-c4like-dense64   逐字节相同  3111729 B
  cells-c4like-k8        逐字节相同  480762 B
  cells-c4like-k128      逐字节相同  5164999 B
  cells-c4like-d3-k32    逐字节相同  1158941 B
  cells-c5like-f16-k64   逐字节相同  1978188 B
  cells-c5like-f16-d2    逐字节相同  1713249 B
  cells-ign-k16          逐字节相同  3182585 B

RESULT: PASS   (0 个用例不一致 / 共 8)
```

### 7.5 `python -B build\v1032_pc.py v1231-idrow 40`（bn=40，AGENTS §9 红线 ⑳）

```
  cells-c5like-f16-k64   A==B: True
  cells-c5like-f16-d2    A==B: True
  cells-ign-k16          A==B: True

RESULT: PASS   (0 个用例不一致 / 共 8)
```

> ⚠️ 本包的 `rowOK` **不读**核数/每核工作量/`cap`/分区平衡（它只读 `bs`、`a.seg`、`a.ignSame`、`segGate`、
> `a.k`、`ntab`），所以 bn=40 不是"改臂是否还成立"的证明，只是"换核数拓扑下新旧仍逐字节相同"。
> 真正的核数敏感性在父包的 `bs`（`nslot <= WSLOT`）里，本包没有改它的任何一项。

### 7.6 `python -B build\_prefire_check.py ops\radius\v1231-idrow --parent=ops\radius\v940-c2vec`

```
差分：新增/改动 127 行（父包 v940-c2vec）
[OK  ] v1231-idrow  (0 err / 0 warn)
RESULT: PASS（可发）
```

### 7.7 `python -B build\hostwin\host_syntax_check.py`

```
    build\hostwin\gen\shadow\v170-hostwin\op_host\radius.cpp:453:60: warning: unused parameter 'context' [-Wunused-parameter]
    build\hostwin\gen\shadow\v170-hostwin\op_host\radius.cpp:456:66: warning: unused parameter 'context' [-Wunused-parameter]

HOST SYNTAX PASS（桩不等于真头文件）
```

**额外**：`python -B build\hostwin\host_syntax_check.py v1231-idrow`（对手上这个包本身跑一遍）

```
    ops\radius\v1231-idrow\op_host\radius.cpp:165:66: warning: unused parameter 'context' [-Wunused-parameter]
!! 开关行没找到，B 态检查跳过

HOST SYNTAX PASS（桩不等于真头文件）
```

（`op_host` 与父包逐字节相同 ⇒ 这条 `!!` 是父包自带的形状，不是本包引入的。）

### 7.8 `python -B build\v1231_cov.py v1231-idrow`（规格 §7 额外要求）

`rowOK` 是**运行期**门（`bs` 依赖 UB 容量/所有权/对齐），靠 Python 复算必然与内核漂移 ⇒
脚本把内核源码在内存里打两处探针（`rowOK` 之后 / `nhx` 之后），用**与门禁完全相同的 shim + driver**
编一份探针可执行，逐用例跑；`ops/` 里的包一个字节不动，临时 TU 全在 `build/cb01/rowvec/_attempt/cov/`。

**A 趟（门禁同款驱动）= 规格要的那个数：**

```
== _suite_vec.py：29 个用例 ==
  ⇒ A 趟：rowOK 真 11 / 29，真跑 m4 向量写 2 / 29
== _suite_cells.py：8 个用例 ==
  ⇒ A 趟：rowOK 真 0 / 8，真跑 m4 向量写 0 / 8
RESULT: rowOK 覆盖 11 / 37 条
```

逐条（A 趟，`第一条拦它的门`；`退回` = `rowOK` 真但该查询 `nhx < 8`）：

```
  n256-d2-k8             False  burst/aln     n257-d3-k32           True   -
  n1025-d2-k8            False  burst/aln     n1025-d3-k8           True   -
  n1025-d3-f16-k32       False  burst/aln     n2048-d2-k8           True   -       (37 退回)
  n2049-d2-k16           True   -   (41 退回) n4097-d2-k8           True   -       (87 退回)
  n4097-d3-k8            False  burst/aln     n4097-d2-f16-k8       True   -       (58 退回)
  n4097-d3-k64           True   -              n16385-d2-k32        True   -       (311 退回)
  dense-d2-n4097         True   -   (33 m4)    dense-d3-n1025        True   -       (97 m4)
  dense-f16-d2-n4097     False  burst/aln     fullk8-d2-n4097       False  segGate
  fullk64-d3-n1025       False  burst/nslot   r0-d2/d3              False  未进 RadiusGridScan
  ign-d2-n1025           False  burst/nslot   ign-d3-n1025-f16      False  ignSame
  f16-d3-n4097-k32       True   -   (5 退回)   f16-d2-n2049-k4       False  burst/aln
  sparse-k64-d2-n2049    False  burst/aln     sparse-k128-d2-n2049  False  burst/nslot
  m75-k64/k128-d2-n256   False  burst/nslot   packmix/packofl-d2-n4097  False  burst/aln
  cells 8 个：5 个「未进 RadiusGridScan」（走 cells 臂），1 个 segGate，2 个同上
```

**B 趟（把驱动的 `o0` 强推到 32 B 对齐）= 判题机代用口径：`rowOK` 真 20 / 29，真跑 m4 4 / 29。**

> **为什么要这一趟**：`bs` 的最后一条是 `(uint64_t)a.o0 & 31 == 0`，而本地驱动的 `o0` 来自
> `std::vector<int64_t>`（glibc 只保证 16 B）⇒ `&31` 随机为 0/16，**同一份代码在不同进程里 `bs` 会翻**。
> 判题机的 `out` 是 `aclrtMalloc` 出来的，恒 512 B 对齐 ⇒ B 趟才是"判题机上 `rowOK` 有多少真"的近似。
> 这条也解释了为什么 A 趟有 13 个用例挂在 `burst` 上：其中 9 个是 `burst/aln`（本地假象），
> 只有 4 个是 `burst/nslot`（`nslot > WSLOT=4096`，判题机上同样会挡）。

**规格要求的 `rowOK 为真的条数` 结论**：`11 / 37`（A 趟、门禁口径）；`20 / 37`（B 趟、判题机对齐口径）。
**两条都给出，因为这两个数回答的是两个不同的问题**（前者=本地门禁实际覆盖了多少，后者=判题机上会有多少条进新路）。

### 7.9 补充证据（**不是**规格七道门之一）：稠密 fixture 上让新写端真的跑起来

A 趟里真正走进 `m4` 的只有 2 个用例（`dense-*` 那两条）——因为其余用例是 `half=400` 的稀疏点云，
每查询命中数 < 8，被 §6 强制的运行期门退回标量支。为了不让"新写端正确"只由 2 个用例支撑，
用 `_suite_vec` 里 `dense-*` 那类参数（`r=2.0, half=4`）铺 `k∈{8,16,32}` × `D∈{2,3}` × `dtype∈{f32,f16}` × `m∈{33,97}`：

```
== 补充证据：稠密 fixture 上 A（标量链） vs B（向量臂）逐字节对拍 + 新写端是否真跑 ==
  X-d2-f32-k8-m33      OK     1/33/0        ...（24 条全 OK，m4 命中数 = 查询数）
  X-d3-f16-k32-m97     OK     1/97/0
RESULT: PASS   （0 个用例有问题 / 共 24）
```

⇒ **24/24 逐字节相同，且每一条的 m4 向量写都覆盖了 100% 的查询**（`rok/m4/fb` 三列 = `1/查询数/0`）。
脚本：`build/cb01/rowvec/_attempt/extra_dense.py`（一次性证据，**不是**常设门禁）。

## 8. `[UNVERIFIED]` 清单 + 反证条件（本包最可能出问题的地方，按危险度排）

1. **`Cast` 的运行期偏移作 `dst` —— 本包唯一"本仓没有先例"的机制。** `Cast(sk.u1[t], gall[done], …)`
   里的 `t`/`done` 都是运行期值。先例只有 `v719-tabdouble` L1151 的 `Adds(ixi[L], …)`（同形，但那是 `Adds`）。
   **反证条件**：真机 c3 若 WA / 结果错位，第一个怀疑这里；次级怀疑是 `sk.u1` 作为 `LocalTensor<int64_t>` 的
   整张视图 vs 偏移子视图的类型合法性（`Cast` 的 dst 类型必须是 `LocalTensor<int64_t>`，本包用的是**整张视图 + 偏移**）。
2. **`Adds` 之后只有 `PipeBarrier<PIPE_V>()` 就标量读 `gall.GetValue(r)`。** 规格逐字要求如此，
   但**标量读向量结果是 `V→S` 依赖**，父包在同类点位（chunk 头 `Duplicate` 之后）用的是
   `SetFlag/WaitFlag<HardEvent::V_S>(0)`。`PipeBarrier<PIPE_V>` 是否足以覆盖 V→S，本地 shim **不建模同步**
   ⇒ 门禁对此**零信息**。**反证条件**：真机出现"`u1` 槽里是脏值/上一查询的值"或间歇性错位（同一输入两次跑结果不同）。
3. **`Duplicate(qi32, (int32_t)qi, m4)` 的 `m4` 不是 32 B 的整数倍时**（`m4 ∈ {4,8,…}` 元素 ⇒ `m4*4 B ∈ {16,32,…}`）：
   `m4` 恒为 4 的倍数 ⇒ ≥16 B，但 `m4 = 4` 时只有 16 B，**不足一个 32 B 写粒度**。
   规格只论证了 `t*8 % 32 == 0`（落点），没有论证 `Duplicate`/`Cast` 的**长度**是否必须 ≥32 B。
   AGENTS §4 第 1 条说的是「按 32 B 落盘、不按 `calCount` 截断 ⇒ 步长与基址要对齐」；
   本包长度取 4 的倍数时，硬件会按 32 B 落 ⇒ **可能覆写 `[cntq+m4, cntq+m4+4)` 这 4 个槽**。
   ⚠️ 这 4 个槽里：`u0`/`u1` 是**同一 chunk 的同一行之后**，而下一轮 `cntq` 会接着往后写（要么写命中，要么留铺底 `-1`）
   ⇒ 若下一轮不写那段，被覆的槽就变成"上一轮的残值"而不是 `-1`。**这是我认为第二可能 WA 的点**，
   但**规格没写、我也没加代码**（规格明令「没写的**不许**自己加」）⇒ 原样记录，交给 lead 决定要不要加 `m4 >= 8` 的门。
   反证条件：真机结果里出现"某查询末尾若干槽是另一个查询的 `(qi, g)` 对"或"空槽既不是 `-1` 也不是命中"。
4. **本包性能一个数字都没测**（`[UNVERIFIED]` 覆盖全部性能陈述）。 上面 §6 的 `+1.2~+1.7` 全部是规格的预登记算式，`[UNVERIFIED]`。
5. **覆盖率的诚实边界**：A 趟 11/37、B 趟 20/37 的 `rowOK` 覆盖率意味着 ——
   **本地七道门禁对"新写端"的证明力只覆盖了 2~4 个用例 + 24 条补充用例**；
   其余用例即便全绿，检验的也是父包路径。这是本包交付时最重要的一条免责声明。

## 9. 反证条件（预登记之外的"整体作废"条件）

- `c4`/`c5` 任一变动 > 2% ⇒ 路由判错（它们走 cells 臂，本包不该碰）⇒ 整包作废。
- `c2`/`c8` 任一变动 > 2% ⇒ `a.seg` 门没生效 ⇒ 整包作废。
- `c3 > 60 µs` ⇒ 机制未兑现（退化成固定开销）⇒ 回滚。
- 任何一格 **WA / RE** ⇒ 先看 §8 第 1、2、3 条，不要先怀疑路由。
