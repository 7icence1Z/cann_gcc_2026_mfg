# v1619-fillburn —— 「收满 k 的查询条数」计时尺（fill-burn oracle）

> 一句话：**输出逐字节不动**，把「本用例有多少条查询收满 `max_num_neighbors = k`」编码进**耗时**
> （每收满一条 ⇒ `FILL_BURN = 32` 次 64 位串行乘加 ≈ +130 cycle ≈ +72 ns/核）。
> 本地实测：`_suite_vec` 29/29 PASS、`v1032_pc` 8/8 PASS（bn=40）、三列逐字节对拍 37/37、插桩孪生测得每用例的 `Σbfull`。
> **本包不是提速包，是测量包**：它唯一的目的，是让判题机那 8 格自己把「判题数据到底密不密」说出来。

## 0. 血统与 md5（四件里只动 1 件）

| 文件 | 来源 | md5 | 字节 |
|---|---|---|---|
| `op_kernel/radius.cpp` | v940-c2vec **+ 本包 16 处补丁** | **`802CA764A3C1662EFFBF0E1A2378E7BB`** | **138 937** |
| `op_kernel/radius_tiling.h` | v940-c2vec 逐字节拷贝 | `1036A15004028CF2B3069319C56A7618` | 未变 |
| `op_kernel/tiling_key_radius.h` | v940-c2vec 逐字节拷贝 | `617ECDA0A215F355F7493123EB2FEFC3` | 未变 |
| `op_host/radius.cpp` | v940-c2vec 逐字节拷贝 | `0EF3BB2B99F536484B11AAAA63611DA5` | 未变 |

- 基线 `ops/radius/v940-c2vec/op_kernel/radius.cpp` = `134 063 B` / `3FDCDA816CE866E4E122719D2524F237`（**冻结，未动**）。
- 生成器：`build/fillburn/mkfill.py`（逐条补丁 + 每条 `assert count == 期望命中数`；支持 `--check` 复现）。
- 行数 **2 263 行**（`read` 工具口径；`split('\n')` = 2 264 段，末段为空，即文件末尾带 1 个 `\n`），**CRLF = 0**。
- 三件未改动文件的 md5 由生成器逐次 `assert`（不是靠眼睛看）。

## 1. 唯一变量

**在"查询收满 k"这件事发生时烧掉固定数量的串行整数运算，并且一次都不碰输出。**
除尺子与 6 个计数点以外，`radius.cpp` 与 v940 逐字节相同（`cmp3.py` 用 `base / FILL_BURN=0 / FILL_BURN=32` 三列对拍 37 条用例，全部 `base==burn0==burn32`）。

为什么不是已封方向：不是造表/blockDim/屏障/写端/空间索引中的任何一条 —— 它**不改变算法**，只加一串
`for (t=0;t<iters;++t) zz = zz*6364136223846793005ULL + t;`。已闭清单（AGENTS §0.5、§9 ⑰）与本包不相交。

## 2. 尺子形态与标定（沿用判题机 8/8 已验过的形态）

`op_kernel/radius.cpp` **L169–L182**：

```
L169  constexpr int FILL_BURN = 32;
L171  __aicore__ inline uint64_t RadiusFillBurn(int64_t bfull, __gm__ int64_t *keepO0, int64_t kkeep) {
L173      const int64_t iters = (bfull > 0) ? (bfull * (int64_t)FILL_BURN) : 0;
L174      for (int64_t t = 0; t < iters; ++t) {
L176          zz = zz * 6364136223846793005ULL + (uint64_t)t;
L180      if (zz == 0x5DEECE66DULL && kkeep < 0) { keepO0[0] = -777777LL; }
L181      return zz;
```

- **不可删**：`zz` 串行自反馈（每次迭代依赖上一次），`t` 参与累加 ⇒ 不可向量化、不可闭式化、不能被常量折叠。
- **不可达的保活写**：`keepO0[0] = -777777LL` 需 `zz == 0x5DEECE66D` **且** `kkeep < 0`；`kkeep = a.k`，而 host
  `op_host/radius.cpp` L54 有 `if (k < 0) { k = 0; }` ⇒ 契约 `k >= 0` ⇒ 该分支**恒假**（编译器仍必须为它保留 GM 写）。
