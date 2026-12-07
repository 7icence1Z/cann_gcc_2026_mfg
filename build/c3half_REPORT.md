# c3half 阶段一：精度可行性判决（**只判精度，没建包、没发炮、没写 ops/**）

> 时间：2026-12-04 02:4x–02:5x。基线 `ops/radius/v2335-us4-fma/op_kernel/radius.cpp` 独立复核：
> **340 492 B / 6103 行 / LF=6102 / CRLF=0 / md5 `6c4387b2b496c7750af718932ce9b9d9`**（与 lead 给的串逐字相同）。
> 全部数字标注：`[源码计数]` / `[判题机实测]` / `[推断]` / `[未证]`。**本文没有一个新实测数。**

---

## 0. 三句话判决

1. **精度可以做，而且是无条件正确** —— 不是在"赌误差余量"，而是**把每一次最终命中决策都交给与今天逐位相同的 fp32 标量表达式**，half 只负责产生一个**已被证明是超集**的候选掩码。全量 fp32 复核的代价按判题密度算约 **1.5% 机身**（§2.5）。
2. **但"仓库里已有先例"这句话是假的，必须按"零执行覆盖"处理**：`RadiusChainBatch<half>` / `RadiusBandHit` 在 `RadiusTile4Scan<2,true>` 里**编译进去了，但八格中一次也不会执行**（§1.3 逐格门表）。真正有先例的是**另一个包 `v1606-halff16`**（`ops/radius/v1606-halff16/`，2360 行 / 147 390 B / md5 `9D0CAA8F…`，43 用例逐字节绿、**未发、sid 未发**）—— 它把同一机制在 `v940` 上完整实现过一遍。**阶段二应当"移植 v1606 的 diff"，不是"照 brief 从零写"。**
3. **brief 里所有行号是 `v2366-c3cut` 的行号，比阶段二的基线 `v2335-us4-fma` 整体 +9**（`Adds(d2, c0, -yy0`：v2335 `L1096` / v2366 `L1105`）。阶段二必须**按内容 grep 定位，禁止按行号改**。另外 brief 的 `+2.3~3.0` 与两条自洽数（`nq=9`、机身 6 op）**偏低**，重算后是 `+1.4 / +3.3 / +5.8` 三档（§4.2）。

---

## 1. Q1 —— `RadiusBandHit` / `RadiusChainBatch<HT>` 究竟是什么

### 1.1 原文（`v2335-us4-fma/op_kernel/radius.cpp`，行号为本文件口径）

**L117–135 `RadiusChainBatch<HT>`**（逐字）

```cpp
template <typename HT>
__aicore__ inline void RadiusChainBatch(LocalTensor<HT> d2, LocalTensor<HT> tt,
                                        LocalTensor<HT> c0, LocalTensor<HT> c1,
                                        const HT *neg0, const HT *neg1, uint32_t na, uint32_t al,
                                        uint32_t mcnt, HT thr, LocalTensor<uint8_t> mk) {
    for (uint32_t t = 0; t < na; ++t) {
        const uint32_t off = t * al;
        Adds(d2[off], c0, neg0[t], (int32_t)al);
        Adds(tt[off], c1, neg1[t], (int32_t)al);
        PipeBarrier<PIPE_V>();
    }
    Mul(d2, d2, d2, (int32_t)mcnt);
    PipeBarrier<PIPE_V>();
    Mul(tt, tt, tt, (int32_t)mcnt);
    PipeBarrier<PIPE_V>();
    Add(d2, d2, tt, (int32_t)mcnt);
    PipeBarrier<PIPE_V>();
    CompareScalar(mk, d2, thr, CMPMODE::LE, (int32_t)mcnt);
    PipeBarrier<PIPE_V>();
}
```

**L138–150 `RadiusBandHit<DD>`**（逐字）

