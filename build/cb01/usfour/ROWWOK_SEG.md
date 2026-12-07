# `a.seg` 与行缓冲向量写回：门的真实形状（usfour，2026-11-26 08:4x）

> 主线 §2 的命题：`rowOK`（`v940` L1353 / L1389）的门里带 `!a.seg` ⇒ c2/c8 没有整行 `DataCopyPad` 写回、
> 只有逐命中 2 次标量 GM 存 ⇒ 768 cycle/查询 全落在标量写。**本文件逐行核这一命题。**

## 0. 先给结论（三条，与主线命题都不同）

1. **`v940` 里没有叫 `rowOK` 的符号**（`grep rowOK` 在 `ops/radius/v940-c2vec/op_kernel/radius.cpp` **零命中**）。
   基线唯一的"整行向量写回"是 `[v464]` 的 burst sink：`struct RadiusGridSink`（L916–926）+ `RadiusPut2`（L930–937）
   + 落盘 `DataCopyPad`（L1371–1394），其闸是 **L1111–1114 的 `bs`**。
2. **`bs` 里没有任何 `a.seg`**。`bs` 的成员逐字（L1111–1114）：
   `wOK && nslot <= WSLOT && a0 <= sbase && b0 >= sbase+nslot && a1 <= sbase && b1 >= sbase+nslot
    && (sbase*8 & 31)==0 && (nslot*8 & 31)==0 && (a.o0 & 31)==0`。
   其中 `wOK = (wEnd <= 188*1024)`（L991）——**纯 UB 容量闸**。`a.seg` 在 `v940` 只出现在 **路由**（L1828 / L1850 / L1864），
   与写回闸无关。⇒ **"门里有 `!a.seg`"在基线这一版上不成立。**
3. 因此"c2/c8 没有向量写回"如果为真，**原因只能是"每核所有权区间 `[a0,b0)` 不包住本 chunk 的槽段"**
   （或 `nslot > 4096` / 对齐），而不是"当年一刀切掉了 seg"。
   **§4 已用三条独立证据判明：它不为真 —— `bs` 在判题机上是真的，c2/c8 早已在用整行 `DataCopyPad` 写回。**
   **⇒ 交付结论 = 不建（不立 `v1522-segrow`）。**

## 1. 逐行证据（全部 `[VERIFIED by reading source]`，文件 `ops/radius/v940-c2vec/op_kernel/radius.cpp`）

| # | 位置 | 事实 |
|---|---|---|
| 1 | L916–926 `struct RadiusGridSink` | `u0/u1` = 两行的 UB 槽缓冲；`Put(s,vi,vj)` 只做两次 **UB** `SetValue`（下标 `s-ubase`） |
| 2 | L930–937 `RadiusPut2` | `if (sk.burst) { sk.Put(...); return; } RadiusPut(a.o0,...)` ⇒ **burst 时零 GM 标量写**，否则逐槽 2 次 GM 标量写 |
| 3 | L980–984 | `WSLOT = 4096`、`WCHUNK = 4096`、`oW0/oW1` = `ubEnd` 向上 64 B 对齐、`wEnd = oW1 + WSLOT*8` |
| 4 | **L991** | `const bool wOK = (wEnd <= (188u*1024u));` ⇒ **唯一的静态闸是 UB 容量 188 KB** |
| 5 | L1101–1105 | 每 chunk：`nq`、`sbase = qbase*kk`、`nslot = nq*kk` |
| 6 | **L1111–1114** | `bs` 的九条合取（见 §0 第 2 条），**无 `a.seg`** |
| 7 | L1127–1134 | `bs` 为真时先 `Duplicate(-1)` 铺底 2×`nslot` 个 int32 lane（`[v626]`） |
| 8 | L1350 | 命中满 `kk` ⇒ `qfl[q]=1`；L1360–1368 **只有 `!bs`** 才走逐槽 `RadiusPut2(-1,-1)` 收尾 |
| 9 | L1371–1394 | **`if (sk.burst)`** ⇒ `S_MTE3` 同步后每 `WCHUNK` 槽一次 `DataCopyPad(gw0[sbase+f], v0, {1, len*8, 0, 0, 0})`，两行各一条；`MTE3_S` 收尾 |
| 10 | L1825 / L1828 / L1850 | 三个**路由**门：`!FP16 && seg && bx>1 && n>=256` → `RadiusRunSegVecF32`；`!FP16 && (!seg \|\| bx==1)` → `RadiusGridScan<,false>`；`FP16 && (!seg \|\| bx==1)` → `RadiusGridScan<,true>` |
| 11 | L1786–1792 | `RadiusRunSegVecF32` **每批调一次** `RadiusGridScan<DD,false>(ax, qlo, qhi, a0, b0, a1, b1)`，`a0..b1` 原样透传 |
| 12 | L1953–1960 | `RadiusRunSegs` 按 host 给的 `RadiusSeg` 两段调 `RadiusRunRange(..., s0.a0, s0.b0, s0.a1, s0.b1)` |

