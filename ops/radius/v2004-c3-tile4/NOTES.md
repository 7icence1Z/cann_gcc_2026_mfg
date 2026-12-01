# v2004-c3-tile4 —— c3 的 `T = 4` query-tile 内层（本包唯一变量）

> **状态：未发（sid：未发）。** 本地三道门（`_prefire_check.py` 差分 / `_suite_vec.py` 29 用例 /
> 自建 `bn=40` 判题拓扑探针）全过。**iben 侧没有任何读数**，本文件里凡带 µs / 均分 / 收益的数字
> 一律标 `[UNVERIFIED]`。
>
> 只写本包自己的编号，不借任何其它包的 sid（AGENTS「远端交接规则」第 4 条）。

---

## 1. 血统与指纹

父包 = **`ops/radius/v2000-c6-tb8`**（当前基线之一，186 炮家族的 c6 档）。

| 上传文件 | 父包 B | 本包 B | md5（父包） | 改动 |
|---|---|---|---|---|
| `op_kernel/radius.cpp` | 258 669 | **276 816** | `e0d44142851bd695b31ea26173a2e8cd` | **+18 147 B，唯一改动文件** |
| `op_host/radius.cpp` | 13 440 | 13 440 | `c281f275527b9b83538cd82513bfc720` | 逐字节相同 |
| `op_kernel/radius_tiling.h` | 1 562 | 1 562 | `1036a15004028cf2b3069319c56a7618` | 逐字节相同 |
| `op_kernel/tiling_key_radius.h` | 1 146 | 1 146 | `c34c69a6ddb6e9922249c51e8a2a1e88` | 逐字节相同 |
| （旧 `NOTES.md`） | 17 241 | — | `4b3553f3939325fe073fd732a1aad07` | 本文件替换 |

本包 `op_kernel/radius.cpp` md5 = **`3af9025a14058b9931d314993e2a1777`**（LF-only，`\r\n == 0`，
全包 4 文件合计 **292 964 B < 390 KB**）。

新增（**不在上传面**，只是本地仪器）：
`build/v2004_c3tile4/drv_t4.cpp`（64 B 对齐 + 计数的探针驱动）、
`build/v2004_c3tile4/test_c3_tile4.py`（`bn=40` 探针脚本）。

---

## 2. 唯一变量（具体到文件与行）

**`op_kernel/radius.cpp` 只加两样东西，`op_host` / `tiling_key` / `radius_tiling.h` 一个字节不动。**

1. **新函数 `RadiusC3Tile4<DD, FP16>`**，插在 `#ifdef RADIUS_HAVE_VEC` 块末尾
   （父包 `#endif  // RADIUS_HAVE_VEC` 与 `// 一个核负责的查询区间` 之间）——即
   **父包 L1505 `}` 与 L1507 `#endif` 之间**（本包 L1505–L1833）。函数体全部是
   `RadiusGridScan` 已有原语的**重新组合**，不引入任何真机未跑过的 API：
   `DataCopy` / `Cast(CAST_NONE)` / `GatherMask` / `Adds` / `Mul` / `Add` / `CompareScalar` /
   `Duplicate` / `DataCopyPad` / `SetValue` / `GetValue` / `PipeBarrier` / `SetFlag`·`WaitFlag`。
2. **两条带闸调用**，插在 `RadiusRunRange` 的两处 `RadiusGridScan` **之前**
   （本包 L3771–3773 fp32 支、L3790–3792 fp16 支）：
   ```cpp
   if (RadiusC3Tile4<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }   // fp32
   if (RadiusC3Tile4<DD, true >(a, qs0, qs1, a0, b0, a1, b1)) { return; }   // fp16
   ```
   返回 `false` ⇒ 一个字节都没写 ⇒ 原路 `RadiusGridScan`（**与父包逐字节相同**）。

### 2.1 机制：把查询维铺进向量 lane

父包内层（`RadiusGridScan` L1341 起）**逐查询**串行做 6 条向量算术 + 1 条 `CompareScalar`，
每条只覆盖 `al`（≤2048）个 lane。本臂把一个**查询批（`na ≤ 4`）**的结果按 lane 拼进同一张
`d2b`/`ttb`：第 `t` 条查询占 `[t*al, (t+1)*al)`，然后：