```cpp
template <int DD>
__aicore__ inline bool RadiusBandHit(LocalTensor<int32_t> d2i, LocalTensor<float> c0,
                                     LocalTensor<float> c1, uint32_t loBits, uint32_t li,
                                     uint32_t liD2, float r2, float y0, float y1) {
    const uint32_t w = (uint32_t)d2i.GetValue(liD2 >> 1u);
    const uint32_t db = (((liD2 & 1u) == 0u) ? (w & 0xFFFFu) : (w >> 16));
    if (db <= loBits) { return true; }
    const float a0 = c0.GetValue(li) - y0;
    const float a1 = c1.GetValue(li) - y1;
    const float s0 = a0 * a0;
    const float s1 = a1 * a1;
    (void)DD;
    return ((s0 + s1) <= r2);
}
```

### 1.2 三个问题的回答

① **带宽怎么算**：`hR2Hi = RadiusHalfFromFloat<HT>(a.r2 * 1.02f)`（L1301）判 `CompareScalar(mk, d2h, thr=hR2Hi, LE)` ⇒ 掩码是 `d2_half ≤ 1.02 r²` 的**超集**；`r2LoBits = RadiusF32ToF16Bits(a.r2 * 0.98f)`（L1302）是 `0.98 r²` 的 half **位型**。
② **命中后复核**：`RadiusBandHit` 先取该 lane 的 d2 half 位型 `db`；`db ≤ loBits`（即 d2_half ≤ 0.98 r²，**用无符号整数比较 half 位型**，因为 d2 ≥ 0 且非负 half 位型与数值同序）⇒ 直接判中，不看 fp32；否则用 **fp32 平面 `c0/c1` + fp32 查询坐标**重算 `(x−qx)² + (y−qy)² ≤ r2`。**这是"带内才复核、带外一票通过/否决"的形态**——正是 brief 设想的那个机制。
③ **谁在调**：唯一调用者 `RadiusTile4Scan<DD,FP16>`——`RadiusChainBatch<half>` 在 L1518（`hfastRun` 为真时），`RadiusBandHit` 在 L1560（逐命中循环里）。另有 `RadiusChainBatch<float>` 在 L1520（`DD==2 && !FP16`，即 c6 的 fp32 路径）。`RadiusGridScan` **一处都没有**。
④ **八格上跑不跑**：见下表。**结论：一次都不跑。**

### 1.3 执行覆盖逐格门表（`[源码计数]`，全部是 `return false` 的路径）

| 格 | fp16 | D | k | seg | 到达 `RadiusTile4Scan<DD,FP16>` 的门 | 结果 |
|---|---|---|---|---|---|---|
| c1 | 0 | 3 | – | 0 | L1266 `if constexpr (DD != 2) return false;` | 不进 |
| c2 | 0 | 2 | – | 1 | L1277 `a.seg || a.ignSame` | 不进 |
| c3 | **1** | **2** | **≥64** | 0 | L1295 **`if (kk > 32) return false;`** | **不进** |
| c4 | 0 | 2 | 64 | 0 | L1295 `kk > 32` | 不进（且是 `Tile4Scan<2,false>`，无 half） |
| c5 | 1 | 3 | 64 | 0 | L1266；另 `USE_CSR=1` 时 L3514 `if constexpr (!USE_CSR)` 连实例都不生成 | 不进 |
| c6 | 0 | 2 | <64 | 0 | **唯一真进 `RadiusTile4Scan` 的格**，但 `FP16=false` ⇒ L1303 `hfastRun=false` ⇒ 走 `RadiusChainBatch<float>`，**永不调 `RadiusBandHit`** | 进，但 half 路径不跑 |
| c7 | 1 | 3 | 32 | 0 | L1266 | 不进 |
| c8 | 1 | 2 | <64 | **1** | L1277（`a.seg`）/ L1278（`by>1`） | 不进 |