⇒ **c2（L1825 臂）与 c8（L1850 臂）都真的进入 `RadiusGridScan`，因此都到得了 L1111 这一行**。
它们拿不到 burst 的唯一可能，是 `a0/b0/a1/b1` 这四个**所有权边界**不包住 `[sbase, sbase+nslot)`。
（旁证：L906 的旧注释写着 *「c2（每核 1 条查询 × K=32 = 32 槽）读 20.353 → 19.433 一类（AGENTS：c2 唯一受影响的格子，−0.92 µs）」*
——**c2 历史上确实吃过这条路线的收益**，与"结构性排除"矛盾。）

## 2. `AGENTS §0.4` 那条"rowOK 在 c2/c8 恒 0"的来源辨析

- 那条的引用是 `plan-a` 插桩 + `build/cb01/rowvec/NOTES.md`，而 `rowOK` 是 **`v1231-idrow` 那一族**的变量名
  （8 槽命中行向量写），**不是基线的 burst sink**；`AGENTS §0.4` 自己也写明"`v1300-us4plana` 是误名、真身 `v1231-idrow`"。
- ⇒ **两个不同的写回机制被混成了一个**：`v1231-idrow` 的 `rowOK`（c2/c8 恒 0）说的是**那一个包的新分支**，
  不能推出"基线 burst sink 在 c2/c8 关闭"。
- 本条要复核的一件事：`v1231-idrow` 的 `rowOK` 门里到底有没有 `!a.seg`（那是它自己的门，不是基线的门）。

## 3. `v1231-idrow` 的门里确有 `!a.seg`，理由写在该包 `NOTES.md` §4 第 2 条

`ops/radius/v1231-idrow/op_kernel/radius.cpp` **L1280–1281**：

```cpp
const bool rowOK = bs && sk.burst && (!a.seg) && (!a.ignSame) && (!segGate)
                   && (a.k > 0) && (a.k <= 256) && (a.k % 4 == 0) && (ntab >= 8u);
```

- 它**建立在 `bs && sk.burst` 之上** ⇒ 那条 `!a.seg` 是**额外的第七八条**，不是替代 `bs`。
- **理由原文**（`ops/radius/v1231-idrow/NOTES.md` L140，§4「`rowOK` 六条排除理由」第 2 条，逐字）：
  > 「**`a.seg`（多批）**：`nbase` 与 `ptr_x`/`ptr_y` 的映射不同，`g` 的全局号要换一套算法 **⇒ v1 不碰**。」
- 同文件 L66 的表格也把它写成「没有它，改动 D/E 会把**所有** chunk 都换路 ⇒ 无法 fail-closed」。
- ⇒ **真实原因不是"输出基址/行号要重算"，而是"命中号 `g`（全局点号）在多批下要换一套映射"**，
  而且结论措辞是 **「v1 不碰」= 该版本的**范围**决定**，不是"结构上做不到"。

