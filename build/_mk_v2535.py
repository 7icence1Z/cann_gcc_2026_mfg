# -*- coding: utf-8 -*-
"""v2535-c6pipe2 生成器。

唯一变量：`RadiusUbDirect` 里 T4（`if (alN >= 2048u)`，基线 L3286-3328）的**两路软件流水**。

  (A) 组内：`op1`（`d2b` 的 `Adds`）与 `op3`（`ttb` 的 `Adds`）同区间发射，`op2` 与 `op4` 同区间
      发射 ⇒ 每组的 `PIPE_V` 由 6 道降到 5 道。**只重排，不删任何 op、不删屏障。**
  (B) 组间：一次处理两组（`b0` 与 `b0+2`），两组的 `op1..op4` 交错发射，`op5..op7` 各自收尾；
      两条 `GatherMask` 的 `sv` 互不依赖 ⇒ 末尾的两道 `PIPE_ALL` 合并成一道。

UB：第二路 scratch **全部复用已死的既有区间**，`uEndT` 一个字不动（185856 B）。
详见 `NOTES.md` 的逐项预算表。

用法：
  python -B build\\_mk_v2535.py             # (A)+(B)，默认
  python -B build\\_mk_v2535.py A           # 只有 (A) 的回退版
  python -B build\\_mk_v2535.py AB --force  # 覆盖已存在的本包目录（只在重生成自己时用）
"""
import hashlib
import shutil
import sys
from pathlib import Path

ROOT = Path(r"D:\cann_gcc_2026_mfg")
OPS = ROOT / "ops" / "radius"
SRC = OPS / "v2523-c4dbl"
DST = OPS / "v2535-c6pipe2"

BASE_MD5 = "4fa010aeff5dc90dec3d899bebf56e37"
T4_MD5 = "5b9291f8de643564e4371dc6a8e33e9a"

A_DECL = b"    LocalTensor<uint32_t> mkbu = mkb8.template ReinterpretCast<uint32_t>();\n"
A_T4 = b"        if (alN >= 2048u) {\n"
E_T4 = b"            }\n        } else {\n            //   `[0,1024)` "

DECL_AB = """    //   ===== [v2535 · 唯一变量] T4 两路流水的第二套 scratch =====
    //   全部落在**已死的既有区间**上，`uEndT` 一个字不动（185856 B）：
    //     `d2c`  -> `uIXC`（132224..148608）16 KB，载入期是分块偏移表，载入后空闲
    //     `ttc`  -> `uT0`（148608..164992）16 KB，即 `tmp8`；T2 / 4x1024 档在 T4 之前已用完
    //     `tmpA` -> `uRAW`（`d2b` 视图）：A 链 `GatherMask` 落点，此时 `d2b` 已被 `CompareScalar` 读完
    //     `tmpB` -> `uT0`（`ttc` 视图）：B 链 `GatherMask` 落点，此时 `ttc` 已被 `Add` 读完
    //     `mkb8c` -> `uROWB`（171136..173184）旧 `rowJ` 槽，无人再用
    //   ⇒ 第二路 scratch 的 UB 增量 = **0 B**。
    LocalTensor<float>   d2c (TPosition::VECCALC, uIXC, 4096);
    LocalTensor<float>   ttc (TPosition::VECCALC, uT0,  4096);
    LocalTensor<int32_t> tmpA(TPosition::VECCALC, uRAW, 4096);
    LocalTensor<int32_t> tmpB(TPosition::VECCALC, uT0,  4096);
    LocalTensor<uint8_t> mkb8c(TPosition::VECCALC, uROWB, 512u);
    LocalTensor<uint32_t> mkbu2 = mkb8c.template ReinterpretCast<uint32_t>();
"""

