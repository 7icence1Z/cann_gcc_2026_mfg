# v2153-c6-true2d —— c6 真 2D UB 网格臂（v2，已修 lead 抓的 3 个 bug）

sid：**未发**

## 血统

| | |
|---|---|
| 血统包 | `ops/radius/v2136-c2-thin-unlock`（整目录复制） |
| 基线 kernel md5 | `f1c4236dce5f6642a1446dedff3938a3`（314,012 B） |
| 本包 kernel md5 | `f68888ecee1c0be5c77e0adc0b8caf67`（328,496 B，**+14,484 B**，5993 行） |
| `op_host/radius.cpp` | md5 `3a9117f4cbec71b55c9dc38203abcd38`，**与基线逐字节相同** |
| 4 文件总字节 | **356,289 B** < 390,000 ✓ |

## 唯一变量（具体到文件与行）

`op_kernel/radius.cpp`，**只在 `RadiusUbDirect` 内部两处锚点插入，不改任何已有语句**：

1. **L3090–3211**（`tmpl` 初始化之后、查询组循环之前）：精确 bbox → 2D 网格参数 → 门槛 →
   UB CSR 建表。`{...}` 裸作用域，末尾只置 `g2d = true`。
2. **L3244–3418**：`if (g2d) { 2D 扫描 } else { 原有 8/4 批量预扫 }`。
   `else` 分支的字节与基线**完全一致**；`g2d == false` ⇒ 零额外 UB / 零额外 DMA / 零额外 `noinline`。

**没有新增 `noinline`**（仍 5 个）、**没有新增 `SyncAll`**（全文件 1 处，与基线同）、`workspace` 严格 0、
7 条禁用原语（`And<uint8_t>` / `And<int32_t>` / `Muls<int32_t>` / `Duplicate<int64_t>` / `Select(` /
`RoundMode::CAST_FLOOR` / `(float)(<无符号>)`）**各 0 次**。

## 🔧 lead 审查抓出的 3 个 bug —— 全部已修（逐条对账）

### Bug 1（必 WA）空槽 `rowI` 写错 —— **确认是真 bug，已修**

基线自己就把这两件事分开了：
- 快路 **L3440/L3445**：`if (tmp1.GetValue(kk32-1) >= 0) { fast = 1; }` ⇒ **只有 K 个槽全满**才让 `rowI = qi`；
- 慢路 **L3449/L3486**：`Duplicate(rowI,-1,kpad)` 之后**只**回填 `[0,h)` ⇒ 空槽 `(-1,-1)`。

我原稿把 `Duplicate(rowI, qi)` 用在 `w > 0` 上 ⇒ 空槽变 `(qi,-1)`。**已改成慢路同构**（L3344-3347）：
```cpp
Adds(rowJ[rof2], grow, (int32_t)0, (uint32_t)kpad);
Duplicate(rowI[rof2], (int32_t)-1, (uint32_t)kpad);
PipeBarrier<PIPE_V>();
for (int32_t u = 0; u < w; ++u) { rowI.SetValue(rof2 + (uint32_t)u, (int32_t)qi2); }
```
写回段确实保留空槽（`GatherMask(pk32, rowI, mkp, ...)` 的 `mkp` 只裁 `[kk,kpad)` 的 8 槽对齐余量），
且基线的慢路在判题 c6 上**天天走**（命中率 10~20%）并 8/8 Pass ⇒ `(-1,-1)` 这一步有判题实证。

### Bug 2（必 507035）向量指令非 32 B 对齐 + `calCount` 非 64 倍数 —— **确认是真 bug，已修**

先给一条**反证据**：`calCount` 不必是 64 的倍数，本仓有多处变长调用（L133 `mcnt`、L1968 `tt`、
L2641 `tl`、L5091 `w`）。但那些点的做法是 **「变长 count + 把窗口外的 lane 毒化成 `+1e30`」**
（L1957-1963、L5082-5088 的 `Mins/Adds/Muls(-1e30f)/Add` 链，紧接 `CompareScalar(..., w)`）——
正因为尾块会按真实 UB 值参与比较，才必须毒化。**lead 的结论对，理由要换成这一条。**

已按 lead 的方案改成（L3263-3287）：`baseA = base & ~7`（32 B）、`skip = base - baseA`、
`padCnt = (skip + cnt + 63) & ~63`（64 的倍数且 ≤ 448，`CHUNK = 384`）、
`Gather(padCnt)` 之后把 `[0,skip) ∪ [skip+cnt,padCnt)` **逐 lane `SetValue(1.0e30f)`** 再 `PIPE_ALL`，
然后 `CompareScalar(padCnt)`、`GatherMask(gsel, gpid4[baseA], gmku, true, padCnt, ...)`
（dst 恒为对齐的 `gsel`，再标量搬 `sv2` 条进 `ghb`）。

