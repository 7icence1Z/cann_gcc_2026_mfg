# v1606-halff16 —— `RadiusGridScan<,true>` 的 d2 链改成 half 原生算

> **状态：本地语义门禁 PASS（43 用例逐字节）、未发炮（sid：未发）、无平台读数。**
> 本包的一切时间/收益数字都是 `[本地 fixture 计算]`（模型算术）或 `[UNVERIFIED]`，
> **没有一次真机执行**。审阅时请按这个口径读下面的表。

---

## 1. 血统与唯一变量

| 项 | 值 |
|---|---|
| 血统包 | `ops/radius/v940-c2vec/`（现行最高分基线，均分 **33.595**） |
| 血统 kernel md5 | `3FDCDA816CE866E4E122719D2524F237`（2201 行） |
| 本包 kernel md5 | `9D0CAA8F9B2FEF869BFFC78DB26F0D43`（2360 行，147 390 B） |
| 其余 4 个文件 | 与血统包**逐字节相同**（`NOTES.md` 除外；md5 见 `build/cb01/halfw/v1606_audit_out.txt`） |

**唯一变量**（一句话）：`RadiusGridScan<DD, FP16>`（定义 L972）在 `FP16 == true` 时，把 d2 的算法
**从「整块 `Cast` 成 fp32 再算」改成「half 原生算 + 宽门 + 带内点 fp32 复核」**。

具体到行（本包 `op_kernel/radius.cpp`，行号以 `read`/`grep` 口径为准）：

| 变更 | 位置 | 内容 |
|---|---|---|
| 门 | L1058 | `const bool hNative = (FP16 && (a.r2 <= 40000.0f) && (NRC_GM_PLANE == 0));` |
| 半精毒值 | L1062 | `farH = RadiusHalfFromBits(0x7BFF)` = 65504（half 的有限最大值，对应 fp32 的 `GRID_FAR = 1e30`） |
| 宽门（带内阈值） | L1066–1076 | `r2wh = Cast(CAST_RINT, a.r2 * 1.0078125f)`，只做一次 | 
| y 的位型数组 | L1079 | `hqy` 占用**原死槽** `oIX`（`v940` 里 `(void)oIX` 的 8192 B） |
| half 视图 | L1082–1086 | `c0h/c1h/c2h/d2h/tth` 直接按 `LocalTensor<half>(VECCALC, oCx, NB)` 构造（原地别名，**不新增一个 UB 地址**） |
| 偏移表步长 | L1152 | `st = hNative ? DD*2 : DD*4` |
| y 解码 | L1217–1225 | y 的 half 位型取**取反位**（`bits ^ 0x8000`）存进 `hqy`（与 fp32 臂的 `Adds(c0, −y)` 同义） |
| 载入（**唯一变量的主体**） | L1271–1281 | `DataCopy(rawH, ...)` **不做 `Cast`**；`else if (FP16)` 分支保留 v940 的 `Cast`（L1285–1288）一字不改 |
| 投毒 + `Gather` | L1306–1330 | half 半平面 `Duplicate(c0h[pf], farH, pfl)` / `Gather(c0h, rawH, ix, 0u, nvu)`（偏移 0/2/4 **字节**） |
| d2 链 | L1368–1392 | `Adds→Mul→…→Add` 全在 half 上；`CompareScalar(mk8, d2h, r2wh, LE, al)` |
| 对齐切换 | L1252 / L1303 | `al`、`pf` 与 `nseg = al>>5` **同时**切到 128 粒度 |
| 取出 + 复核 | L1447–1510 | 8 处下标换算走 `RadiusTabIdx<DD>`；6 处 `RadiusPut2` 前挂 `RadiusHitKeep<DD,FP16>` |
| 三个 helper | L951 / L958 / L963 | `RadiusHalfFromBits` / `RadiusTabIdx` / `RadiusHitKeep` |

**没有动的东西**：`RadiusQueryCells`（cells 臂）、`RadiusRunSegVecF32`、`RadiusVecGateScan`、
`RadiusVecGateScanHalf`（本包不经过它）、`RadiusRunRange` 的路由（L1950–2035 逐字未改：fp32 门 L2007/L2009、fp16 门 L2024/L2026、cells 门 L1985）、
`op_host/radius.cpp`、`radius_tiling.h`、`tiling_key_radius.h`。

---