T4_AB = """        if (alN >= 2048u) {
            //   ===== [v2535 · 唯一变量] T4 两路软件流水 =====
            //   (A) 组内：`op1`(d2b 的 Adds) 与 `op3`(ttb 的 Adds) 同区间发射，
            //       `op2` 与 `op4` 同区间（两条链互相独立：一条吃 c0/d2b，一条吃 c1/ttb）
            //       ⇒ 每组 `PIPE_V` 6 道 -> 5 道。**只重排，不删 op、不删屏障。**
            //   (B) 组间：一次处理两组（`b0` 与 `b0+2`），两组的 `op1..op4` 交错发射，
            //       `op5..op7` 各自收尾；两条 `GatherMask` 的 `sv` 互不依赖
            //       ⇒ 末尾的两道 `PIPE_ALL` 合并成一道。
            //   语义：逐位不变 —— 每条查询的 lane 集合、`c0/c1` 取值、`CompareScalar` 判据、
            //   `GatherMask` 的压实次序与 `sv` 值全部与原码相同；`rowJ` 的写入次序与
            //   `low[]/lowh[]` 的插入次序都保持「先 A 组、后 B 组」即原 `b0` 递增序。
            for (int32_t b0 = 0; b0 < nstill; b0 += 4) {
                const int32_t  mmA = (((nstill - b0) < 2) ? (nstill - b0) : 2);
                const int32_t  rem = nstill - b0 - mmA;
                const int32_t  mmB = (rem <= 0) ? 0 : ((rem < 2) ? rem : 2);
                const uint32_t tlA = (uint32_t)(mmA * 2048);
                const uint32_t tlB = (uint32_t)(mmB * 2048);
                float yA0[2], yA1[2], yB0[2], yB1[2];
                for (int32_t t = 0; t < mmA; ++t) {
                    yA0[t] = yi.GetValue((uint32_t)(still[b0 + t] * DD));
                    yA1[t] = yi.GetValue((uint32_t)(still[b0 + t] * DD + 1));
                }
                for (int32_t t = 0; t < mmB; ++t) {
                    yB0[t] = yi.GetValue((uint32_t)(still[b0 + mmA + t] * DD));
                    yB1[t] = yi.GetValue((uint32_t)(still[b0 + mmA + t] * DD + 1));
                }
                //   ---- 区间 1：4 条独立的 `Adds`（A 的 d2/tt、B 的 d2/tt）----
                for (int32_t t = 0; t < mmA; ++t) { Adds(d2b[t * 2048u], c0, -yA0[t], 2048u); }
                for (int32_t t = 0; t < mmA; ++t) { Adds(ttb[t * 2048u], c1, -yA1[t], 2048u); }
                for (int32_t t = 0; t < mmB; ++t) { Adds(d2c[t * 2048u], c0, -yB0[t], 2048u); }
                for (int32_t t = 0; t < mmB; ++t) { Adds(ttc[t * 2048u], c1, -yB1[t], 2048u); }
                PipeBarrier<PIPE_V>();
                //   ---- 区间 2：4 条独立的 `Mul` ----
                Mul(d2b, d2b, d2b, tlA);
                Mul(ttb, ttb, ttb, tlA);
                if (mmB > 0) { Mul(d2c, d2c, d2c, tlB); Mul(ttc, ttc, ttc, tlB); }
                PipeBarrier<PIPE_V>();
                //   ---- 区间 3：两条独立 `Add` ----
                Add(d2b, d2b, ttb, tlA);
                if (mmB > 0) { Add(d2c, d2c, ttc, tlB); }
                PipeBarrier<PIPE_V>();
                //   ---- 区间 4：两条独立 `CompareScalar`（掩码分槽，互不覆盖）----
                CompareScalar(mkb8, d2b, a.r2, CMPMODE::LE, tlA);
                if (mmB > 0) { CompareScalar(mkb8c, d2c, a.r2, CMPMODE::LE, tlB); }
                PipeBarrier<PIPE_V>();
                //   ---- 区间 5：两条独立 `GatherMask`（落点分别是各自 d2/tt 死后的缓冲）----
                uint64_t svA[2], svB[2];
                for (int32_t t = 0; t < mmA; ++t) { svA[t] = 0; }
                for (int32_t t = 0; t < mmB; ++t) { svB[t] = 0; }
                for (int32_t t = 0; t < mmA; ++t) {
                    GatherMask(tmpA[t * 2048u], ixi, mkbu[(uint32_t)(t * 64)], true, 2048u,
                               {1, 1, 0, 0}, svA[t]);
                }
                for (int32_t t = 0; t < mmB; ++t) {
                    GatherMask(tmpB[t * 2048u], ixi, mkbu2[(uint32_t)(t * 64)], true, 2048u,
                               {1, 1, 0, 0}, svB[t]);
                }
                PipeBarrier<PIPE_ALL>();
                //   ---- 收尾 1：A 组（保持原插入次序在前）----
                for (int32_t t = 0; t < mmA; ++t) {
                    if (svA[t] >= (uint64_t)kk32) {
                        Adds(rowJ[(uint32_t)(still[b0 + t] * kpad)], tmpA[t * 2048u], (int32_t)0,
                             (uint32_t)kpad);
                    } else {
                        Adds(rowJ[(uint32_t)(still[b0 + t] * kpad)], tmpA[t * 2048u], (int32_t)0,
                             (uint32_t)kpad);
                        low[nlow] = ((4 << 16) | still[b0 + t]);
                        lowh[nlow] = (int32_t)svA[t];
                        ++nlow;
                    }
                }
                //   ---- 收尾 2：B 组 ----
                for (int32_t t = 0; t < mmB; ++t) {
                    if (svB[t] >= (uint64_t)kk32) {
                        Adds(rowJ[(uint32_t)(still[b0 + mmA + t] * kpad)], tmpB[t * 2048u], (int32_t)0,
                             (uint32_t)kpad);
                    } else {
                        Adds(rowJ[(uint32_t)(still[b0 + mmA + t] * kpad)], tmpB[t * 2048u], (int32_t)0,
                             (uint32_t)kpad);
                        low[nlow] = ((4 << 16) | still[b0 + mmA + t]);
                        lowh[nlow] = (int32_t)svB[t];
                        ++nlow;
                    }
                }
                PipeBarrier<PIPE_V>();
            }
"""