⇒ **`RadiusChainBatch<half>`、`RadiusBandHit`、half `CompareScalar` 的唯一覆盖 = "编译通过"。** 它证明了这些 half 形态在真 CANN 头下**类型合法、能编过**（`RadiusHalfArith<half>::value == true`，L72 特化，`HT()+HT()` 对 half 成立）；它**不证明**任何运行期行为。阶段二的第一枪就是这族的**首次执行**。

### 1.4 真正算"先例"的东西：`v1606-halff16`

`ops/radius/v1606-halff16/`（2360 行 / 147 390 B / md5 `9D0CAA8F9B2FEF869BFFC78DB26F0D43`，血统 `v940-c2vec`）已经把这套机制落在 `RadiusGridScan<,true>` 上，并且：
- 门禁：**43 用例 × 三列逐字节**（A 标量链 / B 向量自 / R=v940）全 `A==B`、`B==R`；**128 对齐空举** `valid ∈ [1,NB] × NB ∈ {512,2048} × DD ∈ {2,3}` **0 反例**；原语级 half `CompareScalar` / `GatherMask(nvu 截断)` / half `+`、`*` 与 numpy **逐位相同**（`build/cb01/halfw/prim_h166.py`）。
- **未发、sid 未发、无平台读数**；全包数字都是 `[本地 fixture 计算]`。

⇒ brief 的设计（"half 链 + 带内 fp32 复核"）**不是新设计，是 v1606 的复现**。阶段二应该 `diff v940-c2vec v1606-halff16` 然后把同一组 hunk 落到 v2335 上，**这比照着 brief 从零写省一整轮出错的可能**。差异只有一处（重要）：v1606 顺带**删掉了块级 `Cast`**（`Gather(c0h, rawH, ix, 字节偏移 0/2/4)`），brief 明令不许动块级 Cast/解交错 ⇒ 阶段二**保留 Cast**，代价是少赚约 6%~8%（§4.2 已计入）。

---

## 2. Q2 —— 数值范围能不能活

### 2.1 坐标量级：**判题真值找不到，这是本项第一个 `[未证]`**

- `data/statements.md`（raw-LF **L242–L312**）**只给边界 `N,M ≤ 1e6`、`D ∈ {2,3}`、`r ≥ 0`，没有任何坐标域**。逐字只有 L253 `d2 = ||x[j]-y[i]||^2（float32 计算）`。
- 全仓唯一数据形态证据是我们自己重建的 `build/devlab/a2/oracle3.py` L6/L7 `(rs.rand(n,D)*10.0)` ⇒ **`S = 10` 的 `[0,10)^D`**，且 `FACTS.md` L7456 已明记 **"`S` 与 `r` 两个都是未验证的重建参数"**。
- 判题 `r` 的最强证据只有 `FACTS.md` L112/L8695 的 `r ∈ {0.1, 0.126, 2.0}`（也是重建/反解，同样 `[未证]`）。

⇒ **不能把 `S=10` 当已知量。设计必须对坐标域免疫**——这正是下面选"全量 fp32 复核"而不是"带内 2% 免复核"的原因。

### 2.2 `r²` 量级与 half 上界

| 量 | 值 | 出处 |
|---|---|---|
| 判题 `r` | 0.1 / 0.126 / 2.0 ⇒ `r²` = 0.01 / 0.015876 / 4.0 | `FACTS` L112 `[未证]` |
| half 最大有限值 | 65 504 | IEEE binary16 |
| 建议的运行门 | `a.r2 <= 40000.0f`（`r ≤ 200`） | 照 v1606 L1058 |
| 门内 `r²` 上界 | 40 000 ≪ 65 504/1.0156 = 64 500 | 算术 |

