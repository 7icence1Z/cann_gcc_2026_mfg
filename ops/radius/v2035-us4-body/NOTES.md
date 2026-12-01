# v2035-us4-body —— µs 四格：让 `bx > 1 ∧ by > 1`（c2）真正进零 V→S 的 `RadiusSmallDirect`

> **本包唯一机制：把"多 x 批扫描序"从"旋转下标表"改成"旋转点数据本身"**，
> 于是 c2（`bx > 1 ∧ by > 1`）第一次能在 **不建任何索引表** 的前提下进入 `RadiusSmallDirect`
> （零 V→S、批处理 `d2/CompareScalar`）那条机身。
> **未发炮**（sid 记"未发"）。本文件所有时间/收益一律 `[UNVERIFIED]`。
> 血统：`ops/radius/v2032b-csr-sortpool-fix/`（8/8 Pass，均分 37.89，sid `6b0c38fe85ad43bbe057f254`）。

---

## 1. 血统与体积（4 个上传文件）

| 文件 | 父包 `v2032b-csr-sortpool-fix` | 本包 `v2035-us4-body` |
|---|---|---|
| `op_host/radius.cpp` | 18 571 B，md5 `7183ffb1ed4a` | 18 571 B，md5 `7183ffb1ed4a`（**逐字节同**） |
| `op_kernel/radius.cpp` | 358 790 B，md5 `e4fa67793daa` | **361 320 B，md5 `b2d2f2c00199`**（唯一改动） |
| `op_kernel/radius_tiling.h` | 1 562 B，md5 `1036a1500402` | 1 562 B，md5 `1036a1500402`（同） |
| `op_kernel/tiling_key_radius.h` | 3 430 B，md5 `afada4ae46bf` | 3 430 B，md5 `afada4ae46bf`（同） |
| **合计** | 382 353 B | **384 883 B**（门槛 385 000 ⇒ 余量 **117 B**） |

`op_kernel/radius.cpp`：`\r\n == 0`（LF-only），5 554 行（父 5 488；`difflib` 计 **+151 / −85**），
父包全部 4 个文件 `\r\n == 0` 亦已复核。**`op_host` / `*_tiling.h` / `tiling_key_*.h` 一个字节都没动**
⇒ 核数 `blockDim`、`us_cap = 20`、`ASCENDC_TPL_*`（含 `AIV_ONLY` 相关宏）全部原样：
**本包不碰核数、不碰 `AIV_ONLY`**（用户明令）。

---

## 2. 唯一变量（一个机制，三个子件；不能拆的理由见 §2.4）

### 2.1 机制一句话

`a.seg == true`（多 x 批）时，golden 的扫描序不是 `0,1,…,n-1`，而是对第 `b` 批的查询用
`rb = px[min(b, bx-1)]` 做一次**环序起点旋转**：先扫 `[rb, n)`，再扫 `[0, rb)`
（= `RadiusGridScan` 里的 `n0 = rb & ~msk` / `head = rb - n0`，判题 8/8 验证过的顺序）。
v2022/v2024/v2027 试图用**下标表**表达这个旋转（`ixT` 字节偏移表 + `Gather`），
真机 c2 **Wrong Answer，`prec = 0.81875`**（错位/负偏移视角的下标映射写错）。
本包改为**旋转点数据本身**：两段连续 `DataCopy` 把 `x` 重排成环序，之后**所有既有代码（`RadiusSmallDirect`）
一行不改地按 `0..n-1` 顺序扫描**，扫描序天然正确 ⇒ 不引入任何下标映射。

### 2.2 子件 ①：环序前导 + 数据旋转 + 缝毒化 + 恒等表修正（`RadiusSmallDirect` 内）