**🔴 而这条障碍在 `v940` 里已经被它自己解决了**：`v940` L1786–1792 的 `RadiusRunSegVecF32` 每批循环里

```cpp
const int64_t xb = (b < a.bx) ? b : (a.bx - 1);
const int64_t rb = a.px[xb];
RadiusCoreArgs ax = a;              // a 不动
ax.n0   = rb & ~msk;                // ← 每批的 nbase
ax.head = rb - ax.n0;               // ← 每批的头段偏移
RadiusGridScan<DD,false>(ax, qlo, qhi, a0, b0, a1, b1);
```

`nbase` / 头段偏移**已经是逐批现算的**（v940 在 `v1231` 之后做的加臂）⇒ 当年"`g` 要换一套算法"这件事
现在只剩"把 `ax.n0/ax.head` 用上"，**不再是一条未写的映射**。`[VERIFIED by reading source]`

## 4. 结论：**不建**（`v1522-segrow` 不立），三条独立证据

### 证据 A（源码）：基线的写回闸里没有 `a.seg`，c2/c8 与 c1/c7 走的是同一个 `bs`
见 §1 第 6 条。c2 经 L1792、c8 经 L1857 进 `RadiusGridScan` ⇒ 都到 L1111。

### 证据 B（判题机读数反推）：`bs` 在判题机上是**真**的，`off == 0`，因此 c2/c8 的 `bs` 也是真

`bs` 的九条里，只有 `a0 <= sbase && b0 >= sbase+nslot` 依赖运行期几何，而 `[a0,b0)` 来自 L2074 的两条路：

```cpp
if (off == 0 && (kk & 7) == 0) {          // 快路：a0 = 0, b0 = e（整行）⇒ bs 恒真
    s0.a0 = 0; s0.b0 = e; s0.a1 = 0; s0.b1 = e;
} else {                                   // 慢路：lo0 = qs0*kk + ((ph0 - qs0*kk) & 7)
    ph0 = ((64 - off) & 63) >> 3;          // ⇒ lo0 = sbase + ph0 > sbase ⇒ bs 假（bid==0 除外）
```

`off = args_.o0 & 63`（L2067）。⇒ **只要 `off != 0`，除 0 号核外所有核的 `bs` 全假 —— 这对八格一视同仁。**
反过来，`AGENTS §0.4` 记的 `v1231` 插桩读数是 **`rowOK` 在 c1/c7/c3/c6 真跑**，而
`rowOK ⊇ (bs && sk.burst)` ⇒ **那些格 `bs` 为真** ⇒ 判题机上 `off == 0` ⇒ 快路生效。
c2/c8 与它们同 `off`、且 `kk=32`（`kk&7==0` ✓）、`nslot = nq*32 ≤ 4096` ✓、`sbase*8` 是 256 的倍数 ✓、
`a.o0 & 31 == 0` ✓ ⇒ **c2/c8 的 `bs` 同样为真**。`[VERIFIED-推断，依据=AGENTS §0.4 的插桩读数 + 源码]`

### 证据 C（算术，独立）：c2 的机身装不下"逐命中 2 次 GM 标量存"

- `_hits.py` 普查：四个 µs 格的三密度下 **K 都填满**，每查询**约 30 个命中**。
- 若真是逐命中 2 次 GM 标量存：`30 × 2 × 73 = 4 380 cycle/查询`。
- 而 c2 的整条机身 = `7.240 − t0(20) 5.090 − PREP 1.300 = 0.850 µs ≈ 1 533 cycle`（每核 1 条查询）。
- **`4 380 > 1 533`，差 2.9 倍 ⇒ 那 4 380 不在机身里 ⇒ 未命中槽的写已经走 UB（`bs` 真）。**
  ⇒ 768 cycle 那条链是**逐命中取出**（掩码 bit 读 + 下标 `GetValue` + 2 次 UB `SetValue` ≈ 24 cycle/命中），
  **不是 GM 标量存**。`[VERIFIED by 算术；反证条件：若某天真看到 c2 机身 ≈ 4 000+ cycle，则 §4C 作废]`