## 2. 为什么是「half 原生 + 宽门 + fp32 复核」（R2），不是「只做 half 原生」（R1）

两个方案都删掉同一笔 `Cast` 和同一笔半宽 op，区别只在**精度怎么兜**：

* **R2（本包采用）**：宽门 `r2w = r2 × 1.0078125`（= 16u，u = 2⁻¹¹）判 `d2h ≤ r2w`，
  掩码为 1 的点**再逐点用 fp32 标量 oracle 复算一次**（`RadiusHitKeep` 直接调本文件 L129 的 `RadiusDist2`）。
  ⇒ 判题机的 `r` **落在哪都不影响正确性**，因为最终裁决永远来自 fp32。
* **R1（不实现）**：只做 half 原生、不加复核，靠「判题 `r ∈ {0.1, 0.126, 2.0}` 全在证明域内」这一条赌数据形态。

**R1 的收益上界**（只作 `[本地 fixture 计算]` 记录，**本包不实现、不报账**）：
c3 可到 `20.608 µs`（比值 `0.6367 ⇒ 100 分封顶`），三格分数增量 +87.044 ⇒ 均分 **+10.881**。
⇒ 比 R2 的 +3.165 高出 7.7 均分，**但它赌数据**：

* 证明域是 `r ≤ 15.94`（D=2）/ `≤ 7.97`（D=3）（`HALF.md` §2，`band_theorem.py` 24 组 `带外翻转 = 0`）；
* 判题数据只有 3 个 `r`，**下一次换数据、换 seed、换密度就可能越界**，而越界的后果是 **WA**（末位翻转 ⇒ 命中集差 1 个点 ⇒ 逐字节对拍失败）；
* AGENTS.md §5 第 7 条（泛化性）与「不赌数据形态」是硬纪律。
* ⇒ **`R1` 是乐观上界，本包不实现；若将来要，必须单独立项并自带"域外回退"用例。**

**R2 的代价（诚实价）**：带内点要做逐点 fp32 复核。判题密度（命中率 10~20%）下带内点 ≈ 命中数，
每候选 ≈ 3 次 GM 标量读（D=3）≈ **230 cycle / 候选** ⇒ 按判题口径的密度（命中率 10~20%）折 ≈ **58~106 cycle / 查询**。
相对省下的 ≈ 1278 cycle / 查询（c3）仍是大头。**但 `r ≥ 50` 时带内点会退化到接近全量（≈ `al` 个/块），
此时本臂可能比 v940 慢** —— 这正是门 `r2 <= 40000`（`r ≤ 200`）存在的理由；而 `r > 200` 一律回退老路
（本地用例 `f16-d3-OUT-OF-DOMAIN`、`f16-d2-r200-EDGE-OUT` 逐字节证实）。

---

## 3. 三条硬约束怎么落的（每一条都能在本地用例里指到用例名）

### 3.1 `al` / 投毒区间 `[pf, al)` / `nIter` 必须**同时**切到 128

官方 `compare_and_select/Compares.html`（`https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/compare_and_select/Compares.html`）：
`calCount` 必须是 **256 B** 的整数倍 ⇒ half 就是 **128 的倍数**、fp32 是 64。而 `NB ∈ {512, 2048}`
（L980，只有 `k<64 ∧ D=2 ∧ !fp16` 才 512）都是 128 的倍数 ⇒ `al ≤ NB` 恒成立。

| 量 | 行 | 语义 |
|---|---|---|
| `al` | L1252 | `((valid+127)/128)*128`（对比区右端） |
| `pf` | L1303 | `(nvu/128)*128`（毒值左端，保证 `c0h[pf]` 字节偏移是 256 B 倍数） |
| `pfl` | L1305 | `al - pf` |
| `nseg` | L1484 | `al >> 5`（分段压实的分段数，本包**不改**代码，只是共享同一个 `al`） |

**本地穷举**（`v1606_pre_out.txt` 用例 A）：`valid = 1..NB × NB ∈ {512,2048} × DD ∈ {2,3}` 全绿 ——
`al = c128(valid) ≤ NB`、`pf ≤ nvu`、`pf*2 % 32 == 0`、毒值区间 `[pf, al) ⊇ [nvu, al)`、
掩码 `al/8 ≤ LV_MK`（288 B / 96 B）、`nseg*32 == al`、32 B 写越界 ≤ `NB*DD*2`、`Gather` 字节偏移奇偶性 OK。
**注意这一条只证"地址/长度自洽"，不证真机对齐**（shim 没有对齐模型，AGENTS §4 第 1 条）。