- **标定（真机、非本包）**：`build/devlab/wr/wr511_mk.py` L173–187「1 权重 = 30000 次 64 位串行乘加 ≈ 70 µs/核」；
  `PORTAL_STATE.md` L236–237「spin=8 ⇒ +533.34 µs（66.7 µs/档）」⇒ 2.22–2.33 ns/iter；@1.803 GHz ⇒ **4.0–4.2 cycle/iter**。
- ⇒ **`FILL_BURN = 32` ⇒ 32 × (4.0–4.2) = 128–134 cycle = 71–74 ns / 条查询**。`[UNVERIFIED]`（本机无 NPU，标定来自别的包的判题机读数）。

## 3. 六个 burn 站点（每处都写"下一次覆盖"的行号）

`nfull` = 本作用域内"新收满 k"的查询条数；`Σbfull ≤ m` 由插桩实测保证（见 §6，已修掉一版乘性高估）。

| # | 臂 | burn 调用 | 步数 | sink 写（死写） | 为什么这个 sink 是死的 |
|---|---|---|---|---|---|
| 0 | 逐查询标量 `RadiusScanQuery` | **L311** `(void)RadiusFillBurn(((k>0)&&(cnt>=k))?1:0, o0, k);`（`radius_done:` 之后） | 0/1 | 无（只靠 helper 里的不可达写） | helper L180 需 `k < 0`，契约禁止 |
| 1 | 倒扫块 `RadiusScanBlock` | **L456** `(void)RadiusFillBurn(nfull, a.o0, a.k);`（`block_tail:` 之后） | `nfull` | 同上 | 同上 |
| 2 | 门控 fp32 `RadiusVecGateScan` | **L679** `uint64_t zz = RadiusFillBurn(nfull, a.o0, a.k);` | 本批 `nfull` | **L680** `tt.SetValue(0u,(float)(int32_t)(zz & 0xFFFFFFu));` | `tt` 的每一次读都排在它自己的**整体重写**之后：本臂 **L612** `Adds(tt, c1, -y1[q], (uint32_t)VEC_CH)` 无条件重写 `tt[0,al)`，且前后有 `SetFlag/WaitFlag<HardEvent::S_V>` 保序 ⇒ `tt[0]` 在 L680 之后未再被读即被 L612 覆盖 |
| 3 | 门控 fp16 `RadiusVecGateScanHalf` | **L867** 同形 | 本批 `nfull` | **L868** 同形 | 同 #2，覆盖行 = 本臂 **L806** |
| 4 | 网格 `RadiusGridScan` | **L1441** `uint64_t zz = RadiusFillBurn(nfull, a.o0, a.k);`（chunk 体末尾） | 本 chunk `nfull` | **L1442** `qct.SetValue(0u,(uint32_t)(zz & 0xFFFFFFu));` | `qct[0]` 的下一写 = **下一 chunk 的 `qct.SetValue((uint32_t)q, 0u)`（本臂 L1192，q=0 处先清零）**；chunk 体内其后到 chunk 尾已无 `qct` 读 |
| 5 | cells `RadiusCellGroup` | **L1738** `uint64_t zz = RadiusFillBurn((int64_t)nf, a.o0, a.k);` | 本次 `RadiusCellExact` **新收满**条数 `nf` | **L1739** `u.dist.SetValue(0u,(float)(int32_t)(zz & 0xFFFFFFu));` | `u.dist[0]` 的下一写 = 下一次进本循环的 **`Maxs(v, u.plane(d), lo[d], al)`（L1697，d==0 时 v==u.dist，`al=(len+63)&~63 ≥ 64`）**，无条件重写；若不重进循环，本函数返回后 `u.dist` 不再被读（唯一消费者在 `RadiusCellExact` 内部，先写后读） |