| 步骤 | 父包（每查询） | 本臂（每批 `na` 条查询） |
|---|---|---|
| 相减 | `Adds(c0 - y0)` + `Adds(c1 - y1)` | **同一对 `Adds` 逐 t 写进 lane 片**（每查询仍是 2 条，但**批内合并成 2 条指令流**） |
| 平方 | `Mul` ×2 | `Mul(d2b,d2b,d2b,na*al)` + `Mul(ttb,ttb,ttb,na*al)` —— **2 条覆盖全部 na** |
| 求和 | `Add` | `Add(d2b,d2b,ttb,na*al)` —— **1 条覆盖全部 na** |
| 判半径 | `CompareScalar` | `CompareScalar(mk4,d2b,r2,LE,na*al)` —— **1 条覆盖全部 na** |
| 压实 | 每查询 1 次 `GatherMask` | **仍每查询 1 次**（读 `mk4` 的位切片，见 §2.2） |
| 取出 + 写槽 | 逐命中标量 | **不变**（`RadiusPut2` 攒批，同父包） |

⇒ 每 `(查询, 点块)` 的串行算术从 **7 条 op** 降到 **2 条 `Adds` + 4/na 条**（本机实测 `na` 均值
≈ **3.17**，见 §5.3 ⇒ ≈ **3.26 条**，**−53 %**）。`GatherMask`（模型价 ≈410 cycle/次，父包口径）
成为新的单项大头 —— 这正是 §6.1 设计里预期"墙从算术挪到压实"的地方。

### 2.2 为什么 `GatherMask` 的掩码可以切片

`CompareScalar` 的输出是 LSB-first 的位图（`v653-bitscan` 判题机已确认）。批内第 `t` 条查询的
掩码起点 = **字节偏移 `t*al/8`**。本臂的闸门里 `al` 是 64 的倍数 ⇒ `t*al/8` 是 8 的倍数
⇒ **4 B 对齐**，而且 `mk4` 的**基址**是 64 B 对齐。这正是父包 segGate 一直在跑的同一形态
（`oMK + s*4`，判题 8/8 Pass）；这里只是把固定的 `+4` 换成 `t*al/8`。
掩码缓冲 `mk4` 按 `(3*2048+63)/8 向上取整 + 64 B 保护 = 1088 B` 分配，最大写 256 字 = 1024 B。

### 2.3 写出：沿用父包的 burst sink，只把槽窗缩到 2048

`RadiusGridSink`（父包 L946–967）本来就是"命中先攒进 UB、整段 `DataCopyPad` 落 GM"，
本臂**一个字段不改**，只是闸门保证 `nslot = nq*kk ≤ 2048` ⇒ `WSLOT` 取 2048（而不是 4096），
于是 `d2b`/`ttb` 各 32 KB、两行写缓冲各 16 KB，**总 UB 154.6 KB**（§3）。
`sk.ubase = qs0*kk`、`sk.burst = true`；空槽用 `Duplicate(int32 -1, 2*nslot)` 整段预铺
（`int64 (-1,-1)` 的位型就是 8 个 `0xFF`）；末尾 `S_MTE3(0)` → 两行各一次
`DataCopyPad(blockCount=1, blockLen=len*8)` → `MTE3_S(0)`。

---

## 3. UB 预算（逐段，全部 64 B 对齐）

`DD = 2`、`NB = 2048`、`nwtot = DD*NB/32 = 128` 字/张：

