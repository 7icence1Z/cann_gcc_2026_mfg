# `v1380-us4planA` —— 命中槽「整行向量生产」（Plan A 的实现包）

> sid：**未发**（本包从未提交平台；包内只记自己这一炮的 sid，没有就不写别人的）。
> 交付日期：2026-11-26。本文件替代从父包复制过来的 `NOTES.md`。

---

## 1. 血统

| 项 | 值 |
|---|---|
| 直接父包 | `ops/radius/v940-c2vec`（整目录复制，**判题最佳基线，均分 33.595**）|
| 父包内核 md5 | `3FDCDA816CE866E4E122719D2524F237`（`op_kernel/radius.cpp`）|
| 父包宿主 md5 | `0EF3BB2B99F536484B11AAAA63611DA5`（`op_host/radius.cpp`）|
| 本包内核 md5 | `CF453EAD72B6D63F29AC03F2B6AF51DD` |
| 本包宿主 md5 | 与父包**逐字节相同**（未改一个字节）|
| 设计来源 | `build/cb01/plana1/NOTES.md` §4（唯一变量）+ `build/cb01/root/OPLAW.md` |
| 覆盖台 | `build/cb01/us4pa/`（自建，含两次仪器翻车的完整记录）|

**未采用**：`v1220-cellqy`（判题差）；`ops/radius/v1300-us4plana`（**误名、已退役**，里面是 pre-a8 的 4 槽
`v1231-idrow`；Plan A 的真身是 `ops/radius/v1231-idrow/`）；`v1310-c3slot`（与 `v1231` 冗余、已退役）。
`RadiusCellGroup` / `RadiusCellRows` / `RadiusQueryCells`（cells 臂）**一行未动**。

---

## 2. 唯一变量（具体到文件与行）

**`op_kernel/radius.cpp`，`RadiusGridScan` 内**：把「逐命中标量取出 + 逐槽标量填空」换成
**一批查询一次 `GatherMask` 压实 + int32→int64 `Cast` 整行写命中槽**。

| # | 行 | 改动 |
|---|---|---|
| 1 | L948–952（注释 L940–947）| `#if defined(FPGATE_LAND)` 下的 `Cast(LocalTensor<int64_t>, const LocalTensor<int32_t>&, RoundMode, int32_t)` **前置声明**（本地 shim 只有 `int64→int32` 方向，补一个方向；真机不编这一块）|
| 2 | L1146–1147 | 闸 `rowA`（见 §4）|
| 3 | L1148–1149 | 两块舞台：`ixi`→`oIX`、`stg`→`oTT`（**都是父包已有的空槽**，见 §5）|
| 4 | L1151–1173 | 槽号恒等表：8 个 `SetValue` 种子 + `PipeBarrier<PIPE_ALL>` + 倍长 `Adds(ixi[L], ixi[0], L, m)` |
| 5 | L1305 起 | `ignSame` 的 `GRID_FAR` 毒化（`d2` 命中 `j==i` 时把距离设成远值）|
| 6 | L1316–1371 | 主支路：`Adds(ixi …nbase-nbasePrev…)` → `GatherMask(stg, ixi, mk8, …)` → `nhA/capA/ntA` → `rowRel=q*kk` → `if (cntq==0) { wA = ntA&~3; Cast(sk.u1[rowRel], stg, CAST_NONE, wA); …; Duplicate(stg, qi, wA); Cast(sk.u0[rowRel], stg, CAST_NONE, wA); }` + 标量残差 `[wA, ntA)` |

**没有改**：`blockDim` / `numBlocks` / `wide_axis` / `op_host` 的 `cap`；`u.packet` / `u.slab` / `NB` / `nc` /
造表 / `prep`；输出布局；`tiling_key_*.h`（一个字节都没动）。
`workspace` 仍**严格 0**；源码 **155 669 B < 390 KB**；无 `PRINTF` / `getenv` / `(float)(<无符号表达式>)`。

