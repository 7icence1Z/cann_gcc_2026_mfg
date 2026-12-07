# v2283-c6-ubsort —— c6 UB 自建点表（`Sort32`+`MrgSort` 排键，替掉 40 行 GM 直方图 + 5 道 `syncAll`）

## 🔴 现状：**骨架未接线，禁止发炮**
`op_kernel/radius.cpp` 目前**与 `v2278-c6-rowdirect` 逐字节相同**（md5 `1f7dc1a88d490dcbb7f4cbbad4a6c066`，345 247 B / 6 160 行）。
本目录先占位、先过门禁（34/34 与父包同），**新臂一行代码还没接**。谁在这一版上发炮 = 发了一发父包，收益恒 0。

## 血统与唯一变量
- 血统：`ops/radius/v2278-c6-rowdirect/`（34/34 + `bn=40` 14/14 PASS，md5 见上）
- **唯一变量**：DD==2 臂的**建表阶段**（S1–S4）从「40 核协作写 GM 直方图（`gO` 里 `2×40×C×4`，C=576 时 184 320 B）+ 5 道 `syncAll` + 每核 2048 点 GM 往返」
  换成「**每核在 UB 里用自己的 `Sort32`+`MrgSort` 把全部 `n≤8192` 个点按键 `cellId·8192 + pointId` 排序，得到保序点号表**」。
  **查询侧（S5/S6 的四条写回腿、`kDir`、first-K、`(-1,-1)`、`r=0`）逐字不动** ⇒ first-K「扫描序」契约不可能被碰坏（这是选这条路的第一理由）。

## 为什么不是 scatter（lead 已警告的雷）
8192 次标量 `SetValue` = `8192 × 7.4 = 60.6k cycle ≈ 34 µs`/核 ⇒ 直接吞掉全部收益。**必须走排序**。

## fp32 键精度核算（逐位无损，已核）
`cellId < 1024`、`pointId < 8192`（c6 分箱 `n < 8192`）⇒ 键 `cellId·8192 + pointId ≤ 1023·8192 + 8191 = 8 388 607 < 2^23 = 8 388 608` ✓
⇒ `[0, 2^24)` 内的整数在 fp32 里**每一位都精确**，`Sort32` 的比较不会出现并列/精度抖动。
⚠️ **`Sort32` 是降序**（本仓既有用法一律靠取负或反向索引回正）。本臂必须用 **负键** `-(float)(cellId·8192 + pointId)` 排序，
排完再取反回正，才能得到「`cellId` 升序、组内 `pointId` 升序」——这正是现 `gSJ` 的语义。

## ⚠️ UB 账修正（2026-12-03 05:5x，读 `RadiusCsrUB` L3588–3621 后）

`spA/spB` 只有 `spcap = 2*nmax = 2048` 个 float 槽（`nmax=1024`，DD==2）⇒ **不能当归并工作区复用**。
`Sort32`/`MrgSort` 排的是 `(value, index)` 对（每元素 8 B），要排 8192 个必须 `8192×8 = 64 KB` 一块、双缓冲 128 KB；
再加「全点集坐标 64 KB」= **192 KB > 188 928** ⇒ **「全点坐标 + 全点表同时驻留 UB」不成立**（§5b 里那一条作废）。
⇒ 本包的**收窄范围（定稿）**：
- **只换建表**：键 `cellId·8192 + pointId` 的 8192 元素排序改成 **两半各 4096**（每半 32 KB 对 + 双缓冲 64 KB，峰值 64 KB ✓），
  再 `MrgSort` 合并两半（dst 64 KB，可与前半复用则峰值仍 64 KB）；
- **点坐标仍从 GM 读**（S5 逐字不动）⇒ 「0 次 GM 池 DMA」这条**放弃**，只保留「0 道 `syncAll` + 0 次 GM 标量 scatter + 释放 `gO` 里 320 KB 直方图」；
- 收益因此**小于**原估计（预计 10~25 µs，不是 40 µs），**必须实测，禁止预支均分**。

## 🔴 结构结论（2026-12-03 06:0x，读完 `RadiusCsrUB` L3588–3672）：**「0 道 `syncAll`」与「S5 逐字不动」不可兼得**