| 位置（本包行号） | 内容 |
|---|---|
| L2762–2765 | 签名末两参 `bool entryFull = false, int64_t rbRot = -1`（新参，默认值保证**旧调用点零行为变化**） |
| L2965–2985 | `rot = (rbRot > 0) && (DD == 2) && !FP16`；`rbR = (rot && rbRot < n) ? rbRot : 0`；`nSufR = n - rbR`；`gapR` = 后缀段尾到 8 槽对齐的填充槽数；`nvu = nSufR + gapR/DD + rbR`（**环序虚拟长度**）；`al = ⌈nvu/64⌉·64` |
| L3005–3018 | 点 DMA 分两段：`DataCopy(raw, gx[rbR*DD], sa8)` + `DataCopy(raw[sa8], gx, pb8)`，`sa8/pb8` 均为 8 float 的倍数 ⇒ 保留 `raw` 的 `0x5555`…/`0xAAAA`… 交错奇偶性，`DD == 2` 的解交错（两次 `GatherMask`）**逐字不动** |
| L3140–3146 | 缝毒化：`[nSufR, nSufR + gapR/DD)` 这批"垃圾 lane"写 `GRID_FAR = 1e30` ⇒ `d2 <= r²` 恒假 ⇒ 永不命中、永不占 K 槽 |
| L3085–3103 | `ixf`（`Gather` 用的 float 恒等下标表）修正：后缀段整体 `+rbR`（`Adds` 向量 + 标量尾），前缀段 `-(pL)` 归零 ⇒ `Gather(ixf)` 取到的仍是"环序下标" |
| L3283–3292 | `ignSame` 重映射：第 `qi` 个查询点在环序里的位置是 `pp = qi - rbR`（`< 0` 再加 `nvu`）；原代码把"自比较"毒在 `t*asw + qi`，现改为 `t*asw + pp` |

### 2.3 子件 ②③④：调用侧（新臂 + 接线 + `k % 8 != 0` 的落盘）

| 位置 | 内容 |
|---|---|
| L3480–3516 | **新增** `template <int DD, bool FP16> RadiusSmallDirectSeg(...)`：按 `a.py` 二分（与 `RadiusRunSegVec` 逐字同式）枚举本核涉及的 y 批；每批取 `xb = min(b, bx-1)`、`rb = px[xb]`；把 `[qlo,qhi)` 按 `cap` 条切块，逐块以 `entryFull = true`、`rbRot = rb` 调 `RadiusSmallDirect` |
| L2841–2847 | **`kk8 != kk` 且 64 B 接缝前提不成立时不再 decline**，改为置 `rowW`（见子件 ④）。父包此处是 `return false` |
| L3384–3405 | **新增落盘分支 ③ `rowW`**：`Cast(int64)` 两条 + 逐查询 `DataCopyPad`（每行只取前 `kk` 槽、长度 `kk*8` B、GM 基址无需对齐、**不越写**）⇒ 窗口起点 `qs0` 不再需要 `qs0*kk % 8 == 0` |
| L4128–4136 | 接线：`if constexpr (SMALL_US)` 块里在既有 `RadiusSmallDirect(...)` 之后加一行新臂调用，命中即 `return`；未命中**自然回落**到既有链路（`RadiusRunSegVec` → `RadiusGridScan`） |

### 2.4 为什么不能拆成多发

子件 ①②③④ 单拆任何一件都**不产生任何机器码执行**：①的环序前导没有调用者永远不会带 `rbRot > 0`；
②③没有 `RadiusSmallDirectSeg` 就永远不被触发；④没有 `rbRot` 就用不到新落盘分支。
它们共同定义**一个**可执行路径（"多批 + 环序 + 零 V→S"），拆开发等于把同一个机制切成三份无效代码。
因此本包按"一个机制"计唯一变量，但**逐件**在 §5 给出 fail-closed 论证。

---

## 3. 为什么不是已封方向（逐条对照 AGENTS §0.5 / §0.8）

| 已闭方向 | 本包为什么不是它 |
|---|---|
| `AIV_ONLY`（v2033b 全负） | **没碰** `tiling_key_radius.h`（md5 与父包逐字节同） |
| 降核数（`us_cap = 10`，E3 负） | **没碰** host（md5 逐字节同）⇒ 核数仍 `min(AIV, m)` 且被 `wide_axis` 钳到 20 |
| 造表向量化 / `int32` 向量算术族 | 本包**不建表**：没有 `ixT`、没有 `Gather` 字节偏移表；`ixf` 是**父包已有**的恒等表，只加了 `Adds` 修正 |
| `ixT`/`ixF` 下标表旋转（v2022/24/27 WA） | 那是**下标**旋转；本包旋转**点数据**，扫描序由数据顺序保证，没有下标映射可写错 |
| 块级 AABB 预筛 / 1-D F2 桶 / 标量 qgrid | 都不涉及：本包不做任何空间剪枝 |
| `NB` 4096 / `segGate` / `QM` | 常量全同父包 |
| 写端攒批（burst sink）/ 空槽预填 | 本包的落盘是**逐查询精确长度** `DataCopyPad`（子件 ④），是"对齐前提兜底"，不是攒批机制 |
| DD=3 解交错改 `GatherMask`（v1987/92 负） | `DD == 3` 的解交错一个字节没动；新臂 `if constexpr (DD != 2 || FP16) return false` |
| FMA 融进 `d2` / fp16 打包 | 没碰 |