**溢出分析（③）——严格**：half 链里 `d2` 溢出成 `inf` 只可能在真值 `≥ 65 520` 时发生；而门内 `r² ≤ 40 000 < 65 520` ⇒ **溢出点必是远点，`inf ≤ thr` 为假 ⇒ 正确否决**。所以**溢出无害，且不需要任何额外判断**。反向的唯一危险是 `r²` 本身贴近 65 504，被 `a.r2 ≤ 40000` 门挡住 ⇒ **不成立**。若有人把门放宽到 `r > 251`，则 `r² > 65 504` 会变成"阈值自己溢出" ⇒ **门是硬约束，不许抬**。（brief 提的"若 `r² > 65 504/1.02` 则否决"——`40000 × 1.0156 = 40 625`，门内成立，**非否决项**。）

### 2.3 half 误差预算（④）

`u = 2⁻¹¹ = 4.883e-4`。逐级：`dx` 舍入 ≤ u；平方 → 相对 ≤ 3u（减法误差 2u + 平方自身 u）；相加 → +u。

⇒ **`|d2_h − d2_f| ≤ (4D−1)·u·d2_f = 7u = 3.42e-3`（D=2，本文推导）**
⇒ 与 `RadiusBandHit`/`RadiusChainBatch` 的注释口径 `8u` 一致（`band_theorem.py` L9 推 `(4D−1)u`，L11–L13 把阈值误差也并进去写成 8u）`[源码计数]`。

**这不是估计，是逐级舍入的标准上界**；`band_theorem.py` 用 24 组（`r` 六档 × D2/D3 × 格点/通用 half）× 5.4e7 次决策做过证伪试验，**带外翻转 = 0**（`FACTS` L8693–8695 `[本地 fixture 计算]`）。

### 2.4 "2% 带够不够"（⑤）—— **不够按你的 10× 判据，够按 5× —— 所以别用 2% 带，改用"全量复核"**

- 2% / 0.342% = **5.8×**（用 7u）；2% / 0.39% = **5.1×**（用 8u）。**达不到你要求的 ≥10×。**
- 但还有一条更硬的事实：**仓库里已验过的那个实现（v1606）根本不用 0.98 免复核**。它的掩码是 `d2h ≤ r²·1.0078125`（= 1 + 16u），**凡进掩码的点 100% 走 fp32 复核**，免复核接受区**为空集**。于是：
  - 超集正确性只需 `1 + 16u > 1 + 8u`（**2× 余量就够，因为 8u 是严格上界不是估计**）；
  - 命中侧零容差：**没有一个命中是靠 half 判出来的**。
- **这正是我建议的构造**，它把"带够不够"这个问题整体消掉。**代价**：复核点数从"带内 ~8%"变成"掩码内 100%"，而掩码内点数 ≈ 命中数（`r` 门只多出 16u 宽的薄壳，面积占比 `2×16u ≈ 1.6%`）。

### 2.5 复核代价（按判题密度算）

每候选复核 = 1 次 UB 标量读 `d2i` + 2 次 UB 标量读 `c0/c1` + 3 乘 2 加 ≈ **7.4×3 + ~4 ≈ 26 cycle**（UB 标量访问 7.4 cycle 是 `AGENTS §0.7` 第 5 条的判题机值 `[推断]`，本包内 `radius.cpp` L1560 的 v867 注释同值）。
判题稀疏密度下命中 ~6–13 条/查询 ⇒ **~160–340 cycle/查询**。c3 每查询机身 `52.756 µs / 346 查询 × 1.8 GHz ≈ 10 560 cycle`（`[推断]`：由 c3body2 的 `94 961 cycle / 9 查询` 反推）⇒ **复核税 1.5%~3.2%**。
⇒ 相对 half 省下的 `≈ 5 280 cycle/查询`（§4.2），**净赚仍然成立**。

### 2.6 预先写死的否决条件（读到任何一条就不做）