### 2.1 为什么不是已闭方向

- **不是"造表向量化 4/4 RE"那条线**（v365/v371/v370/v640）：本包用 `Adds<int32_t>` 是**活的**
  （`v719-tabdouble` 判题 8/8 Pass、每格都真跑），且本包的建表**只建一次恒等表**、之后只做一次平移 `Adds`。
- **不是 `v1231-idrow` 的复读**：本包修掉它的两个结构性洞 —— ① `m4 < 8` 的 32 B 写粒度洞
  （改为 `wA = ntA & ~3` + 标量残差，**永不发出非 4 对齐的 `Cast`**）；② `ignore_same_index`
  与向量写冲突（`GRID_FAR` 毒化）。并且**闸里绝不含 `a.seg`**（父包 plan-a 那版写成 `!a.seg`，
  把最值钱的 c2/c8 结构性关在门外）。
- **不是写端攒批**（v381/382/383/384/604/606/608 已闭）：本包不改落盘手法，改的是**填空**手法。

---

## 3. 覆盖与实测触发（判题拓扑 `bn=20/40`，`build/cb01/us4pa/`）

| 格 | `bn` | 每核 `ok` | 新支路查询数 | 向量写次数 | `Σnq == m` |
|---|---|---|---|---|---|
| c1 | 20 | **160/160** | 450 | 450 | 75 ✔ |
| c7 | 20 | **160/160** | 450 | 450 | 75 ✔ |
| c2 | 20 | **0/160** | 0 | 0 | 20 ✔ |
| c8 | 20 | **0/160** | 0 | 0 | 20 ✔ |
| c3 | 40 | **240/240** | 38 645 | 4 159 | 1250 ✔ |
| c3late | 40 | **80/80** | 22 500 | 1 673 | 1250 ✔ |
| c6 | 40 | **240/240** | 6 445 | 1 666 | 512 ✔ |

- 自建 c3 fixture：`m=1250, n=16385, k=64, D=2, fp16, bn=40`，密度按判题口径反解（`h ∈ {0,37,90}`，
  37 = 判题实测档），**没有**用 `build/v1032_pc.py` 的 `cells-c4like-dense64`（那是 `h≫k` 的反向区）。
- c3 `h=37` 单档：`ok=40/40`、`nhsum=44 903`、`ntsum=5 620`（**输出槽覆盖率 12.5%**）。
- c6 fixture：`m=512, n=4096, k=16, D=2, fp32, bn=40` ⇒ `ok=240/240`。**c6 只报触发，不报增益**
  （`h` 太小、判题 `m` 未知 `[UNVERIFIED]`）。
- **c1/c7 逐密度**：`r=0` 不触发；`r=0.1/0.126` 覆盖 67% 输出槽；`r=2.0` 覆盖 **100%**（`ntsum = m·k = 2400`）。
- **c2/c8 = 结构性 no-op，原因是本包自己的摊销门 `(qs1-qs0) >= 2`**：这两格 `m=20`、`bn=20` ⇒ **每核 1 条查询**，
  建表 438 cycle 摊不掉，改了对它们只会更慢。**本包不解决 c2/c8**（它们恰是最值钱的两格，0.069 均分/%）。
- ⚠️ 覆盖读数曾被**两个仪器缺陷**污染（`compose(KB,'B')` 编译错臂、hostsim 的 `a.o0` 堆对齐让 `bs` 第 9 项
  恒假 ⇒ 覆盖由 malloc 决定），修复过程与证据见 `build/cb01/us4pa/NOTES.md` §2/§3。
  **修复后**才有上表；负对照 `--break=hitoff` 在 c3 `bn=40` 上产生 **4/6 用例 `DIFF`** ⇒ 向量写确实是输出的生产者。

---

## 4. 闸（九项，`rowA`）

```cpp
const bool rowA = bs && ((kk & 3) == 0) && (kk <= (int64_t)NB) && (ntab >= 8u) && ((qs1 - qs0) >= 2);
```