---

## 4. 语义等价证明

记号：本核负责的查询窗口 `[qs0, qs1)`，其中落在第 `b` 批的部分是 `[qlo, qhi)`；
`rb = px[min(b, bx-1)]`；`n` = 点数。

1. **扫描序等价**。标量链（`_suite_seg.py` 的 A 列 = 权威口径）对第 `b` 批的查询执行两次扫描：
   `for j in [xb, n)` 然后 `for j in [0, xb)`。本包构造的环序数组是
   `A[rb], A[rb+1], …, A[n-1], gap(毒化), A[0], A[1], …, A[rb-1]`
   ⇒ 按 `0..n-1` 顺序扫它，等价于先扫 `[rb,n)` 再扫 `[0,rb)`，中间只多了 `gap` 个
   `GRID_FAR` 的假点（`d2 = 1e60 > r²` 必假，且 `ignSame` 毒化覆盖不到它们）⇒ **命中集与顺序逐位相同**。
   `gap` 的长度与位置只影响加载，不影响结果（`GRID_FAR` 保证）。
2. **lane ↔ 点号映射**。虚拟数组第 `L` 个 lane 装的点号是
   `L < nSufR ? rb+L : (L < nSufR+g ? 垃圾 : L-(nSufR+g))`，`g = gapR/DD`（`DD == 2`）。
   于是 `ixf`（`Gather` 后写回输出时用的点号来源）必须给出**同一个**点号，这正是子件 ① 的
   `ixf` 修正（后缀 `+rbR`、前缀 `-pL`）。若两者不一致，输出下标会整体错位 —— 这也正是 v2022 的反面教材。
3. **首 K 截断顺序**。题面是"按扫描序 first-K 截断"（不是最近 K）。`RadiusSmallDirect` 内部用
   `CompareScalar` 生成掩码 + `GatherMask` 压实，压实顺序 = lane 顺序 = 本包构造的环序
   ⇒ 截断顺序与标量链相同。**新臂没有重排 lane**，只是改变了 lane 里装的是哪个点。
4. **写回**。写回槽位仍是 `[qs0*kk, qs1*kk)`（绝对槽号，父包算法不变）；子件 ④ 的逐查询
   `DataCopyPad` 长度恰为 `kk` 槽、基址恰为 `(row*kk)*8` ⇒ 与本核窗口外的字节**零重叠**，
   也不越行。空槽仍是 `(-1,-1)`（父包魔数链 `-1` 填充逻辑未改）⇒ `(-1,-1)` 契约不变。
5. **`ignSame`**。题面钉死"全局号 `j == i`"。环序下点 `qi` 位于 lane `pp`，所以毒化必须写在
   `d2[*, pp]` 上（子件 ① 最后一行）；若不改，毒化会打到别的点上（漏毒 + 误杀）⇒ 这正是
   §6 探针里 `us4-c2prof-ign-same-*` 会立刻炸的原因。
6. **批边界**。`[qlo, qhi)` 由 `a.py` 二分得到，与 `RadiusRunSegVec` 的同式代码逐字相同
   （同一 `lo/hi` 初值、同一 `mid = (lo+hi+1)>>1`、同一 `min(a.py[b+1], qs1)` 截断）
   ⇒ 分段边界与既有链路一致，不产生跨批配对。

---

## 5. fail-closed 闸表（**全部在任何字节写之前判完**）

新臂 `RadiusSmallDirectSeg`（L3480–3504）自身的闸：

| 闸 | 理由（不满足就 `return false`，调用方回落既有链路） |
|---|---|
| `if constexpr (DD != 2 || FP16) return false` | 环序只在 fp32/2D 上验证过；`DD == 3` 的环序取模表达未做，fp16 精度未验 |
| `!a.seg \|\| a.bx < 2 \|\| a.bx > 64 \|\| a.by < 1 \|\| qs1 <= qs0` | 只服务多批；`bx > 64` 超出 `px` 窗口语义假设；空窗口直接不干 |
| `a.n < 64 \|\| a.n > 2032` | 环序虚拟长度 `nvu ≤ n + 2·⌈rb/8⌉·8 ≤ 2035` ⇒ `al ≤ 2048 = NB`（UB 解交错缓冲上限）。**`n = 2048` 的用例（`us4-c2prof-sparse-b2-n2048-k17`）就是被这条挡下并回落的** |
| `kk <= 0 \|\| kk > 64` | `kk8 = ⌈kk/8⌉·8 ≤ 64` 是 `o0l/o1l`（各 1024 int64）与掩码 512 B 的容量前提 |
| `a.m >= 16777215` | 父包同一道闸：魔数链 `qi + 1` 要求 fp32 逐位精确（`< 2^24`） |
| `!(a.r > 0.0f) \|\| !(a.r2 <= 3.402823466e38f)` | 父包同一道闸：`r = 0`（整段 `(-1,-1)`）与 `r²` 溢出都不在本路径处理 |
| `cap < 1` | `cap = min(1024/kk, 16)`；`kk > 64` 时会是 0，但已被上一道闸挡掉（双保险） |