S5 的池是 **UB 张量** `ppx/ppy/ppj`（`oPX/oPY/oPJ`，各 `pcap=4096` float），由 `RadiusCsrPoolLoadH`（L4145）按批从 GM 装；
建表结果落在 **GM** `gSX/gSY/gSJ`，40 核协作写 + 5 道 `syncAll` 就是为了「谁写哪段」。
⇒ 若每核自建全表却仍写 GM，则 **40 核往同一段 GM 写同一份内容**（官方明写：同地址并发访问有额外时延）⇒ 必负；
⇒ 要真省掉 5 道 `syncAll`，**S5 必须直接吃 UB 里的表**，即**必须改 `RadiusCsrPoolLoadH` 的取数源**、并重排 UB 布局（现 `ubEnd` 已 188 928，全点坐标 64 KB **没有空位**：`ppz` 死区仅 16 KB、`[]` 尾部仅 1 536 B）。
⇒ **代价**：UB 布局重排 + 池取数改写 + 排序树，**三项都在「查询侧逐字不动」之外**。这就是本包的真实工作量（不是接线问题）。

## ✅ 骨架已落地（2026-12-03 06:1x，`build/v2283_scaffold.py` 幂等生成）

- kernel = `v2278` 的 md5 `1f7dc1a8…` base + **`RadiusC6Ub` 结构体**（只有常量与 `static_assert`，**无可执行逻辑**）；
  当前 `348 513 B / 6 204 行 / CRLF=0 / md5 88aadfa1d39ecbcf3ed6ea43ea65a706`，**34/34 PASS**。
- **字节账已由编译器验证**（不是我手算）：`static_assert(ubEndC6 <= 188928)` 与 `srtEnd <= 188928` 均通过 ⇒
  查询阶段 **187 680 B**（`px/py` 65 536 + `pid` 32 768 + `cOff` 4 100 + 池 57 344 + `row32/row64` 24 576 + `qcb/msk` 3 328 + 对齐补 28），
  排序阶段 **131 072 B**（8192 对 keys + 8192 对 dst，从基址 0 起，此时坐标/pid 未装）⇒ 两个峰值都 ≤ 188 928 ✓；
  8 个向量基址的 `% 32 == 0` 断言也全部通过 ✓。
- `oPOL` 不能用类内 `constexpr` 成员函数求（`A32()` 在该点尚不完整），**写死** `align32(102404) = 102432`。

## 🔴 门禁覆盖范围（新发现，接线的同学必读）

`run_suite.py` 只编译 **`[CORE-BEGIN]`(L12) .. `[CORE-END]`** 之间（`ab.SIM.extract_core` 按两个标记切）。
⇒ 本包第一版把 `RadiusC6Ub` 追加在**文件尾（CORE-END 之后）**，门禁**根本没编译它**（假绿，已排除）。
⇒ 新臂代码**必须插在 CORE 内**；`RadiusGlobalCSR`（L4186）在 CORE 内 ⇒ 接线调用点会被门禁编译 ✓，
但 `KernelRadius::Process` 的 dispatch（CORE-END 之后）门禁不覆盖 ⇒ 入口改造要尽量小、逐字复核。

## 📦 体积预算

4 文件 = **376 306 B**（kernel 348 513）⇒ 距 `< 389 000` 还剩 **12 694 B**，新臂代码约 **350 行**上限。
排序树的 `Sort32`/`MrgSort` 调用形态直接照抄 `RadiusSortGP`(L3762)/`RadiusSort256`(L3718)，避免体积膨胀。

## 🧩 复用模板已定位（2026-12-03 06:0x 读码结果，接线的同学直接照抄这三处）

1. **查询循环模板 = `useHalo` 腿（L5423–5464）**，它已经是「逐查询标量扫池 + `row32` 追加 + `Cast` + `DataCopyPad`」的
   最小形态，正是本臂要的：`Duplicate(row32,-1,kk8)` → 逐候选 `dx*dx+dy*dy <= a.r2` 追加 → `Cast(row64,row32)` →
   `DataCopyPad(gO1[qi*kk], row64, {1, kk*8})` → `pCN[qi]=cnt`。**新臂只需把池的取数源从 GM 换成 UB**
   （`pSX/pSY/pSJ` 是 GM 指针视图；换成 `px/py/pid` 的 `GetValue`），其余逐字不动 ⇒ 输出约定零风险。
   ⚠️ 该腿**只写 `gO1`**（j 列表）；`gO0` 在另一处（L5693+）⇒ 接线前必须先确认 `gO0` 的语义（本臂不能漏写）。
2. **排序模板 = `RadiusSort256`（L3718–3740）**：`Sort32(spA, sf, idx, 8)` + 两级 `MrgSort`，专为 3×3 池（256 lane）
   按**原始 j 升序**排好 —— 正是 first-K 需要的保序。它吃 `RadiusCsrUB<DD>&`，本臂要**照抄这 25 行**换成自己的缓冲区。
3. **参数面 = `RadiusCoreArgs`（L14–39）**：`x/y`（`__gm__ uint8_t*`，需转 float 指针）、`n/m/k/q0/q1/r2/r/ignSame/o0/o1/bn/bid`。
   查询坐标**不在** args 里，与点共用 `x/y`（单批同集）；`q0/q1` 就是本核查询区间。