| 段 | 起点 B | 长度 B | 终点 B | 用途 |
|---|---|---|---|---|
| `pmsk` | 0 | 1 024 | 1 024 | DD==2 解交错两张常量掩码（`0x55555555` / `0xAAAAAAAA`） |
| `ix` | 1 024 | 8 192 | 9 216 | 字节偏移表 `e*(DD*4)`（`GatherMask` 的 dst 索引源） |
| `raw` | 9 216 | 16 384 | 25 600 | fp32 物化点块（`NB*DD` float） |
| `rawH` | 25 600 | 8 192 | 33 792 | fp16 点块（`NB*DD` half；fp32 实例只占 1 lane，仍按此预留） |
| `c0` | 33 792 | 8 192 | 41 984 | 解交错后的 x 列（尾部用 `GRID_FAR` 毒化到 `al`） |
| `c1` | 41 984 | 8 192 | 50 176 | 解交错后的 y 列 |
| `d2b` | 50 176 | 32 768 | 82 944 | **`T=4` 的 `dx²+dy²` 拼接缓冲（`4*NB` float）** |
| `ttb` | 82 944 | 32 768 | 115 712 | `T=4` 的 `dy²` 暂存（与 `d2b` 同长，合并前用完即弃） |
| `sel` | 115 712 | 8 192 | 123 904 | 压实后的字节偏移（`GatherMask` 输出） |
| `mk4` | 123 904 | 1 088 | 124 992 | `CompareScalar` 位图 1 024 B + 64 B 保护 |
| `qy0`/`qy1` | 124 992 / 125 120 | 128 / 128 | 125 248 | 本核 `nq` 条查询的 y 坐标（≤32 条） |
| `qct`/`qfl` | 125 248 / 125 376 | 128 / 128 | **125 504** | 每查询已写槽数 / 已顶满 K 的死亡位 |
| `w0` | 125 504 | 16 384 | 141 888 | o0 行攒批（2048 槽 int64） |
| `w1` | 141 888 | 16 384 | **158 272** | o1 行攒批 |

**`wEnd = 158 272 B = 154.56 KiB ≤ 188 KiB`（=192 512 B），余量 34 240 B。**
函数入口还有一道运行时兜底：`if (wEnd > 188u*1024u) return false;`（fail-closed，父包同形）。

对齐自检（都是 `((x + 63) & ~63)` 的产物）：
`al` 是 64 的倍数（`al = ceil(valid/64)*64`）⇒ `t*al` 是 64 的倍数
⇒ `d2b[t*al]` 的**字节偏移 `t*al*4` 是 256 的倍数**（≥32 B 要求，实测 256 倍）
⇒ 向量写片起点恒 32 B/64 B 对齐；`t*al/8` 是 8 的倍数 ⇒ 掩码切片 4 B 对齐。

---

## 4. 闸门（全部 fail-closed，任何一个不过 ⇒ 未写一字节）

`DD != 2` 用 `if constexpr` 编译期扔掉（D=3 三格 c1/c5/c7 连代码都不进）。

| # | 条件 | 挡掉谁 |
|---|---|---|
| 1 | `!a.seg`、`!a.ignSame`、`!a.probe` | c2/c8（多批）、ign 用例 |
| 2 | `a.bx == 1 && a.by == 1`、`a.head == 0 && a.n0 == 0` | 多批 / 毒头 |
| 3 | `a.r > 0 && a.r2 > 0 && a.r2 <= 3.4e38f` | `r = 0`（整段空槽）与 `r` 溢出 |
| 4 | `4096 <= n <= 32768` | c6（n<8192 但那格是 fp32 k<64，本来就进不来）/ 极端大 shape |
| 5 | `64 <= kk <= 512 && (kk & 7) == 0` | 小 K 档、非 8 倍数的 K |
| 6 | `1 <= nq <= 32` | **c1/c7（m=75 ⇒ nq=75/20≈4？不，见下）**、c4/c5（m≈1500 ⇒ nq≈37 > 32） |
| 7 | `0 < a.m <= 16 777 215` | 退化 m |
| 8 | `nslot = nq*kk <= 2048` | WSLOT 溢出 |
| 9 | `a0 <= sbase && b0 >= sbase+nslot && a1 <= sbase && b1 >= sbase+nslot` | 槽段不整段属于本核 |
| 10 | `(sbase*8) & 31 == 0`、`(nslot*8) & 31 == 0` | 行基址/长度非 32 B |
| 11 | `a.x`、`a.y`、`a.o0`、`a.o1` 的地址 `& 31 == 0` | GM 基址非 32 B 对齐 |

**判题机上到底谁进得来（本包自己的账，不是外推）**：
- c3：`n=16384, m≈1210~1280, D=2, fp16, k=64, r=0.068` ⇒ `nq = 30~32` ⇒ **全中，进臂**。
- c1/c7：`m = 75`、`blockDim = 20` ⇒ `nq = 3~4` **也满足 1..32**！但它们 `D=3`（c7 还是 fp16）
  ⇒ 被 `if constexpr (DD != 2)` 挡掉；c1 是 D=3 fp32 ⇒ 同样挡掉。
