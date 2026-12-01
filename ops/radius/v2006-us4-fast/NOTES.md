# v2006-us4-fast —— µs 四格的机身改写（y 批量 DMA / batchMask 解锁 / ignSame 整批 / D=2 GatherMask）

> **sid：未发**（本包从未上过判题机；本文所有时间数字一律 `[UNVERIFIED]`，仿真只证语义、不证性能）。
> 血统：`v2000-c6-tb8`（父包，本文所有"父包"即指它）→ 本包。**只改 1 个文件**：`op_kernel/radius.cpp`，
> 且**只改 1 个函数** `RadiusSmallDirect`（L2310 起，`#ifdef RADIUS_HAVE_VEC` 区内）。`op_host/radius.cpp`、
> `radius_tiling.h`、`tiling_key_radius.h` **逐字节未动**（md5 见 §1）。

---

## 1. 血统与 md5

| 文件 | 字节 | md5(12) | 相对父包 |
|---|---|---|---|
| `op_kernel/radius.cpp` | 272 178 | `762d7e5ec6e5` | **唯一改动**（+212/-? 行，`_prefire_check.py` 报"新增/改动 212 行"） |
| `op_host/radius.cpp` | 13 440 | `c281f275527b` | 逐字节同父包 |
| `op_kernel/radius_tiling.h` | 1 562 | `1036a1500402` | 逐字节同父包 |
| `op_kernel/tiling_key_radius.h` | 1 146 | `c34c69a6ddb6` | 逐字节同父包 |

四个上传文件合计 **288 326 B < 390 KB**；四个文件 `\r\n == 0`（LF-only）；`workspace` 仍 = 0（host 未动）。

> 父包 md5（复核用）：`op_kernel/radius.cpp` = 见 `_prefire_check.py --parent=` 的差分口径；本包与该父包
> **只有 `RadiusSmallDirect` 内部**不同，差分 212 行全部落在 L2310–L2954 与 L4045–L4135 的注释块。

---

## 2. 唯一变量（4 个动作，逐条给"哪一行 + 为什么不能拆"）

一句话：**四个动作改的是同一件事的四个面 ——「µs 四格（c1/c2/c7/c8）的机身太贵，因为每查询要付 O(nq) 次
GM 标量读、O(nq) 次 `CompareScalar`、`D=2` 还要 2 次 `Gather`」**。任一动作单独发都只能吃到自己那一格的一部分，
而它们的**共同前提**是同一个 `as = align256(al)` 段步长（见 2.2），所以必须同包发、但**逐条可 A/B 复位**：

| # | 动作 | 位置 | 换掉了什么 | 为什么不能拆 |
|---|---|---|---|---|
| 1 | `y` 批量 DMA 进 UB | L2440–2450（声明）、L2600–2645（DMA）、L2744–2766（读取） | `nq*D` 次 GM 标量读（**73 cyc/次**）→ 1 次 `DataCopyPad` + `nq*D` 次 UB 标量读（**7.4 cyc/次**） | 没有 2.2 的 `as` 就没法保证 UB 段与查询一一对应；没有 4 的 `rawYu` 复用就没有零新增 UB 的落点 |
| 2 | `batchMask` 解锁到**全部 `al % 64 == 0`** | L2723–2730（`Tb`）、L2798–2803（整批 `CompareScalar`）、L2819（`mOff`） | `nq` 次 `CompareScalar` → `ceil(nq/Tb)` 次（**掩码字扫描 15.5 cyc/次**） | 父包的整批门是 `(al & 255) == 0`，在 c1/c7 的 `al = 448` 上**恒假** ⇒ 父包这套机器**一次没跑过**（见 §3）；解它的钥匙正是 2.2 |
| 3 | `ignSame` 毒化整批一次 | L2783–2796 | `2*nq` 道 `PipeBarrier<PIPE_ALL>` → **2 道/批**（每核 −700 道，实测计数见 §5） | 父包因为"要逐查询 S→V→S"才关掉整批；不解这条，动作 2 在 `ignore_same` 形状上就没法开 |
| 4 | `D=2` 的**解交错**换 `GatherMask` | L2550–2575 | 2 次 `Gather`（字节偏移表 `ix` 的读方）→ 2 次 `Duplicate` 常量掩码 + 2 次 `GatherMask` | 与 1、2 同域（都把"逐 lane 串行"换成"整段向量"）；**`D=3` 一行不动** |