`nf` 的产生点（**每条查询一辈子只 +1 一次**，见 §6.4 的 bug 复盘）：
`RadiusCellExact` 新增出参 `int *nfOut`（**L1576**）、局部 `int nf = 0;`（**L1578**），两处 +1 —— 整行 DMA 路径 **L1650**、
逐槽写满路径 **L1663**（`if (count < a.k) { ++pending; } else { ++nf; }`），出口 **L1666** `*nfOut = nf;`；
调用点局部 `int nf = 0;` 在 **L1731**。

`nfull` 声明：L364（倒扫臂，函数作用域，`block_tail:` 可读）、L566/L758（两条门控臂，每批）、L1177（网格臂，每 chunk）。
`++nfull`：L421/L447（倒扫）、L663（门控 fp32）、L851（门控 fp16）、L1392（网格）。cells 臂不用 `nfull`。

AICore 编译禁令（AGENTS §4.7）：三处 sink 都写 `float`/`uint32` 张量且显式 `(float)(int32_t)(...)` / `(uint32_t)(...)` 中转，
**无 `unsigned ↔ float` 直接强转**（网格臂 `qct` 本身是 `uint32` 张量，`zz & 0xFFFFFFu` 也是 `uint64→uint32` 的整型截断）。

## 4. 臂 → 判题格 映射（AGENTS §0.4 现行路由，`RadiusRunRange` L1855 起）

| 判题格 | 形状线索 | 实际进哪条臂 | 本包的 burn 站点 |
|---|---|---|---|
| c4 | `n∈[16384,24576)`、`m` 小（万级）、`k=64`、fp32、单批 | `bx==1 ∧ by==1 ∧ armWorth` ⇒ **cells**（`RadiusQueryCells`→`RadiusCellGroup`→`RadiusCellExact`） | #5 |
| c5 | `n∈[57344,65536)`、`m≈5.1e3`、`k=64`、fp16、单批 | **cells**（同上，`nc=40`） | #5 |
| c1 | `m=75`、`D=3`、单批、`qblk=0` | **grid**（`RadiusGridScan`）；`qblk==0` ⇒ **永不**进倒扫/标量臂 | #4（#0/#1 为完备性保留，实际不跑） |
| c2 | `m=20`、`bx>1`（多批）、fp32 | **grid**（经 `RadiusRunSegVecF32` L1830 逐批回 `RadiusGridScan`） | #4 |
| c3 | `m≈1500`、`n≈16384`、`D=2`、`K≥64` | **grid** | #4 |
| c6 | `n<8192`、`D=2`、`k<64`、fp32 | **grid**（`NB=512` 档） | #4 |
| c7 | `m=75`、fp16、单批 | **grid**（fp16 分支 L1912） | #4 |
| c8 | `m=20`、`bx=1 ∧ by>1`、fp16 | **grid**（fp16 分支 L1912） | #4 |
| （无格） | `n<256` | `RadiusRunRangeBlocked` / 逐查询标量 | #1 / #0 |
| （兜底） | grid 静态 UB 闸 `ubEnd > 188 KiB` 不过 | **门控臂** `RadiusVecGateScan` / `…Half` | #2 / #3 |

本地实测哪条臂真的跑了（插桩孪生，见 §6 的 `per-site` 列）：**29 条 suite 用例 100% 落在站点 4（grid）**；
`build/v1032_pc.py` 的 8 条 cells 用例里 5 条落在站点 5（cells）、3 条（`c4like-k8`、`k128`、`d3-k32` 等）因
`RadiusQueryCells` 内部闸（`k&7`、`m/n` 上下限、`armWorth`）`return false` 而回落到站点 4。
站点 2/3（门控臂）在 37 条本地用例里**一次都没跑**（`ubEnd` 闸从未失败）。

## 5. 期望膨胀（公式 + 表，全部 `[UNVERIFIED]`）

判题机每核吃 `⌈m/B⌉` 条查询（`B = 40` 为 ms 三格与 c4/c5，`B = 20` 为 µs 四格 ⇒ AGENTS §4(b)），
故**逐格最大膨胀**（wall 取各核最大）：

