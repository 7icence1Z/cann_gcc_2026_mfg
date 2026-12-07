# v2334-arith5 —— D=3 距离链**重排**（唯一变量：依赖深度 6 → 3，op 条数不变）

> **一句话**：`c1` 同形（`m=75 K=32 D=3 fp16 n=2048`）的算术段是 **8 条 2048-lane 向量 op**。
> 本包**不动公式、不动 op 条数、不动舍入**，只把"d0 与 d1 交替烧同一块 `tt`"的写法改成
> **三条 diff 落三个独立缓冲 → 三条 `Mul` 并行 → `((s0+s1)+s2)` 归约**，把依赖深度从 **6 条**压到 **3 条**。
> 目标是把"算术段 1.66 µs（本机 B=20）/ 1.51 µs（判题刻度）"里**由串行等待撑起来的那部分**拿掉。

## 0. 血统与文件

| 文件 | 父包 `v2323-v2202-best` | 本包 `v2334-arith5` |
|---|---|---|
| `op_kernel/radius.cpp` | 338 609 B / `2dff59733beba102f561d204fe553cd0` | 340 188 B / `47a56756f92ffee5c7e990d2eb4e53b8` |
| `op_host/radius.cpp` | 22 801 B / `3a9117f4cbec71b55c9dc38203abcd38` | **逐字节未改** |
| `op_kernel/radius_tiling.h` | 1 562 B / `1036a15004028cf2b3069319c56a7618` | **逐字节未改** |
| `op_kernel/tiling_key_radius.h` | 3 430 B / `afada4ae46bf3485043760dd0bd40bde` | **逐字节未改** |

合计 **367 981 B < 390 000 B**；`CRLF = 0`、无 BOM、`currentWorkspace[0] = 0`（host 未改）、`__aicore__` 齐全（未新增函数）。

## 1. 唯一变量（逐字）

**文件 `op_kernel/radius.cpp`，父包 L2612–L2627（本包 L2625–L2639）。**

改**前**（父包）：

```cpp
        for (int32_t t = 0; t < rem; ++t) { Adds(d2[t * asw], c0, -yy0[t], al); }
        PipeBarrier<PIPE_V>();
        Mul(d2, d2, d2, (uint32_t)tl);
        for (int32_t t = 0; t < rem; ++t) { Adds(tt[t * asw], c1, -yy1[t], al); }
        PipeBarrier<PIPE_V>();
        Mul(tt, tt, tt, (uint32_t)tl);
        PipeBarrier<PIPE_V>();
        Add(d2, d2, tt, (uint32_t)tl);
        if (DD == 3) {
            PipeBarrier<PIPE_V>();
            for (int32_t t = 0; t < rem; ++t) { Adds(tt[t * asw], c2, -yy2[t], al); }
            PipeBarrier<PIPE_V>();
            Mul(tt, tt, tt, (uint32_t)tl);
            PipeBarrier<PIPE_V>();
            Add(d2, d2, tt, (uint32_t)tl);
        }
```

改**后**（本包）：

```cpp
        for (int32_t t = 0; t < rem; ++t) { Adds(d2[t * asw], c0, -yy0[t], al); }
        for (int32_t t = 0; t < rem; ++t) { Adds(tt[t * asw], c1, -yy1[t], al); }
        if (DD == 3) {
            for (int32_t t = 0; t < rem; ++t) { Adds(c2d[t * asw], c2, -yy2[t], al); }
        }
        PipeBarrier<PIPE_V>();
        Mul(d2, d2, d2, (uint32_t)tl);
        Mul(tt, tt, tt, (uint32_t)tl);
        if (DD == 3) { Mul(c2d, c2d, c2d, (uint32_t)tl); }
        PipeBarrier<PIPE_V>();
        Add(d2, d2, tt, (uint32_t)tl);
        if (DD == 3) {
            PipeBarrier<PIPE_V>();
            Add(d2, d2, c2d, (uint32_t)tl);
        }
```

外加一处**声明**（本包 L2404–L2406，紧跟 `raw`）：

```cpp
    LocalTensor<float>    c2d  (TPosition::VECCALC, oRAW,  NB * 3u);
```

`c2d` **与 `raw` 同址**（`oRAW`，24 KB = 6 144 float）：批循环里 `raw` 的最后一次读是 L2554–L2556 的 `Gather`（`c0/c1/c2` 解交错），
此后到函数结束**再无任何 `raw` 读**（逐行核过 L2541–L2900）。容量校验：`tl = rem*as <= 4096`，`c2d[t*asw + al) <= 4096 < 6144` ✓。

**等价性**：每个 lane 上仍是"先 `c = x + (-y)`（一次舍入）→ `c*c`（一次舍入）→ 按 `((s0+s1)+s2)` 相加"，
与父包**逐 lane 同式、同两次舍入、同加法次序**；`DD==2` 支同样只留 `Add(d2,d2,tt)`。
唯一改变的是**发射顺序与第三块缓冲的地址**（`tt` 不再被第三条坐标复用）。
`ignSame` 的 `V_S` 事件仍在整批 `d2` 写完之后（L2640 起，未动）。

## 2. 为什么不是已封方向

| 已封线 | 本包为什么不碰 |
|---|---|
| **FMA 融进 `d2`**（`AGENTS` §0.2，单次舍入改末位 ⇒ 必 WA） | 一条 FMA 都没用；`Adds`/`Mul`/`Add` 与父包同一批 API |
| **fp16 打包**（1e-3 判据贴边） | dtype 路径未动 |
| **屏障数量**（一道 ≈1.04 cycle，`v836`） | 屏障**只少 2 道**（4→2 在算术段内），且不是本包的卖点；收益若兑现，来自依赖深度不是屏障数 |
| **写端 / 压实**（`v626`/`v838`，3.05 µs 已吃干净） | 压实、`GatherMask`、落盘一行未动 |
| **发射侧 / 体积**（`v385-onekey`、`us4` §5：体积税 = 0） | 源码只 +1 579 B，且已证与体积无关 |
| **blockDim / 核数** | host 未改，`bstar=19` 照旧 |