### 3.2 half 语义逐条确认（官方 + 本地最小用例）

| 原语 | 官方依据 | 本地最小用例 |
|---|---|---|
| `CompareScalar`(half) | `Compares.html`：A2 支持 `half`，`src1Scalar` 与 `src0` 同 dtype，count 256 B 对齐 | `shim_h166.h` 的 half 重载 + 43 用例的 `cmp/lane` 计数 |
| 掩码位序 | `Compare.html`：输出为 bit-packed `uint8_t`；v653 判题确认 **LSB-first** | shim 的 `ShimMaskBit`（与 fp32 版同一约定） |
| `Gather`(half) | `scatter_gather/Gather.html`：A2 支持 `half`；`srcOffset`/`srcBaseOffset` **均为字节**；32 B 对齐；`src ≠ dst` | 用例 `f16-d2-n2048-edge` / `f16-d2-n2049-tail`（满块 + 尾块各 1 点） |
| `Adds`(half, `half` 标量) | `basic_arithmetic/Adds.html`：A2 `T,U ∈ {int16_t, half, int32_t, float}`，`scalarValue` 与 dst 同 dtype | 同上；half 标量由 `hqy` 位型解出，**不从 float 构造** |
| `Mul`(half) | `basic_arithmetic/Mul.html`：A2 含 `half` | 同上 |
| `Duplicate`(half) | `data_padding/Duplicate.html`：A2 含 `half` | 毒值 `farH` |
| `GatherMask`(half) | `SIMD_compute/mask.html` + `GatherMask.html`：16-bit ⇒ 128 lane，A2 支持 | 6 个 `RadiusPut2` 站点 + 分段压实共用 |

「先绿最小用例再动主链」的实际做法：**half 的 `CompareScalar`、half 的 `operator+/*`（RNE）、
`Gather`(half) 的字节偏移**这三件先在 `build/cb01/halfw/shim_h166.h` 里实现到「与 numpy float16 逐位一致」，
再用 43 个用例（29 常设 + 14 靶向）在同一份内核上跑三列对拍 —— 不是一次性改完再看结果。

### 3.3 `RadiusHalf2Float`（L105）只解 y，`x` 走整块 `Cast`（L1288）—— 两者**不许混**

本包的做法：**y 的 2~3 次标量解码保持原样**（每次都在 `qbase` 循环里、块循环之外，摊薄到每查询一次），
只是把解码出的 half **位型**（取反号位）写进 `hqy`（L1214–1216 解出 fp32、L1222–1224 另存 half 位型）；`x` 的整块 `Cast` 被**整段删掉**（L1271 的 `DataCopy` 之后不再 `Cast`，对比 fp32/fp16 回退臂的 L1288），
half 原始平面直接进 `d2` 链。

⇒ `RadiusHalf2Float` 与新的 `RadiusHalfFromBits` **不共用代码路径**：前者是「y 的一次性标量整理」，
后者是「把已经存在的 half 位型原样取出来」。混用会引入 fp32↔half 往返（那是精度风险，也是本包要避免的开销）。

---

## 4. 精度论证（为什么宽门 16u 够，且判题数据不在赌）

**定理**（`HALF.md` §2，`fp16_d2_flip.py`/`band_theorem.py` 是它的数值实现）：

```
|d2_h − d2_f| ≤ (4D−1)·u·d2_f ，  u = 2⁻¹¹
```

⇒ 用 `r2w = r2(1+16u)` 做门，则 `d2_f ≤ r2 ⇒ d2_h ≤ r2w` **永不漏**（D=2 留 9u 余量、D=3 留 5u 余量），
误差方向只会**多收**（带内假点），而多收的点被 fp32 复核杀掉。
`band_theorem.py` 24 组（判题三点 `r` × 三种 lattice × D=2/3）**带外翻转 = 0**。
`v1606_pre_out.txt` 用例 B：`r ∈ {0.1,0.126,2,6,50,100,300}` × `valid ∈ {2048,1911,1}`，
毒值桶假命中 **0**（这一条专门防「`farH` 被当成真点」这类事故）。

