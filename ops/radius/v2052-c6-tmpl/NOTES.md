# v2052-c6-tmpl —— c6 `RadiusUbDirect` 的 fast 行号改成"常量模板 + 每核一次 + 每组一次 `Adds`"

**血统**：`ops/radius/v2045-csr-v4`（sid `6b0c72ff85ad43bbe004904e`，8/8 Pass，均分 37.70）**整目录复制**，
只改 `op_kernel/radius.cpp` 一个文件；`op_host/radius.cpp`、`op_kernel/radius_tiling.h`、
`op_kernel/tiling_key_radius.h` 三个文件的 **md5 与血统逐个相同**（见 §0）。

**sid：未发。** 本包只写自己的门禁读数，不借别人的 sid。

## 0. 四个文件（本包自检读数）

| 文件 | 字节 | md5 | CRLF |
|---|---|---|---|
| `op_kernel/radius.cpp` | 343878 | `2D5EAB264443D1DB3133D2EAD60DF0C6` | 0 |
| `op_host/radius.cpp` | 18571 | `7183FFB1ED4A26997B8CD76867FE3ABB` | 0 |
| `op_kernel/radius_tiling.h` | 1562 | `1036A15004028CF2B3069319C56A7618` | 0 |
| `op_kernel/tiling_key_radius.h` | 3430 | `AFADA4AE46BF3485043760DD0BD40BDE` | 0 |
| **合计** | **367441**（< 390000） | | |

血统 kernel = 341825 B ⇒ 净 **+2053 B**（新增注释 + 模板初始化/组级 `Adds` − 删掉的逐查询 `Duplicate` 两段）。
`workspace` 仍为 **0**（host 一个字节没动，`GetWorkspaceSizes(1)[0] = 0`）。

## 1. 唯一变量（一处机制，两处必然推论）

### 变量：fast 查询的 `rowI` 不再逐查询 `Duplicate`，改由"常量模板"批量生成

血统（v2045）在 `RadiusUbDirect` 的两处批循环里，对**每条 fast 查询**各做一次
`Duplicate(rowI[rof], qi, kpad)`（`kpad = ceil(kk/8)*8`，8/16/24/32 个 int32）：

- `Tb = 8` 满批：一条 `Duplicate` + 一条批末 `PipeBarrier<PIPE_ALL>()`；
- `Tb = 4` 尾批：同上。

本包（行号均指本包 `op_kernel/radius.cpp`）：

| 位置 | 改动 |
|---|---|
| L3293–3295 | 新增 `uTMPL = uEnd`（183808，%32==0）、`uEndT = uTMPL + GRP*32*4`（185856）、`static_assert(uEndT <= 188*1024)` |
| L3394 | 新增 `LocalTensor<int32_t> tmpl(TPosition::VECCALC, uTMPL, GRP*kpad)` |
| L3419–3425 | **每核一次**：`for r in [0,GRP)`：`Duplicate(tmpl[r*kpad], r, kpad)` + 一道 `PipeBarrier<PIPE_V>()` |
| L3453–3460 | **每组一次**：`Adds(rowI, tmpl, (int32_t)qg, gn*kpad)` + 一道 `PipeBarrier<PIPE_V>()`（紧跟 y-DMA 之后、`Tb` 预扫之前） |
| L3506–3510 | `Tb = 8` 的逐查询 `Duplicate(rowI[rof8], ...)` 整段删除，**同时删掉批末** `PipeBarrier<PIPE_ALL>()` |
| L3546–3552 | `Tb = 4` 的逐查询 `Duplicate(rowI[rof4], ...)` 整段删除，**同时删掉批末** `PipeBarrier<PIPE_ALL>()` |

`Adds` 的语义：`tmpl[r*kpad + s] = r`（`s ∈ [0,kpad)`）⇒
`rowI[(qb+t)*kpad + s] = qg + qb + t = qi`，与逐查询 `Duplicate(rowI[rof], qi, kpad)` **逐元素相同**。
`gn ∈ [1,GRP]` ⇒ 写入区 `[0, gn*kpad) ⊆ [0, GRP*kpad)`，不越界 `tmpl`。

**为什么可以只算 fast 行**：本组 `gn` 行全部先被这条 `Adds` 填成 `qi`；随后**非 fast 查询的回落路
会整行重写** `rowI`：