T4_A = """        if (alN >= 2048u) {
            //   ===== [v2535 · 唯一变量 · 回退版] T4 组内两路 =====
            //   (A) 上移 `op3`，并让 `op2`/`op4` 同区间：`PIPE_V` 6 -> 5 道。
            //   (B) 未做（两套 scratch 需要 32 768 B，静态空闲只有 25 088 B，见 NOTES.md）。
            //   **只重排，不删 op、不删屏障。**
            for (int32_t b0 = 0; b0 < nstill; b0 += 2) {
                const int32_t  mm = (((nstill - b0) < 2) ? (nstill - b0) : 2);
                const uint32_t tl = (uint32_t)(mm * 2048);
                float yA[2], yB[2];
                for (int32_t t = 0; t < mm; ++t) {
                    yA[t] = yi.GetValue((uint32_t)(still[b0 + t] * DD));
                    yB[t] = yi.GetValue((uint32_t)(still[b0 + t] * DD + 1));
                }
                for (int32_t t = 0; t < mm; ++t) { Adds(d2b[t * 2048u], c0, -yA[t], 2048u); }
                for (int32_t t = 0; t < mm; ++t) { Adds(ttb[t * 2048u], c1, -yB[t], 2048u); }
                PipeBarrier<PIPE_V>();
                Mul(d2b, d2b, d2b, tl);
                Mul(ttb, ttb, ttb, tl);
                PipeBarrier<PIPE_V>();
                Add(d2b, d2b, ttb, tl);
                PipeBarrier<PIPE_V>();
                CompareScalar(mkb8, d2b, a.r2, CMPMODE::LE, tl);
                PipeBarrier<PIPE_V>();
                uint64_t sv[2];
                for (int32_t t = 0; t < mm; ++t) { sv[t] = 0; }
                for (int32_t t = 0; t < mm; ++t) {
                    GatherMask(tmp8[t * 2048u], ixi, mkbu[(uint32_t)(t * 64)], true, 2048u,
                               {1, 1, 0, 0}, sv[t]);
                }
                PipeBarrier<PIPE_ALL>();
                for (int32_t t = 0; t < mm; ++t) {
                    if (sv[t] >= (uint64_t)kk32) {
                        Adds(rowJ[(uint32_t)(still[b0 + t] * kpad)], tmp8[t * 2048u], (int32_t)0,
                             (uint32_t)kpad);
                    } else {
                        Adds(rowJ[(uint32_t)(still[b0 + t] * kpad)], tmp8[t * 2048u], (int32_t)0,
                             (uint32_t)kpad);
                        low[nlow] = ((4 << 16) | still[b0 + t]);
                        lowh[nlow] = (int32_t)sv[t];
                        ++nlow;
                    }
                }
                PipeBarrier<PIPE_V>();
            }
"""