`RadiusSmallDirect` 内部既有的闸对环序调用仍然有效且**先于任何写**：
`nq <= 0`、`kk8==kk ? nq>16 : tot8>1024`（容量）、`fastW` 形态判定、32 B 基址闸、
以及本包新加的 `rowW`（见 §2.3）。环序本身的三条容量前提
（`pL + ⌈rb/8⌉·8 ≤ nvu + 7 < 2048`、`as ≤ 2048`、`Tb = min(4, 4096/as) ≥ 2`）在 `n ≤ 2032` 下由上表逐条守住。

**部分写也是安全的**：若某一块（`cap` 条）在内层被 decline，新臂立即 `return false`，
调用方整体回落到 `RadiusRunSegVec` ⇒ 该窗口的每一行会被**重写一遍**（同样的语义），不会留下半行。

---

## 6. 机制覆盖证据（**这是本包最重要的门禁**；AGENTS ⑳）

本机没有 NPU，只能证语义。但"69/69 全绿"在 `bn=1` 下可能只是"旧路自比旧路"，
所以另做了一次**反证探针**（`build/_v2035_probe.py`，跑完自动删临时包，**不碰本包**）：

- 做法：造一份临时副本，把新臂里唯一一处轮转量 `rb` 换成 `-1`（`rot = false` ⇒ 退化成恒等序 = 不旋转），
  用**同一套** 69 用例跑 `REF / B / T` 三列。
- 读数：**15 / 69 次对拍出现不一致**，且**逐个都是 c2 形状**：

| 用例 | `bn` | 探针不一致 |
|---|---|---|
| `seg:fullk-b2-n1025-k8` | 1 | ✓ |
| `us4-c2prof-dense-b2-n448-k17` | 1 / 20 / 40 | ✓ ×3 |
| `us4-c2prof-dense-b3-n1024-k25` | 1 / 20 / 40 | ✓ ×3 |
| `us4-c2prof-ign-same-b2-n512-k25` | 1 / 20 / 40 | ✓ ×3 |
| `us4-capedge-d2-n448-m40-k17` | 1 / 20 / 40 | ✓ ×3 |
| `us4-tiny-b2-n64-k17` | 1 / 20 | ✓ ×2 |

- 结论：**新臂在 `bx > 1 ∧ by > 1` 的 fp32/2D 用例上真的进了 `RadiusSmallDirect`**
  （若没进，换掉 `rb` 不可能改变任何输出）；同时**正式包（带正确 `rb`）与 REF 逐位相同**（69/69）。
- 诚实边界：`us4-c2prof-sparse-b2-n2048-k17`（`n = 2048`）**不在**这张表里 —— 它是被 `n ≤ 2032` 闸
  挡下回落的，属**预期行为**，不是覆盖。⇒ 若判题机 c2 的 `n > 2032`，本包对 c2 就是 no-op（§9 反证条件）。

---

## 7. 本地门禁读数