- c4/c5（fp32/fp16、`k=64`、`n≈16384/57344`）：`m ≈ 5.1e3` ⇒ `nq ≈ 128` ⇒ **`nq <= 32` 挡掉**；
  c5 的 `n = 57344 > 32768` 也是第二道闸。**这两个格是本包最需要盯的"不应进臂"对照**。
- c2/c8：`seg`（多批）⇒ 挡掉。c6：`n < 8192`（且 `k < 64`）⇒ 挡掉。

### 4.1 为什么不是已封方向

- **不是"去掉逐查询 V→S"**（`q-vs` 那条线要的是"每批一次"）。本臂的 `GatherMask` 与
  `GetValue` 仍**每查询一次** —— 它只削减**向量算术条数**，不碰 V→S 的频次。这条也正是它
  为什么能落地：它不依赖任何"把标量取出也批量化"的未证假设。
- **不是造表向量化 / blockDim / 屏障数量 / FMA / fp16 打包 / AABB 预筛**（AGENTS §0.5 全闭）。
  造表段是**逐字照抄**父包 v429 的 64 位并写形态，一个字没改。
- **不是写端新方向**：burst sink 自 `v372` 起就在跑，本包只是把它的槽窗按 `nq*kk<=2048` 缩小。
- **不是 cells 臂**：`armWorth = n*(0.156-6/128) - 1400 - n*128/m`，c3 上 ≈ **−1345 < 0**
  ⇒ cells 臂在 c3 上本来就"判负"；本包走的是与它并列的 `RadiusGridScan` 位置。

---

## 5. 同步 / 对齐清单（真机纪律逐条）

### 5.1 `PipeBarrier<PIPE_V>` 与 `HardEvent`（都用父包已出现的名字）

| 位置 | 同步 | 理由 |
|---|---|---|
| 造表 `ix64.SetValue` → `RadiusBuildDeintMask` / `DataCopy` | `PipeBarrier<PIPE_ALL>()` | 标量写 UB → 向量/MTE2 读，跨 pipe |
| 每块 `DataCopy` → `Cast`/`GatherMask` | `SetFlag/WaitFlag<MTE2_V>(0)` | DMA 写 `rawH` → 向量读 |
| `Cast(raw,...)` → 解交错 `GatherMask` | `PipeBarrier<PIPE_V>`（`Cast` 后紧跟 `GatherMask`，见 §5.2 注） | 同 tensor 相邻写→读 |
| `GatherMask(c0)` → `GatherMask(c1)` | `PipeBarrier<PIPE_V>()` | 同 `raw` 读、同 `pmsk` 读；两个 dst 不同 |
| 毒尾 `SetValue` 循环 → `Duplicate` | `PipeBarrier<PIPE_ALL>()` | 标量写 `c0/c1` → 向量写 |
| 每 t 的 `Adds(d2b[off])` 与 `Adds(ttb[off])` | `PipeBarrier<PIPE_V>()`（每 t 一次） | `d2b`/`ttb` 上一轮的读者尚未排空（保守但便宜：1.04 cycle/道） |
| `Adds` → `Mul` → `Mul` → `Add` → `CompareScalar` | 每条之间 `PipeBarrier<PIPE_V>()` | 同 tensor 相邻读写，纪律 0 |
| `CompareScalar` → 逐查询 `GatherMask` | `PipeBarrier<PIPE_V>()` | `mk4` 写 → 读 |
| `GatherMask(sel)` → 标量 `GetValue(sel2)` | `PipeBarrier<PIPE_ALL>()` | V → S |
| 一批结束 → 下一批向量写 `d2b/ttb/sel` | `SetFlag/WaitFlag<S_V>(0)` | S 读完 `sel` → V 可覆盖 |
| 每块末 → 下一块 `DataCopy` | `SetFlag/WaitFlag<V_MTE2>(1)` | 向量读完 `raw` → MTE2 可覆盖（用 id 1，与父包 `RadiusUbDirect` 同形；父包 `RadiusGridScan` 用 id 0） |
| 预铺 `Duplicate` → 逐槽标量写 | `SetFlag/WaitFlag<V_S>(0)` | V → S |
| 全部标量写 → `DataCopyPad` | `SetFlag/WaitFlag<S_MTE3>(0)` | S → MTE3 |
| `DataCopyPad` → 返回 | `SetFlag/WaitFlag<MTE3_S>(0)` | MTE3 → S（父包同位同形） |