1. `a.r2` 在判题八格上必须 `< 40000`；若某格 `> 40000` 且该格是 fp16 D=2（今天只有 c3/c8 可能），该格走 fp32 老路 ⇒ **若 c3 本身越门，本包收益 = 0，直接取消**（`[未证]` 风险点，因为 `r` 是重建值）。
2. 若 `a.r2` 的 fp32 值本身溢出 half（`> 65 504`）⇒ **half 链整体否决**（门已兜住，但门若被后人抬掉就重演）。
3. 若局部门禁里"带内复核"用例出现**任何一个** `A != B`（v1606 口径 43 用例三列）⇒ 否决。
4. 若 `alH` 128 对齐后出现 `alH > NB` ⇒ 否决（c3 最坏 1280 ≤ 2048，不触发）。
5. 若真机读数 c3 掉到 44 µs 以下、而 c8 或其它格升 >0.3 µs ⇒ **说明税按字节收（`AGENTS §5` 第 5 条），判负**。

---

## 3. Q3 —— 改哪些行、UB 够不够

### 3.1 UB 现状（`[源码计数]`，v2335 的 `RadiusGridScan<2,true>`，`NB = GrdChunk<2>::NB = 2048`）

| 段 | offset | 大小 |
|---|---|---|
| `mk8`(LV_MK) | 0 | 288 |
| `c0` / `c1` (float·NB) | 320 / 8 512 | 8 192 ×2 |
| `c2` (DD=2 只 4 B) | 16 704 | 64 |
| `d2` / `tt` (float·NB) | 16 768 / 24 960 | 8 192 ×2 |
| `ix` / `ix64` | 33 152 / 41 344 | 8 192 ×2 |
| `raw` (float·NB·DD) | 49 536 | 16 384 |
| `rawH` (half·NB·DD) | 65 920 | 8 192 |
| `qy0` / `qy1` / `qy2` | 74 112 / 76 160 / 78 208 | 2 048 / 2 048 / 64 |
| `qct` / `qfl` | 78 272 / 80 320 | 2 048 ×2 |
| **`ubEnd`** | **82 368** | — |
| `oW0` / `oW1`（`WSLOT=4096` int64） | 82 368 / 115 136 | 32 768 ×2 |
| **`wEnd`** | **147 904** | — |
| 闸 | `if (ubEnd > 188u*1024u) return false;`（L853） | 上限 **192 512** |

⇒ **headroom = 192 512 − 147 904 = 44 608 B。**

### 3.2 需要多少

| 项 | 大小 | 说明 |
|---|---|---|
| `c0h` / `c1h`（half·NB） | 4 096 ×2 | 必须新增：`Adds` 不接受 float src + half dst |
| `d2h` / `tth`（half·NB） | 4 096 ×2 | **可以原地别名**：`d2h` 覆盖 `oD2` 前 4 096 B（fp32 `d2` 在 `CompareScalar` 之后即死）；`tth` 覆盖 `oTT` 前 4 096 B（`sel` 本来就是 `oTT` 的 int32 别名，且 `tth` 在 `sel` 写入前已死）——**这是仓库既有写法，不是新发明** |
| 合计新增 | **8 192 B**（别名版）/ 16 384 B（分离版） | 两者都 **< 44 608**，**UB 够**，且**一条既有 offset 都不动**（新块追加在 `wEnd` 之后） |

`mk8` **不用改**：half `CompareScalar` 的 mask 仍是 1 bit/lane、LSB-first（`AGENTS §0.7` 第 4 条已由 `v653` 判题证实；v1606 的原语用例 C1/C2 也在 numpy 上逐位对过）。**`sel` 不用改**：`GatherMask` 仍是 int32 索引表、`nvu` 截断。

### 3.3 逐行 hunk 草案（**不写盘**，仅作阶段二施工图；行号是 v2335 口径）