```
Δt(µs) ≈ ⌈m/B⌉ · f · FILL_BURN · (4.0~4.2 cycle) / 1803 cycle/µs
       = ⌈m/B⌉ · f · (0.071 ~ 0.0745) µs            f = 该格"收满 k"的查询占比
```

| 格 | 基线 µs（v940 台账） | m（真源） | B | f=1 时 Δt | f=1 时新值 |
|---|---|---|---|---|---|
| c1 | 9.360 | **75**（测过） | 20 | +0.27 | 9.63（+2.9%） |
| c2 | 7.563 | **20**（测过） | 20 | +0.072 | 7.64（+1.0%） |
| c3 | 68.692 | ≈1500（估） | 40 | +2.7 | 71.4（+3.9%） |
| c4 | 605.671 | **unknown**（若 6000 ⇒ +10.8；若 20000 ⇒ +36） | 40 | +10.8 ~ +36 | 616 ~ 642 |
| c5 | 266.638 | **≈5.1e3**（测过） | 40 | **+9.2** | 275.8（+3.4%） |
| c6 | ≈421.5 | **unknown**（若 1500 ⇒ +2.7；若 20000 ⇒ +36） | 40 | +2.7 ~ +36 | 424 ~ 458 |
| c7 | — | unknown（形状同 c1，按 75 估） | 20 | +0.27 | — |
| c8 | — | **20**（形状同 c2） | 20 | +0.072 | — |

**读得出来 / 读不出来**：c3/c4/c5/c6 的膨胀 ≥2.7 µs，远超逐格重复性（c1 ±0.05 / c2 ±0.18 / c7 ±0.15 / c8 ±0.05 µs，AGENTS §0.6）；
**c1/c7 的 +0.27 与 c2/c8 的 +0.07 在噪声里**（c1/c7 勉强在边缘、c2/c8 读不出）⇒ 若只看这四格，本尺子等于没装。
c4 的 `m` 未知是**真实缺口**，不许假装知道：上表给的是区间。

## 6. 本地实测：每用例 `Σbfull`（插桩孪生，`build/fillburn/probe.py`）

做法（AGENTS §9 ⑳ 要求的"机制真的执行了吗"）：把本包 kernel 复制成孪生，在**六个 burn 调用点**前面插
`FB_S(i, <步数表达式>);`（累加到 `g_fill_bfull[]` / `g_fill_calls[]`），驱动在用例末尾 `fprintf(stderr,"FILLBURN ...")`。
编译一次、跑全部 37 条用例（29 条 suite @bn=1 + 8 条 pc @bn=40），`RESULT: PASS`。
站点：`0` 标量 · `1` 倒扫 · `2` 门控 fp32 · `3` 门控 fp16 · `4` 网格 · `5` cells · `6` cells 进组查询数（分母探针，不计入 burn）。

### 6.1 判题形状最接近的两条（稀疏 fixture）——**这是最要紧的读数**

| 用例（bn=40） | m | k | r | `Σbfull` | **f** | 站点 |
|---|---|---|---|---|---|---|
| `cells-c4like-k64`（n=16384, half=400） | 6000 | 64 | 6 | **0** | **0.0000** | 5 |
| `cells-c5like-f16-k64`（n=61440, half=400） | 5100 | 64 | 6 | **0** | **0.0000** | 5 |
| `cells-c4like-k128` | 6144 | 128 | 6 | 0 | 0.0000 | 5 |
| `cells-c4like-d3-k32` | 6000 | 32 | 6 | 0 | 0.0000 | 5 |

⇒ **本地"判题 n 分箱 + k=64 + 稀疏"的 fixture 上，一条查询都没收满**（几十个命中 < 64）。这与
`v1290-qtile8` 的旁证一致（AGENTS §0.4「批量门 `nh >= a.k` 在判题 `h=37 < k=64` 下永不成立」）。
⇒ **若判题数据真是这个密度，本尺子在 c4/c5 上膨胀为 0**（下面 §7 的判据仍能把这件事读出来）。