**`(float)(<无符号>)` 强转：新增行里 0 处**（`(float)(int32_t)` 中转也不需要 —— 本函数没有
整型→浮点转换，坐标解码走父包 `RadiusHalf2Float` 与直接 `GetValue`）。

### 5.2 一处"看似多余"的保守屏障
`Cast` 之后没有单独的 `PipeBarrier<PIPE_V>`：`Cast` 与后面的 `GatherMask` 之间隔着
`LocalTensor<int32_t> rawI = raw.ReinterpretCast<int32_t>()`（纯类型视图，无指令），
而 `GatherMask` 自身对 `raw` 的读与 `Cast` 的写是同 pipe —— **契约上 Cast(v) → GatherMask(v)
不需要跨 pipe flag**（同 pipe 内按程序序）。为稳妥，`GatherMask(c0)` 与 `GatherMask(c1)` 之间
以及 `CompareScalar` 之后都上了 `PipeBarrier<PIPE_V>`。

### 5.3 32 B / 64 B 对齐
- `al` 恒 64 的倍数；`T*al` 恒 64 的倍数（`T ≤ 4`）；`d2b[t*al]` 字节偏移 256 的倍数。
- `mk4` 基址 64 B 对齐，切片偏移 `t*al/8` 是 8 的倍数。
- 写出行基址 `sbase*8`、长度 `nslot*8` 由闸门 10 保证 32 B；实测判题口径 `kk=64` ⇒ `sbase*8`
  是 512 的倍数。
- 毒尾：`[nvu, nvu8)` 用逐槽 `SetValue(GRID_FAR)`（`GRID_FAR = 1e30`，与父包同值），
  `[nvu8, al)` 用 `Duplicate(GRID_FAR)`。`1e30²` 仍是有限值 ⇒ `CompareScalar(<= r2)` 必假
  ⇒ 不会给尾部假命中（`tailhit` 用例在 suite 里已覆盖这套逻辑）。

---

## 6. 本地验证读数（都不是性能证据）

### 6.1 差分闸门（`_prefire_check.py --parent`）
```
差分：新增/改动 333 行
[WARN] ... 0 err / 14 warn
RESULT: PASS（可发）
```
14 条 warn 全是 **B2「新增 flag 编号」** 提示（`V_S(0)`/`MTE2_V(0)`/`S_V(0)`/`V_MTE2(1)`/
`S_MTE3(0)`/`MTE3_S(0)`）。**这些 (event, id) 组合父包全都在用**（`V_MTE2(1)` 也在父包
`RadiusUbDirect` 里出现过）⇒ 不是新事件、不冲突。`A1/A2/A3/A4` 零告警。

### 6.2 语义对拍（`_suite_vec.py v2004-c3-tile4`）：29/29 `A==B`
```
RESULT: PASS   （0 个用例不一致 / 共 29）
```
⚠️ **这一条对本臂几乎零覆盖**：suite 全跑 `bn=1` 且 29 个用例 `m >= 33` ⇒ `nq = m >= 33`
⇒ `nq <= 32` 门把新臂全挡掉（`AGENTS.md` §9 第 ⑳ 条的原型情形）。它证明的只是
"**没有把父包路径改坏**"。

### 6.3 `bn=40` 判题拓扑探针（`build/v2004_c3tile4/test_c3_tile4.py`）

驱动与 `build/research/2dtile/drv.cpp` 同一套 IO/切分（`q0 = m*bid/bn`），但
**x/y/o0/o1 全部 64 B 对齐**（本地 `std::vector` 只保证 16 B；不对齐会让 32 B 门
fail-closed，新臂一次不跑 = 假阴性），并打印每核 `T4` 计数。

坐标：`[0,1)^2` 均匀（fp16 先量化到 fp16 格点，因为 `dump_case` 拒绝不可表示的坐标）；
c3 口径 `n=16384, D=2, k=64, r=0.068` ⇒ 单点命中率 `π r² ≈ 1.45%` ⇒ 每查询约 4380 点饱和
（≈2.14 个 2048 点块），与 `XBAND_REFUTATION.md` §2 的判题 c3 实测吻合。