- 回落快路：`Duplicate(rowI[rof], (int32_t)qi, kpad)`（L3602，与组级 `Adds` 写同样的值）；
- 回落慢路：`Duplicate(rowI[rof], -1, kpad)`（L3607）+ 对 `h < kk` 逐槽 `rowI.SetValue(rof+h, qi)`。

所以"多填的槽"既不会落盘、也不会残留到下一组。**这正是 `kpad` 必须是 8 的倍数的原因**：
模板行起点 `r*kpad*4 B` 恒为 32 B 整数倍，命中 32 B 向量写粒度（AGENTS §4 第 1 条）。

### 推论①：为什么必须删掉两处批末 `PipeBarrier<PIPE_ALL>()`

保留它只是"多一道屏障"（≈1.04 cycle），功能仍对；删掉它需要证明**跨 `qb` 迭代无 V/S 依赖**：

1. 批内 `GatherMask` 之后（L3499）已经有一道 `PipeBarrier<PIPE_ALL>()`，它把**本批所有在途 V op 全部排空**，
   之后读 `selvV` 的标量代码是安全的（这道**保留不动**）；
2. `selvV` 读完之后到批末只剩**标量**工作（`bmask` 位运算、`fastMask |=`），**没有任何 V op**；
3. 下一批的第一条 V op 是 `Adds(d2b[...], c0, -y0v[t], 512)`，它读的 `y0v` 由 `yi.GetValue` 而来；
   `yi` 是**组首 DMA** 写的，本批没有任何 V/S 写 `yi` ⇒ 不存在 WAR/RAW；
4. 组间也一样：组首 `PipeBarrier<PIPE_ALL>()`（L3442 或慢路的 S→V）在 y 落 `yi` 后已经同步过一次。

⇒ 删掉的是"重复排空"，不是唯一的一道同步。**`kpad` 与 `qg` 无关的那道 `PipeBarrier<PIPE_V>()`
（L3460）是新增的，保证 `Adds` 与后面的 `GatherMask`/`Duplicate` 同管道有序。**

## 2. UB 预算（AGENTS §4 第 1 条／§0.7 (a)）

| 量 | 值 | 说明 |
|---|---|---|
| 血统 `uEnd` | **183808 B** | c6 档（`NB=512`、`qblk=0`）的已用上界 |
| `tmpl` 最坏占用 | `GRP * 32 * 4` = **2048 B** | `kpad` 最大 32（`k = 25..31`） |
| 本包 `uEndT` | **185856 B** | 183808 + 2048 |
| 预算 | 192512 B（188 KiB） | 余量 **6656 B** |

`tmpl` 的实际声明长度是 `GRP*kpad`（`kpad = 8/16/24/32`），所以 `k ∈ [1,16]` 时只占 512/1024 B；
`static_assert` 按**最坏 kpad=32** 卡，与运行期 `k` 无关，编译期即失败。

> 血的教训（血统 NOTES §1）：设计期写 `pcap=3072` 被自己的 `static_assert(200192 > 192512)` 拦下。
> 本包新增 `tmpl` 后 185856 ≤ 192512，余量 6.5 KB，是为了不重演这一类。

## 3. 不是已封方向（逐条对照 AGENTS §0.5）

- **不是"造表向量化"**（§0.5 第 1 条）：那条讲的是 `ixi` 造表（`Muls`/`Cast`/`CreateVecIndex` 四发 RE）。
  本包不碰 `ixi`，只在**每核一次**的 `tmpl` 上做 16 条 `Duplicate`；`Adds<int32_t>` 本身有真机先例
  （`v719-tabdouble` 判题 8/8 Pass，每格都真执行）。
- **不是"屏障族"**（§0.5 第 3 条）：那条说"减屏障数量不换原语=0.08"，指**整体减屏障**没有兑现收益；
  本包删两处批末屏障是**删逐查询 `Duplicate` 的必然推论**（不删也对，只是白付），账面收益来自
  `Duplicate` 数量：`Δvec = 16*ncores + ngroups − nfast`。