### 顺带纠正两条项目级记录

1. `AGENTS §0.4` 那句「`rowOK` … **c2（L1792）与 c8（L1857）恒 0**（门里有 `!a.seg`）」
   ——**「恒 0」只对 `v1231-idrow` 那一版成立，不能读成"基线在 c2/c8 上没有向量写回"**。
   引用的行号 L1792/L1857 是**进臂点**，不是门；基线门在 L1111。
2. **`AGENTS §0.5-4` 说"没测过"的那条「命中先攒进 query-tile 的 UB、再按输出行分段落盘」，
   其实就是 `[v464]`/`[v372]` 的 burst sink，早已上机并 8/8 Pass 在跑**（本文件 §1 第 1/3/8/9 条）。
   ⇒ 它不是未测杠杆，不要再派工给它。

## 5. 那么 c2/c8 剩下的钱在哪：**逐命中取出（V→S）**，不是写回

- c2 机身 1 533 cycle 的现有自洽分解：`511`（7×73 向量算术/`CompareScalar`/`GatherMask`）
  `+ 146`（2×73 GM 标量读 y）+ `768`（30~32 命中 × 24，取出）+ `102` 尾 ⇒ **取出占 50%**。
- 能压它的只有 `v1231-idrow` 的**改动 D/E**（`GatherMask` 的 src 换成恒等表 ⇒ 命中号在向量里直接出，省掉逐命中标量取下标）。
  该包自己给 c2/c8 的估值是 **+162 cycle/查询**（`NOTES.md` L186）。
- 换成钱：`162/1533 = 10.6%` ⇒ c2 `7.240 → 7.147`、c8 类似 ⇒ 两格各约 **+0.08~0.10 均分**。
- **⇒ 低于 +0.5 发炮门槛，且它要动的是"D/E 整块 + 放开 `a.seg`"的复合改动**（`v1231-idrow` 与 `v940` 是两个血统，
  merge 面 = 改动 D/E 全部 + 门 + `g` 的逐批映射）⇒ **不建议单独发；要发就并进别的 µs 格动作里当搭车。**

## 6. 附：本机插桩口径（若主线仍要数一遍）

`bn=1` 的六门对 `bs` 零覆盖（`a0=0, b0=e` 恒真）。要数必须 `bn=40`（`build/v1032_pc.py` 口径），
逐 chunk 打 `(cell, core, qbase, nq, kk, sbase, nslot, a0, b0, off, bs)`，并满足：
`Σnq == m`、每核 `bs=0/1` 计数、`r ∈ {0.1, 0.126, 2.0}` 三密度。
**但 §4B/§4C 已把结论钉在"`bs` 在判题机上为真"上，这一步只对"`off` 到底是多少"有信息增益，对"建不建"没有。**

## 7. 待办的插桩口径（`bn=40` + 三密度 + `Σnq == m`）

要在本机把 `bs` 数出来，必须在**判题拓扑**（`bn=40`）下跑，并逐 chunk 打三样：
`(cell, core, qbase, nq, kk, sbase, nslot, a0, b0, bs)`。计数口径：
- 每核 `bs=1/0` 次数、`bs=1` 覆盖的槽数占该核总槽数；
- `Σnq == m`（每密度）；
- `r ∈ {0.1, 0.126, 2.0}` 各一遍（判题是稀疏 10~20%，`r=2.0` 是稠密反例）；
- 全核 `bs=1` 才算"这条路在 c2/c8 真开"。

（本节只是"若主线仍要数一遍"的操作口径。§2/§4 已经把"建不建"钉死：**不建**。）