### 2.1 动作 1：`y` 批量 DMA（L2600–2645）

```text
父包（逐查询，D 次）:  RadiusLoadPoint<DD,FP16>(a.y, qs0+q0+t, ...)   // 每次 GM 标量读 ≈ 73 cyc
本包（每核 1 次）:     DataCopyPad(rawY/rawYu, gy, ycp, padY)          // blockCount=1, blockLen=nq*D*esz
                       然后 nq*D 次 rawY/rawYu.GetValue(lane)          // UB 标量读 ≈ 7.4 cyc
```

* **为什么用 `uint16_t` 而不是 `half`**：本地 shim 的 `DataCopyPadExtParams<T>` 里有
  `T paddingValue = (T)0;`，而桩里的 `half` 是**不带构造函数的 POD** ⇒ `DataCopyPadExtParams<half>`
  **编译不过**（真实报错：`no matching function for call to 'AscendC::half::half(int)'`）。
  改走 `LocalTensor<uint16_t>` + `GlobalTensor<uint16_t>` + `DataCopyPadExtParams<uint16_t>` 之后，
  解码用**出厂的** `RadiusHalf2Float(uint16_t)`（L111；`RadiusLoadPoint` 自己就在 L323–324 用它）
  ⇒ 与大包标量链**逐位相同**，不是"我另写了一个半精度解码"。
* **板卡依据的成色**：这个形态抄的是 `ops/radius/v1975-all8-breakthrough` L2343/L2368-2373，但
  **v1975 的 `NOTES.md` 明写 `sid = 未发`** ⇒ 它的 y-DMA **没有判题机读数**，不能写"已判题实证"。
  真机上只有 `LocalTensor<uint16_t>::GetValue` 本身有读数（`v800~v998` 用过）。
  ⇒ 本条标 **`[UNVERIFIED-真机]`**：语义已被本地 golden 逐位证实，性能是模型账。
* **长度是精确字节**（`blockLen = nq*D*esz`，不向上取 32 B）：`DataCopyPad` 允许非 32 B 长度
  （它本来就是干这个的），且搬运源是 GM `a.y + qs0*D`，基址不要求 32 B 对齐。
  父包的 `DataCopyPad` 落盘侧同理（`prefire` 的 A1/A2 只查"常量长度/字面量 % 8"）。
* **`yb` 必须带 `q0`**（本次本地门禁抓到的**真 bug**，值得留档）：
  DMA 搬的是本核 `[qs0*D, qs1*D)` 这**一整段**，buffer 第 0 lane 是本核第一条查询
  ⇒ 全核 lane 序号 = `(q0 + t) * D`。第一版写成 `t * D`（批内序号），于是
  **第 2 批起的查询读到的是第 1 批第 0 条的 y** ⇒ `ign`(nq≈13) 整行点号全错、
  176/256 个查询的 4090/8192 个槽不一致。`c1like`/`c8like`（`nq <= Tb`，只有一批）**发现不了**它
  —— 这正是"本地五门全绿 ≠ 机制被覆盖"的又一例（AGENTS §9 ⑳）。

### 2.2 段步长 `as = align256(al)`（L2723 之前）

父包只有 `al % 256 == 0` 才敢整批，因为掩码读地址要按 `as/8` 字节偏移（`as` 的倍数必须是 32 B）。
本包把"段长 `al`"与"段步长 `as = align256(al)`"拆开：

* 末段 `[al, as)` 是**填充 lane**：`Adds` 只写 `[0, al)`，其余车道留着上一次的残值（含 inf/nan），
  它们的掩码位**永远不被读**（`GatherMask` 只读 `nvu = n` 个 bit，且 `n <= al`）。