HEAD = """# v2535-c6pipe2

**血统**：`ops/radius/v2523-c4dbl`（sid `6b133bf285ad43bbe04e80a5`、均分 38.02；c1 6.887 / c2 7.000 /
c3 66.439 / c4 415.463 / c5 196.578 / c6 184.527 / c7 7.300 / c8 7.240）。
基线 kernel：**349 317 B / 6 215 行 / md5 `4fa010aeff5dc90dec3d899bebf56e37`**（生成器先断言这个 md5 才动手）。
本包从 `v2523-c4dbl` **整目录复制**，不用 `v2534-c6nopre` 当基（那是另一个变量：前缀档）。

**唯一变量**：`op_kernel/radius.cpp` 的 `RadiusUbDirect` 里 **T4**（基线 `L3286` 的 `if (alN >= 2048u)`，
基线行区间 **L3286–L3328**，2 239 B，切片 md5 `5b9291f8de643564e4371dc6a8e33e9a`，生成器逐字节断言）
的**两路软件流水**。不动 host、不动 tiling、不动任何其他臂、不动 T1/T2/4x1024 档、不动兜底循环、
不动 `rowI` 的预填（`L3148` 的 `Adds(rowI, tmpl, qg, gn*kpad)`）。

## 依据（判题机钉死的账，本包不重推）

* c6 唯一执行臂 = `RadiusUbDirect`（`v2532-c6notub`：掐掉它 c6 从 184.5 µs 炸到 1 880.7 且 WA）。
* c6 形状：`n = 1960`、`m = 15232`、`k ∈ {17,31}`、`bn = 40`、`alN = 2048`、`nu = 4`、
  `h ≈ 1.31 < k`（每一档都凑不满）。
* 实测 c6 = 184.5 ~ 189.4 µs ⇒ **每趟 6 837 cycle**（一趟 = 8 条查询；每核 `m/40/8 ≈ 47.6` 趟）。
* 已排除：前缀档。`v2534-c6nopre`（sid `6b136cae85ad43bbe0eaaccd`，8/8 Pass、precision 全 1）跳过
  全部前缀档，c6 189.400 vs 184.527（Δ = 窗口量级）⇒ **本包不碰前缀档**。
* 已排除：`L3343` 起的兜底循环对 c6 一次都不跑（`nm0 = 4 == nu` ⇒ `L3399` 的 `u0 = nm0 < nu` 为假）。
* 成本（唯一活着的解释，闭合到 1 cycle）：T4 每趟 4 组、每组 **1 709 cycle** = 448 发射
  （7 条向量 op × 4 096 lane ÷ 64）+ **1 261 cycle 的 6 道 `PipeBarrier<PIPE_V>` 逐条暴露的满向量延迟**；
  `4 × 1 709 = 6 836` vs 实测 6 837。
* 折算：c6 每查询 `1960 × 7 = 13 720` lane-op，八条一批 = 109 760 ⇒ 峰值 1 715 cycle，实测 6 837
  ⇒ **25% 峰值利用率**（冠军 `tbest` c6 = 30.931 µs，~100%）。

## (A) 组内交错 —— **做了**

`op3`（`ttb` 的 `Adds`）上移到 `op1` 之后、`op1` 后那道屏障之前；`op2` 与 `op4` 两道 `Mul` 也落进
同一区间（两条链互相独立：一条吃 `c0`/`d2b`，一条吃 `c1`/`ttb`）。
**只重排，不删任何 op、不删任何屏障** ⇒ `PIPE_V` 由 **6 道降到 5 道**。

## (B) 组间双缓冲流水 —— **做了，第二套 scratch 全部复用「已死」区间（UB 增量 0）**

`b0 += 2` 改成 `b0 += 4`：A 组 = `b0..b0+1`、B 组 = `b0+2..b0+3`（`mmA/mmB` 各取 `min(2, 剩余)`）。
两组的 `op1..op4` 交错进同一批区间：

| 区间 | 内容 |
|---|---|
| 1 | 4 条 `Adds`（A 的 `d2b`/`ttb`、B 的 `d2c`/`ttc`） |
| 2 | 4 条 `Mul` |
| 3 | 2 条 `Add` |
| 4 | 2 条 `CompareScalar`（`mkb8` / `mkb8c`，分槽） |
| 5 | 2 条 `GatherMask`（落点 `tmpA` / `tmpB`） |
| 收尾 | A 组写回 → B 组写回 |

### `GatherMask` 的 `sv[t]` 出参（V→S 串行抽干点）—— **选了「合并成一道 `PIPE_ALL`」**

依据：两条 `GatherMask` 的 `svA[]`/`svB[]` 是**互不依赖的两组出参**（不同 mask、不同源、不同落点），
中间没有任何跨越它们的标量读；合并不改变任何 `sv` 值，也不改变标量收尾的先后（A 组先、B 组后，
`low[]`/`lowh[]` 的插入次序 = 原 `b0` 递增次序）。⇒ 每 4 组的两道 `PIPE_ALL` 合成一道。
（另一条路「保留两道、承认收益减半」不采用：它把区间 5 劈成两段串行，正好砍掉 (B) 的全部收益。）

### 落点重排（不改语义、不改 UB）

| 新缓冲 | 落在 | 为什么安全 |
|---|---|---|
| `d2c[4096]` | `uIXC`（132 224..148 608，16 KB） | 载入期的「分块字节偏移表」，**载入完成后空闲**（v2000 起不再复用），T4 在其后 |
| `ttc[4096]` | `uT0`（148 608..164 992，16 KB） | 即 `tmp8`；T2 与 4x1024 档在 T4 **之前**已经用完它 |
| `tmpA[4096]` | `uRAW`（= `d2b` 视图） | A 链 `CompareScalar` 读完 `d2b` 后 `d2b` 已死，`GatherMask` 落进去 |
| `tmpB[4096]` | `uT0`（= `ttc` 视图） | B 链 `Add(d2c,d2c,ttc)` 读完 `ttc` 后 `ttc` 已死，`GatherMask` 落进去 |
| `mkb8c[512]` | `uROWB`（171 136..173 184） | 旧 `rowJ` 槽，基线注释明写「已弃用」，全函数无第二处引用 |

`uEndT` 一个字不动（**185 856 B**）。

## UB 预算（逐项，数字读自 `RadiusUbDirect` 的 L3002–L3028，不是猜）

| 区间 | 偏移 | 大小 (B) | c6 实用（`alN = 2048`） | 本包 |
|---|---|---|---|---|
| `uMK` | 0 | 1 024 | 256（`mk`） | `mkb8` 占 512 |
| `uIXI` | 1 024 | 32 896 | 8 192（`ixi`） | 不动 |
| `uC0` | 33 920 | 32 768 | 8 192 | 不动 |
| `uC1` | 66 688 | 32 768 | 8 192 | 不动 |
| `uRAW` | 99 456 | 32 768 | 32 768（`d2b` + `ttb`）**满** | `tmpA` 别名 `d2b` |
| `uIXC` | 132 224 | 16 384 | 载入后 **空闲** | **`d2c`** |
| `uT0` | 148 608 | 16 384 | `tmp8` **满** | **`ttc` / `tmpB`**（T4 时 `tmp8` 已死） |
| `uD2` / `uTT` | 164 992 / 167 040 | 2 048 ×2 | 只有兜底循环用 | 不动 |
| `uROWA` | 169 088 | 2 048 | `rowI` | 不动 |
| `uROWB` | 171 136 | 2 048 | **空闲** | **`mkb8c`** |
| `uMKB` / `uPK32` / `uPK64` | 173 184 / 173 312 / 175 360 | 128 / 2 048 / 4 096 | 收尾用 | 不动 |
| `uYI` | 179 456 | 256 | `yi` 128 | 不动 |
| `uROWJ` | 179 712 | 4 096 | `rowJ` | 不动 |
| `uTMPL` | 183 808 | 2 048 | `tmpl` | 不动 |
| 尾部空闲 | 185 856 | 6 656 | — | 不动 |

* **严格静态空闲** = `uIXC` 16 384 + `uROWB` 2 048 + 尾部 6 656 = **25 088 B**
  < 两套 `d2/tt`（4 × 16 KB）需要的 **32 768 B** ⇒ **按「另开一套 scratch」的字面算法差 7 680 B，放不下**。
  （这是先算帐的结果：`v2523` 的 `uEndT` 已到 185 856，只剩 6 656 B 到 188 KB 硬顶。）
* 所以改用上表的**死后区间别名**，第二路 scratch 的**新增 UB = 0 B**，且不碰任何 `static_assert`。
* 汇总：**原用 185 856 B（181.5 KB）＋ 新增 0 B ＝ 185 856 B / 192 512 B（188 KB）**，余量 6 656 B。
  硬顶来自本文件的 `static_assert(uEndT <= 188 * 1024)`（`188 KB = 192 512 B`），未改。
* 另一处 `ubEnd = 188 928` 是 **CSR 臂** `RadiusCsrUB<2>` 的峰值（`static_assert` 钉住），与本包无关、未被触碰。

## 屏障数

| | 基线 | 本包 |
|---|---|---|
| 每组 `PIPE_V` | **6** | **5**（A） |
| 每 4 组（= 本包 2 步） | 12 道 `PIPE_V` + 2 道 `PIPE_ALL` | **5 道 `PIPE_V` + 1 道 `PIPE_ALL`**（A+B） |
| 折合每组 | 6 + 1 | **2.5 + 0.5** |

## 预登记判据（发炮前写下，逐条可判）

| 分支 | 条件 | 结论 |
|---|---|---|
| 无效 | 任何 WA / 任何格 RE | 作废，说明流水破坏了依赖（先查 `tmpA`/`tmpB` 别名与 `mkb8c`） |
| A | 8/8 Pass 且 c6 ≤ 130 µs | 兑现：停等确实是主因 |
| B | 130 < c6 < 175 | 部分：流水有效但没到 2 路理论值 |
| C | \\|Δc6\\| < 8 µs | 闭线：停等假设错，`PIPE_V` 延迟远小于 250 cycle，**必须回头重估每 op 单价** |

预期：**(A)+(B) ⇒ c6 ≈ 118–130 µs**（暴露的满向量延迟 1 261 → ~630）。
其余七格必须落窗（µs 四格 ±0.31、c3 ±11%、c4 ±2%、c5 ±3%），任一格出窗 ⇒ 不可归因。

## 门禁

* `python -B build\\v2202_suite\\run_suite.py v2535-c6pipe2` ⇒ **`RESULT: PASS`（34/34 用例）**
* `python -B build\\uslean2\\harness_uslean32.py v2535-c6pipe2 --bns=40` ⇒ **`102/102 PASS`**
* 任一门红 ⇒ 回退到 `python -B build\\_mk_v2535.py A --force` 的「只做 (A)」版本。

### ⚠️ 两道门禁对新分支的覆盖 = **0 次**（必须自造用例，否则是假绿）

读两张用例表：`run_suite.py` 的 `CASES`（L464–504）里 `n ∈ {1025, 2049, 4096, 4097, 8192, 16385, 24576}`，
`harness_uslean32.py` 的 `n ∈ {128, 1025, 8192}`，而 `alN = ((n+511)/512)*512`：
`alN(1025) = 1536`、`alN(2049) = 2560`、`alN(2048) = 2048` ⇒ **两张表里没有一个 `n` 落在 `[1537, 2048]`**。
再叠加「`r = 6.0` 的稠密用例 `h ≫ k` ⇒ 前缀档就凑满、`nstill = 0`」，
⇒ **`if (alN >= 2048u)` 的新块在两门禁里一次都不会跑**。本地 8/8 / 34/34 / 102/102 只证明「别的臂没被带坏」。

因此额外跑了（`python -B -` 内联驱动 `run_suite.build_exe` + `ab2dt.case_of` + `cmp_gold`，不新建任何文件）：

| 自造用例（`bn = 40`，`d = 2`，`f32`，`r = 6.0` ⇒ `h ≈ 1.38 < k`） | 结果 |
|---|---|
| `n = 1960, m = 1520, k = 17`（≈ c6 形状） | **PASS（golden 逐字节）** |
| `n = 1960, m = 1520, k = 31`（c6 的另一档 `k`） | **PASS** |
| `n = 1537, m = 512, k = 17`（`alN = 2048` 的下界） | **PASS** |
| `n = 2048, m = 400, k = 17`（`alN = 2048` 的上界） | **PASS** |

**触发证明（变异体）**：把 A 链 `GatherMask` 的 mask 槽 `mkbu[t*64]` 有意改成 B 链的 `mkbu2[t*64]`
（只可能在新块内生效）⇒ `n = 1960 k17 / k31`、`n = 2048` 三例 **DIFF**（`n = 1537` 该例命中太少未触发差异）
⇒ **新 T4 块确实被执行**，且 4 例在原状下全部 PASS ⇒ 别名重排没有破坏读序。
（变异体已用原字节写回，恢复后 `md5` 与本包一致。）

## `[未证]` 清单

1. **`[未证]` 每 op 单价**：448 cycle 发射 + 每道屏障 ≈210 cycle 满向量延迟，是从 6 837 cycle **反解**出来的
   模型；本机无 NPU，无法独立测单条 `Adds` 的 L1 段宽与延迟。
2. **`[未证]` 别名的时间安全性**：`tmpA`/`tmpB` 依赖「`CompareScalar`/`Add` 读完 ⇒ 源已死」这一读序事实，
   由 `PipeBarrier<PIPE_V>` 保证顺序，但**没有真机探针**证明编译器不会把 `GatherMask` 提前调度或重排；
   若真机 WA，第一个怀疑点就是这里（回退版只做 (A)、不碰别名，可作 A/B 对照）。
3. **`[未证]` 两道 `PIPE_ALL` 合并**：`svA`/`svB` 无依赖是读码结论，没有插桩计数证明两条 `GatherMask`
   在真机上确实是「同一批 V→S 抽干」。
4. **`[未证]` `h ≈ 1.31`**：沿用 `build/ubcost/REPORT.md` 与 `FACTS.md` §23 的口径，本包未复测。
5. **`[未证]` 收益兑现率**：本地无 NPU，c6 的 µs 全是预登记值，不是实测。
6. **`[未证]` T1/T2/4x1024 档单价**：本包沿用「它们不是 c6 成本」的判题机结论（v2534），未重新分解。
7. **`[未证]` `uIXC` 在其它 shape 上是否真的全程空闲**：本包只依赖基线注释「载入后空闲」与「T4 在载入之后」，
   未逐臂核对 `uIXC` 的其它别名（本函数内 grep 只有 `ixc` 一处声明 + 载入期使用）。
"""