- **不是"写端/铺底"**（§0.5 第 4 条）：不碰输出、不碰 `DataCopyPad`、不碰空槽预填。
- **不是"加代码的税"**（§0.5 第 5 条）：本包**净删**逐 fast 查询的串行 V op；新增只有每核 16 条
  `Duplicate`（一次性）+ 每组 1 条 `Adds`（14 条查询的组摊 1 条）。dense 用例实测 `Δvec = −1272`
  （见 §5.1），说明它确实在**减少**向量 op，不是增加。
- **`bn=1` 门禁对本包零覆盖**（§4 ⑳）：分组循环在 `bn=1` 时只跑 1 组，`Adds` 与模板初始化几乎不被压到；
  本包的所有结论都来自 **`bn=40`** 的 `build/v2052_c6/test_v2052.py`（§5.1）。

## 4. 预期增益与反证条件（**[UNVERIFIED] 未上真机**）

| 格 | 预期 | 依据 | 反证条件 |
|---|---|---|---|
| c6 | 每查询少 1 条 `Duplicate`，fast 占比越高省得越多 | §5.1 的 `Δvec` 逐用例可算 | c6 µs 不降或 `ok` 掉出 40/40 |
| 其它格 | **零影响** | `RadiusUbDirect` 只服务 c6（`DD==2 ∧ !FP16 ∧ !seg ∧ bx==by==1 ∧ !ignSame ∧ k%8!=0`） | 任何其它格 µs 变化超出窗口（§0.6 重复性） |

**⚠️ 本机门禁只证语义，不证性能，也不证真机 UB 对齐。** 上面不是读数。
预登记判据（发炮前已定）：

- **语义**（缺一条不发）：`_prefire_check.py --parent` PASS、`host_syntax_check.py` PASS、
  `build/v2052_c6/test_v2052.py` 24/24 PASS。
- **必须真跑到**：`bn = 40`；`k ∈ {5,7,10,12,15,17,20,23,31}`（`qa = 8/4/2` 全档）、
  `n ∈ {512,1024,2048,3000,4096,6144,7000,8192}`、`m ∈ {64,128,512,1024,2048}`、
  `T ∈ {1,2,3,4,6,8,2000}`；进臂用例 **40/40 核 `ok=1`**、`Σnq == m`、`unw == 0/0`；
  退回用例 **40/40 核 `ok=0`**（`ignSame`/`k=64`/`k=8`/`n=256`/`r=0` 五道入口闸）且输出仍等于标量链。
- **反证条件**：`Δvec ≠ 16·ncores + Σgroups − Σfast` 或 `Δbar ≠ ncores + Σgroups − Σbatches`
  ⇒ 机制模型与代码不符，**整包作废**；`A != B` 或 `GOLD` 非零 ⇒ 语义错，整包作废。

## 5. 门禁读数（本机，全部真跑完）

| 门 | 命令 | 结果 |
|---|---|---|
| 发炮前静态体检 | `python -B build/_prefire_check.py ops/radius/v2052-c6-tmpl` | **PASS**（0 err / 0 warn，无 `--parent` 只体检） |
| 发炮前差分 | 同上 `--parent=ops/radius/v2045-csr-v4` | **PASS（可发）**，新增/改动 **37 行**，0 err / 0 warn |
| host 语法 | `python -B build/hostwin/host_syntax_check.py ops/radius/v2052-c6-tmpl` | **PASS**（`[A 默认态] PASS`；桩不等于真头文件） |
| 40 核真同步 A/B/PAR | `python -B build/v2052_c6/test_v2052.py` | **PASS  24/24 用例** |
| µs 三列对拍（血统门禁） | `python -B build/v2035_us4_body/suite_us4_sort.py v2052-c6-tmpl` | **PASS  69/69** |
| 段排序（血统门禁） | `python -B build/v2035_us4_body/suite_seg_sort.py v2052-c6-tmpl` | **PASS  13/13** |
| AICore 无符号↔浮点扫描 | 正则 `(float)(` 后紧跟 `(uint/unsigned/uintN_t` | **0 处**（AGENTS §4 第 7 条） |