* `as % 256 == 0` ⇒ `t*as` 是 256 的倍数 ⇒ `t*as/8` 恒为 32 B 倍数 ⇒ `mk8U[mOff]` 合法。
* 容量：`Tb = min(4, 4096/as)` ⇒ `Tb*as <= 4096`（`d2`/`tt` 各 16 KB、`oMK` 512 B 的硬界），
  与 PLAN 的 `B* = sqrt(926·c)` 无关 —— 这是**容量**，不是计价交点（AGENTS §0.7 ⑨(a)）。

### 2.3 `ignSame` 的等价性

毒化的 lane 是 `d2[t*as + qi]`，`qi = qs0 + q0 + t`。毒化是**逐 lane 的标量写**，与"哪条查询先算"无关
⇒ 一批里先算完 `rem` 条距离、再一次性毒 `rem` 个 lane、再 1 次整批比较，与父包"每条算完就毒该条"
**逐位等价**。屏障从 `2*nq` 降到 `2*ceil(nq/Tb)`。

---

## 3. 为什么不是已封方向（逐条对 AGENTS 的"已闭线"）

| 已封的东西 | 本包碰了没有 |
|---|---|
| `v1992`：`D=3` 用 `GatherMask` 解交错 ⇒ c1/c7 **+0.5~1.0 µs** | **没有**。`D=3` 支（L2580–2598）**逐字节保留父包的 `pf/pfl Duplicate` + 3 条 `Gather`**。本探针实测 `gath` 在 D=3 两格**与父包完全相同（60）**，D=2 两格才是 40→0。 |
| `v1998`：`blockDim` 20→12 ⇒ 四格全慢 | **没有**。`op_host/radius.cpp` 逐字节未动。 |
| §0.5 第 1 条：造表向量化（`Muls<int32>` / `int↔float Cast` / `ArithProgression` / `CreateVecIndex`） | **没有**。本包**一条造表 op 都没加**（恒等表 `ixf` 是父包就有的 float `Adds` 链）。 |
| §0.5 第 3 条：`PipeBarrier<PIPE_ALL>` → flags / 减数量 | 动作 3 **是减数量**（`2*nq` → 2/批），不是"换原语"；且每条 ≈**1.04 cycle**，本包省的是 **700 道/核**（`ign` 格），真实量级 ≈ 730 cycle ≈ **0.49 µs `[UNVERIFIED]`**。 |
| §0.5 第 4 条：写端攒批 / 空槽预填 | **没有**。落盘路径（2 条 bulk `Cast` + 2 条 `DataCopyPad`）逐字节同父包。 |
| §0.5 第 2 条：发射侧（`AIV_ONLY`、`KERNEL_TASK_TYPE`） | **没有**。`tiling_key_radius.h` 未动。 |

---

## 4. UB 预算：**零新增字节**

`uEnd = oPK32 + 4096 = 148 096 B = 144.6 KB`，`static_assert(uEnd <= 188u*1024u)`（L2429-2430）**未改**。

新用的两块 buffer 全是**父包布局里已有、且在本点已死**的槽：

| 视图 | 基址 | 长度 | 为什么已死 |
|---|---|---|---|
| `rawY`（float） | `oRAW`（24 KB，`raw`） | `YN=384` float = 1 536 B | 3 条 `Gather` / 2 条 `GatherMask` 解交错之后 `raw` 不再被读 |
| `rawYu`（uint16） | `oRAWH`（12 KB，`rawH`） | `YN=384` ⇒ 768 B | fp16 `Cast` 之后 `rawH` 不再被读 |

`static_assert(YN*4 <= 24576)` / `static_assert(YN*2 <= 12288)` 两条闸守着不越界；
`YN = 384` 的依据：入口闸 `n <= 2048`、`k <= 64`，而本函数每个核最多 `nq <= 16` 条查询、`D <= 3`
⇒ `nq*D <= 48`，`YN=384` 留 8 倍余量（`yUb` 在 `ynd > YN` 时**自动退回父包的标量读路**，不改语义）。

---

## 5. 证据（本地，**只证语义与机制，不证性能**）

### 5.1 常设门禁