```text
[A] L852 之后（wEnd 定完、闸之前）——新增 half scratch 与门
    + constexpr bool HF = (DD == 2) && FP16;                  // 编译期
    + const uint32_t oC0H = (wEnd + 63u) & ~63u;
    + const uint32_t oC1H = oC0H + (uint32_t)(HF ? NB * 2 : 0);
    + const uint32_t oHT  = oC1H + (uint32_t)(HF ? NB * 2 : 0);
    + if (oHT > 188u * 1024u) { return false; }                // c3 实算 0+8 192 ⇒ 不触发

[B] L871 之后（现有 tensor 声明后）——half 视图
    + LocalTensor<half> c0h(TPosition::VECCALC, oC0H, (uint32_t)NB);
    + LocalTensor<half> c1h(TPosition::VECCALC, oC1H, (uint32_t)NB);
    + LocalTensor<half> d2h = (HF ? LocalTensor<half>(TPosition::VECCALC, oD2, (uint32_t)NB)
    +                             : LocalTensor<half>());      // 别名 fp32 d2
    + LocalTensor<half> tth = (HF ? LocalTensor<half>(TPosition::VECCALC, oTT, (uint32_t)NB)
    +                             : LocalTensor<half>());      // 别名 fp32 tt（sel 死之后）
    + auto d2i = d2h.template ReinterpretCast<int32_t>();

[C] 块前导（L1061 / L1069 现有 Duplicate 毒值之后）——两笔 Cast + 对齐量
    + const uint32_t alH = (al + 127u) & ~127u;                // half 粒度 128
    + if (HF) {
    +     Cast(c0h, c0, RoundMode::CAST_NONE, (int32_t)al);     // 照 L1482 的写法
    +     Cast(c1h, c1, RoundMode::CAST_NONE, (int32_t)al);
    +     PipeBarrier<PIPE_V>();
    + }
    （毒值只毒到 al，[al, alH) 的残值是**安全的**：GatherMask 用 nvu 截断，
      超过 nvu 的掩码位一律不读 —— v1606 原语用例 C2 已验）

[D] 查询循环 L1088 之后 —— 每查询一次 half 坐标
    + const half hn0 = RadiusHalfFromFloat<half>(-yy0);        // 与 -half(yy0) 等值（取反精确）
    + const half hn1 = RadiusHalfFromFloat<half>(-yy1);

[E] L1096–L1106 —— 算术链分叉（**fp32 臂一字不改**）
    + if (HF) {
    +     const uint32_t r2w = RadiusF32ToF16Bits(a.r2 * 1.015625f);   // = 1 + 32u，留 4× 余量
    +     const half hw = RadiusHalfFromBits(r2w);
    +     Adds(d2h, c0h, hn0, (int32_t)alH);
    +     Mul(d2h, d2h, d2h, (int32_t)alH);
    +     Adds(tth, c1h, hn1, (int32_t)alH);
    +     Mul(tth, tth, tth, (int32_t)alH);
    +     Add(d2h, d2h, tth, (int32_t)alH);
    +     PipeBarrier<PIPE_V>();
    +     CompareScalar(mk8, d2h, hw, CMPMODE::LE, (int32_t)alH);
    + } else {
          （原文 L1096–L1106 六行，逐字保留）
    + }

[F] 命中循环 L1119–L1148（4 个循环体）——每候选复核
    把 RadiusPut2 前插一道：
    + const int64_t li = (int64_t)((int32_t)((uint32_t)(pr & 0xFFFFFFFFULL)) / (int32_t)(DD * 4));
    + if (HF && !RadiusBandHit<DD>(d2i, c0, c1, /*loBits=*/0u,
    +                              (uint32_t)li, (uint32_t)li, a.r2, yy0, yy1)) { continue; }
    （loBits=0 ⇒ 免复核接受区**只剩 d2h==0**：half 位上 d2==0 ⇔ |dx|,|dy| < 2⁻¹⁴
      ⇔ 真 d2 < 7e-9 < r² 必中 ⇒ 仍然正确。想彻底空集就 loBits=0 且把 db<=loBits 那行删掉。）

[G] 不变项（必须逐字节相同）：`RadiusTile4Scan` 全部、c6 路径（`RadiusChainBatch<float>`）、
    路由 `RadiusRunRange`、`op_host/radius.cpp`、`radius_tiling.h`、`tiling_key_radius.h`。
```