| 门 | 命令 | 读数 |
|---|---|---|
| 预检（父包差分 + 体例 + 体积 + CRLF + 禁用 API） | `python -X utf8 -B build/_prefire_check.py ops/radius/v2035-us4-body --parent=ops/radius/v2032b-csr-sortpool-fix` | `[WARN] 0 err / 4 warn` ⇒ **`RESULT: PASS（可发）`**；差分 151 行；4 条 WARN 全是子件 ④ 新增的 `V_MTE3(0)` / `MTE3_V(0)`（set/wait **紧邻成对、无交叠**，且与父包 ①② 用同一 id 的用法同构 ⇒ 无数值串扰） |
| host 语法（桩，不等于真头文件） | `python -X utf8 -B build/hostwin/host_syntax_check.py ops/radius/v2035-us4-body` | `[A 默认态] PASS` + `HOST SYNTAX PASS`；仅父包就有的 3 条 warning；B 态"开关行没找到，跳过"（**与父包同**） |
| us4 套件（69 次对拍） | `python -X utf8 -B build/v2035_us4_body/suite_us4_sort.py v2035-us4-body` | **`RESULT: PASS (0 / 69)`** |
| 同一套件跑父包（可比性对照） | `... suite_us4_sort.py v2032b-csr-sortpool-fix` | **`PASS (0 / 69)`** |
| 多批契约（13 用例 A/B 列） | `python -X utf8 -B build/v2035_us4_body/suite_seg_sort.py v2035-us4-body` | **`RESULT: PASS (0 / 13)`** |
| 同上跑父包 | `... suite_seg_sort.py v2032b-csr-sortpool-fix` | **`PASS (0 / 13)`** |
| 体积 / 换行 | 见 §1 | 384 883 B（余量 117 B）、4 文件 `\r\n == 0` |

### 7.1 ⚠️ 为什么上面两个套件是"本地克隆"而不是冻结脚本

冻结脚本 `build/us4_break5/_suite_us4.py` 与 `build/_suite_seg.py` 用的是
`build/research/2dtile/shim2dt.h`，该 shim **不含 `Sort32` / `MrgSort` / `MrgSortSrcList`**，
而 v2032b 血统的 `SMALL_US == false` 实例（B 列）会实例化 CSR 排序池 ⇒
**在父包上就会 `error: 'Sort32' was not declared in this scope`**（已在本包复现一次，属既有断裂，
与本包改动无关）。因此本包用**新建**的克隆脚本（不改任何冻结文件）：

- `build/v2035_us4_body/suite_us4_sort.py`（生成器 `build/_v2035_mksuite.py`）
- `build/v2035_us4_body/suite_seg_sort.py`（生成器 `build/_v2035_mkseg.py`）

两者都把 shim 换/扩成"`shim1997.h` 的排序族段 + 自撰六参 `MrgSort` 转发 + 惰性 `ShimUbOff`"。
**两套件都同时在父包上跑过且同样 PASS** ⇒ 克隆本身不改变判定（否则父包读数会变）。
诚实边界：**自撰的六参 `MrgSort` 只是本地桩**（真头文件形态；`USE_CSR == false` 时该臂连实例化都不会发生，
本地 `SMALL_US == true` 实例里它是死码）⇒ 它对"排序语义是否正确"零信息量，只用于让 B 列编译通过。

---

## 8. 体积自述（**必须诚实披露**）

为把 4 个文件压进 385 000 B 门槛，`op_kernel/radius.cpp` 里有 **约 64 行既有注释**被压缩成短行
（只删文字，**不删任何代码/常量/闸**）：`build/_v2035_trim.py`（3178–3234 三段）与
`build/_v2035_trim2.py`（3202–3237 两段，避开中间的 `const int32_t Tb = ...` 代码行）。
被压缩的内容是历史变体的经过说明（`[v1998/v2006] 查询铺 lane`、`[v1930]`、`[v1952]`、`[v1998] oIX 复用`、
`[v2006] Tb 容量`、`[v2027] 段循环` 等），要点保留在本文件与父包 `NOTES.md`。
**当前余量只有 117 B**：任何后续加注释都需要先删等量注释。

---

## 9. 预期收益（**`[UNVERIFIED]`**，本机无 NPU / 无 CANN，一切时间均为建模）

### 9.1 结构账（为什么这条是 c2 唯一可动的余量）

- 现行 µs 四格基线（v2032b，均分 37.89）：c1 ≈ 7.03 / c2 ≈ 6.66 / c7 ≈ 7.85 / c8 ≈ 7.10 µs。
- 结构地板（frozen，本包未动）：`t0(20) ≈ 5.09 µs` + `prep_fp32 ≈ 1.02–1.38 µs` + 每查询机身 `β ≈ 0.30 µs`。
  c1/c7（`m = 75`，≈4 查询/核）已在 `5.09 + prep + ~0.56 ≈ 6.0–6.6` 量级 ⇒ **5.0–5.8 µs 只有降核数才可能**
  （用户明令禁止）；c2（`m ∈ [25,30]`）的机身只有 `6.66 − 6.47 ≈ 0.19 µs` 可动。