| 门 | 结果 |
|---|---|
| `python -B build\_prefire_check.py ops\radius\v2006-us4-fast --parent=ops\radius\v2000-c6-tb8` | **PASS（可发）**，0 err / **4 warn**，差分 212 行 |
| `python -B build\_suite_vec.py v2006-us4-fast` | **PASS（0 个用例不一致 / 共 29）** |

**4 条 WARN 全是 B2「新 flag 编号」**：L2620/2621 `V_MTE2(0)`、L2641/2642 `MTE2_V(0)`。
它们都是**紧贴着的 Set/Wait 对**（编号 0 立即被同一个 Wait 消耗，父包 L2533-2534 就是同一形态），
且桩里 flag 编号不共享状态 ⇒ 不冲突。检查器按"父包里没出现过这个编号"报 WARN，属**误报**。

### 5.2 机制门禁（**新增**，`build\v2006_us4\test_v2006.py`，7 用例 / `bn=20`）

`_suite_vec.py` 走的是 `build/research/2dtile/drv.cpp`，它调 `RadiusRunRange<DD,FP16>(a)` ——
模板第三参 `SMALL_US` 取默认 **false** ⇒ `if constexpr (SMALL_US)` 里的 `RadiusSmallDirect`
**一次都不实例化**。⇒ **29/29 全绿对本包 4 个动作是零覆盖**（AGENTS §9 ⑳）。
为此另建 `build/v2006_us4/`（新目录，**不改** `build/` 既有脚本）：

* `drv_small.cpp`：逐字复刻 `radius()` 快路（L4045–4135）的 `qa` 外扩 / `kAli` / 容量闸 / `ze`，
  调 `RadiusSmallDirect<DD,FP16>(fa, q0, q1, 0, ze, 0, ze, true)`；`o0` 自己抬到 **64 B 对齐**
  （真机 `out` 是 512 B 对齐的 GM，本地 `std::vector` 只给 8/16 B —— 不抬会让**所有核 decline**，
  第一版就这样假绿成 `ok=0`）；
* `test_v2006.py`：三列同源对拍 + **一份独立 Python golden**（`tools/radius_ref.py::golden`）。
  * A = 本包**不定义** `RADIUS_HAVE_VEC`（出厂标量链，**不**经过本函数）
  * B = 本包定义宏（走本包的 4 个动作）
  * P = 父包 `v2000-c6-tb8` 定义宏（对照列，量化"每秒省了几次什么"）
  * G = `REF.golden(c, {'excl':'attr','beyond':'full'})` —— **题面契约 oracle**，不是任何一列的自比
* **为什么 golden 在这里是精确的**：用例坐标都是 0.5 的整数倍 ⇒ 平方是 0.25 的整数倍，
  `D<=3` 之和最大 `3*200²=120000 = 0.25*480000 < 2²³` ⇒ fp32 下**每一步都无舍入**，
  与求和顺序无关 ⇒ 与内核的 `Adds/Mul/Add` 链**逐位可比**（`r=6.0` 的 `36.0` 也精确）。
* **`beyond='full'` 不是随手挑的**：拿 A 列（未改动的出厂链）去试四种 cell，只有
  `beyond ∈ {'full','clamp_last'}` 能让 `bx=1,by>1` 两格逐位吻合（`beyond='empty'` 差 4 / 8 槽），
  而 `radius_ref.py` L151-153 明写「`by>bx` 时那些没有 x 伙伴的查询按**单批全扫**回答（TP1 路径）」
  —— 正是本内核的行为（`bx==1` 时每查询扫全部 `n` 点）。