## ✅ 新臂已实现并接线（2026-12-03 06:2x，`build/v2283_arm.py` 幂等生成）

**唯一变量**：新增 `RadiusC6UbSort(const RadiusCoreArgs&)`（**非模板**、纯 UB、0 `SyncAll`、0 GM scatter、
0 直方图、0 `Sort32/MrgSort`、0 池 DMA、0 逐查询排序），挂在 `RadiusGlobalCSR` 函数体**第一行**
（`if constexpr (DD == 2 && !FP16) { if (RadiusC6UbSort(a)) { return true; } }`），
且函数定义插在 `template <int DD, bool FP16, class SyncFn>` **之前**（同处 `[CORE-BEGIN]..[CORE-END]` 内 ⇒ 门禁真编译）。

**门（任一不满足即 `return false` 回退父路径，零风险）**：
`!a.seg && a.bx==1 && a.by==1 && 0 < a.n <= 8192 && 1 <= kk <= 64 && kk%4==0 && a.r > 0 && !a.probe`。

**算法**（`kk <= 64`、`n <= 8192`、DD==2 交错 `(x,y)`）：
1. 点 `x/y` 用 2D `DataCopyPad`（`blockCount` 点、`blockLen` 4 B、`srcStride` 4 B）**解交错常驻 UB**（`px`/`py` 各 32 KB）；
2. 逐查询 2048-lane 满宽扫 `Adds(-qx)/(-qy) → Mul → Mul → Add → CompareScalar(LE) → GatherMask`，
   **按 id 升序压实** ⇒ 命中天然 `j` 升序 ⇒ first-K 直接取前 `kk` 个；**命中满即早停**（`cnt == kk` 跳出块循环）；
3. `gO1` = (`j`/`-1`)、`gO0` = (`qi`/`-1`)，每行 `Cast(int32→int64)` + `DataCopyPad(blockCount=1, kk*8 B)` 直写
   （`kk%4==0` ⇒ 行首 32 B 对齐，绕开 507035）；`ignSame` 逐命中跳过 `j == qi`；`r == 0` 直接回退（契约全空槽）。

**UB 账（绝对偏移，全部 32 B 对齐）**：`px`0 / `py`32768 / `dx`65536 / `dy`73728 / `d2`81920 / `ramp`90112 /
`hits`98304 / `mask`98816 / `rowJ`99072 / `rowI`99584 / `o64`100096 ⇒ **峰值 101 120 B ≤ 192 512 B**。

### 验证读数（本机，语义级，**T93 整改后** 2026-12-03 06:3x）

| 门 | 结果 |
|---|---|
| `python -B build\v2202_suite\run_suite.py v2283-c6-ubsort` | **`RESULT: PASS`（34/34）** |
| `python -B build\v2283_armprobe.py`（`bn=40`，**50 例**） | **`RESULT: PASS`**：`k ∈ {10,12,15,16,20,28,30,31,32,64}` × `r ∈ {0.126,2.0}` × `ign ∈ {0,1}` + `n ∈ {5000,7777,6144,8192}` + `r=100` 稠密压测 ⇒ **全部 40/40 核进新臂**、`Σnq == m`、golden **逐字节一致** |
| 4 文件总量 | **381 180 B**（kernel 353 387 + host 22 801 + tiling 1 562 + key 3 430）< 386 000 ✓ |
| `CRLF` | **0**（4 个文件全是 0）✓；kernel md5 `8100fdcb80861d8092bdcef410a060f9` |
| `workspace[0]` | **0**（`op_host` 未动）✓ |
| `SyncAll` | 新臂 **0 次** ✓ |

### T93 整改（对 lead 五条审计的落实）