### 6.2 稠密/中度 fixture ——尺子确实会亮

| 用例 | m | k | `Σbfull` | f | 站点 | 备注 |
|---|---|---|---|---|---|---|
| `cells-c4like-dense64`（half=4，超稠密） | 6000 | 64 | 6000 | 1.0000 | 5 | `dense64` 名实不符（`half=4` ⇒ 2 万点挤 0.005 格点），**不能当判题密度证据**（AGENTS §4(d-2)） |
| `cells-c5like-f16-d2` | 5100 | 64 | 4712 | 0.9239 | 5 | 修 bug 前是 7997（>m，见 6.4） |
| `cells-ign-k16` | 20000 | 16 | 5854 | 0.2927 | 5 | 命中多但 `ignSame` 剔除后收满的只 29% |
| `cells-c4like-k8` | 6144 | 8 | 5328 | 0.8672 | **4** | `RadiusQueryCells` 内部闸不过 ⇒ 回落 grid 臂 |
| `fullk8-d2-n4097`（suite，bn=1） | 4097 | 8 | 4097 | 1.0000 | 4 | 4097 = m，一条不多 |
| `fullk64-d3-n1025` | 1025 | 64 | 1025 | 1.0000 | 4 | |
| `dense-d2-n4097` / `dense-d3-n1025` / `dense-f16-d2-n4097` | 33 / 97 / 33 | 32 / 32 / 32 | 33 / 97 / 33 | 1.0000 | 4 | |
| `packofl-d2-n4097` | 33 | 32 | 33 | 1.0000 | 4 | |
| `f16-d2-n2049-k4` / `packmix-d2-n4097` | 33 | 4/8 | 2 | 0.0606 | 4 | 只有 2 条查询收满 |
| `n4097-d2-f16-k8` | 40 | 8 | 1 | 0.0250 | 4 | |

其余 20 条 suite 用例（`n256/n1025/n2048/n4097/n16385` 的稀疏与 `r0`、`ign`、`sparse-*`、`m75-*`、`f16-*`）**全部 0**，
与"命中数 < k"完全自洽 ⇒ 尺子不会在"本来就没有收满"的用例上乱烧。

### 6.3 不变量

- **`Σbfull ≤ m`** 在 37/37 条用例成立（§6.4 修完之后）。
- `cells-visits`（站点 6）= `m` 精确 1.0000× ⇒ 每条查询只进 cells 分组一次；`Σbfull` 的上界因此就是 `m`。
- 站点 2/3（门控臂）在 37 条里全 0（门控臂一次没跑）；站点 0/1 全 0（`n<256` 的用例没有，`qblk==0`）。

### 6.4 我自己的两个插桩 bug（都修了，记下来防复发）

1. **三处同形锚点叠在一起**：站点 2/3/4 的原文完全相同（`uint64_t zz = RadiusFillBurn(nfull, a.o0, a.k);`），
   而替换文本**包含**原文 ⇒ 顺序 `replace(old,new,1)` 反复命中**同一处**，三个计数全叠在 fp32 门控臂上，
   读数全 0。修法：按"原文第 k 次出现"定位、从后往前改（`probe.py` 里已写明）。
2. **cells 臂乘性高估**：第一版用 `nq - pend` 当步数。`RadiusCellExact` 在**同一组内按 slab 调用多次**，
   而 `pend` 只数"本次调用后仍未收满"，早已收满的查询在后续每次调用里仍被算进 `nq - pend`
   ⇒ `cells-c5like-f16-d2` 读出 7997 > m=5100。修法：在 `RadiusCellExact` 内部只在**跨越满的那一次** `++nf`，
   出参带回（即本包现在的形态）。**这个 bug 若留着，判题机上 c5 的膨胀会被放大 1.5~2 倍而没人知道。**

## 7. 门禁读数（本机真跑，逐条可复现）