| 用例（`bn=20`） | 形状 | B vs golden | A/P vs golden | 机制计数（B ← P） |
|---|---|---|---|---|
| `c1like-448-75-d3-k32` | n448/m75/D3/f32/k32 | **OK** | OK / OK | `cmp 20←75`、`dc +20`、`bar 725←815`、**`gath 60←60`** |
| `c7like-448-75-d3-k32-f16` | 同上 fp16 | **OK** | OK / OK | `cmp 20←75`、`dc +20`、`bar 745←835`、`gath 60←60` |
| `c8like-192-40-d2-k16-f16` | n192/m40/D2/f16/k16/by4 | **OK** | OK / OK | `cmp 20←40`、`dc +20`、**`gath 0←40`**、`gmsk 80←40` |
| `c8k13-192-64-d2-k13-f16` | k=13（`k%8!=0` 支） | **OK** | OK / OK | `cmp 16←64`、`dc +8`、`gath 0←16`、`ok=8 empty=12 Σnq=64=m` |
| `ign-256-d3-k32` | n=m=256，ign+sama，half=20 | **OK** | OK / OK | `cmp 76←256`、**`bar 1848←2548`（−700）**、`dc +20` |
| `big-1088-200-d2-k32` | n1088/m200/D2/f32/k32（`Tb=3`，4 批/核） | **OK** | OK / OK | `cmp 80←200`、`gath 0←40`、`bar 1420←1600` |
| `gate-bx2-448-75-d3-k32` | **bx=2（c2 形态）** | **OK** | OK / OK | **`ok=0`、`Σnq=0`、144 项计数与父包逐项相同** |

⇒ 结论：① 4 个动作**都真的执行了**（不是"编译进去了但没跑"）；② `D=3` 的解交错**没被动**
（`gath` 与父包相等）；③ **c2 形态（`bx>1`）结构性进不了快路**，与父包逐项同（`ok=0`）；
④ 所有格与题面契约逐位一致。

`RESULT: PASS (0 条用例不合格 / 共 7)`。

---

## 6. 预期增益（`[UNVERIFIED]`，模型账 + 判题机价目表）

价目表（真机校准过的常数，不是本节发明）：GM 标量读 **73 cyc**、UB 标量访问 **7.4 cyc**、
掩码字扫描 **15.5 cyc**、一道 `PipeBarrier<PIPE_ALL>` **≈1.04 cyc**（AGENTS §0.7 第 5 条）。

**c1（n=448, m=75, D=3, fp32, 20 核 ⇒ 每核 nq=4/3）：**

| 项 | 父包 | 本包 | 差 |
|---|---|---|---|
| y 取点 | `3.75*3 = 11.25` 次 GM@73 ≈ **821** | 1 次 DMA + `11.25` 次 UB@7.4 ≈ **84** | **−737** |
| 掩码 | `3.75` 次×(`al/64=7` + 15.5 + 2×1.04) ≈ **90** | 1 次×(7+15.5+2×1.04) ≈ **25** | ~**−65** |
| 合计 | | | **≈ −800 cyc/核** |

按 `f≈1.5 GHz` 折算 ≈ **−0.53 µs**；再叠加 `Gather`/`Adds` 发射数随整批下降的少量收益
（`vec` 985←1040，−5.3%）。⇒ **c1/c7 预期 `−0.5 ~ −0.9 µs`**。

**c8（D=2, fp16, n≤256）：** 解交错 2×`Gather` → 2×`GatherMask`：`Gather` 是逐 lane 索引读，
`GatherMask` 是整段掩码压缩（`v1996` 在 c3 上实测 **−4.2 µs**，同形态、40 核、大 n）。
c8 的 `nq ≈ 2`、`n ≤ 256` ⇒ 量级按比例缩：**`−0.3 ~ −0.6 µs`**。
另外 `cmp 40→20`、`gath 40→0`。

**c2：结构性不动**（`fastOK` 要求 `bx == 1`，c2 是 `bx > 1`；探针栅栏格 `ok=0` 逐项同父包）。

**均分灵敏度**（AGENTS §0.2 表：c1 0.056 / c7 0.056 / c8 0.069 均分 per 1%）：
若 c1 实测基线 ≈ 7.0 µs、c8 ≈ 5.0 µs，则 `−0.6 µs`(c1)/`−0.9`(c7) = 8.6%/12.9%、
`−0.4 µs`(c8) = 8% ⇒ 约 **+0.5 / +0.7 / +0.55 均分**。**⚠️ 这是斜率外推，只许看量级**；
报账时按"两端各算一遍分再相减"，不拿斜率乘跨度（AGENTS §0.7 ⑨(b)）。