**这条修法的必要性是本地可证的**：L2 里同一套模型去掉毒化后，210 个用例中有 **36 个**的
first-K 与金标不一致；加上毒化后 **mismatches = 0**。

### Bug 3 放宽 `nsel >= kk32` 的整条回退 —— **采纳（略作改写），已改**

- 取消 `nsel >= kk32 ⇒ ovf`：命中数够 K 也照样收集（`nsel + padCnt <= 576` 才是容量门），
  最后按 512 号块分桶 + 块内插入排序，**只取前 `min(nsel, kk32)` 个最小 `j`** ⇒ 严格 first-K 不变。
- 门槛不能简单换成 `hEst < 256`，否则 `v2151` 那种回归会重开。改成**按"基线预计扫多少块"摊销**：
  ```
  hPess  = 2·hEst            // 命中密度按 2× 悲观（防聚集），只会高估基线成本
  scanPts= kk32·n / hPess
  blkBase= clamp(scanPts/512 + 1, 1, nu)
  sv     = blkBase - bc      // 省下的 512 块数；bc = 3×3 邻域要扫的块数
  worth  = (hEst <= 400) && (sv >= 2) && (nq·sv·480 >= n·164)
  ```
  ⇒ `h ≥ K` 的查询**在基线仍然很慢时（`blkBase` 大）照样进 2D**，而基线一个块就早退时进不来。
  这比 `hEst < kk` 和 `hEst < 256` 都更贴机制。

## 算法（三步，全 UB）

- **T1 精确 bbox**（标量一遍）。**必须精确**：bbox 偏小 ⇒ 右侧越界点被钳进末格、查询仍在中间格 ⇒
  3×3 邻域漏配对（`bx1 = mnx + 0.3·span` 的反例距离可任意小）；偏大安全但采样必偏小 ⇒ 这一遍不能省。
- **T2 网格**：`gx = clamp(⌊spanX/r⌋,1,16)`、`gy` 同；`gx·gy ≥ 16` 否则回退。**真 2D 的意义**：
  v2151/T44 的 1D y-band 要求 `5·w3 ≤ n` 才能拉出连续带，这里对 `n` 与 `gx/gy` 形状**无约束**。
- **T3 UB CSR**：计数 → 前缀和 → `j` 升序散射，存 `id*4`（同时当 `Gather` 的字节偏移表与 `GatherMask` 源，
  省一张表）。每格内点号天然升序。
- **T4 扫描**：3 个连续 y-row 段 × `[lx,rx]` 三格 → `Gather` 取候选 x/y → `Adds/Mul/Adds/Mul/Add` 算 `d2`
  → **毒化窗口外** → `CompareScalar(≤ r2)` → `GatherMask` 压实成命中点号（L3250-3353）。
- **T5 严格 first-K**：命中按 512 号块计数分桶（桶容量 48）+ 块内插入排序 ⇒ 块升序 × 块内升序
  = 全序升序 = **扫描序 first-K**。`ovf`（容量/桶溢出）时**不置 `fastMask` 位** ⇒ 该查询交回原主循环
  从零重算，逐位不变。

## UB 预算（不新增 tensor 空间）

| 区域 | 字节 | 用途 |
|---|---|---|
| `uRAW` 99456 | 32,768 + 2,048 溢出到 `uIXC` 头 | `gpid4` = `alN + 512` int32（512 尾部保护区必须先填 0，否则 `Gather` 读到未初始化偏移） |
| `uIXC` 132224 起 | 13,872 | 网格工作区：`gcur`/`gcnt`/`gpx`(兼 `gsel`)/`gpy`/`gd2v`/`gmkr`/`ghb`(576)/`gbin`(768)/`grow`/`gbc` |
| 合计 | 48,688 / 57,856 可用 | `static_assert(... <= 148608)` 编译期兜底（不碰 `uT0` 的 `tmp8/tmp1`） |

`g2d == false` 时这两块一个字节都不碰 ⇒ 不惩罚没进入的 shape。

## 本地验证（`python -B build/v2153_verify.py` ⇒ **exit 0 / ALL GREEN**）