**R2 不需要判题 `r` 落在域内**：即使 `r` 越出证明域，最坏后果是**带内点变多**（复核次数上升 = 慢），
**不是**答案错 —— 因为最终裁决是 fp32。这就是它和 R1 的本质区别。

---

## 5. 本地语义门禁（`build/cb01/halfw/suite_v1606.py`，**只证语义**）

三列对拍：**A** = 同一份内核不定义 `RADIUS_HAVE_VEC`（逐查询标量链）、**B** = 定义后走向量臂、
**R** = 血统 `v940-c2vec` 向量臂。判据与结果：

| 判据 | 结果 |
|---|---|
| ① `A == B`（向量臂 ≡ 标量链） | **43/43** |
| ② `B == R`（v1606 ≡ v940，逐字节） | **43/43** |
| ③ 同用例 `bn=1` 与 `bn=40` 的 half 臂计数**相同**（核无关性） | 3/3（`120 / 120 / 120`） |
| ④ fp16 ∧ 域内 ⇒ `[H16] cmp > 0`（机制**真的执行了**） | 全部命中（例：c3like 120、c8like(by=4) 120、`ign` 1025） |
| ⑤ fp32 / `r=300` / `r=200.0001` ⇒ `[H16] cmp == 0`（half 臂**一次都不介入**） | 全部为 0 |
| ⑥ 每次 half `CompareScalar` 的 `calCount` 是 128 的倍数 | 全部成立 |
| ⑦ `bn=40` 分核账 `Σnq == m`（`m ∈ {33,40,64,75,97,100,120,1025,4097}`） | **全部相等**，40 核非空 |

用例覆盖面：常设 29 条（与 `_suite_vec.py` **逐字同表、同 seed**）+ 14 条靶向
（c3/c7/c8 形状代理、`seg`（`by=4`）、`ignSame`、`n=2048` 满块/`n=2049` 尾块、
**域外 `r=300` 回退**、门边界 `r=200`（进）/`r=200.0001`（出）、fp32 两格）。

**关于常设门禁**：`build/_suite_vec.py` 对本包**结构性编不过** —— 它用的冻结 `shim2dt.h` 里
`Adds/Mul/Add` 是 `template<T>`，而 `half` 没有 `operator+/*`（真机有，桩里没有）⇒
任何做 fp16 算术的内核在它那里都是编译错误，即**常设门禁对 half 原生臂零覆盖**。
本套件就是它的等价超集（同 29 条 + 额外两列 + 插桩判据），失败归因写在这里，不是本包 WA。

### 5.1 原语级最小用例（**先绿它、再动主链**，`build/cb01/halfw/prim_h166.py`）

整内核用例只能证明"最终输出对"，而掩码位序/`maskCount` 截断这类错**可能被输出巧合掩盖**。
所以先在三个原语上逐位对拍，基准是 **numpy 的 float16**（独立实现，不是我这套 C++ 的翻译）：

| 用例 | 内容 | 结果 |
|---|---|---|
| C1 | half `CompareScalar(LE)`，`al = 128` 与 `256`（256 B 对齐的两种长度），输入含 `±0 / ±inf / NaN / 次正规 / farH / 1+16u 邻域` | 掩码**逐位相同** |
| C2 | `GatherMask(maskCount = nvu)`，`nvu ∈ {al, 120, 100}` —— 专门验证 `>= nvu` 的掩码位**一律不读**（v940 L1299 的语义依赖） | 压缩序列 + `selectCnt` 全对（128/120/100 lane 三档） |
| C3 | half `+` 与 `*` 各 4096 组随机位型 | **非 NaN 全部逐位相同**；249 组两侧都是 NaN 但**载荷**不同 |
| C3 说明 | NaN 载荷（sign/quiet/尾数）IEEE 754 不规定：numpy 传播操作数载荷，我的实现吃 x86 的默认 NaN（`0xFE00`） | **不影响判定**：`d2` 为 NaN ⇒ `CompareScalar(LE)` 两臂都判"不命中" ⇒ 输出逐字节相同。真机 NaN 载荷 `[UNVERIFIED]`，且无从影响结果 |

⇒ 这三条绿了之后才改主链（顺序：`v1606_pre.py` 用例 A 的 128 对齐穷举 → 本原语级 C1/C2 → C3 → 整内核）。

---

## 6. 插桩口径（为什么这组计数器能证明机制跑过）