- `bs` = 父包 L1125–1128 的 burst 闸（**未改动**）：本核完整拥有整段槽区间 + `nslot ≤ WSLOT` + 三处 32 B 对齐。
  新支路是**挂在 burst 落盘通道上**的，`sk.burst` 为假时父包直接走 GM 标量写，本支路结构上不能接。
- `kk % 4 == 0`：行首 `q*kk*8` 才是 32 B 整数倍 ⇒ `Cast` 的 dst 对齐达标。
- `kk <= NB`：int32 舞台（`NB*4 B`）放得下一行。
- `ntab >= 8`：倍长建表至少要 8 个种子。
- `nq >= 2`：把 438 cycle 的建表摊销到至少 2 条查询上（c2/c8 只有 1 条 ⇒ 退回父包，见 §3）。
- **绝不含 `a.seg`**（硬约束：只为形状量设闸）。
- 闸全在 `RadiusGridScan` 内，`ok` 的逐核计数见 §3；任何一个核 `ok=0` 那格收益按 0 计。

---

## 5. UB 布局（按 `DD` / `FP16` 展开）—— **新增 0 B**

| 槽 | 大小 | 谁分配 | `DD=2` | `DD=3` | `FP16=0` | `FP16=1` | 本包用途 |
|---|---|---|---|---|---|---|---|
| `oIX` | `NB*4` B（8 192 B）| 父包 L981 分配、L982 `(void)oIX;` 明写"已无消费者" | 用 | 用 | 用 | 用 | `ixi`（int32 槽号表）|
| `oTT` | `NB*4` B（8 192 B）| 父包 L980（`tt`/`sel` 同址）| 用 | 用 | 用 | 用 | `stg`（int32 命中下标舞台）|
| `oW0`/`oW1` | 各 `WSLOT*8` B（各 32 KB，`WSLOT=4096`）| 父包 L996–998（`oW0=(ubEnd+63)&~63` ⇒ 恒 64 B 对齐）| 未改 | 未改 | 未改 | 未改 | 命中槽 int64 行（`sk.u0/u1`）|

- **`oIX` 的容量恒等于 `NB*4 B`，而 `ntab = min(n, NB)`** ⇒ `ixi` 索引 `[0, ntab)` 永远在界内，**与 `DD`/`FP16` 无关**。
- 本包的槽号是**恒等表**（`ixi[e] = e`，单位就是槽号），所以 **`st = DD*4` 这个量在本包里根本不出现** ⇒
  "c3 是 D=2 所以 `st=8` 不是 12"这条对本包无影响（本包不需要按 `DD` 特化）。
- `oW0/oW1` 按 `WSLOT = 4096` 槽**满额**分配，本包只写前 `nslot = nq*kk` 个（`bs` 保证 `nslot ≤ WSLOT`）
  ⇒ 不会写出缓冲。
- `oIXB`（`NRC_GM_PLANE ? 0 : NB*4`，L983）是父包的字节偏移表槽；本包**完全不碰**它
  ⇒ 不会因为动 UB 槽把 c3/c6 的收益清零。
- `oTT` 与父包的 `tt`/`sel` 同址：本支路只在 `!segGate` 上跑，而 `segGate` 真时才用 `sel` 走分段压实
  ⇒ **两支互斥**；`tt` 是 `d2` 算术链的临时量，本支路所有使用点都在 `CompareScalar` **之后**
  （与父包 `sel` 的复用位置逐位相同）。⚠️ 这条是**顺序推理**，本地顺序执行看不见别名冲突 ⇒ §9 第 6 条。

---

## 6. 📋 API 面静态审计（类型对 / TPosition / 对齐 / 覆盖范围 + 文件行 + 文档行）

审计范围：**本包改动区与它依赖的全部设施**（`L1130`–`L1530`，即 `RadiusGridScan` 的块载入 → 算术 → 压实 →
填空 → 落盘全链）。本包未改区域的其它调用点（输入 prep、别的臂）逐字同父包，不在本表。