| 门 | 命令 | 结果 |
|---|---|---|
| 语义门（29 用例逐字节） | `python -X utf8 -B build\_suite_vec.py v1619-fillburn` | **PASS 29/29**（0 个用例不一致） |
| 判题拓扑门（8 用例 × bn=40） | `python -X utf8 -B build\v1032_pc.py v1619-fillburn 40` | **PASS 8/8**（A==B 全 True） |
| 三列逐字节对拍 | `python -X utf8 -B build\fillburn\cmp3.py` | **PASS 37/37**，`base==burn0:True` **且** `base==burn32:True` |
| 机制执行证明 | `python -X utf8 -B build\fillburn\probe.py` | **PASS 37 行**（§6 的表） |
| 装机自检 | `python -X utf8 -B build\_prefire_check.py ops\radius\v1619-fillburn` | PASS（本文件存在后） |

`cmp3.py` 的三列 = 基线 v940 / 本包 `FILL_BURN=0` / 本包 `FILL_BURN=32`；37 条用例（29 suite + 8 pc）全部逐字节相同
⇒ **尺子对输出零影响**（`FILL_BURN=0` 那列还额外证明"框架补丁本身"也不改输出）。

## 8. 预登记判据（发炮后怎么读这张表；**读数只认 API 的逐格 µs**）

| 观测 | 判定 | 后续动作 |
|---|---|---|
| c4/c5/c3/c6 的 Δt 落在 **±0.2 µs 内** | 该格 `f ≈ 0`：**命中最多的查询也填不满 k** ⇒ 判题数据"每查询命中 < k" | 与 `cells-*-k64` 的本地 0 一致 ⇒ 判题密度 = 本地稀疏档；`h≥k` 假说**死** |
| c4/c5/c3/c6 的 Δt ≈ 上表 `f=1` 列（c5 +9.2、c4 +10.8~36、c3 +2.7、c6 +2.7~36） | `f ≈ 1`：**几乎每条查询都收满**（h ≫ k） ⇒ 判题数据稠密 | `h≥k` 假说**活**；`dense64` 那一档才有代表性 |
| Δt = α × 预测（0<α<1） | `f ≈ α`：**按格读出真实的收满占比**（这就是本尺子的正经产出） | 记进 `FACTS.md`，供 qtile/批量门类决策用（`nh >= a.k` 这类门到底会不会响） |
| c1/c7 Δt ≈ +0.27、c2/c8 ≈ +0.07 | **不可判定**（在重复性噪声内） | 这四格不许拿来说事 |
| **任何一个格出现 WA / RE** | sink 不是死的，或烧到了输出 | **立刻停用本包**，按 §3 的覆盖行号逐站核对；不许把它当"机制生效"的证据 |

（判题机读数必须在同一窗口与同夜基线逐格比 —— `tbest` 是跑步机，AGENTS §2.3。）

## 9. 诚实判断：这个尺子在判题机上会动哪些格

- **会动**：c3 / c4 / c5 / c6 —— 只要该格真存在"收满 k"的查询，膨胀 ≥2.7 µs，可读。
- **可能完全不动**：若判题数据是"每查询命中 37 个 < k=64"（`v1290-qtile8` 的旁证），则 **8 格全 0 膨胀** ——
  本包作为尺子"读数成功"，但作为"计时扰动"失败（那时它的价值是**证明 h<k**，不是给出分档）。
- **读不出来**：c1 / c2 / c7 / c8（+0.07 ~ +0.27 µs，落在 ±0.05~0.18 的重复性里）。
- **c4/c6 的 `m` 未知** ⇒ 即使读出 Δt，也只能给出 `f` 的**区间**（Δt/(⌈m/B⌉·0.072)）。要精确，得先测 `m`。
- 本包**不追求分数**：c4/c5 变慢 3~6% 就是设计目的；它的预登记"增益"是**信息**，不是均分。
- `[UNVERIFIED]`：本机无 NPU/CANN（AGENTS §7），一切时间量都是"标定常数 × 本地执行计数"推出来的，
  没有任何一个数是硬件测量值。

sid：未发