```
case                  m    nq  ok/blk   launch    batches      hits Snq==m  A==B
c3like-f16         1210   30-31    40/40       40      955     77440    yes    OK
c3like-f32         1210   30-31    40/40       40      955     77440    yes    OK
c3like-sparse      1210   30-31    40/40       40     2560      6179    yes    OK
nq1                  40    1-1     40/40       40      114      2560    yes    OK
nq3                 120    3-3     40/40       40      135      7680    yes    OK
nq5                 200    5-5     40/40       40      232     12800    yes    OK
nq31               1240   31-31    40/40       40      953     79360    yes    OK
nq32-wslot2k       1280   32-32    40/40       40      968     81920    yes    OK
tail-n16390        1210   30-31    40/40       40      950     77440    yes    OK
tail-n4096         1210   30-31    40/40       40      640     66398    yes    OK
decl-nq33          1320   33-33    40/40        0        0         0    yes    OK
decl-k60           1210   30-31    40/40        0        0         0    yes    OK
decl-n4000         1210   30-31    40/40        0        0         0    yes    OK
decl-d3            1210   30-31    40/40        0        0         0    yes    OK
RESULT: PASS   (14/14)
```

读数解读（**每一条都能自己复算**）：
- **`ok/blk = 40/40`**：40 个核**每一个**都进了新臂（不是"平均进去了"）。
- **`launch = 40`** 与 `batches = 955`：新内层真执行了；`955/40 ≈ 23.9 批/核`。
- **`hits = 77 440 = 1210 × 64`**：c3 口径下每条查询都顶满 K ⇒ 命中数与 `m*kk` **精确相等**
  （多一个或少一个都会在这里暴露）。
- **`nq` 均值 ≈ 3.17**（`batches` 与查询/块参与数之比）：`na` 大多在 3~4，`T=4` 的 lane
  填充率约 79% ⇒ 合并 op 的收益不会因为 `na` 太小而蒸发。
- **`c3like-sparse`（`r=0.01`）**：`2560 = 40 核 × 8 块 × 8 批` —— 每条查询都扫满全部 8 个
  点块（不饱和），`hits = 6179 ≈ 1210 × 5.1` ⇒ **"永不顶满 K" 的路径也覆盖到了**。
- **`tail-n16390` / `tail-n4096`**：尾块 `valid = 6` / `al = 64` 与 `n = 4096`（正好 2 块）
  都对，`hits` 分别 `= m*kk` 与 `65 398 < m*kk`（后者因 `n` 小、命中不足）—— 尾块毒化没有造假命中。
- **反例 4 条**：`nq=33` / `k=60` / `n=4000` / `D=3` 全部 `launch = 0` 且 `A==B` ⇒
  闸门 fail-closed 且**不写一字节**（这正是 c4/c5/c6/c1/c7 在判题机上的情形）。

---

## 7. 预期增益与判据（`[UNVERIFIED]`）

### 7.1 模型账（**不是实测**）
父包 c3 的 73~76 µs 里，逐查询内层的向量算术按 `0.156 cycle/lane`、`al≈2048` 计 ≈
**319 cycle/查询/块**；本臂把它压到 `(2 + 4/3.17)/7 ≈ 47 %` ⇒ 每查询/块省 ≈ **170 cycle**。
按 `nq·(n/NB) ≈ 31×8 = 248` 个 (查询,块) 对、每核 40 核并行、1.6 GHz 粗估，
**每核省 ≈ 4.2 万 cycle ≈ 26 µs** ⇒ c3 落在 **45~52 µs**（`XBAND_REFUTATION.md` §6.1 / §7 的
预测区间）。`[UNVERIFIED]`：判题机的 `al`、命中率、窗口漂移都没法在本机标定。

**反向条件（预先写死，避免事后解释）**：
- c3 `≤ 52 µs` ⇒ 机制成立，留包。
- c3 `≥ 60 µs` ⇒ 负结果（`GatherMask` 与 `PIPE_ALL` 的固定价吃掉了算术收益），回滚。
- c3 `> 73 µs`（比父包更慢）⇒ 立即可疑：先查"是不是掉进了标量链"（`nq` 或 `m` 读出与假设不符）。
- **其它 7 格必须逐格不动**（本臂在它们身上 `launch = 0`）。若 c1/c2/c4/c5/c6/c7/c8 有任何一格
  动了 >2 %，说明闸门漏了（本地反例 4 条只覆盖了已知形状，判题机的 `m` 可能与我假设的不同）。