## 3. 条数下界（**这是本包最重要的负结论**）

同形态（先减、再平方、再相加，两次舍入）的算术下界是 **8 条**：`3 diff + 3 Mul + 2 Add`。
`n` 个平方数求和至少要 `n-1` 条 `Add`，3 个坐标至少要 3 条 `Adds`（三个不同的标量），
`x²` 至少 3 条 `Mul` ⇒ **8 条，一条都减不掉**。

要压到 5 条只有两条路，**都改舍入**：

1. **展开式** `d² = |x|² - 2x·y + |y|²`：`|x|²` 可整批预建（摊销），逐查询只剩 `3 Mul + 2 Add`= 5 条；
   但 `|x|² - 2x·y` 是**大数相减**，同一 lane 的舍入结果与 `(x-y)²` 不同 ⇒ 命中判据 `d2 <= r2` 在边界上会翻 ⇒ 契约风险。
2. **FMA / `Axpy`**：单次舍入，末位必变 ⇒ `AGENTS` §0.2 已闭。

另外两条"看起来能省"的写法实测**省不了 lane**：

- **把三个平方合成一条 3·`al` 的 `Mul`**：需要第三个坐标的 diff 与前两个**连续**落在同一块 3·`al` 缓冲里。
  本 shape 下 `Tb = min(4, NBB/as) = 2` ⇒ 一批 2 条查询要 6·`al` = 12 288 float = **48 KB**，UB 里没有（现用 162/188 KB）；
  只有 `rem == 1` 才放得下 3·`al`，而 `c1` 每核 4 条查询恒以 `rem=2` 成批 ⇒ **该支在 c1 上一次都不会跑**。
- **三条 diff 合成一条 `Add`**：需要一条 `Y = [y0]*al ++ [y1]*al ++ [y2]*al` 的向量，`Duplicate` 一个标量只能铺满整段
  ⇒ 造 `Y` 要 3 条 `Duplicate`，**净亏 2 条**（`Brcb` 一次只铺 8 lane/值，更差）。

⇒ **本包交付的是"8 条里的串行等待"而不是"更少的条数"**；这条下界本身就是交付物之一。

## 4. 预登记判据（发炮后按此裁决）

夹具：`c1` 同形（`m=75 K=32 D=3 fp16 n=2048 r_req=2.0`，`oracle3.py` 定 `R_used=2.080`），`blockDim` 由 host 定（c1 ⇒ 19）。

- **赢**：`c1 < 6.90 µs`（父包 7.097 ⇒ 需 −2.8%，即算术段 −0.20 µs 以上），**且** `c2/c7/c8` 同向（`< 6.894 / 7.313 / 7.244`）。
- **死**：`c1 >= 7.05 µs`（落在重复性 ±0.05 之外仍然没动）⇒ 算术段的串行等待不是成本项，`q-vs` 那条线也不要再往调度上投人。
- **中间态（6.90~7.05）**：算中性，**不发第二发**，只把"依赖深度不值钱"记进 `FACTS`。

## 5. 门禁记录（本机，2026-12-03）

- `python -X utf8 -B build\v2202_suite\run_suite.py v2334-arith5` ⇒ **34/34 PASS**（单元自检 PASS）。
- `python -X utf8 -B build\v2325_us_tu.py`（默认指向本包）⇒ **34/34 PASS**；末行「一次 Sort32 都没跑」是该脚本对 µs 键的**预期**提示，非失败。
- `build\c3diag.py v2334-arith5` ⇒ **无法运行**：该脚本把 `bool over = false;` 等锚点写死在 `v2314-c3-flat2d` 上，对本包 `AssertionError: anchor x0`。不是本包的问题，如实记。
- 910B2 `Task Duration` A/B 见 §6。

## 6. 910B2 A/B（`msprof op`，设备侧 `Task Duration(us)`，每点 5 发取中位，`blockDim=19`）

两包使用**同一套探针**：`us4f_patch.py` 的 `var=2`(prep 后 `return`) / `var=3`(每查询算完 `d2`+`CompareScalar` 后 `continue`) / `var=4`(完整)。

| 段 | 父包 `v2323-v2202-best` | 本包 | Δ |
|---|---|---|---|
| B = prep 后 | 5.500 | 5.300 | −0.20（噪声） |
| C = 算术+比较后 | 7.260 | 7.040 | −0.22（噪声） |
| D = 完整 | 7.920（复测 7.940） | 7.360（复测 7.840） | −0.56 / −0.10 ⇒ **不可复现** |
| **算术段 C−B** | **1.760** | **1.740** | **−0.02（−1.1 %）⇒ 0** |

**判决：零收益，不发炮。** 跨 install 漂移 0.78 µs（本包 D 自己就 7.36→7.84），只有同 install 内的 `C−B` 能抵掉漂移，
而它是 −0.02 µs。原因：算术段 **0.048 cycle/lane ≈ 20.7 lane/cycle**，已达本项目历史最好（紧凑循环 28 lane/cycle）的 74 %
⇒ 这段是**被 lane 数撑满的**，不是被依赖/屏障撑满的；合并 op 条数一条 lane 都省不掉。
与 `AGENTS` §0.5 第 3 条「依赖深度 0.00」第三次一致。详见 `build/us4f_arith5_REPORT.md` §4–§5。

## 7. sid

**未发**（本包只做了本地门禁 + 910B2 读数；没有任何判题机提交）。