### 3.4 UB 结论

**够。** 新增 8 192 B（别名版）/ 16 384 B（分离版），headroom 44 608 B；**并且把新块放在 `wEnd` 之后，既有 21 个 offset 一个都不动** ⇒ 不会触发 `AGENTS §5` 第 5 条那类"UB 布局整体移位惩罚没碰的 shape"。**建议直接用分离版（16 384 B，剩 28 224 B）**，可读性与 review 成本优先，UB 不缺这 8 KB。

---

## 4. Q4 —— 做不做

### 4.1 判决：**做。** 而且不是"赌"，因为最坏情况的构造如下

> **最坏情况构造**：`d2_h` 在 7u 内偏大/偏小、`r²` 在 1u 内偏、坐标是任意 float16（非 0.5 格点）、`r` 落在判题真值以外任何位置。
> 掩码 = `d2_h ≤ r²(1+32u)`，复核 = **全量 fp32**。
> 令真命中点 `d2_f ≤ r²`：则 `d2_h ≤ d2_f(1+7u) ≤ r²(1+7u) < r²(1+32u)` ⇒ **必进掩码**。
> 令真远点 `d2_f > r²`：即便进掩码，复核也判否；复核表达式 `(c0[li]−y0)² + (c1[li]−y1)² ≤ a.r2` 与今天 `L1096–L1106` 的 fp32 链**是同一串 IEEE 单次舍入运算、同操作数、同顺序** ⇒ **逐位相同**。
> ⇒ **最终命中集合与今天的 fp32 臂恒等，与 half 误差、坐标域、`r` 取值全部无关。** 这不是"余量够"，是"决策不经过 half"。

唯一的**新增**失败模式是"某点进了掩码但 `RadiusBandHit` 判否而 fp32 链判是"——不可能，因为复核用的就是 fp32 链本身；以及"没进掩码但 fp32 链判是"——由上面 7u < 32u 排除。

### 4.2 收益（**两端各算一遍分**，`tbest(c3) = 32.367` 用 brief 给的同一套；`score = 100/(1+ln(t/32.367)/0.405465)`）

基线读数 c3 `65.039`（v2202@01:20）/ `65.113`（v2366@01:50）⇒ **现分 36.76**。机身 `52.756 µs`（`c3body2_REPORT` §Q5）。

| 情形 | 假设 | c3 机身 → 总时 | c3 分 | Δ格 | **Δ均分** |
|---|---|---|---|---|---|
| 乐观 | half = 2× 且 `MulAddDst` 把 6 op 融成 4.5 | ~22.5 → **35.2** | 82.9 | +46.1 | **+5.76** |
| 中位 | half = 2×，不融 FMA，+2 笔 Cast + 复核税 | ~28.3 → **41.0** | 63.2 | +26.4 | **+3.30** |
| 保守 | half 只值 1.5× | ~38.0 → **50.5** | 47.7 | +10.9 | **+1.36** |
| 归零 | half 每迭代与 fp32 同价（`HALF.md` 唯一未证项） | ~55.8 → **68.0** | 35.3 | −1.4 | **−0.18** |

**为什么"中位"不是 brief 的 `38~44`**：brief 的 2.67× 是**对全部 lane-op** 用的，包括块前导的 `Cast`/`GatherMask` 与解交错——那些是 32-bit 元素操作，**不随 half 减半**，而且 c3 每核只有 9 条查询 ⇒ 前导只摊 9 次（`FACTS §0.7` 第 9(e) 条：摊销分母必须同时有"几条查询"与"几次块访问"）。按 `6 op × 17 600 点 × 9 查询 = 950 400 lane-op`（= `c3body2` 的 B 项逐字）算，**只有这 950 400 条减半**，前导 110 592 条不减 ⇒ 机身降到 `52.8 × (475 200 + 110 592)/(950 400 + 110 592) ≈ 29.2 µs`，再加 Cast 与复核税 ⇒ **41 µs 左右**。**所以 brief 的 `+2.3~3.0` 应更正为 `+1.4 ~ +3.3`，乐观档到 `+5.8`。**