FOOT_A = """
## 本包是回退版（只有 (A)）

(B) 未做：两套 `d2/tt` 需要 `4 × 16 384 = 65 536 B` 的**新** UB（其中 A 组已占 `uRAW` 的 32 768 B，
B 组要再加 32 768 B），而本函数静态空闲只有 `25 088 B`（`uIXC` 16 384 + `uROWB` 2 048 + 尾部 6 656），
差 7 680 B ⇒ **UB 不够，(B) 未做**。预期收益因此按「只 (A)」报：c6 ≈ 175 µs（屏障 6 → 5）。
"""


def md5b(b):
    return hashlib.md5(b).hexdigest()


def main():
    argv = [x for x in sys.argv[1:] if not x.startswith("--")]
    force = "--force" in sys.argv
    mode = argv[0].upper() if argv else "AB"
    if mode not in ("A", "AB"):
        print("FAIL: mode must be A or AB")
        return 1
    print("mode = %s" % mode)
    if DST.exists():
        if not force:
            print("FAIL: %s already exists" % DST)
            return 1
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)

    def bail(msg):
        print("FAIL: " + msg)
        if DST.exists():
            shutil.rmtree(DST)
            print("rolled back: removed %s" % DST)
        return 1

    kp = DST / "op_kernel" / "radius.cpp"
    raw = kp.read_bytes()
    if md5b(raw) != BASE_MD5:
        return bail("base md5 = %s (expect %s)" % (md5b(raw), BASE_MD5))
    text = raw.replace(b"\r\n", b"\n")
    if b"\r" in text:
        return bail("bare CR in base")

    for nm, a in (("decl", A_DECL), ("T4 head", A_T4), ("T4 tail", E_T4)):
        c = text.count(a)
        if c != 1:
            return bail("%s anchor hit %d" % (nm, c))

    i = text.index(A_T4)
    j = text.index(E_T4, i)
    old = text[i:j + len(b"            }\n")]
    if md5b(old) != T4_MD5:
        return bail("T4 slice md5 = %s (expect %s)" % (md5b(old), T4_MD5))

    new_t4 = (T4_AB if mode == "AB" else T4_A).encode("utf-8")
    out = text[:i] + new_t4 + text[i + len(old):]
    if mode == "AB":
        k = out.index(A_DECL) + len(A_DECL)
        out = out[:k] + DECL_AB.encode("utf-8") + out[k:]

    for name in (b"RadiusUbDirect<", b"RadiusTile4Scan<", b"RadiusGridScan<",
                 b"RadiusQueryCells<", b"RadiusSmallDirect<"):
        if out.count(name) < 1:
            return bail("%r vanished" % name)
    if b"\r" in out or b"\xef\xbb\xbf" in out:
        return bail("CR or BOM")
    bad = [c for c in out if c < 0x20 and c not in (0x0A, 0x09)]
    if bad:
        return bail("ctrl %r" % bad[:5])
    try:
        s = out.decode("utf-8")
    except UnicodeDecodeError as e:
        return bail("not utf-8: %s" % e)
    if "\ufffd" in s:
        return bail("U+FFFD")
    if out.count(b"PipeBarrier<PIPE_V>();") < 1:
        return bail("no PipeBarrier left")

    kp.write_bytes(out)

    notes = HEAD + ("" if mode == "AB" else FOOT_A)
    npth = DST / "NOTES.md"
    npth.write_text(notes, encoding="utf-8", newline="\n")

    raw2 = kp.read_bytes()
    total = sum(p.stat().st_size for p in DST.rglob("*")
                if p.is_file() and p.suffix in (".cpp", ".h"))
    print("new kernel %d B / %d lines  md5 %s"
          % (len(raw2), raw2.count(b"\n") + 1, md5b(raw2)))
    print("NOTES %d B  md5 %s" % (npth.stat().st_size, md5b(npth.read_bytes())))
    print("four-file total %d B  headroom %d B" % (total, 390000 - total))
    print("CRLF %d  bare CR %d  ctrl %d  U+FFFD %d"
          % (raw2.count(b"\r\n"), raw2.count(b"\r"), len(bad), s.count("\ufffd")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