文档列口径：`_Cast_official.md` = `build/cb01/root/_Cast_official.md`（本机存档的官方 `Cast` 页，
版本 URL：`https://ascgit.com/.../type_conversion/Cast.html`，34 913 B）。该页有 10 张分芯片表，
**Atlas A2 表在 L221 起**（`<!-- npu="910b" -->` 在 L219）。`GatherMask` / `Gather` / `DataCopyPad`
**本机未存档官方页** ⇒ 该列写 `[UNVERIFIED-文档未存档]`，依据换成"shim 语义 + 8/8 判题 golden + 父包在判题机上的既有读数"。

| # | 文件行 | 调用 | 类型对（dst ← src） | TPosition | 对齐 / 长度约束 | 覆盖范围 | 文档行 |
|---|---|---|---|---|---|---|---|
| 1 | L1219–1221 | `DataCopyPad(cN, gx[nbase*DD+j], cpp, ppp)` | `float ← __gm__ float`（fp16 时 `← half`）| VECCALC ← GM | `blockLen = DD*4`、`srcStride = (DD-1)*4`、`blockCount = nvu` | 点平面三通道，`[0, nvu)` | `[UNVERIFIED-文档未存档]`（父包原样，未改）|
| 2 | L1235 | `Cast(raw, rawH, CAST_NONE, al*DD)` | **float ← half** | VECCALC ← VECCALC | 长度 `al*DD`；同源异构**必须不重叠**（本处 dst/src 是两块独立槽）| `[0, al*DD)` | `_Cast_official.md` L148（`half → float CAST_NONE`，A2 表在 L221 起，此行在 A2 表内）+ L391（重叠约束）|
| 3 | L1253–1255 | `Duplicate(cN[pf], GRID_FAR, pfl)` | float | VECCALC | `pfl = al - pf` | `[pf, al)` 残留通道毒化 | 非本次审计四类，仅列 |
| 4 | L1258–1260 | `Gather(cN, raw, ix, 0/4/8u, nvu)` | **float**（`raw`/`ix` 均为 float 域）| VECCALC | 偏移按**字节** 0/4/8；`nvu` 个 | `[0, nvu)` 三通道解交错 | `[UNVERIFIED-文档未存档]`；**`Gather` 的 `T` 列表里没有 `int64_t`** ⇒ 这正是本包必须用 `Cast` 而不能用 `Gather` 的原因（父包原样，未改）|
| 5 | L1291–1297 | `Adds(d2/tt, cN, -yyN, al)` | float ← float | VECCALC | `al` 个 | `[0, al)` | 非四类，仅列 |
| 6 | L1333 | `Adds(ixi, ixi, (int32_t)(nbase-nbasePrev), ntab)` | **int32 ← int32** | VECCALC | `ntab` 个；同址（in-place）| `[0, ntab)` | 非四类；`Adds<int32>` 是活的（v719 判题 8/8）|
| 7 | L1339 | `GatherMask(stg, ixi, mk8.ReinterpretCast<uint32_t>(), true, nvu, {1,1,0,0}, selvA)` | **int32 ← int32**（mask `uint32`）| VECCALC | mask 由 `CompareScalar` 生成、`nvu` = 本块点数；`{1,1,0,0}` | `[0, nvu)` 内的命中下标压实到 `[0, nh)` | `[UNVERIFIED-文档未存档]`；`v653-bitscan` 已证 bit 序 **LSB-first**（判题 8/8）|
| 8 | **L1350** | **`Cast(sk.u1[rowRel], stg, CAST_NONE, wA)`** | **int64 ← int32** | VECCALC ← VECCALC | ① A2 **支持**该类型对；② 每次迭代按"字节较大的类型"算 ⇒ int32→int64 **每迭代 ≤32 元素**；③ `wA = ntA & ~3` ⇒ 长度恒 4 的倍数；④ 行首 `rowRel = q*kk`，`kk % 4 == 0` ⇒ 源/dst 都是 32 B 整数倍；⑤ **窄→宽转换必须不重叠**（本处源 `stg`(oTT) 与 dst `sk.u1`(oW1) 是两块不同槽 ⇒ 满足）；⑥ **局部覆盖会把其余 lane 留成未初始化** ⇒ 本包只写 `[0, wA)` 且 `wA` 内全有效 | `[0, wA)` = 命中槽的 `o1`（点号）| `_Cast_official.md` **L241**（A2 表 `\| int32_t \| int64_t \| CAST_NONE \|`）+ **L393**（迭代元素数按大者）+ **L391**（窄→宽不重叠）+ **L527**（局部覆盖其余未初始化）+ **L390**（地址对齐见通用约束）|
| 9 | L1359 | `Duplicate(stg, qi, wA)` | int32 | VECCALC | `wA` 个（4 的倍数）| `[0, wA)` 全部写成查询号（**先清后写**，规避第 8 条的"未初始化"）| 非四类 |
| 10 | **L1361** | **`Cast(sk.u0[rowRel], stg, CAST_NONE, wA)`** | **int64 ← int32** | VECCALC ← VECCALC | 同 #8（源此刻已整段是 `qi`）| `[0, wA)` = 命中槽的 `o0`（查询号）| 同 #8（L241/L393/L391/L527/L390）|
| 11 | L1391 | `GatherMask(sel, ix.ReinterpretCast<int32_t>(), mk8.ReinterpretCast<uint32_t>(), true, nvu, {1,1,0,0}, selv)` | int32 ← int32（mask `uint32`）| VECCALC | 同 #7 | 父包原样（非 `rowA` 时走）| `[UNVERIFIED-文档未存档]` |
| 12 | L1443 | `GatherMask(sel, ixseg.ReinterpretCast<int32_t>(), mkseg, true, 32, {1,1,0,0}, selv)` | int32 ← int32 | VECCALC | `maskCount = 32`（段宽 32 lane，`v648` 的判题纪录就是 32）| 父包原样（`segGate` 支）| `[UNVERIFIED-文档未存档]` |
| 13 | L1504–1505 | `DataCopyPad(gw0[sbase+f], v0, cp)` / `gw1` | **__gm__ int64 ← int64**（UB）| GM ← VECCALC | `cp.blockLen = len*8`、`len = min(WCHUNK, nslot-f)`；`nslot % 4 == 0` 由 `bs` 保证，`sbase` 32 B 对齐由 `bs` 保证 | `[sbase+f, sbase+f+len)` 逐槽落盘 | `[UNVERIFIED-文档未存档]`；**32 B 写粒度只在真机生效**（hostsim 无对齐规则）⇒ 见 §8 |