### 预登记判据（发炮前写死，不接受事后解释）

1. **必须 8/8 Pass**，且 `prec` 一致；任何一格 WA/RE ⇒ 视为本包失败，不回滚也不重发（先查退化分支）。
2. **兑现判据**：`c1 ≤ 基线−0.5 µs` **且** `c7 ≤ 基线−0.5 µs` **且** `c8 ≤ 基线−0.3 µs`，
   且 `c2` 相对基线在 `±0.18 µs` 噪声内（c2 是窗口计，AGENTS §0.6）。
3. **反证条件（预先写死，命中就判本包负）**：
   * `c1`/`c7` **变慢 ≥ 0.2 µs** ⇒ y-DMA 的 `MTE2→V` 等待在本拓扑下比 73 cyc 的标量读更贵
     （或 `DataCopyPad` 的启动税 > 批量收益）⇒ 动作 1 单独回滚；
   * `c8` **变慢 ≥ 0.2 µs** ⇒ `GatherMask` 在这个 `n` 档不比 `Gather` 便宜 ⇒ 动作 4 单独回滚；
   * `c2` 掉出噪声带（`> +0.4 µs`）⇒ 说明快路门口被我不认识的形状吃到了，**整包不能发**。
4. 四格任何一格 `+2 µs` 级退化 ⇒ 优先怀疑"死批量机器复活"（`v1998` 的教训）或 UB 布局整体移位。

---

## 7. 已知风险 / `[UNVERIFIED]` 清单

1. **`[UNVERIFIED-真机]` y 批量 DMA 的形态**（`DataCopyPad` GM→UB、`blockLen` 非 32 B 倍数、基址非 32 B 对齐）：
   语义已被 golden 逐位证实，**性能与"真机不炸"都没读数**。本地 shim **不建模 32 B 写粒度**，
   也不建模 MTE2/V 的真实流水。反证条件见 §6 的第 3 条。
2. **`[UNVERIFIED]` 全部时间数字**：本机**无 NPU / 无 CANN**，`_devlab.py ping` 恒坏。
3. **`[UNVERIFIED]` 判题形状的 `m`**：`m(c1)=75` 来自第 131 炮反解，`m(c2/c8) > 20` 但**具体值未知**
   （AGENTS §0.3 ④ 已作废"每核 1 条查询"的旧说法）⇒ 若 `m(c8)` 远大于 40，`Tb` 的批数会变多，
   但**语义与容量闸与 `m` 无关**（只影响摊薄）。
4. **`KernelTaskType` 未设**：本包不动 `tiling_key_radius.h`（§0.5 第 2 条已闭）。
5. **`_suite_vec.py` 的 29 用例对 `SMALL_US` 零覆盖** —— 见 §5.2，这是本包自带探针存在的理由。
   该探针**不是常设门禁**（不进台账），新目录 `build/v2006_us4/` 下三个文件：
   `drv_small.cpp`、`test_v2006.py`、以及跑完留下的 `_*.exe`/`*.txt` 中间物。
6. **`RadiusHalf2Float` 的位精确性**：与 `RadiusLoadPoint` 同入口（L111），故与出厂链逐位一致；
   但 `RadiusHalf2Float` 若真机上是"软件展开"（多条标量 op），则 UB 路相对 GM 路的**比例**会变
   —— 不影响正确性，只影响 §6 的折算。

---

## 8. 复核命令（逐条可复现）

```text
python -B build\_prefire_check.py ops\radius\v2006-us4-fast --parent=ops\radius\v2000-c6-tb8   # PASS 0err/4warn
python -B build\_suite_vec.py v2006-us4-fast                                                    # PASS 29/29
python -X utf8 -B build\v2006_us4\test_v2006.py                                                 # PASS 7/7（机制）
```

只上传 4 个文件（`op_host/radius.cpp`、`op_kernel/radius.cpp`、`radius_tiling.h`、`tiling_key_radius.h`），
**`NOTES.md` 与 `build/v2006_us4/**` 不上传**。