| 层 | 结果 |
|---|---|
| **L1 静态红线** | 全绿（4 文件 356,289 B / 7 条禁用原语 0 次 / `noinline` 未增 / `SyncAll` 1→1 / 单一 `if (g2d)` 入口 / `workspace=0` / `op_host` 逐字节同基线 / `{`与`}` 各 +62 平衡） |
| **L2 算法等价** | `numpy float32` 复刻「标量 first-K 金标」vs「真 2D 网格（含 32 B 对齐 + 64 倍数窗口 + 毒化 + 空槽 `-1` 全量对拍）」：`n∈{512..8192} × kk∈{1,3,5,9,15,20,31} × r/span∈{0.03,0.08,0.10,0.15,0.40}` = **210 用例**，含越界/贴 bbox 角/`r=0`；**`mismatches = 0`**（2D 臂进入 168 次） |
| **L2 反证** | 同一模型**去掉毒化**后 36 个用例出错 ⇒ Bug 2 修法既必要也充分 |
| **L3 门槛经济性** | 进入率 **7/120 = 5.8 %**（`nq=300`/核、`bn=40`）；进入样本：`n=2048 r/span=0.03` 候选 72 点/查询（**28.4× 压缩**）、`n=4096 kk≥15 r/span=0.03` 候选 144 点（28.4×） |

## ⚠️ 本地无法验证的部分

**`build/_suite_vec.py v2136-c2-thin-unlock`（基线自己）就编不过 B 列**：`'MTE2_S' is not a member of
AscendC::HardEvent` / `'MrgSortSrcList'` / `'MrgSort'` / `'Sort32' was not declared` ——
`build/research/2dtile/shim2dt.h` 没实现这四个符号，而 `RadiusGlobalCSR` 用到它们。
⇒ **v2136 血统（含本包）的「29 用例 PASS」在本机不可能达成**，A 列能编过、B 列编不过；
**这不是本包引入的**（基线同样失败）。⇒ 本包**没有**在本机跑过内核语义，真机语义须 910B3 预检 + 一发判题。

## 预期增益 + 预登记判据（全部 `[UNVERIFIED]`）

| shape | 基线每查询扫块 | 2D 每查询 | 预期 |
|---|---|---|---|
| `n=2048, kk≥9, r/span=0.03` | 4 | ~1 + 建表摊销 | 约 2~3×（该查询维） |
| `n=8192, kk=31, r/span=0.03` | 16 | ~1 | 约 3~4× |
| **判题 c6 实际（命中率 10~20%）** | 1~2 | — | **进不来，走原路 ⇒ 0** |

⇒ **诚实定位：本炮不承诺 c6 判题变快，它承诺「c6 上不变慢 + 稀疏尾区间换族」。**

**预登记判据（任一命中即判负、立即回滚）**：
1. c6 µs **> 190.704**（基线）⇒ 负；
2. 插桩 c6 上 `g2d` 进入次数 = **0** ⇒ 价值 0（不许记成"验证过"）；
3. 任一格 WA / RE ⇒ 契约破，负；
4. c4/c5/c7 任一格变慢 ⇒ UB 布局移位税兑现，负。

兑现条件：c6 进入率 > 0 **且** c6 µs 下降 > 1 %（c6 每 1 % 只值 0.007 均分）。

## 为什么不是已封方向

- **不是块级 AABB 预筛**（跳过率恒 0.000）：那是在原始点序上做块级盒；这里先按空间重排点再按查询格取邻域，候选压缩 **28.4×**（L2/L3 实测）。
- **不是 `v576-qgrid-csr` 的标量内层**（慢 4.9×）：这里 3×3 邻域是 `Gather + 5 op + GatherMask` 纯向量。
- **不是 `v1542-c6csr`**（`r/L↔h↔C↔UB` 方程不自洽）：本包 UB 账自洽，CSR 落在载入后空闲的 `uRAW`。
- **不是 `v2151`/T44 的 1D y-band**：那条要求 `5·w3 ≤ n` 且限 `kk≤8 ∧ n≥2048`；本包对形状无约束、`kk∈[1,31]`。

## 已知弱点（不许隐藏）

1. **建表是 O(n) 标量**（3 遍 ≈82 cycle/点），`n=8192` 时 ≈672 K cycle ≈ 整核预算的 1.8 倍 ⇒ 只有 `nq` 大
   （判题 c6 每核 ≈300）才摊销得掉；`nq` 小时 `worth` 门自己挡住。
2. **每查询 3 段 × 至多 2 个 384 候选块**，每块多一次 ≤70 lane 的标量毒化写（≈250~520 cycle）；
   候选越界到 576 槽会整条回退（正确但变慢）。
3. **`Gather` 一次 ≤448 候选**（窗口上限），候选更多的格要分块。
4. **未在真机跑过**：所有 API 签名逐字抄 `RadiusUbDirect` 里已跑过的用法，但没有一次实际编译/执行。