**审计结论**：本包新增的 3 个真·向量原语（#7 压实、#8/#10 两次 int32→int64 `Cast`）在
**类型对（A2 表 L241 支持）**、**TPosition（VECCALC 内，源 dst 不重叠）**、**对齐（长度恒 4 的倍数、
行首 32 B 整数倍）**、**覆盖（只写 `[0, wA)` 且整段有效值）** 四条上都过；`Cast` 的
"`count==0` = NOP（A2，L401–409）"和"局部覆盖留未初始化（L527）"这两条**没有被本包踩到**
（`wA > 0` 才调用，且调用前 `Duplicate` 整段清）。

---

## 7. 八门输出（2026-11-26 05:2x，本包 md5 `CF453EAD…`）

```text
=== python -B build\_suite_vec.py v1380-us4planA
RESULT: PASS   (0 个用例不一致 / 共 29)
=== python -B build\_suite_cells.py v1380-us4planA
RESULT: PASS   (0 个用例不一致 / 共 8)
=== python -B build\_suite_seg.py v1380-us4planA
   注意：当前 seg 分支是逐查询标量链 ⇒ A/B 同码，本跑 PASS 属**同义反复**；
RESULT: PASS   (0 个用例不一致 / 共 13)
=== python -B build\_golden_cmp.py v940-c2vec v1380-us4planA
RESULT: PASS   (0 个用例不一致 / 共 8)
=== python -B build\_prefire_check.py ops\radius\v1380-us4planA --parent=ops\radius\v940-c2vec
差分：新增/改动 115 行（父包 v940-c2vec）
RESULT: PASS（可发）
=== python -B build\hostwin\host_syntax_check.py ops\radius\v1380-us4planA
[A 默认态] PASS
HOST SYNTAX PASS（桩不等于真头文件）
=== python -B build\v1032_pc.py v1380-us4planA 40
RESULT: PASS   (0 个用例不一致 / 共 8)
=== python -B build\cb01\root\_codesize.py v940-c2vec v1380-us4planA
v940-c2vec         raw= 146457  nocomment=  79581  code= 47754  lines= 2405  code/raw=0.326
v1380-us4planA     raw= 155669  nocomment=  83772  code= 49450  lines= 2520  code/raw=0.318
  raw           +9212 B
  nocomment     +4191 B
  code          +1696 B   <-- 这才是「代码量」的代理
RESULT: OK (comments stripped cleanly)
```