> ⚠️ 通用 29 用例套件 `python -B build/_suite_vec.py v2052-c6-tmpl` **编译失败**，但这不是本包的退步：
> **冻结父包 `v2045-csr-v4` 在本机跑同一条命令报的是逐字相同的错**
> （`_tu_..._B.cpp:2285: no known conversion ... from 'LocalTensor<float>' to 'LocalTensor<int>'`）。
> 根因：c6 臂用 `Cast(LocalTensor<float>, LocalTensor<int32_t>, ...)`，而 `_suite_vec.py` 用的桩只有
> `Cast(int32 ← float)`。血统 NOTES §3 登记的语义门是 `test_csrv4.py` + 上面两条 `v2035_us4_body` 套件，
> 所以本包用同族门禁，未把 29 用例套件算作本包门禁。

### 5.1 `test_v2052.py` 的关键读数（40 核，`bn=40`）

三列同源：**A** = 本包内核走出厂标量链（不定义 `RADIUS_HAVE_VEC`）；**B** = 本包内核走
`RadiusUbDirect`（40 线程各一份假 UB）；**PAR** = 冻结父包 `v2045-csr-v4` 同一驱动。

- **19 个进臂用例全部**：`A == B == PAR` 逐字节、`GOLD` 逐字节（numpy float32 复算 first-K）、
  `ok = 40/40`、`Σnq == m`、`unw = 0/0`；`cmp / gmsk / cmplane / gmsklane` **逐位等于 PAR**
  （本包没碰掩码/压实，侧证"只动了 `rowI` 填充"）。
- **5 个必退回用例全部**：`ok = 0/40`、`A == B == PAR` 逐字节
  （`fb-ign-same` / `fb-k64` / `fb-k8-pad` / `fb-n256` / `fb-r0`）。
- **机制模型逐用例命中**（`Δvec` / `Δbar`，实测/模型）：
  - `n512-k10-T1`：`792/792`，`-80/-80`
  - `n2048-k20-T4`（`qa=4`，`Tb=4` 尾批）：`800/800`，`-64/-64`
  - `n6144-k31-dense`（`T=2000`，几乎全 fast）：**`-1272/-1272`**，`-80/-80`
    ⇒ 该用例本包比父包**少 1272 条向量 op**（`nfast ≈ 1912 + Σgroups`），是本包收益上界的样子
  - `m64-n2048-k10`（`qa=4`，`gn=4` 全 `Tb=4` 批）：`272/272`，**`16/16`**（净增：16 核各 1 组、
    0 条 fast，新增 16×16=256 条 `Duplicate` 初始化 + 16 条 `Adds`，删 0 条）
  - `m512-n4096-k20`：`680/680`，`0/0`（新增与删除恰好抵消）
  ⇒ **等式一成立就同时证明**：模板每核只初始化一次、组级 `Adds` 每组正好一次、
  `Tb=8`/`Tb=4` 两处逐查询 `Duplicate` 全部消失、两处批末 `PIPE_ALL` 全部消失。
- 进臂用例的掩码/压实参与元素总量：**B = PAR = 352780288**（比值 1.000000）⇒ 这些 op 一字节没变。
- 静态结构检查 8 条（`uTMPL`/`uEndT`/`tmpl` 声明与初始化/组级 `Adds`/逐查询 `Duplicate` 已删/回落两处仍在）
  与 `ubEndT = 185856 ≤ 192512` 全部 OK。

### 5.2 本机门禁的盲点（照实写）

1. 五道门都是 CPU 桩/仿真：**只证语义，不证性能，也不证真机 UB 对齐**。
   `tmpl` 行起点 32 B 对齐是"`kpad` 为 8 的倍数 × int32 × 32 B 粒度"推出来的，本地没有对齐规则能替真机背书。
2. `shim2dt.h` 的 `Duplicate` 是逐元素循环，**不建模 32 B 写粒度、不建模 V 管道深度**；
   `PipeBarrier<PIPE_V>` 只记计数、不建模真实排空。删掉两处批末 `PIPE_ALL` 的安全性靠 §1 推论①
   的**推理**（`GatherMask` 后已有 `PIPE_ALL`、之后无 V op），不是本地能证的东西。
3. `tiling_key_radius.h` 一个字节没动（md5 与血统相同），所以 AGENTS §4(d) 那条"本地对 `tiling_key`
   零校验"不适用本包。
4. `bn = 40` 用例用 `std::thread` 40 份 `thread_local` 假 UB 模拟判题拓扑；它**不是**真机同步，
   也不覆盖"40 核同时访问同地址"的硬件代价。