AGENTS §9 ⑳ 两个实例（`v1290-qtile8` 七门全绿但机制触发 0 次、`v1231-idrow` 只真跑 2 条）
说明「门全绿」不等于「机制跑过」。本包的插桩**全部在桩里，内核保持纯净**（无 `#ifdef` 钩子、无 `PRINTF`）：

| 计数器 | 只在哪里 `++` | 为什么它能当证据 |
|---|---|---|
| `g_h16_cmp` | half 版 `CompareScalar` | 整个内核里**只有** half 原生 d2 链会调用它 ⇒ `> 0` 等于「本臂执行过 N 个（查询,块）对」 |
| `g_h16_lane` | 同上，累加 `calCount` | 每次都是 128 的倍数 ⇒ 平均 `al` 可反推，验证 128 对齐真的生效 |
| `g_h16_add` / `g_h16_mul` | half 的 `operator+` / `operator*` | half 算术**只**存在于 half d2 链 ⇒ 是「算术真的在 half 上做」的直接证人 |

计数器**每用例一个独立进程**递出（suite 一例一进程）⇒ 不会跨用例串味。
`v940` 的 R 列 `cmp == 0` 是必须的（它根本没有 half 比较）。

复核次数（`RadiusHitKeep` 的调用数）**没有单独计数**——它是纯标量分支，加计数会改内核；
改为**解析上界**：带内点数 ≤ 命中数 + 带内被复核掉的假点，后者由 `v1606_pre_out.txt` 用例 B 的
`band/hits/reject` 三列给出（判题 `r ≤ 2` 时 ≈ 0~71/块）。

---

## 7. 预期收益（**全部 `[UNVERIFIED]`：无平台读数**）

单价来源：`rho = 0.156 cyc/(查询,点)`（本文件 L1982 `armWorth` 里的那个 `0.156f`，由 c4/c5 真机基线反解）
⇒ 迭代单价 `P = 1.664 cyc`；官方口径「1 迭代 = 256 B」（half 128 元素 / fp32 64 元素）。

每 128 点的向量迭代数（现状 → half 原生）：**D=2 22 → 9（×2.444）**、**D=3 32 → 13（×2.462）**。
`Cast` 一项就占现状的 4/22（D=2）、6/32（D=3）。

| 格 | 现状 µs | 保守 dcyc | 保守 µs | 保守分 | 现分 |
|---|---|---|---|---|---|
| c3 | 69.754 | 1278 | **47.071** | 51.98 | 34.56 |
| c7 | 8.983 | 479 | **7.920** | 49.04 | 42.56 |
| c8 | 7.297 | 319 | **7.120** | 48.89 | 47.48 |

**保守合计：三格分数增量 +25.318 ⇒ 均分 +3.165**（8 格等权，不含 c5）。

* 这个数**只数了 d2 链减半**（12→6 op/128 点），没算 `Cast` 消失、`Gather` 与 `GatherMask` 减半 ⇒ 偏保守。
* **乐观档本包不报账**，只记一句供参考：*若 half 与 fp32 的每次迭代同价且 `Cast` 全免，c3 可到 `20.608 µs`（`0.6367×`，分封顶）*。
* ⚠️ **前提**：half 的一次迭代与 fp32 的一次迭代**同价**。官方只给了容量（256 B/迭代），
  **没有给 cycle** ⇒ 若半精迭代要 2 拍，上表全部归零。这是本包最大的 `[UNVERIFIED]`。

**发炮判据（预登记）**：判题读数 c3 ≤ **60.0 µs** 且 c7 ≤ 8.5 且 c8 ≤ 7.0（保守档的 60~70% 兑现），
8/8 Pass、**无 WA**。

**反证线（任一命中即整包作废，不做局部回滚）**：
1. c3 **> 69.754 µs** ⇒ half 原生比整块 `Cast` 更贵，机制方向错，整包作废；
2. c3/c7/c8 任一 **WA** ⇒ 语义/对齐有漏，整包作废；
3. 域外 `r` 回退路径输出与 fp32 不一致 ⇒ 「不赌数据」的唯一证据塌了，整包作废。

---

## 8. 与其它包的叠加关系