第九项（覆盖台）：`python -B build\cb01\us4pa\cov.py v1380-us4planA` ⇒ 见 §3 表。

---

## 8. 预期增益 + 预登记判据（**全部 `[UNVERIFIED]`，本机无 NPU**）

### 8.1 账面（`score = 100/(1+ln(t/tbest)/ln1.5)`，`tbest` = c1 5.130 / c7 5.197 / c3 34.610 / c6 38.860；
边距：c1 0.056 / c7 0.056 / c3 0.037 / c6 0.007 均分每 1%）

机制省掉的是**每条查询第一个命中块的逐命中标量取出**（≤ `min(nh, 32)` 个命中 × 每命中
一次 `sel.GetValue` + 一次下标算术 + 两次 `SetValue`），换成 4~5 个依赖向量 op（律 2′：每个
`max(73, lanes×0.036)`，32 lane ⇒ **73 cycle/op**）。按每命中价的两个口径：

| 每命中标量价 | 依据 | c1（`h≈45`、`k=32`）| 判定 |
|---|---|---|---|
| **8.5 cycle/hit**（乐观上限，UB 标量访问单次价）| `FACTS.md`「UB 标量访问 ≈8.5 cycle」| 省 32×8.5 = 272，花 4×73 = 292 + 建表摊销 110 ⇒ **+130 cycle/查询** | **更慢** |
| **34 cycle/hit**（4 次串行 UB 访问）| 上届"依赖链 `SetValue` ≈34 cycle" | 省 32×34 = 1088，花 292+110 ⇒ **−686 cycle/查询 ≈ −27% 机身** | **明显更快** |

⇒ **账面符号不确定**，区间（两端各算一遍分再相减）：

| 格 | 悲观 | 乐观 | 均分贡献（悲观 → 乐观）|
|---|---|---|---|
| c1 | +2% ~ +6%（更慢）| −6% ~ −10% | −0.11 → +0.34 ~ +0.56 |
| c7 | 同 c1 | 同 c1 | −0.11 → +0.34 ~ +0.56 |
| c3（`h=37`、`k=64`、`nq=31` 均摊建表）| −0.5% | −3% ~ −5% | +0.02 → +0.11 ~ +0.19 |
| c6（`k=16`，向量宽度只用 16 lane，固定价占比最高）| +2% | −1% | −0.01 → +0.01 |
| c2 / c8 | 0（no-op）| 0（no-op）| 0 |
| **合计** | **−0.21** | **+0.69 ~ +1.31** | **中位 ≈ +0.4** |