### 7.2 预期均分
`score = 100/(1 + ln(t/tbest)/ln1.5)`。c3 从 73~76 到 45~52 µs（`tbest = 34.610`）：
`t/tbest` 从 2.11~2.20 降到 1.30~1.50 ⇒ 单格 ≈ **+1.3 ~ +1.8 均分**（8 格等权）。
`[UNVERIFIED]`：`tbest` 是跑步机，报账时要用当场 `_read_shot.py` 的那一套。

---

## 8. 风险清单（按"最可能先炸"排序）

1. **`GatherMask` 的掩码切片**（§2.2）：本机 shim 与父包同形，但"切片 + `bool reduce` +
   `pattern {1,1,0,0}`"这个**组合**在真机只有 segGate 的 `+4` 先例。若真机炸 → 症状是
   c3 Runtime Error 或 `mismatches` 大量（掩码读错位）；回滚只需删两条调用行。
2. **`V_MTE2(1)` 的 flag id**：父包 `RadiusUbDirect` 用过 `(1)`，`RadiusGridScan` 只用 `(0)`。
   同一个 (`V_MTE2`, id) 在不同函数里**串行**使用没有冲突（不会并发），但这是本包唯一
   "新配对的 `(event, id)`"。
3. **`nq` 假设**：判题机 c3 的 `m` 我只从 `XBAND_REFUTATION.md` 的实测知道是 1210~1280 一档。
   若 `m ≥ 1320`（`nq ≥ 33`）⇒ 本臂在 c3 上**一次都不进**，读数会是"与父包完全相同"。
   **这一条是判读 c3 读数的第一分叉**：c3 完全不动 ⇒ 先怀疑 `nq > 32`，不要先怀疑机制。
   **第二分叉（同一个症状、不同的门）**：闸门 9 要求本核**完整拥有** `[qs0*kk, qs1*kk)` 这段槽。
   `KernelRadius::Process` 只在 `off == 0 && (kk & 7) == 0`（`off = (uint64)o0 & 63`）的快路上
   给 `a0 = 0, b0 = e`（整行），否则走慢路、按 32 B 缓存行吸附出
   `lo0 = qs0*kk + ((ph0 - qs0*kk) & 7) > qs0*kk` 的逐核窗口 ⇒ 除 0 号核外**全部** `a0 > sbase`
   ⇒ 闸门 9 fail-closed。c3 的 `kk = 64`（8 的倍数）恒满足后半句，所以真正的未知只有
   **判题机 `out` 基址是否 64 B 对齐**（本地 `drv_t4.cpp` 已按 64 B 对齐建 buffer 来复现快路）。
   ⇒ c3 完全不动时的排查顺序：`nq > 32` → `out` 基址非 64 B → 机制本身。
4. **`al` 的 UB 放大**：`4*NB` float 的 `d2b/ttb` 是 32 KB 各一，加上两行写缓冲 32 KB ⇒
   154.6 KB。**离 188 KB 还有 34 KB，但 c3 的 `kk=64` 若变成 `kk=512`（nslot 会爆 2048）⇒
   闸门 8 直接挡掉**，不会 UB 溢出。
5. **窗口漂移**：c3 是 ms 格（`blockDim=40`），窗口噪声比 µs 四格小（AGENTS §0.6），
   但仍建议与同夜重交的父包逐格比。
6. **`CompareScalar` 的位图尾部**：`na*al` 最多 8192 lane，掩码 256 字；`mk4` 只读取用到的
   `[t*al/8, ...)` 切片，`GatherMask` 的 `nvu` 参数是**有效点数**（不是 `al`），
   ⇒ 尾部毒化 lane 不会被固化进掩码。

---

## 9. 本地复现

```bash
python -X utf8 -B build/_prefire_check.py ops/radius/v2004-c3-tile4 --parent=ops/radius/v2000-c6-tb8
python -X utf8 -B build/_suite_vec.py v2004-c3-tile4
python -X utf8 -B build/v2004_c3tile4/test_c3_tile4.py      # bn=40 探针（本包自建，不是常设门禁）
```
三条命令都在 `< 60 s` 内出结论；前两条是常设门禁，第三条是本包的**必跑**补充
（因为常设门禁对 `nq` 敏感分支零覆盖）。