- ⇒ 本包的全部赌注：**c2 从"每查询一次 V→S 的 `RadiusGridScan`"换成"批处理 `d2/CompareScalar` 的
  `RadiusSmallDirect`"**。若判题机 c2 的 `n ≤ 2032`（§6 的 15 条 c2 形状用例都满足），
  该格机身按同族形态（父包 `RadiusSmallDirect` 在 c1/c7 的实测机身）应显著小于 `RadiusGridScan`。
- 预期 `[UNVERIFIED]`：c2 **6.66 → 5.9–6.3 µs**（−5%～−11%）。按 §2 的报账口径：
  `6.66/5.9 = 1.129 → ÷0.405465 = 0.318 → +1 = 1.318 → 100/1.318 = 75.9`；
  `6.66/6.3 = 1.057 → 0.1388 → 1.1388 → 87.8`；两端都要与 `tbest(c2) = 4.5275` 口径下的现行 100/… 相减，
  **不许用单一斜率外推**。⇒ 单格 +? —— **本包不给"+"，只给区间，判题机读数才有意义**。

### 9.2 风险 / 反证条件（预登记）

| 风险 | 反证条件（真机读数出现即判负，直接回滚） |
|---|---|
| 判题机 c2 的 `n > 2032` | c2 的 µs 与父包**逐格相同**（±0.1） ⇒ 新臂从未跑，包为 no-op |
| 判题机 c2 的 `k` 使 `tot8 > 1024`（`kk8 ≥ 64` 且 `nq > 16`） | 同上（容量闸 decline ⇒ no-op，不是 WA） |
| 环序语义仍有漏洞 | c2 出现 **Wrong Answer**（`prec < 1`）⇒ 立刻回滚，并按 §4 第 2 条复核 `ixf` |
| 逐查询 `DataCopyPad`（子件 ④）比 ② 的批量压实更贵 | c2 **变慢**（≥ +0.3 µs）⇒ 说明"每行一条 DMA"的固定开销 > 省下的机身 |
| 每块 prep 摊销不掉 | c2 只在"一个核里有多条同批查询"时划算；c2 `m ∈ [25,30]`、`bn = 20` ⇒ 每核 1–2 条 ⇒ **prep 是每核一次的固定价**，这条最可能吞掉收益 |
| `us4-c2prof-sparse-b2-n2048-k17` 这类 `n = 2048` 的 c2 变体 | 直接回落 ⇒ 该变体无收益（已知、可接受） |

### 9.3 我**没有**做的事（避免误读）

- 没有动 `blockDim` / `us_cap` / `AIV_ONLY` / `wide_axis`；
- 没有动 ms 三格（`SMALL_US == false` 实例里新臂不实例化；`RadiusSmallDirect` 的新分支只在
  `entryFull == false` 时等价于父包，而 ms/CSR 调用点全是 `entryFull == true` —— 见下条）；
- **⚠️ 一处必须说清的耦合**：`RadiusSmallDirect` 内部改动（`rowW` + 分支 ③）对**所有**调用点可见，
  包括 `Process()` 的 CSR 快路（L5521–5525 那几个 `entryFull == true` 调用）。
  但那个调用点只在 `USE_CSR == true` 实例里存在，而 `USE_CSR == true` 只出现在
  `if constexpr (!SMALL_US && USE_CSR)` 分支里（L5210；本仓 8 个 tiling key 的 `USE_CSR` 取值与父包**逐字节相同**
  （`tiling_key_radius.h` md5 同）⇒ 该实例的可达性与父包一致。
  行为上：原本在这些点 `kk8 != kk` 且 64 B 不对齐会 `return false`（回落），现在改走 `rowW` 分支**真的写**。
  这是本包唯一可能触及 ms 格的路径 —— 若真机上出现 c3/c4/c5/c6 的 WA 或变慢，**先回滚子件 ④**（L2841–2847 + L3384–3405），
  环序臂本身可独立保留（`rowW` 恒假）。

---

## 10. 结论

- 语义：本机 4 道门全绿（69/69 + 13/13，两套都在父包上对照跑过），并用**反证探针**证明新臂真执行（15 条 c2 形状）。
- 体积/换行：4 文件 384 883 B（余量 117 B），`\r\n == 0`。
- 性能：**`[UNVERIFIED]`**，预期 c2 −5%～−11%（≈ 6.66 → 5.9–6.3 µs），其余七格结构上不变；
  最可能吞掉收益的是"每核 prep 固定价 vs c2 每核仅 1–2 条查询"。
- **未发炮**，等发炮人按 §9.2 预登记判据决策。