**结论：中位预期 < 发炮线 +0.5，且悲观端为负 ⇒ 本包本轮建议「不发」，留作待测**。
理由不是机制不干净（八门全绿、覆盖已证、负对照已咬住），而是**判题密度下 `h≈37~45 < 32 lane 的经济区边缘`**：
稀疏档只有一次向量写能省，稠密档（`r=2.0`，100% 槽）才明显占优，而判题数据是稀疏的（命中率 10~20%）。

### 8.2 预登记判据（若决定发）

1. **c1 与 c7 必须同向**：`c1` 相对 `v940-c2vec` 的 µs 变化 ≥ **−3%**（提速 3% 以上）且 `c7` 同步（±1% 内）
   ⇒ 机制成立；`c1` 在 **±2%** 内 ⇒ 判"固定价吃掉收益"，回滚。
2. `c1` 若 **> +2%（更慢）** ⇒ 直接回滚（说明每命中价落在 8.5 档，本路线的账是负的）。
3. `c2` / `c8` 应**逐格不动**（±0.2%）；若这两格也动了 ⇒ 说明 `nq>=2` 门没起作用，去查 `bn`/`m`。
4. `c3` 若 **慢于 +1%** ⇒ 回滚（`nq=31` 摊得动建表，没有理由更慢）。
5. 任一格 **WA / RE** ⇒ 立即回滚（32 B 写粒度是本地门禁看不见的类，见 §9）。
6. `c4` / `c5` 应**完全不动**（cells 臂，本包不碰）⇒ 若它们动了，说明改动泄漏到了 cells 臂，回滚。

### 8.3 与 `v1400-qyplane` 的账面重叠（lead 2026-11-26 通告）

本包的增量是在**含** `RadiusGridScan` L1179–1197 那段"每条查询 `DD` 次 GM 标量读 + `DD+2` 次 UB `SetValue`"
的机身上登记的。`v1400-qyplane` 若先落地把那段删掉，**本包的边际值按比例缩小**（那一段是机身，不是本包省的部分）。
⇒ 两个机制独立可叠，但**任何"两包同时兑现"的报账都会重复计算**，必须逐炮逐格比 µs。

### 8.4 c3 的三个口径（lead 2026-11-26 通告，`[UNVERIFIED-未在本包复核行号]`）

1. **c3 的 `NB` = 2048，不是 4096**：`v940-c2vec` 里**没有** 4096 那条路（4096 是 `v659/v663` 的变体）；
   c3（`D=2 ∧ fp16 ∧ k≥64`）落在 `NB=2048` 档 ⇒ `kk = 64 ≤ 2048` **恒真**，`kk <= NB` 这条闸对 c3 不构成限制。
   本包 `ixi` 只需要 `min(n, 2048)*4 = 8 192 B`。
2. **`u.slab = 2048` 只活在 cells 臂**：c3 的 `armWorth = −1 262 < 0` ⇒ 根本不进 cells 臂
   ⇒ 与本包无关（本包也不碰 cells 臂）。
3. **`[L1555]` 那道闸在 `RadiusCellExact` 内部** ⇒ 对 c3 的成本为 **0**。
⇒ 以上三条**都不改变本包的方向**（本包不依赖 `NB` 选择、不依赖 cells 臂）。