* **`v1603-idrowgsc`（对 c3 做掩码位清零）**：它在**掩码**上清位，本包**不清任何位**，
  只在**取出时**用 `RadiusHitKeep` 跳过 ⇒ 两者作用点不同、可以叠。
  叠加时的**顺序**：先 `v1603` 的位清理（把 `mask` 变成"整块有效"），再本包的取出复核（`RadiusHitKeep`）；
  若同时存在，`RadiusHitKeep` 必须在**位移换算之后**（因为它要拿到全局点号 `g`）—— 本包已经是这个顺序（L1447–1448）。
  ⚠️ 若叠加后 c3 反而变慢，优先怀疑「两处都在扫同一段掩码」的重复成本，而不是语义冲突。
* **`c5` 不在本包**：c5 走 cells 臂（`RadiusQueryCells`，定义 L1856、入口 L1985），它自己的整块 `Cast` 在 L1635，
  与 `RadiusGridScan` 的 d2 链是两条独立的路 ⇒ **half 原生必须作为独立项目做**，本包一个字节都没碰 cells 臂。
  这也是本包 `+3.165` 里**不含 c5** 的原因（c5 现分 22.77、8 格之一，值 ≈ 2.8 均分/满兑现）。
* `RadiusVecGateScanHalf`（定义 L677、调用 L2026）是 fp16 的**回退臂**（`RadiusGridScan` 返回 `false` 时才走），
  本包不经过它，也不改它。

---

## 9. 未决 / `[UNVERIFIED]` 清单

| # | 未知 | 影响 | 怎么才能定 |
|---|---|---|---|
| 1 | **half 一次迭代是否与 fp32 同价** | 同价 ⇒ 上表成立；贵 2 倍 ⇒ 收益归零 | 只能真机（官方文档无数） |
| 2 | 32 B 写粒度在 half 平面上的表现 | 可能 RE | 真机 |
| 3 | 掩码 bit 序在 half `CompareScalar` 上是否仍是 LSB-first | 反了 ⇒ 取出全错 | 真机（v653 只证了 fp32 版） |
| 4 | `Gather`(half) 的 `srcBaseOffset` 字节语义真机是否一致 | 偏移错 ⇒ 假命中 | 真机 |
| 5 | 无 `ReinterpretCast` 的 half 视图在真 `__fp16` 上是否合法 | 编不过 | 判题机编译日志 |
| 6 | c3 的 `m`（1280 还是 1500） | 影响 `cyc/查询` 19%，进而影响保守 µs | 台账/源码回读（`v940` L1812 注释支持 1500，取 1500 计账） |
| 7 | 逐点 fp32 复核在 **真机** 上的单价（本包按 230 cycle/候选 估） | 复核变贵 ⇒ 保守档打七折 | 真机 |
| 8 | `r ≥ 50` 时本臂可能**慢于** v940 | 判题 `r ≤ 2` 不受影响，但泛化性上是负的 | 真机（本地只证语义） |

---

## 10. 复现

```
python -B build\cb01\halfw\v1606_pre.py        # 用例 A（128 对齐穷举）+ 用例 B（numpy 精度预演）
python -B build\cb01\halfw\prim_h166.py        # 原语级：half CompareScalar / GatherMask / half 算术（对 numpy）
python -B build\cb01\halfw\suite_v1606.py      # 43 用例三列对拍 + 插桩计数（唯一整内核语义门禁）
python -B build\cb01\halfw\audit_v1606.py      # 靶向边界审计（冻结区 0 改动 / 5 文件 / LF）
```
输出分别在 `v1606_pre_out.txt`、`v1606_prim_out.txt`、`v1606_suite_out.txt`、`v1606_audit_out.txt`。

⚠️ `handoff/gpt/tools/check_scope.py --check` 的基线钉在 **2026-11-23 21:49**，而本仓此后一直在被推进
（那一次运行报 HEAD 前进 692 文件、分支 `overnight/radius-overnight-1121 → main`、3909 条"越界"，
全部是本轮之前就存在的仓库状态，与本包无关）⇒ 本包用 `audit_v1606.py` 做**靶向边界审计**替代：
① 全项目硬冻结区（`data/ tools/ docs/ refs/ handoff/ours/ AGENTS.md`）本轮 **0 个**文件被改；
② 包内 5 个文件里**只有** `op_kernel/radius.cpp` 与 `NOTES.md` 与血统包不同（后者是强制要求自带；
其余 3 个 md5 逐个相同）；
③ 允许区内所有新文件 `CRLF = 0`、无控制字符。