1. **`hi` 128 → 2048 int32**（8 KB）：`GatherMask(len=2048)` 满块可写 2048 个，原 128 会踩穿 `mk/rj/ri/o64`。基址全部顺延，峰值 **136 192 B** ≤ 188 928 B。
2. **点加载改 1D `DataCopy` + `Gather` 解交错**（照抄本文件 L3922/L517 真机已验证写法）：`DataCopy(rw, gx[p*2], 2*bulk)` → `Gather(px, rw, rpi, 0u, bulk)` / `Gather(py, rw, rpi, 4u, bulk)`；**弃用 2D `DataCopyPad(blockLen=4)`**（真机按 32 B 对齐补零，本地 shim 不建模）。
3. **`ignSame` 截断 bug 修掉**（不再提前截 `got`，循环内 `cnt >= kk` 才停）；**尾部 pad 到 64 倍数**（`px=1e30, py=-1e30 ⇒ d2=inf` 恒不命中），`CompareScalar` 的 `calCount` 恒 64 对齐。
4. **每条向量 op 之后插 `PipeBarrier<PIPE_V>()`**（`Adds/Mul/Mul/Add/CompareScalar/GatherMask` 六处 + `Cast` 前后）。
5. **`kk` 全解锁（1..64，含 `k%4≠0`）**：`ramp` 改 8 次 `SetValue` + 倍长 `Adds<int32_t>`（v719 已验证）；写回按 **4 查询打包**（`qi*kk*8 = (qi/4)*32*kk` ⇒ 恒 32 B 对齐），头尾 ≤3 条零头走 `RADIUS_ROWSCAL` 标量写。
6. **`segA` 未改**：它只影响 `seg ∧ bx>1` 的形状（c2/c8），**与本臂的 `!seg` 门无交集**，而 T92 的 `c2 = 6.727 µs` 正是在它原状下测得（c2 地板 `t0(20)+prep = 6.471`，已在贴地）⇒ 翻成 `false` 属于**第二变量**且只能把 c2 推离地板，等 lead 确认后再单独一炮。

### 已知风险（发炮前必须知道）

1. **本机无法证性能**：早停路径的收益只能由判题机读数判定。预期方向：每查询通常 **1 块**（7 条 2048-lane 向量 op），
   比父路径的「池组装 + 逐查询排序 + GM 池 DMA」便宜；**稠密 `r` 也早停**（首块就凑满 `kk`）。
   反证条件：若 c6 仍是 ~186 µs，说明瓶颈不在池/排序而在写回，本线关。
2. **`kk % 4 != 0` 回退**：判题 c6 若 `k % 4 != 0`（如 `k=10/15`）则新臂不触发、收益为 0（但**不会更慢**）。
3. **`n > 8192` 回退**：c6 分箱 `n < 8192`（`v534-nruler`），符合；其余格与本臂无关。

## 预登记判据（接线后必须全绿才算成）
1. `python -B build\v2202_suite\run_suite.py v2283-c6-ubsort` **34/34 PASS**（与父包逐例同）；
2. `python -B build\v2278_ext_b40.py` 全矩阵 PASS，且插桩证明 **40/40 核进新臂**、**新臂内 `syncAll` 计数 = 0**、`Σnq == m`、golden 逐字节；
3. 新臂内部自检：UB 排出的点号表与父包 GM 建表结果**逐元素相等**（不符即 `return false` 回退父路径）；
4. 红线：`ubEnd ≤ 192 512`、32 B 对齐、4 文件 `< 389 000 B`、CRLF=0、`workspace[0]=0`、无 `PRINTF/getenv`。
5. **反证条件**：若新臂建表本身 ≥ 父包 S1–S4 的实测耗时，则本包判负（预计不发生，但没量过就不许当成真）。

## 待办（按顺序，下一窗做）
1. **UB 账定稿**：键 32 KB（8192×4）+ 点号表 32 KB + 点坐标 x/y 64 KB + 格偏移 4.6 KB + 归并工作区（复用 `spA/spB` 2×8 KB）+ 查询面/行缓冲
   ⇒ 合计 ≈ 151 KB，`ubEnd ≤ 188 928` ✓；**`C` 可从 576 抬回 1024**（9 邻域 ~72 点），但要先确认 `gO` 容量式仍成立。
2. **排序树**：8192 键 = 4 段 × 2048，各用 `RadiusSortGP`（L3762，真机已验证）排，再 2 级 `MrgSort` 合并；每级 `PipeBarrier<PIPE_V>`。
3. **格偏移**：对排好的键做 576/1024 元素前缀（`RadiusSortTabs` L3742 同款 `Adds` 链），不 scatter。
4. **接线**：`RadiusGlobalCSR` 开头加门（`DD==2 && !FP16 && !a.seg && bx==1 && by==1 && n<=8192 && kk<=64`），失败一律 `return false` 回退；
   父包那条 `stB=0`+S6 的路径原样保留当 fallback。
5. **验证顺序**：先跑单例 `csr-c6-k12-n8k b40` 的**自检相等**（判据 3），再跑 34/34，再跑 `bn=40` 矩阵。

## 已知风险
- 每核要排 8192 个键（×40 核冗余），预计 8~11 µs/核；若父包 S1–S4 本就不足 15 µs，**净收益可能 ≈ 0**（必须实测，禁止预支均分）。
- 4 文件体积：新臂会加 ~200~300 行（≈15~25 KB），当前 345 247 B ⇒ 距离 389 000 B 仍有 ~43 KB 余量，但要盯住。
- `build/` 与既有包一律不改（`v2278-c6-rowdirect` 保持原样当 fallback）。