| # | 断言 | 反证条件（真机上看到什么就作废）|
|---|---|---|
| 1 | 本包在 c1/c7 上更快 | c1 相对父包 µs **≥ +2%** ⇒ 路线账为负（§8.2 第 1/2 条）|
| 2 | c3 上 −0.5% ~ −5% | c3 **慢于 +1%** ⇒ 固定价模型错，回滚 |
| 3 | **32 B 写粒度**：`wA % 4 == 0` 且行首 32 B 对齐 ⇒ 不会 507035 | 任何格 **RE / vector core exception** ⇒ 本地无对齐规则，真机必炸 |
| 4 | `Cast<int32_t,int64_t>` 在 A2 上可用 | **编译错**（`no matching function` / 类型对不支持）⇒ 文档 L241 与真机不符 |
| 5 | `sk.u0/u1` 的 int64 行写与父包标量写**逐位等价** | golden 落 **WA**（to 0.001 相对误差）⇒ `o0/o1` 归属或 `(-1,-1)` 空槽被弄脏 |
| 6 | `oTT` 与 `tt`/`sel` 复用安全（`!segGate` 互斥 + `CompareScalar` 之后）| c3 或任何 `!seg` 格出现**偶发**输出错 ⇒ 别名冲突（本地顺序执行看不到）|
| 7 | `nq >= 2` 门使 c2/c8 完全走父包 | c2/c8 **读数变化** ⇒ 门失效 |
| 8 | 建表 438 cycle/块、`Cast` 73 cycle/op | 真机 c1 提速远小于账面 ⇒ 单价错，账要重算 |

**无 NPU、无 CANN ⇒ 本文件不含任何实测时间。** 所有时间口径均为 `[UNVERIFIED]`。

---

## 10. 失败日志

1. **`Cast` 重载声明位置**：最初把 `Cast<int64_t,int32_t>` 的补丁声明写在 `RadiusGridScan` **之后** ⇒
   `no matching function`。改为 **L948–952** 的前置声明（`#if defined(FPGATE_LAND)`，真机不编）。
2. **`Cast<int64_t, int64_t>` 是错的**：lead 已核——**同类型 `Cast` 不存在**（A2 表里没有
   `int64_t → int64_t` 行）⇒ 只能用 `Duplicate<int64_t>` 清槽，本包的 `Duplicate` 走的是 **int32 舞台**
   `stg`（先清成 `qi` 再 `Cast`），**没有**用同类型 `Cast`。
3. **设计稿三处算术/事实纠正**（代码事实优先，已按此实现）：
   - `w0v[q*k]` 应为 `2*q*kk`（int64 行是 `2·nslot` 个 int32 等价物）；
   - `qrow` 必须是**块内相对**（`q*kk`），不是全局；
   - `plana1` 的 227 cycle/命中违反律 2′（一 op 至少 73）⇒ 已按 §8.1 的两口径重算；
   - `plana1` 的"预填 4 个 plane 一次"是**过期**结论（本包用恒等表，不 plane）；
   - `plana1` 的"`Cast` 展开行需要交错"是**错**的（`Cast` 是逐元素保序）；
   - `plana1` **漏算**了恒等表建表成本（438 cycle/块）。
4. **两次仪器翻车**（`build/cb01/us4pa/NOTES.md` §2/§3 有完整证据链）：
   - `cov.py` 的 `compose(KB,'B')` 编译了**未打补丁**的原包 ⇒ 六种负对照全 `eq`；
   - hostsim 的 `a.o0` 堆对齐让父包 `bs` 的第九项恒假 ⇒ 覆盖读数由 malloc 决定（c3 偶然 32 B 对齐才 40/40）。
   两处都修好后，`--break=hitoff` 在 c3 `bn=40` 上给出 4/6 `DIFF`，覆盖表才成立。
   **教训（AGENTS §8.3 的又一实例）**：报"机制已跑"之前，必须先证明**打坏它会让读数变**。

---

## 11. 结论句（可直接引用）

- **生效格**：`c1` / `c7` / `c3` / `c3late` / `c6`（`ok` 全核真跑，`Σnq == m` 闭合）。
- **no-op 格**：`c2` / `c8` —— **本包不解决这两格**（每核 1 条查询，建表摊不掉）。
- **账**：判题密度下**中位 +0.4 均分、悲观端为负** ⇒ **低于 +0.5 发炮线，本轮建议不发**。
- **安全**：八门全绿 + 8/8 golden + `bn=40` 覆盖已证 + 负对照已咬住；唯一剩余风险是**真机 32 B 写粒度**（local 无此规则）。