### 4.3 三个必须随包写清的 `[未证]`

1. **half 30-bit/迭代是否与 fp32 同价**（`HALF.md` §7 的自述"唯二能推翻"之一）。旁证只有一条：`tbest(c3)=32.367 µs` 反解的 `0.1113 cyc/点` 与 fp16-原生模型 `0.098~0.117` 吻合、与 fp32 模型 `0.286` 差 2.4× ⇒ `[推断]`，不是实测。
2. **half `CompareScalar`/`Adds`/`Mul`/`Add` 在本机 AIV 上的首次执行**（§1.3：今天零覆盖）。
3. **判题 `r`**（`[未证]`，但设计对它免疫；只有 `r > 200` 会让本臂回退 ⇒ 收益 0，不是错误）。

### 4.4 关于"FMA 融 6→4.5"

`AGENTS §0.2` 的"FMA 融进 d2 必 WA"是**在 fp32 精确判据下**成立的；本包的判定权已交给 fp32 复核，理论上 half 侧用 `MulAddDst` 不会改变最终命中集（只会改变掩码的超集宽度，仍在 32u 内）。但：① `MulAddDst` 的 half 支持**未在任何真机跑过**；② 它给"超集宽度"再叠一层未证的舍入。⇒ **阶段二第一版不做 FMA，把 `+5.76` 那档留作第二阶段单变量**。这也是"一次只改一件事"的要求。

---

## 5. 对 brief 的三处更正（阶段二施工必须先认这三条）

1. **行号整体 +9**：brief 的 `L1097/L1105/L1304/L3535` 是 **`v2366-c3cut`** 的行号（该包 `Adds(d2, c0, -yy0` 在 L1105，6102→6112 行、341 455 B）。阶段二基线 `v2335-us4-fma` 同一行是 **L1096**（6 103 行、340 492 B）。**先 `grep -n "Adds(d2, c0, -yy0"` 再改，禁止按行号。**
2. **`al` 不是 `ceil64(n)`**：`al` 是**块内**有效点数、`al ≤ NB = 2048`；c3 的 `n ≈ 17 600` 是 **9 个块**（8×2048 + 1 216）。half 的对齐粒度是 **128**，所以尾块要 `alH = 1 280`，不是全量 17 600。（brief 里"`al = ceil64(n)` 在 c3 是 17 600 量级"是把总量当块量了。）
3. **`nq`**：c3 `m = 346`、`blockDim = 40` ⇒ 每核 `⌈346/40⌉ = 9` 条（8 或 9，尾部 26 核只 8 条）。摊销分母 = 81 个（查询,块）对，**不是 brief 两式里的 81/45 那个 81**（那个 81 是 NB=2048 下的 9×9；NB=4096 下是 5×9=45 —— 算术自洽，但请把它写成 `nblk × nq` 而不是裸 81）。

---

## 6. 阶段二给 lead 的建议顺序（等你口令，我不动手）

1. `diff -u v940-c2vec v1606-halff16` 取 5 组 hunk（v1606 NOTES §1 已列到行）⇒ 去掉"删块级 Cast"那一组 ⇒ 落到 `v2335-us4-fma` 的副本上。
2. 局部门禁：`gate_kentry --base v2335-us4-fma` 的三行 outsum **必须逐字节相同** + `v2202_suite` + `v2325_us_tu` + `nqbug_probe --full` + **`bn=40` 每核 `ok=0/1` 与 `Σnq == m`**。
3. 若门禁全绿且 `bn=40` 显示 c3 每核 9 条查询都进 half 臂 ⇒ 才值得花一发。

**本节结束。没有建 `ops/radius/v2373-c3half/`，没有改任何既有文件，没有跑 `cannjudge`/`fire_pkg`/`devlab`，没有 git 写操作。**
